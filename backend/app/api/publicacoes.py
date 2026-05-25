"""
Módulo: api/publicacoes.py
Responsabilidade: Endpoints para listagem de envios (Lista de Envio).
Consulta SendQueue + HistoricoEnvio + ProdutoClonado(cupons) para exibir
o status de todos os envios feitos ou agendados para os grupos WhatsApp.
"""
import logging
import uuid
from datetime import datetime
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.esquemas.comum import RespostaBase, RespostaPaginada
from app.modelos.produto_shopee import (
    GrupoCampanha,
    GrupoWhatsAppCampanha,
    HistoricoEnvio,
    ProdutoClonado,
    ProdutoShopee,
    SendQueue,
    StatusConversao,
    StatusFilaEnvio,
)
from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual

roteador = APIRouter()
logger = logging.getLogger("afiliadoia.publicacoes")


# ── Schemas de resposta ────────────────────────────────────────────────────────


class ProdutoResumo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    preco_com_desconto: float
    preco_original: Optional[float] = None
    percentual_desconto: Optional[float] = None
    url_imagem: Optional[str] = None
    shopee_product_id: Optional[str] = None
    percentual_comissao: Optional[float] = None
    valor_comissao: Optional[float] = None
    buscado_em: Optional[datetime] = None


class CupomResumo(BaseModel):
    """Dados de um cupom Shopee capturado e enviado."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    texto_original: Optional[str] = None
    url_afiliado: Optional[str] = None


class CampanhaResumo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str


class EnvioResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tipo: str = "produto"  # "produto" | "cupom"
    status: str
    produto: Optional[ProdutoResumo] = None
    cupom: Optional[CupomResumo] = None
    campanha: Optional[CampanhaResumo] = None
    # Grupos que já receberam (para status SENT)
    grupos_receberam: int = 0
    membros_alcancados: int = 0
    # Agendamento / envio
    scheduled_after: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    criado_em: datetime
    # Mensagem
    generated_message: Optional[str] = None
    affiliate_url: Optional[str] = None
    error_message: Optional[str] = None
    # Fila: prioridade e origem (para exibir posição na fila)
    prioridade_envio: int = 5
    origin: str = "auto"  # "auto" | "manual"


class FiltrosCampanhaResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    total_enviados: int = 0
    total_pendentes: int = 0


# ── Endpoints ─────────────────────────────────────────────────────────────────


@roteador.get(
    "/publicacoes",
    response_model=RespostaBase[RespostaPaginada[EnvioResposta]],
    summary="Listar envios (Lista de Envio)",
    tags=["Publicações"],
)
async def listar_envios(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    status: Optional[List[str]] = Query(
        None, description="Filtrar por status: pending, generating, ready, sending, sent, failed"
    ),
    campanha_id: Optional[uuid.UUID] = Query(None, description="Filtrar por campanha (só para produtos)"),
    busca: Optional[str] = Query(None, description="Buscar por nome do produto"),
    data_de: Optional[datetime] = Query(None, description="Data inicial do envio"),
    data_ate: Optional[datetime] = Query(None, description="Data final do envio"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
):
    """
    Lista todos os envios do usuário: itens da SendQueue (produtos) e
    ProdutoClonado com nome_produto='CUPOM' (cupons).
    """
    # ── Mapeamento de status texto → StatusConversao para cupons ──────────
    _STATUS_CUPOM_MAP = {
        "sent": StatusConversao.SUCESSO,
        "failed": StatusConversao.ERRO,
        "pending": StatusConversao.PENDENTE,
    }
    _STATUS_CUPOM_REVERSO = {
        StatusConversao.SUCESSO: "sent",
        StatusConversao.ERRO: "failed",
        StatusConversao.PENDENTE: "pending",
    }

    # ── Determinar se deve incluir cupons baseado nos filtros de status ───
    incluir_cupons = True
    incluir_produtos = True
    if status:
        validos = [s for s in status if s in StatusFilaEnvio._value2member_map_]
        # Cupons só aparecem em: sent, failed, pending
        cupom_statuses_validos = [s for s in status if s in _STATUS_CUPOM_MAP]
        incluir_cupons = bool(cupom_statuses_validos)
        incluir_produtos = bool(validos)

    # campanha_id filtra só produtos (cupons vão para todas as campanhas)
    if campanha_id:
        incluir_cupons = False

    # ── Query de produtos (SendQueue) ──────────────────────────────────────
    stmt_prod = select(SendQueue).where(SendQueue.user_id == usuario.id)

    if status and incluir_produtos:
        validos = [s for s in status if s in StatusFilaEnvio._value2member_map_]
        if validos:
            stmt_prod = stmt_prod.where(SendQueue.status.in_(validos))

    if campanha_id:
        stmt_prod = stmt_prod.where(SendQueue.campaign_id == campanha_id)

    if busca:
        subq = select(ProdutoShopee.id).where(ProdutoShopee.nome.ilike(f"%{busca}%"))
        stmt_prod = stmt_prod.where(SendQueue.product_id.in_(subq))

    if data_de:
        stmt_prod = stmt_prod.where(
            or_(SendQueue.sent_at >= data_de, SendQueue.criado_em >= data_de)
        )
    if data_ate:
        stmt_prod = stmt_prod.where(
            or_(SendQueue.sent_at <= data_ate, SendQueue.criado_em <= data_ate)
        )

    # ── Query de cupons (ProdutoClonado) ───────────────────────────────────
    stmt_cupom = select(ProdutoClonado).where(
        ProdutoClonado.usuario_id == usuario.id,
        ProdutoClonado.nome_produto == "CUPOM",
    )

    if status and incluir_cupons:
        cupom_statuses_validos = [
            _STATUS_CUPOM_MAP[s] for s in status if s in _STATUS_CUPOM_MAP
        ]
        if cupom_statuses_validos:
            stmt_cupom = stmt_cupom.where(ProdutoClonado.status_conversao.in_(cupom_statuses_validos))

    if busca:
        # Cupons filtrados por busca no texto original
        stmt_cupom = stmt_cupom.where(
            ProdutoClonado.mensagem_original.ilike(f"%{busca}%")
        )

    if data_de:
        stmt_cupom = stmt_cupom.where(ProdutoClonado.criado_em >= data_de)
    if data_ate:
        stmt_cupom = stmt_cupom.where(ProdutoClonado.criado_em <= data_ate)

    # ── Contar totais ──────────────────────────────────────────────────────
    total_prod = 0
    total_cupom = 0

    if incluir_produtos:
        count_prod = (await sessao.execute(
            select(func.count()).select_from(stmt_prod.subquery())
        )).scalar_one()
        total_prod = count_prod

    if incluir_cupons:
        count_cupom = (await sessao.execute(
            select(func.count()).select_from(stmt_cupom.subquery())
        )).scalar_one()
        total_cupom = count_cupom

    total = total_prod + total_cupom

    # ── Paginação: buscar items da página ──────────────────────────────────
    # Estratégia: buscar os dois conjuntos e fazer merge manual + paginar
    # Para páginas grandes, busca todos os ids de ambos e ordena por criado_em
    # (aceitável pois por_pagina ≤ 100)
    offset = (pagina - 1) * por_pagina

    # Detectar se é visão de fila (apenas statuses pendentes) → usar ordem do worker
    _PENDING_STATUSES = {'pending', 'generating', 'ready', 'sending'}
    is_fila_view = bool(status) and set(status).issubset(_PENDING_STATUSES)

    items_prod: list[SendQueue] = []
    items_cupom: list[ProdutoClonado] = []

    if incluir_produtos and total_prod > 0:
        if is_fila_view:
            # Mesma ordem que o worker usa: prioridade DESC (manual primeiro),
            # depois FIFO por scheduled_after ASC dentro da mesma prioridade
            stmt_prod_p = (
                stmt_prod
                .order_by(
                    SendQueue.prioridade_envio.desc(),
                    SendQueue.scheduled_after.asc(),
                )
                .limit(offset + por_pagina)
            )
        else:
            stmt_prod_p = (
                stmt_prod
                .order_by(
                    SendQueue.sent_at.desc().nullslast(),
                    SendQueue.scheduled_after.desc(),
                )
                .limit(offset + por_pagina)
            )
        res_prod = await sessao.execute(stmt_prod_p)
        items_prod = list(res_prod.scalars().all())

    if incluir_cupons and total_cupom > 0:
        stmt_cupom_p = (
            stmt_cupom
            .order_by(ProdutoClonado.criado_em.desc())
            .limit(offset + por_pagina)
        )
        res_cupom = await sessao.execute(stmt_cupom_p)
        items_cupom = list(res_cupom.scalars().all())

    # ── Merge por data decrescente e paginar ──────────────────────────────
    def _sort_key_prod(item: SendQueue):
        return item.sent_at or item.scheduled_after or item.criado_em

    def _sort_key_cupom(item: ProdutoClonado):
        return item.criado_em

    merged: list[tuple[str, object]] = (
        [("produto", i) for i in items_prod] +
        [("cupom", i) for i in items_cupom]
    )
    if is_fila_view:
        # Ordem da fila: prioridade DESC, scheduled_after ASC
        # Cupons ficam no final (sem prioridade definida)
        def _sort_fila(x: tuple):
            tipo, item = x
            if tipo == "produto":
                sq_item: SendQueue = item  # type: ignore[assignment]
                return (-(sq_item.prioridade_envio or 5), sq_item.scheduled_after or sq_item.criado_em)
            else:
                return (0, item.criado_em)  # type: ignore[union-attr]
        merged.sort(key=_sort_fila)
    else:
        merged.sort(
            key=lambda x: _sort_key_prod(x[1]) if x[0] == "produto" else _sort_key_cupom(x[1]),  # type: ignore[arg-type]
            reverse=True,
        )
    paginated = merged[offset: offset + por_pagina]

    if not paginated:
        return RespostaBase.sucesso(
            RespostaPaginada.criar(itens=[], total=total, pagina=pagina, por_pagina=por_pagina)
        )

    # ── Carregar produtos em lote ──────────────────────────────────────────
    product_ids = list({
        item.product_id for tipo, item in paginated
        if tipo == "produto"
    })
    produtos_map: dict[uuid.UUID, ProdutoShopee] = {}
    if product_ids:
        res_produtos = await sessao.execute(
            select(ProdutoShopee).where(ProdutoShopee.id.in_(product_ids))
        )
        produtos_map = {p.id: p for p in res_produtos.scalars().all()}

    # ── Carregar campanhas em lote ─────────────────────────────────────────
    campaign_ids = list({
        item.campaign_id for tipo, item in paginated
        if tipo == "produto"
    })
    campanhas_map: dict[uuid.UUID, GrupoCampanha] = {}
    if campaign_ids:
        res_campanhas = await sessao.execute(
            select(GrupoCampanha).where(GrupoCampanha.id.in_(campaign_ids))
        )
        campanhas_map = {c.id: c for c in res_campanhas.scalars().all()}

    # ── Alcance para itens SENT ────────────────────────────────────────────
    sent_pairs = [
        (item.product_id, item.campaign_id)
        for tipo, item in paginated
        if tipo == "produto" and item.status == StatusFilaEnvio.SENT  # type: ignore[union-attr]
    ]
    alcance_map: dict[tuple, tuple[int, int]] = {}

    if sent_pairs and campaign_ids:
        res_grupos = await sessao.execute(
            select(GrupoWhatsAppCampanha).where(
                GrupoWhatsAppCampanha.campanha_id.in_(campaign_ids)
            )
        )
        grupos_por_campanha: dict[uuid.UUID, list[GrupoWhatsAppCampanha]] = {}
        for g in res_grupos.scalars().all():
            grupos_por_campanha.setdefault(g.campanha_id, []).append(g)

        for product_id, campaign_id in sent_pairs:
            grupos_campanha = grupos_por_campanha.get(campaign_id, [])
            grupo_ids = [g.id for g in grupos_campanha]
            if not grupo_ids:
                alcance_map[(product_id, campaign_id)] = (0, 0)
                continue

            res_hist = await sessao.execute(
                select(func.count(HistoricoEnvio.id)).where(
                    HistoricoEnvio.produto_id == product_id,
                    HistoricoEnvio.grupo_id.in_(grupo_ids),
                )
            )
            grupos_receberam = res_hist.scalar_one() or 0

            if grupos_receberam > 0:
                res_membros = await sessao.execute(
                    select(func.sum(GrupoWhatsAppCampanha.total_membros)).where(
                        GrupoWhatsAppCampanha.id.in_(grupo_ids)
                    )
                )
                membros_alcancados = int(res_membros.scalar_one() or 0)
            else:
                membros_alcancados = 0

            alcance_map[(product_id, campaign_id)] = (grupos_receberam, membros_alcancados)

    # ── Contar grupos alcançados para cupons (todas as campanhas ativas) ───
    # Para cupons enviados, estima alcance pelas campanhas ativas do usuário
    cupons_sent_ids = [
        item.id for tipo, item in paginated
        if tipo == "cupom" and item.status_conversao == StatusConversao.SUCESSO  # type: ignore[union-attr]
    ]
    cupom_alcance: tuple[int, int] = (0, 0)
    if cupons_sent_ids:
        res_campanhas_all = await sessao.execute(
            select(GrupoCampanha).where(
                GrupoCampanha.usuario_id == usuario.id,
                GrupoCampanha.ativo == True,  # noqa: E712
            )
        )
        campanhas_ativas = list(res_campanhas_all.scalars().all())
        if campanhas_ativas:
            camp_ids_all = [c.id for c in campanhas_ativas]
            res_grupos_all = await sessao.execute(
                select(
                    func.count(GrupoWhatsAppCampanha.id),
                    func.coalesce(func.sum(GrupoWhatsAppCampanha.total_membros), 0),
                ).where(
                    GrupoWhatsAppCampanha.campanha_id.in_(camp_ids_all),
                )
            )
            row = res_grupos_all.one()
            cupom_alcance = (int(row[0] or 0), int(row[1] or 0))

    # ── Montar resposta ────────────────────────────────────────────────────
    resposta_items: list[EnvioResposta] = []
    for tipo, item in paginated:
        if tipo == "produto":
            sq: SendQueue = item  # type: ignore[assignment]
            produto = produtos_map.get(sq.product_id)
            campanha = campanhas_map.get(sq.campaign_id)
            if not produto or not campanha:
                continue

            grupos_receberam, membros_alcancados = alcance_map.get(
                (sq.product_id, sq.campaign_id), (0, 0)
            )
            resposta_items.append(
                EnvioResposta(
                    id=sq.id,
                    tipo="produto",
                    status=sq.status.value,
                    produto=ProdutoResumo(
                        id=produto.id,
                        nome=produto.nome,
                        preco_com_desconto=float(produto.preco_com_desconto),
                        preco_original=float(produto.preco_original) if produto.preco_original else None,
                        percentual_desconto=float(produto.percentual_desconto) if produto.percentual_desconto else None,
                        url_imagem=produto.url_imagem,
                        shopee_product_id=produto.shopee_product_id,
                        percentual_comissao=float(produto.percentual_comissao) if produto.percentual_comissao else None,
                        valor_comissao=float(produto.valor_comissao) if produto.valor_comissao else None,
                        buscado_em=produto.buscado_em,
                    ),
                    campanha=CampanhaResumo(id=campanha.id, nome=campanha.nome),
                    grupos_receberam=grupos_receberam,
                    membros_alcancados=membros_alcancados,
                    scheduled_after=sq.scheduled_after,
                    sent_at=sq.sent_at,
                    criado_em=sq.criado_em,
                    generated_message=sq.generated_message,
                    affiliate_url=sq.affiliate_url,
                    error_message=sq.error_message,
                    prioridade_envio=sq.prioridade_envio or 5,
                    origin=sq.origin.value if sq.origin else "auto",
                )
            )
        else:
            pc: ProdutoClonado = item  # type: ignore[assignment]
            status_str = _STATUS_CUPOM_REVERSO.get(pc.status_conversao, "pending")
            grupos_receberam_c, membros_c = cupom_alcance if status_str == "sent" else (0, 0)
            resposta_items.append(
                EnvioResposta(
                    id=pc.id,
                    tipo="cupom",
                    status=status_str,
                    cupom=CupomResumo(
                        id=pc.id,
                        texto_original=pc.mensagem_original,
                        url_afiliado=pc.url_afiliado,
                    ),
                    grupos_receberam=grupos_receberam_c,
                    membros_alcancados=membros_c,
                    sent_at=pc.criado_em if status_str == "sent" else None,
                    criado_em=pc.criado_em,
                    generated_message=pc.mensagem_gerada,
                    affiliate_url=pc.url_afiliado,
                    error_message=pc.erro_conversao,
                )
            )

    return RespostaBase.sucesso(
        RespostaPaginada.criar(
            itens=resposta_items,
            total=total,
            pagina=pagina,
            por_pagina=por_pagina,
        )
    )


@roteador.get(
    "/publicacoes/filtros/campanhas",
    response_model=RespostaBase[list[FiltrosCampanhaResposta]],
    summary="Listar campanhas com contagens para filtro",
    tags=["Publicações"],
)
async def listar_campanhas_filtro(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna campanhas do usuário com contagem de enviados e pendentes."""
    # Campanhas com pelo menos um item na fila
    res = await sessao.execute(
        select(GrupoCampanha).where(
            GrupoCampanha.usuario_id == usuario.id,
            GrupoCampanha.ativo == True,  # noqa: E712
        )
    )
    campanhas = res.scalars().all()

    resultado: list[FiltrosCampanhaResposta] = []
    for campanha in campanhas:
        res_counts = await sessao.execute(
            select(
                SendQueue.status,
                func.count(SendQueue.id).label("total"),
            )
            .where(
                SendQueue.campaign_id == campanha.id,
                SendQueue.user_id == usuario.id,
            )
            .group_by(SendQueue.status)
        )
        counts = {row[0]: row[1] for row in res_counts.all()}
        enviados = counts.get(StatusFilaEnvio.SENT, 0)
        pendentes = sum(
            counts.get(s, 0)
            for s in [
                StatusFilaEnvio.PENDING,
                StatusFilaEnvio.GENERATING,
                StatusFilaEnvio.READY,
                StatusFilaEnvio.SENDING,
            ]
        )
        resultado.append(
            FiltrosCampanhaResposta(
                id=campanha.id,
                nome=campanha.nome,
                total_enviados=enviados,
                total_pendentes=pendentes,
            )
        )

    return RespostaBase.sucesso(resultado)


@roteador.post(
    "/publicacoes/{id}/retentar",
    response_model=RespostaBase[dict],
    summary="Retentar envio com falha",
    tags=["Publicações"],
)
async def retentar_envio(
    id: int,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    tipo: str = Query("produto", description="Tipo do item: produto | cupom"),
):
    """
    Recoloca um item com status 'failed' de volta para 'pending',
    permitindo que o worker tente reenviá-lo.
    """
    if tipo == "cupom":
        res = await sessao.execute(
            select(ProdutoClonado).where(
                ProdutoClonado.id == id,
                ProdutoClonado.usuario_id == usuario.id,
                ProdutoClonado.nome_produto == "CUPOM",
            )
        )
        pc = res.scalar_one_or_none()
        if not pc:
            raise HTTPException(status_code=404, detail="Cupom não encontrado")
        if pc.status_conversao != StatusConversao.ERRO:
            raise HTTPException(status_code=400, detail="Este item não está com falha")
        pc.status_conversao = StatusConversao.PENDENTE
        pc.erro_conversao = None
        await sessao.commit()
    else:
        res = await sessao.execute(
            select(SendQueue).where(
                SendQueue.id == id,
                SendQueue.user_id == usuario.id,
            )
        )
        sq = res.scalar_one_or_none()
        if not sq:
            raise HTTPException(status_code=404, detail="Envio não encontrado")
        if sq.status != StatusFilaEnvio.FAILED:
            raise HTTPException(status_code=400, detail="Este item não está com falha")
        sq.status = StatusFilaEnvio.PENDING
        sq.error_message = None
        sq.generated_message = None  # força regeneração da mensagem
        await sessao.commit()
        logger.info("Envio %s (user %s) reenfileirado para reenvio", id, usuario.id)

    return RespostaBase.sucesso({"retentado": True})
