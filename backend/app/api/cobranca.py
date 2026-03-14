"""
Módulo: api/cobranca.py
Responsabilidade: Endpoints de cobrança Stripe — checkout, portal e webhooks.
SEGURANÇA: Stripe webhook valida assinatura ANTES de qualquer processamento.
"""
import asyncio
import json
from typing import Annotated

import stripe
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.config import obter_configuracoes
from app.nucleo.dependencias import obter_usuario_atual
from app.esquemas.comum import RespostaBase

_cfg = obter_configuracoes()
stripe.api_key = _cfg.stripe_secret_key

roteador = APIRouter()
UsuarioAtual = Annotated[object, Depends(obter_usuario_atual)]


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _garantir_cliente_stripe(usuario, sessao: AsyncSession) -> str:
    """Cria ou retorna o Stripe customer_id do usuário."""
    if usuario.stripe_cliente_id:
        return usuario.stripe_cliente_id

    cliente = await asyncio.to_thread(
        stripe.Customer.create,
        email=usuario.email,
        name=usuario.nome,
        metadata={"usuario_id": str(usuario.id)},
    )
    usuario.stripe_cliente_id = cliente.id
    await sessao.commit()
    return cliente.id


# ── Endpoints ─────────────────────────────────────────────────────────────────

@roteador.post(
    "/checkout",
    response_model=RespostaBase[dict],
    summary="Criar sessão de checkout Stripe",
)
async def criar_checkout(
    usuario: UsuarioAtual,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    plano_id: str = Body(..., embed=True),
):
    """
    Cria sessão de Stripe Checkout para upgrade de plano.
    Retorna URL da página de pagamento hospedada pelo Stripe.
    """
    import uuid as uuid_mod
    from app.modelos.plano import Plano

    try:
        uid = uuid_mod.UUID(plano_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="plano_id inválido")

    resultado = await sessao.execute(select(Plano).where(Plano.id == uid))
    plano = resultado.scalar_one_or_none()
    if plano is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plano não encontrado")
    if not plano.stripe_price_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Plano sem preço configurado no Stripe",
        )

    stripe_cliente_id = await _garantir_cliente_stripe(usuario, sessao)

    sessao_checkout = await asyncio.to_thread(
        stripe.checkout.Session.create,
        customer=stripe_cliente_id,
        payment_method_types=["card"],
        line_items=[{"price": plano.stripe_price_id, "quantity": 1}],
        mode="subscription",
        success_url="https://app.afiliadoia.com/dashboard?checkout=success",
        cancel_url="https://app.afiliadoia.com/planos?checkout=cancelled",
        metadata={"usuario_id": str(usuario.id), "plano_id": plano_id},
    )
    return RespostaBase.sucesso({"url": sessao_checkout.url, "session_id": sessao_checkout.id})


@roteador.post(
    "/portal",
    response_model=RespostaBase[dict],
    summary="Acessar Customer Portal Stripe",
)
async def acessar_portal(
    usuario: UsuarioAtual,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """
    Gera URL do Customer Portal do Stripe.
    Permite: trocar plano, atualizar cartão, cancelar assinatura.
    """
    if not usuario.stripe_cliente_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhuma assinatura ativa encontrada",
        )

    portal = await asyncio.to_thread(
        stripe.billing_portal.Session.create,
        customer=usuario.stripe_cliente_id,
        return_url="https://app.afiliadoia.com/configuracoes",
    )
    return RespostaBase.sucesso({"url": portal.url})


@roteador.post(
    "/webhook",
    status_code=status.HTTP_200_OK,
    summary="Receber webhooks do Stripe",
    include_in_schema=False,
)
async def receber_webhook(
    request: Request,
    stripe_signature: Annotated[str, Header(alias="stripe-signature")],
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """
    Processa webhooks do Stripe.
    Eventos:
      - invoice.paid → status=ATIVO
      - customer.subscription.deleted → status=CANCELADO
      - invoice.payment_failed → status=SUSPENSO
      - customer.subscription.updated → atualiza plano
      - customer.subscription.trial_will_end → agenda email
    """
    from app.modelos.usuario import Usuario, StatusUsuario
    from app.modelos.plano import Plano
    from app.worker import tarefa_enviar_email_trial

    corpo = await request.body()

    try:
        evento = await asyncio.to_thread(
            stripe.Webhook.construct_event,
            corpo,
            stripe_signature,
            _cfg.stripe_webhook_secret,
        )
    except stripe.error.SignatureVerificationError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assinatura do webhook inválida",
        )

    tipo = evento["type"]
    dados = evento["data"]["object"]

    async def _usuario_por_cliente(stripe_cliente_id: str):
        res = await sessao.execute(
            select(Usuario).where(Usuario.stripe_cliente_id == stripe_cliente_id)
        )
        return res.scalar_one_or_none()

    if tipo == "invoice.paid":
        cliente_id = dados.get("customer")
        usuario = await _usuario_por_cliente(cliente_id)
        if usuario and usuario.status != StatusUsuario.ATIVO:
            usuario.status = StatusUsuario.ATIVO
            await sessao.commit()

    elif tipo == "customer.subscription.deleted":
        cliente_id = dados.get("customer")
        usuario = await _usuario_por_cliente(cliente_id)
        if usuario:
            usuario.status = StatusUsuario.CANCELADO
            await sessao.commit()

    elif tipo == "invoice.payment_failed":
        cliente_id = dados.get("customer")
        usuario = await _usuario_por_cliente(cliente_id)
        if usuario and usuario.status == StatusUsuario.ATIVO:
            usuario.status = StatusUsuario.SUSPENSO
            await sessao.commit()

    elif tipo == "customer.subscription.updated":
        stripe_price_id = None
        items = dados.get("items", {}).get("data", [])
        if items:
            stripe_price_id = items[0].get("price", {}).get("id")

        if stripe_price_id:
            res_plano = await sessao.execute(
                select(Plano).where(Plano.stripe_price_id == stripe_price_id)
            )
            plano = res_plano.scalar_one_or_none()
            if plano:
                cliente_id = dados.get("customer")
                usuario = await _usuario_por_cliente(cliente_id)
                if usuario:
                    usuario.plano_id = plano.id
                    await sessao.commit()

    elif tipo == "customer.subscription.trial_will_end":
        cliente_id = dados.get("customer")
        trial_end = dados.get("trial_end")
        usuario = await _usuario_por_cliente(cliente_id)
        if usuario and trial_end:
            from datetime import datetime, timezone
            expira = datetime.fromtimestamp(trial_end, tz=timezone.utc)
            agora = datetime.now(timezone.utc)
            dias = max(0, (expira - agora).days)
            tarefa_enviar_email_trial.delay(str(usuario.id), dias)

    return {"status": "ok", "evento": tipo}
