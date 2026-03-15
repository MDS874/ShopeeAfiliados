"""
Módulo: api/ofertas.py
Responsabilidade: Endpoints para consultar ofertas classificadas pelo Gemini,
listar ofertas brutas do scraper e disparar scraping manualmente.
"""
import logging
import uuid
from typing import Annotated, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.esquemas.comum import RespostaBase, RespostaPaginada
from app.esquemas.oferta import ClassificacaoResposta, OfertaClassificadaResposta, OfertaResposta
from app.modelos.classificacao_ia import ClassificacaoIA
from app.modelos.oferta import Oferta
from app.modelos.persona import Persona
from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual

roteador = APIRouter()
logger = logging.getLogger("afiliadoia.ofertas")


@roteador.get(
    "",
    response_model=RespostaBase[RespostaPaginada[OfertaClassificadaResposta]],
    summary="Listar ofertas classificadas para o usuário",
)
async def listar_ofertas_classificadas(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    persona_id: Optional[uuid.UUID] = Query(None, description="Filtrar por persona específica"),
    marketplace: Optional[str] = Query(None, description="Filtrar por marketplace: ml | amazon | shopee"),
    apenas_aprovadas: bool = Query(True, description="Retornar apenas aprovadas pelo Gemini"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
):
    """
    Lista ofertas classificadas pelo Gemini para as personas do usuário.
    Por padrão retorna apenas as aprovadas (pontuação >= limiar da persona).
    """
    # Verificar persona pertence ao usuário (se filtro fornecido)
    if persona_id:
        resultado = await sessao.execute(
            select(Persona).where(
                Persona.id == persona_id,
                Persona.usuario_id == usuario.id,
                Persona.ativa == True,  # noqa: E712
            )
        )
        persona = resultado.scalar_one_or_none()
        if persona is None:
            return RespostaBase.sucesso(
                RespostaPaginada.criar(itens=[], total=0, pagina=pagina, por_pagina=por_pagina)
            )
        persona_ids = [persona_id]
    else:
        # Todas as personas ativas do usuário
        res_personas = await sessao.execute(
            select(Persona.id).where(
                Persona.usuario_id == usuario.id,
                Persona.ativa == True,  # noqa: E712
            )
        )
        persona_ids = list(res_personas.scalars().all())
        if not persona_ids:
            return RespostaBase.sucesso(
                RespostaPaginada.criar(itens=[], total=0, pagina=pagina, por_pagina=por_pagina)
            )

    # Query base — ClassificacaoIA JOIN Oferta
    stmt_base = (
        select(ClassificacaoIA)
        .join(Oferta, ClassificacaoIA.oferta_id == Oferta.id)
        .where(ClassificacaoIA.persona_id.in_(persona_ids))
        .options(selectinload(ClassificacaoIA.oferta))
    )

    if apenas_aprovadas:
        stmt_base = stmt_base.where(ClassificacaoIA.aprovado == True)  # noqa: E712

    if marketplace:
        stmt_base = stmt_base.where(Oferta.marketplace == marketplace)

    # Total
    stmt_count = select(func.count()).select_from(stmt_base.subquery())
    total = await sessao.scalar(stmt_count) or 0

    # Paginação — ordenar por pontuação decrescente
    stmt_pag = (
        stmt_base
        .order_by(ClassificacaoIA.pontuacao.desc(), ClassificacaoIA.classificado_em.desc())
        .offset((pagina - 1) * por_pagina)
        .limit(por_pagina)
    )
    resultado = await sessao.execute(stmt_pag)
    classificacoes = list(resultado.scalars().all())

    itens = [
        OfertaClassificadaResposta(
            oferta=OfertaResposta.model_validate(cls.oferta),
            classificacao=ClassificacaoResposta.model_validate(cls),
        )
        for cls in classificacoes
    ]

    return RespostaBase.sucesso(
        RespostaPaginada.criar(
            itens=itens,
            total=total,
            pagina=pagina,
            por_pagina=por_pagina,
        )
    )


# ── GET /ofertas/todas — listar ofertas brutas (sem classificação) ────────

@roteador.get(
    "/todas",
    response_model=RespostaBase[RespostaPaginada[OfertaResposta]],
    summary="Listar todas as ofertas coletadas pelo scraper",
)
async def listar_todas_ofertas(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    marketplace: Optional[str] = Query(None, description="Filtrar por marketplace: ml | amazon | shopee"),
    busca: Optional[str] = Query(None, description="Buscar no título"),
    desconto_min: Optional[float] = Query(None, ge=0, le=100, description="Desconto mínimo (%)"),
    ordenar: str = Query("recente", description="Ordenação: recente | desconto | preco_asc | preco_desc | avaliacao"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
):
    """
    Lista TODAS as ofertas do banco, independente de classificação.
    Usado na tela de Ofertas para o usuário ver o resultado do scraper.
    """
    stmt_base = select(Oferta)

    if marketplace:
        stmt_base = stmt_base.where(Oferta.marketplace == marketplace)

    if busca:
        stmt_base = stmt_base.where(Oferta.titulo.ilike(f"%{busca}%"))

    if desconto_min is not None:
        stmt_base = stmt_base.where(Oferta.percentual_desconto >= desconto_min)

    # Total
    stmt_count = select(func.count()).select_from(stmt_base.subquery())
    total = await sessao.scalar(stmt_count) or 0

    # Ordenação
    if ordenar == "desconto":
        stmt_ord = stmt_base.order_by(Oferta.percentual_desconto.desc().nullslast())
    elif ordenar == "preco_asc":
        stmt_ord = stmt_base.order_by(Oferta.preco_atual.asc())
    elif ordenar == "preco_desc":
        stmt_ord = stmt_base.order_by(Oferta.preco_atual.desc())
    elif ordenar == "avaliacao":
        stmt_ord = stmt_base.order_by(Oferta.nota_media.desc().nullslast())
    else:  # recente
        stmt_ord = stmt_base.order_by(Oferta.capturado_em.desc())

    stmt_pag = stmt_ord.offset((pagina - 1) * por_pagina).limit(por_pagina)
    resultado = await sessao.execute(stmt_pag)
    ofertas = list(resultado.scalars().all())

    itens = [OfertaResposta.model_validate(o) for o in ofertas]

    return RespostaBase.sucesso(
        RespostaPaginada.criar(
            itens=itens,
            total=total,
            pagina=pagina,
            por_pagina=por_pagina,
        )
    )


# ── ML OAuth2 — autorização para usar a API do Mercado Livre ─────────────

@roteador.get(
    "/ml/auth-url",
    response_model=RespostaBase[dict],
    summary="Obter URL de autorização do Mercado Livre",
)
async def obter_url_auth_ml(
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna a URL que o administrador deve abrir no browser para autorizar
    o app no Mercado Livre. Após autorizar, o ML redireciona com um ?code=
    que deve ser enviado via POST /ofertas/ml/callback.
    """
    from app.nucleo.config import obter_configuracoes
    cfg = obter_configuracoes()

    if not cfg.ml_client_id or not cfg.ml_client_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ML_CLIENT_ID e ML_CLIENT_SECRET não configurados no .env",
        )

    from app.modulos.scraper.ml_auth import gerar_url_autorizacao, token_disponivel
    return RespostaBase.sucesso({
        "auth_url": gerar_url_autorizacao(),
        "token_ativo": token_disponivel(),
        "instrucoes": (
            "1. Abra auth_url no browser\n"
            "2. Autorize o aplicativo\n"
            "3. Copie o parâmetro 'code' da URL de callback\n"
            "4. Envie via POST /ofertas/ml/callback com body {\"code\": \"TG-xxx\"}"
        ),
    })


class MLCallbackRequest(BaseModel):
    """Body para enviar o code do ML após autorização."""
    code: str = Field(..., description="Código de autorização retornado pelo ML (TG-xxx)")


@roteador.post(
    "/ml/callback",
    response_model=RespostaBase[dict],
    summary="Trocar código de autorização do ML por access_token",
)
async def callback_auth_ml(
    body: MLCallbackRequest,
    usuario=Depends(obter_usuario_atual),
):
    """
    Recebe o authorization code do ML e troca por access_token.
    Após isso, o scraper poderá coletar ofertas automaticamente.
    """
    try:
        from app.modulos.scraper.ml_auth import trocar_code_por_token
        result = await trocar_code_por_token(body.code)
        return RespostaBase.sucesso({
            "status": "ok",
            "mensagem": "Token ML obtido com sucesso! O scraper já pode coletar ofertas.",
            "token_expira_em": int(result.get("expires_at", 0)),
            "tem_refresh_token": bool(result.get("refresh_token")),
        })
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:300] if exc.response else str(exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"ML rejeitou o código: {detail}",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro ao trocar código ML: {str(exc)}",
        )


@roteador.get(
    "/ml/status",
    response_model=RespostaBase[dict],
    summary="Verificar status da autenticação ML",
)
async def status_auth_ml(
    usuario=Depends(obter_usuario_atual),
):
    """Verifica se há um token ML válido disponível."""
    from app.modulos.scraper.ml_auth import token_disponivel, obter_access_token
    from app.nucleo.config import obter_configuracoes
    cfg = obter_configuracoes()

    tem_credenciais = bool(cfg.ml_client_id and cfg.ml_client_secret)
    tem_token = token_disponivel()

    # Tenta validar o token
    token_valido = False
    if tem_token:
        token = await obter_access_token()
        if token:
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(
                        "https://api.mercadolibre.com/sites/MLB",
                        headers={"Authorization": f"Bearer {token}"},
                    )
                    token_valido = resp.status_code == 200
            except Exception:
                pass

    return RespostaBase.sucesso({
        "credenciais_configuradas": tem_credenciais,
        "token_disponivel": tem_token,
        "token_valido": token_valido,
        "ml_client_id": cfg.ml_client_id[:8] + "..." if cfg.ml_client_id else None,
    })


# ── POST /ofertas/scraper/executar — disparar scraping manual ────────────

# ── POST /ofertas/scraper/executar — disparar scraping manual ────────────

class ScraperRequest(BaseModel):
    """Body para disparar scraping manual."""
    marketplace: str = Field("ml", description="Marketplace: ml (único suportado)")
    queries: list[str] | None = Field(None, description="Termos de busca (None = padrão)")
    limite: int = Field(20, ge=1, le=100, description="Máx ofertas por query")
    modo: str = Field("web", description="Modo de coleta — atualmente só 'web'")
    incluir_ofertas_dia: bool = Field(True, description="Incluir página de ofertas do dia do ML")


@roteador.post(
    "/scraper/executar",
    summary="Disparar scraping manual de ofertas",
)
async def executar_scraper(
    body: ScraperRequest,
    usuario=Depends(obter_usuario_atual),
):
    """
    Delega a coleta de ofertas ao microserviço de scraping e persiste os resultados.

    O microserviço retorna a lista bruta de ofertas; este endpoint faz o upsert no banco.
    A URL do serviço é configurada via SCRAPER_URL (padrão: http://localhost:9000).
    """
    if body.marketplace != "ml":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Marketplace '{body.marketplace}' não suportado. Use: ml",
        )

    logger.info(
        "Scraping manual iniciado marketplace=%s modo=%s usuario_id=%s",
        body.marketplace, body.modo, str(usuario.id),
    )

    # ── 1. Chamar o microserviço de scraping ──────────────────────────────
    from app.nucleo.config import obter_configuracoes
    cfg = obter_configuracoes()
    scraper_url = cfg.scraper_url
    headers_scraper = {}
    if cfg.scraper_api_key:
        headers_scraper["X-API-Key"] = cfg.scraper_api_key

    try:
        async with httpx.AsyncClient(timeout=120.0, headers=headers_scraper) as client:
            resp = await client.post(
                f"{scraper_url}/executar",
                json={
                    "marketplace": body.marketplace,
                    "queries": body.queries,
                    "limite": body.limite,
                    "modo": body.modo,
                    "incluir_ofertas_dia": body.incluir_ofertas_dia,
                },
            )
            resp.raise_for_status()
            resultado_scraper = resp.json()
    except httpx.HTTPStatusError as exc:
        logger.error("Scraper service erro HTTP: %s", exc.response.text)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Serviço de scraping retornou HTTP {exc.response.status_code}",
        )
    except httpx.RequestError as exc:
        logger.error("Scraper service inacessível: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Serviço de scraping indisponível em {scraper_url}. "
                "Verifique se o container 'scraper' está rodando."
            ),
        )

    ofertas_raw: list[dict] = resultado_scraper.get("ofertas", [])
    modo_usado: str = resultado_scraper.get("modo_usado", body.modo)

    logger.info("Scraper service retornou %d ofertas modo=%s", len(ofertas_raw), modo_usado)

    if not ofertas_raw:
        from fastapi.responses import JSONResponse as _JR
        return _JR(content={"dados": {
            "status": "ok",
            "ofertas_coletadas": 0,
            "ofertas_salvas": 0,
            "mensagem": "Nenhuma oferta encontrada no scraping.",
        }, "erro": None})

    # ── 2. Persistir no banco ─────────────────────────────────────────────
    from datetime import datetime
    from app.nucleo.banco import FabricaSessaoAsync
    sessao = FabricaSessaoAsync()
    salvas = 0
    erros = 0

    try:
        for dados in ofertas_raw:
            try:
                # Converter datas de ISO string → datetime (o microserviço envia strings)
                for campo_data in ("capturado_em", "valido_ate"):
                    valor = dados.get(campo_data)
                    if isinstance(valor, str):
                        dados[campo_data] = datetime.fromisoformat(valor)

                stmt = select(Oferta).where(
                    Oferta.marketplace == dados["marketplace"],
                    Oferta.id_produto_externo == dados["id_produto_externo"],
                )
                res_db = await sessao.execute(stmt)
                oferta = res_db.scalar_one_or_none()

                if oferta:
                    for campo in ("preco_atual", "preco_original", "percentual_desconto",
                                  "nota_media", "quantidade_avaliacoes", "quantidade_vendas",
                                  "url_imagem", "capturado_em", "valido_ate"):
                        valor = dados.get(campo)
                        if valor is not None:
                            setattr(oferta, campo, valor)
                else:
                    oferta = Oferta(**dados)
                    sessao.add(oferta)

                await sessao.flush()
                salvas += 1
            except Exception as exc_inner:
                logger.warning(
                    "Falha ao persistir oferta id_externo=%s erro=%s",
                    dados.get("id_produto_externo"), exc_inner,
                )
                erros += 1

        await sessao.commit()
    except Exception as exc:
        logger.error("Erro na persistência das ofertas", exc_info=True)
        await sessao.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro ao persistir ofertas: {exc}",
        )
    finally:
        await sessao.close()

    from fastapi.responses import JSONResponse as _JR
    return _JR(content={"dados": {
        "status": "ok",
        "ofertas_coletadas": len(ofertas_raw),
        "ofertas_salvas": salvas,
        "erros": erros,
        "marketplace": body.marketplace,
        "modo": modo_usado,
    }, "erro": None})


# ── GET /ofertas/stats — estatísticas das ofertas ─────────────────────────

@roteador.get(
    "/stats",
    response_model=RespostaBase[dict],
    summary="Estatísticas das ofertas coletadas",
)
async def obter_estatisticas(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna contadores e métricas das ofertas no banco."""
    # Total de ofertas
    total = await sessao.scalar(select(func.count()).select_from(Oferta)) or 0

    # Por marketplace
    stmt_ml = select(func.count()).select_from(Oferta).where(Oferta.marketplace == "ml")
    total_ml = await sessao.scalar(stmt_ml) or 0

    # Desconto médio
    desconto_medio = await sessao.scalar(
        select(func.avg(Oferta.percentual_desconto)).where(Oferta.percentual_desconto.isnot(None))
    )

    # Maior desconto
    maior_desconto = await sessao.scalar(
        select(func.max(Oferta.percentual_desconto))
    )

    # Último scraping
    ultimo_scraping = await sessao.scalar(
        select(func.max(Oferta.capturado_em))
    )

    return RespostaBase.sucesso({
        "total_ofertas": total,
        "por_marketplace": {
            "ml": total_ml,
        },
        "desconto_medio": round(float(desconto_medio), 1) if desconto_medio else 0,
        "maior_desconto": round(float(maior_desconto), 1) if maior_desconto else 0,
        "ultimo_scraping": ultimo_scraping.isoformat() if ultimo_scraping else None,
    })


# ── GET /ofertas/{classificacao_id} — detalhe de uma classificação ────────
# IMPORTANTE: rotas com path param devem vir DEPOIS das rotas com paths fixos

@roteador.get(
    "/{classificacao_id}",
    response_model=RespostaBase[OfertaClassificadaResposta],
    summary="Obter oferta classificada por ID",
)
async def obter_oferta_classificada(
    classificacao_id: uuid.UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna detalhes de uma classificação específica, garantindo isolamento por usuario_id."""
    res_personas = await sessao.execute(
        select(Persona.id).where(
            Persona.usuario_id == usuario.id,
            Persona.ativa == True,  # noqa: E712
        )
    )
    persona_ids = list(res_personas.scalars().all())

    stmt = (
        select(ClassificacaoIA)
        .where(
            ClassificacaoIA.id == classificacao_id,
            ClassificacaoIA.persona_id.in_(persona_ids),
        )
        .options(selectinload(ClassificacaoIA.oferta))
    )
    resultado = await sessao.execute(stmt)
    cls = resultado.scalar_one_or_none()

    if cls is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Classificação não encontrada")

    return RespostaBase.sucesso(
        OfertaClassificadaResposta(
            oferta=OfertaResposta.model_validate(cls.oferta),
            classificacao=ClassificacaoResposta.model_validate(cls),
        )
    )