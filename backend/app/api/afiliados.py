"""
Módulo: api/afiliados.py
Responsabilidade: Gerenciamento de credenciais de afiliado por marketplace.
Permite ao usuário cadastrar, atualizar e remover suas próprias chaves Shopee
para geração de links de afiliado personalizados.

SEGURANÇA:
- Credenciais são criptografadas antes de persistir (Fernet AES-256).
- Endpoints NUNCA retornam as credenciais em texto plano.
- Apenas o status e metadados são expostos.
"""
import json
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.nucleo.seguranca import criptografar_credenciais
from app.esquemas.comum import RespostaBase

roteador = APIRouter()
logger = logging.getLogger("afiliadoia.afiliados")


# ── Schemas ───────────────────────────────────────────────────────────────────

class CredenciaisShopeeEntrada(BaseModel):
    app_id: str = Field(..., min_length=1, max_length=100, description="App ID do programa de afiliados Shopee")
    secret_key: str = Field(..., min_length=1, max_length=200, description="Secret Key do programa de afiliados Shopee")


class StatusCredenciaisShopee(BaseModel):
    configurado: bool
    app_id_prefixo: str | None = None   # Ex: "12345..." — prefixo mascarado
    status: str | None = None           # ativo | expirado | invalido
    criado_em: str | None = None
    atualizado_em: str | None = None


# ── GET /afiliados/shopee ─────────────────────────────────────────────────────

@roteador.get(
    "/shopee",
    response_model=RespostaBase[StatusCredenciaisShopee],
    summary="Status das credenciais Shopee do usuário",
)
async def obter_status_shopee(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna se o usuário tem credenciais Shopee configuradas e seu status.
    Nunca retorna as credenciais em texto plano.
    """
    from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum

    res = await sessao.execute(
        select(ContaAfiliado).where(
            ContaAfiliado.usuario_id == usuario.id,
            ContaAfiliado.marketplace == MarketplaceEnum.SHOPEE,
        )
    )
    conta = res.scalar_one_or_none()

    if conta is None:
        return RespostaBase.sucesso(StatusCredenciaisShopee(configurado=False))

    # Extrair prefixo mascarado do app_id (apenas metadado, não expõe a chave)
    app_id_prefixo = (conta.id_afiliado[:6] + "...") if conta.id_afiliado else None

    return RespostaBase.sucesso(StatusCredenciaisShopee(
        configurado=True,
        app_id_prefixo=app_id_prefixo,
        status=conta.status.value,
        criado_em=conta.criado_em.isoformat() if conta.criado_em else None,
        atualizado_em=None,
    ))


# ── PUT /afiliados/shopee ─────────────────────────────────────────────────────

@roteador.put(
    "/shopee",
    response_model=RespostaBase[StatusCredenciaisShopee],
    summary="Salvar ou atualizar credenciais Shopee",
)
async def salvar_credenciais_shopee(
    body: CredenciaisShopeeEntrada,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Cria ou substitui as credenciais Shopee do usuário.
    As credenciais são criptografadas com Fernet antes de persistir.
    """
    from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum, StatusContaAfiliado

    # Criptografar credenciais antes de salvar
    credenciais_json = json.dumps({"app_id": body.app_id, "secret_key": body.secret_key})
    credenciais_enc = criptografar_credenciais(credenciais_json)

    res = await sessao.execute(
        select(ContaAfiliado).where(
            ContaAfiliado.usuario_id == usuario.id,
            ContaAfiliado.marketplace == MarketplaceEnum.SHOPEE,
        )
    )
    conta = res.scalar_one_or_none()

    if conta is None:
        conta = ContaAfiliado(
            usuario_id=usuario.id,
            marketplace=MarketplaceEnum.SHOPEE,
            id_afiliado=body.app_id,
            credenciais=credenciais_enc,
            status=StatusContaAfiliado.ATIVO,
        )
        sessao.add(conta)
        logger.info("Credenciais Shopee criadas", extra={"usuario_id": str(usuario.id)})
    else:
        conta.id_afiliado = body.app_id
        conta.credenciais = credenciais_enc
        conta.status = StatusContaAfiliado.ATIVO
        logger.info("Credenciais Shopee atualizadas", extra={"usuario_id": str(usuario.id)})

    await sessao.commit()
    await sessao.refresh(conta)

    app_id_prefixo = (conta.id_afiliado[:6] + "...") if conta.id_afiliado else None
    return RespostaBase.sucesso(StatusCredenciaisShopee(
        configurado=True,
        app_id_prefixo=app_id_prefixo,
        status=conta.status.value,
        criado_em=conta.criado_em.isoformat() if conta.criado_em else None,
    ))


# ── DELETE /afiliados/shopee ──────────────────────────────────────────────────

@roteador.delete(
    "/shopee",
    response_model=RespostaBase[dict],
    summary="Remover credenciais Shopee",
)
async def remover_credenciais_shopee(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Remove as credenciais Shopee do usuário.
    Links de afiliado passarão a usar o link padrão do produto como fallback.
    """
    from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum

    res = await sessao.execute(
        select(ContaAfiliado).where(
            ContaAfiliado.usuario_id == usuario.id,
            ContaAfiliado.marketplace == MarketplaceEnum.SHOPEE,
        )
    )
    conta = res.scalar_one_or_none()

    if conta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma credencial Shopee configurada.",
        )

    await sessao.delete(conta)
    await sessao.commit()
    logger.info("Credenciais Shopee removidas", extra={"usuario_id": str(usuario.id)})
    return RespostaBase.sucesso({"removido": True})


# ── POST /afiliados/shopee/testar ─────────────────────────────────────────────

@roteador.post(
    "/shopee/testar",
    response_model=RespostaBase[dict],
    summary="Testar credenciais Shopee cadastradas",
)
async def testar_credenciais_shopee(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Faz uma chamada de teste à API Shopee com as credenciais do usuário.
    Retorna {valido: true} se autenticação for bem-sucedida.
    """
    from app.modulos.afiliados.shopee import gerar_link_afiliado_shopee

    try:
        # Produto de teste conhecido na Shopee Brasil (ID estável)
        TEST_ITEM_ID = "11879660"
        link = await gerar_link_afiliado_shopee(TEST_ITEM_ID, usuario.id, sessao)
        return RespostaBase.sucesso({"valido": True, "link_teste": link})
    except ValueError as exc:
        return RespostaBase.sucesso({"valido": False, "erro": str(exc)})
    except Exception as exc:
        logger.warning(
            "Falha ao testar credenciais Shopee",
            extra={"usuario_id": str(usuario.id), "erro": str(exc)},
        )
        return RespostaBase.sucesso({"valido": False, "erro": "Credenciais inválidas ou API indisponível."})


# ── POST /afiliados/shopee/link ───────────────────────────────────────────────

class SolicitarLinkEntrada(BaseModel):
    shopee_product_id: str = Field(..., min_length=1, max_length=200, description="ID do produto na Shopee")


class LinkAfiliadoResposta(BaseModel):
    link: str
    cache: bool = False  # True se retornado do cache, False se recém-gerado


@roteador.post(
    "/shopee/link",
    response_model=RespostaBase[LinkAfiliadoResposta],
    summary="Gerar ou recuperar link de afiliado Shopee para um produto",
)
async def obter_link_afiliado_shopee(
    body: SolicitarLinkEntrada,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna o link de afiliado Shopee para o produto informado, usando as
    credenciais do usuário. O link é armazenado em cache para evitar chamadas
    repetidas à API da Shopee (economia de recursos e respeito aos rate limits).

    - Se o link já foi gerado anteriormente → retorna do cache instantaneamente.
    - Se não existe → gera via API Shopee, salva no cache e retorna.

    Requer que o usuário tenha credenciais Shopee configuradas em Configurações.
    """
    from app.modelos.link_afiliado_cache import LinkAfiliadoCache
    from app.modulos.afiliados.shopee import gerar_link_afiliado_shopee
    import uuid as _uuid

    MARKETPLACE = "shopee"

    # 1. Verificar cache
    res = await sessao.execute(
        select(LinkAfiliadoCache).where(
            LinkAfiliadoCache.usuario_id == usuario.id,
            LinkAfiliadoCache.marketplace == MARKETPLACE,
            LinkAfiliadoCache.produto_externo_id == body.shopee_product_id,
        )
    )
    cache = res.scalar_one_or_none()

    if cache is not None:
        logger.info(
            "Link Shopee retornado do cache",
            extra={"usuario_id": str(usuario.id), "produto_id": body.shopee_product_id},
        )
        return RespostaBase.sucesso(LinkAfiliadoResposta(link=cache.link, cache=True))

    # 2. Gerar novo link via API Shopee
    try:
        link = await gerar_link_afiliado_shopee(body.shopee_product_id, usuario.id, sessao)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        logger.error(
            "Falha ao gerar link Shopee",
            extra={"usuario_id": str(usuario.id), "produto_id": body.shopee_product_id, "erro": str(exc)},
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Falha ao gerar link via API Shopee. Tente novamente.",
        )

    if not link:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="API Shopee retornou link vazio.",
        )

    # 3. Salvar no cache
    novo_cache = LinkAfiliadoCache(
        id=_uuid.uuid4(),
        usuario_id=usuario.id,
        marketplace=MARKETPLACE,
        produto_externo_id=body.shopee_product_id,
        link=link,
    )
    sessao.add(novo_cache)
    await sessao.commit()

    logger.info(
        "Link Shopee gerado e cacheado",
        extra={"usuario_id": str(usuario.id), "produto_id": body.shopee_product_id},
    )
    return RespostaBase.sucesso(LinkAfiliadoResposta(link=link, cache=False))
