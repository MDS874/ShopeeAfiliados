"""
Módulo: modulos/afiliados/shopee.py
Responsabilidade: Geração de links de afiliado Shopee usando credenciais do cliente.
REGRA CRÍTICA: NUNCA usar credenciais do sistema para gerar link do cliente.

Fluxo:
1. Buscar credenciais criptografadas do cliente (contas_afiliado)
2. Descriptografar credenciais Fernet
3. Chamar API Shopee ProductLink com app_id e secret_key do cliente
4. Retornar short_link personalizado

Docs da API: https://open.shopee.com/documents/v2/v2.product.get_product_link
"""
import hashlib
import time
import uuid
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum
from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger
from app.nucleo.seguranca import descriptografar_credenciais

logger = obter_logger("afiliadoia.modulos.afiliados.shopee")
_cfg = obter_configuracoes()


async def gerar_link_afiliado_shopee(
    produto_id: str,
    usuario_id: uuid.UUID,
    sessao: AsyncSession,
) -> Optional[str]:
    """
    Gera link de afiliado Shopee usando as credenciais do cliente.
    
    Args:
        produto_id: ID do produto na Shopee (ex: "123456789")
        usuario_id: UUID do usuário que receberá a comissão
        sessao: Sessão assíncrona SQLAlchemy
    
    Returns:
        URL curta de afiliado ou None se falhar
    
    Raises:
        ValueError: Se credenciais do cliente não existirem ou estiverem inválidas
        httpx.HTTPStatusError: Se API Shopee retornar erro
    """
    # 1. Buscar credenciais do cliente
    res = await sessao.execute(
        select(ContaAfiliado).where(
            ContaAfiliado.usuario_id == usuario_id,
            ContaAfiliado.marketplace == MarketplaceEnum.SHOPEE,
        )
    )
    conta = res.scalar_one_or_none()
    
    if conta is None:
        logger.warning(
            f"Cliente {usuario_id} não possui credenciais Shopee cadastradas",
            extra={"usuario_id": str(usuario_id)}
        )
        raise ValueError(
            "Cliente não possui credenciais Shopee. "
            "Configure suas credenciais em Configurações > Contas de Afiliado."
        )
    
    # 2. Descriptografar credenciais (NUNCA logar isso!)
    try:
        credenciais = descriptografar_credenciais(conta.credenciais)
    except Exception as exc:
        logger.error(
            f"Falha ao descriptografar credenciais Shopee do cliente {usuario_id}",
            extra={"usuario_id": str(usuario_id), "erro": str(exc)}
        )
        raise ValueError("Credenciais corrompidas. Entre em contato com o suporte.")
    
    app_id = credenciais.get("app_id")
    secret_key = credenciais.get("secret_key")
    
    if not app_id or not secret_key:
        logger.error(
            f"Credenciais Shopee do cliente {usuario_id} incompletas",
            extra={"usuario_id": str(usuario_id), "tem_app_id": bool(app_id), "tem_secret": bool(secret_key)}
        )
        raise ValueError("Credenciais incompletas. Reconfigure suas credenciais Shopee.")
    
    # 3. Chamar API Shopee ProductLink
    try:
        link = await _chamar_api_shopee_link(
            produto_id=produto_id,
            app_id=app_id,
            secret_key=secret_key,
        )
        logger.info(
            f"Link de afiliado gerado com sucesso para produto {produto_id}",
            extra={"usuario_id": str(usuario_id), "produto_id": produto_id}
        )
        return link
    except Exception as exc:
        logger.error(
            f"Falha ao gerar link Shopee via API para cliente {usuario_id}",
            extra={"usuario_id": str(usuario_id), "produto_id": produto_id, "erro": str(exc)}
        )
        raise


async def _chamar_api_shopee_link(
    produto_id: str,
    app_id: str,
    secret_key: str,
) -> str:
    """
    Chama API Shopee para gerar link de afiliado curto.
    
    Endpoint: POST /api/v3/affiliate/product/get_product_link
    Autenticação: SHA256(path + timestamp + app_id + secret_key)
    
    Docs: https://open.shopee.com/documents/v2/v2.product.get_product_link
    """
    timestamp = int(time.time())
    path = "/api/v3/affiliate/product/get_product_link"
    
    # Gerar assinatura
    base_string = f"{path}{timestamp}{app_id}{secret_key}"
    sign = hashlib.sha256(base_string.encode()).hexdigest()
    
    url = f"{_cfg.shopee_base_url}{path}"
    headers = {
        "Content-Type": "application/json",
    }
    params = {
        "app_id": app_id,
        "timestamp": timestamp,
        "sign": sign,
    }
    
    payload = {
        "item_id": int(produto_id),
        "sub_id": "",  # Opcional: para tracking adicional
    }
    
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            url,
            headers=headers,
            params=params,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        
        if "short_link" in data:
            return data["short_link"]
        elif "data" in data and "short_link" in data["data"]:
            return data["data"]["short_link"]
        else:
            logger.error(
                "Resposta inesperada da API Shopee ProductLink",
                extra={"response": data}
            )
            raise ValueError("API Shopee retornou resposta sem short_link")


async def gerar_short_link_cupom(
    origin_url: str,
    usuario_id: uuid.UUID,
    sessao: AsyncSession,
) -> Optional[str]:
    """
    Converte uma URL Shopee de cupom/categoria em link afiliado curto usando
    o `generateShortLink` GraphQL com as credenciais do cliente.

    Args:
        origin_url: URL Shopee original do cupom ou página de destino
        usuario_id: UUID do usuário afiliado
        sessao: Sessão assíncrona SQLAlchemy

    Returns:
        URL curta de afiliado ou None se falhar (sem credenciais ou erro na API)
    """
    from app.modulos.scraper.shopee import gerar_link_curto_graphql

    # 1. Buscar credenciais do cliente
    res = await sessao.execute(
        select(ContaAfiliado).where(
            ContaAfiliado.usuario_id == usuario_id,
            ContaAfiliado.marketplace == MarketplaceEnum.SHOPEE,
        )
    )
    conta = res.scalar_one_or_none()

    if conta is None:
        logger.warning(
            "gerar_short_link_cupom: cliente sem credenciais Shopee",
            extra={"usuario_id": str(usuario_id)},
        )
        return None

    try:
        credenciais = descriptografar_credenciais(conta.credenciais)
    except Exception as exc:
        logger.error(
            "gerar_short_link_cupom: falha ao descriptografar credenciais",
            extra={"usuario_id": str(usuario_id), "erro": str(exc)},
        )
        return None

    app_id = credenciais.get("app_id")
    secret_key = credenciais.get("secret_key")

    if not app_id or not secret_key:
        logger.error(
            "gerar_short_link_cupom: credenciais incompletas",
            extra={"usuario_id": str(usuario_id)},
        )
        return None

    # 2. Chamar mutation generateShortLink
    short_link = await gerar_link_curto_graphql(origin_url, app_id, secret_key)
    if short_link:
        logger.info(
            "gerar_short_link_cupom: link gerado com sucesso",
            extra={"usuario_id": str(usuario_id), "origin_url": origin_url, "short_link": short_link},
        )
    return short_link

