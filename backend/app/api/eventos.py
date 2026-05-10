"""
Módulo: api/eventos.py
Responsabilidade: Endpoints de rastreamento de eventos de clique/compra.

Recebe eventos quando um usuário clica ou confirma compra via link afiliado.
Registra na tabela click_events e dispara o feedback loop da persona.
"""
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.esquemas.comum import RespostaBase

roteador = APIRouter()


class RegistrarEventoEntrada(BaseModel):
    """Payload para registrar um evento de clique ou compra."""
    produto_id: UUID
    persona_id: UUID
    acao: str = "clique"          # "clique" | "compra"
    referencia: Optional[str] = None  # UTM param ou shortcode do link


@roteador.post(
    "/clique",
    response_model=RespostaBase[dict],
    status_code=status.HTTP_201_CREATED,
    summary="Registrar evento de clique ou compra em link afiliado",
)
async def registrar_evento_clique(
    dados: RegistrarEventoEntrada,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Registra um clique (``acao="clique"``) ou compra (``acao="compra"``) em
    link afiliado enviado via WhatsApp e retroalimenta o perfil da persona.

    O feedback reforça os ``category_id_scores`` e ``categorias_interesse_score``
    no ``fetch_profile`` da persona com base nos atributos do produto.

    - **clique** → peso 1
    - **compra** → peso 3 (compra vale três vezes mais)
    """
    from app.modelos.produto_shopee import ProdutoShopee
    from app.modelos.persona import Persona
    from app.modelos.click_event import ClickEvent, TipoEvento
    from app.modulos.classificador.feedback_clique import processar_feedback_clique

    if dados.acao not in ("clique", "compra"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Campo 'acao' deve ser 'clique' ou 'compra'.",
        )

    # Verificar produto existe
    res_prod = await sessao.execute(
        select(ProdutoShopee).where(ProdutoShopee.id == dados.produto_id)
    )
    produto = res_prod.scalar_one_or_none()
    if not produto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Produto não encontrado.",
        )

    # Verificar persona pertence ao usuário autenticado
    res_persona = await sessao.execute(
        select(Persona).where(
            Persona.id == dados.persona_id,
            Persona.usuario_id == usuario.id,
        )
    )
    persona = res_persona.scalar_one_or_none()
    if not persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Persona não encontrada.",
        )

    # Registrar evento
    evento = ClickEvent(
        produto_id=dados.produto_id,
        persona_id=dados.persona_id,
        usuario_id=usuario.id,
        acao=TipoEvento(dados.acao),
        referencia=dados.referencia,
    )
    sessao.add(evento)

    # Processar feedback na persona
    processar_feedback_clique(persona, produto, dados.acao)

    await sessao.commit()

    return RespostaBase.sucesso({
        "evento_id": str(evento.id),
        "acao": dados.acao,
        "persona_id": str(dados.persona_id),
        "produto_id": str(dados.produto_id),
    })
