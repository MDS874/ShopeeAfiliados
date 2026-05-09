"""
Módulo: api/webhooks.py
Responsabilidade: Receber eventos da Evolution API via webhook.
Detecta links Shopee em mensagens de grupo e enfileira conversão para link afiliado.
"""
import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modelos.produto_shopee import GrupoMonitorado, MensagemMonitorada, ProdutoClonado, StatusConversao
from app.modelos.usuario import Usuario
from app.nucleo.banco import obter_sessao
from app.nucleo.registrador import obter_logger

roteador = APIRouter()
logger = obter_logger("afiliadoia.api.webhooks")

# Padrões de URL da Shopee detectáveis em mensagens
_PADRAO_SHOPEE = re.compile(
    r"https?://(?:s\.shopee\.com\.br|shopee\.com\.br|shope\.ee)"
    r"[^\s<>\"']*",
    re.IGNORECASE,
)

_PADRAO_URL_GERAL = re.compile(
    r"https?://[^\s<>\"']+",
    re.IGNORECASE,
)


def _extrair_urls_shopee(texto: str) -> tuple[list[str], list[str]]:
    """
    Extrai todas as URLs e especificamente as URLs da Shopee de um texto.

    Returns:
        Tuple (todas_urls, urls_shopee)
    """
    todas = _PADRAO_URL_GERAL.findall(texto or "")
    shopee = _PADRAO_SHOPEE.findall(texto or "")
    return todas, shopee


def _resolver_usuario_da_instancia(instancia_id: str) -> str | None:
    """
    Extrai o usuario_id a partir do nome da instância Evolution.
    Convenção: nome da instância = "usuario_{uuid}" ou "evolution_{uuid}".
    """
    for prefixo in ("usuario_", "evolution_"):
        if instancia_id.startswith(prefixo):
            return instancia_id[len(prefixo):]
    return None


@roteador.post(
    "/evolution/{instancia_id}/upsert",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Webhook de mensagens da Evolution API",
)
async def receber_webhook_evolution(
    instancia_id: str,
    request: Request,
    sessao: AsyncSession = Depends(obter_sessao),
):
    """
    Endpoint chamado pela Evolution API quando uma nova mensagem chega.
    Filtra mensagens de grupos monitorados, detecta links Shopee e
    salva MensagemMonitorada para análise posterior.
    """
    try:
        corpo: dict[str, Any] = await request.json()
    except Exception:
        # Payload inválido — retornar 204 para não gerar retentativas da Evolution
        return

    # Ignorar eventos que não são mensagens de grupo
    tipo_evento = corpo.get("event") or corpo.get("type") or ""
    if "message" not in tipo_evento.lower() and "upsert" not in tipo_evento.lower():
        return

    dados_msg = corpo.get("data") or corpo.get("message") or {}
    if not dados_msg:
        return

    # Identificar grupo de origem
    key = dados_msg.get("key") or {}
    remote_jid: str = key.get("remoteJid") or dados_msg.get("remoteJid") or ""
    if not remote_jid.endswith("@g.us"):
        return  # Não é grupo, ignorar

    # Extrair texto
    msg_content = dados_msg.get("message") or {}
    texto: str = (
        msg_content.get("conversation")
        or (msg_content.get("extendedTextMessage") or {}).get("text")
        or ""
    )

    # Extrair URLs independente do texto ter Shopee ou não
    todas_urls, urls_shopee = _extrair_urls_shopee(texto)
    tem_shopee = len(urls_shopee) > 0

    # Identificar usuário pela instância
    usuario_id_str = _resolver_usuario_da_instancia(instancia_id)
    if not usuario_id_str:
        logger.debug("Instância %s não mapeada para usuário", instancia_id)
        return

    try:
        import uuid as uuid_mod
        usuario_uuid = uuid_mod.UUID(usuario_id_str)
    except ValueError:
        return

    # Verificar se o grupo está sendo monitorado
    res_monitor = await sessao.execute(
        select(GrupoMonitorado).where(
            GrupoMonitorado.usuario_id == usuario_uuid,
            GrupoMonitorado.group_jid == remote_jid,
            GrupoMonitorado.ativo == True,  # noqa: E712
        )
    )
    grupo_monitor = res_monitor.scalar_one_or_none()

    # Processar apenas se monitorado e tem Shopee (ou captura_todas_mensagens)
    if not grupo_monitor:
        return
    if not tem_shopee and not grupo_monitor.capturar_todas_mensagens:
        return

    # Extrair metadados da mensagem
    agora = datetime.now(timezone.utc)
    sender_jid: str = key.get("participant") or key.get("fromMe") and instancia_id or ""
    nome_grupo: str = (dados_msg.get("pushName") or corpo.get("instanceName") or "")[:300]

    # Salvar mensagem monitorada
    mensagem = MensagemMonitorada(
        usuario_id=usuario_uuid,
        group_jid=remote_jid,
        nome_grupo=nome_grupo or None,
        sender_jid=sender_jid or None,
        texto_mensagem=texto or None,
        urls_encontradas=todas_urls or None,
        urls_shopee=urls_shopee or None,
        tem_link_shopee=tem_shopee,
        recebida_em=agora,
        dia_semana=agora.weekday(),
        hora_do_dia=agora.hour,
        processada=False,
    )
    sessao.add(mensagem)
    await sessao.flush()

    # Enfileirar conversão para link afiliado
    if tem_shopee:
        for url in urls_shopee:
            produto_clonado = ProdutoClonado(
                usuario_id=usuario_uuid,
                mensagem_id=mensagem.id,
                url_original=url,
                url_afiliado=None,
                status_conversao=StatusConversao.PENDENTE,
                enviado_para_grupos=False,
                criado_em=agora,
            )
            sessao.add(produto_clonado)

    await sessao.commit()

    if tem_shopee:
        logger.info(
            "Webhook: %d link(s) Shopee capturado(s) de grupo=%s usuario=%s",
            len(urls_shopee),
            remote_jid,
            usuario_id_str,
        )
