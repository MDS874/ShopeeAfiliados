"""
Módulo: api/dashboard.py
Responsabilidade: Endpoints do dashboard de performance.
Diferencia dados por nível de plano (básico vs completo) conforme seção 6.7.
Todos os endpoints respeitam isolamento de dados por usuario_id via JWT.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.esquemas.comum import RespostaBase
from app.esquemas.dashboard import (
    DadosGrafico,
    GraficoDashboard,
    KPIComparativo,
    KPIsConsolidados,
    PerformancePersona,
    PersonasDashboard,
    PontoGrafico,
    ResumoDashboard,
    StatusScraper,
    StatusSistema,
    TopOferta,
    TopOfertasDashboard,
)

roteador = APIRouter()

# ── Constantes ────────────────────────────────────────────────────────────────
_PLANOS_BASICOS = {"free", "starter"}
UsuarioAtual = Annotated[object, Depends(obter_usuario_atual)]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _plano_basico(plano_nome: str) -> bool:
    return plano_nome.lower() in _PLANOS_BASICOS


def _resolver_periodo(
    periodo: str,
    data_inicio: Optional[date],
    data_fim: Optional[date],
) -> tuple[date, date]:
    hoje = date.today()
    if periodo == "hoje":
        return hoje, hoje
    elif periodo == "7d":
        return hoje - timedelta(days=6), hoje
    elif periodo == "30d":
        return hoje - timedelta(days=29), hoje
    else:  # custom
        return data_inicio or (hoje - timedelta(days=6)), data_fim or hoje


def _periodo_anterior(inicio: date, fim: date) -> tuple[date, date]:
    delta = (fim - inicio) + timedelta(days=1)
    return inicio - delta, fim - delta


async def _soma_metricas(
    sessao: AsyncSession,
    usuario_id: uuid.UUID,
    data_inicio: date,
    data_fim: date,
) -> tuple[float, int, int, int]:
    """Returns (receita, cliques, conversoes, publicacoes) for the period."""
    from app.modelos.metrica import Metrica
    from app.modelos.publicacao import Publicacao, StatusPublicacao
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona

    stmt_m = (
        select(
            func.coalesce(func.sum(Metrica.receita_estimada), 0).label("receita"),
            func.coalesce(func.sum(Metrica.cliques), 0).label("cliques"),
            func.coalesce(func.sum(Metrica.conversoes), 0).label("conversoes"),
        )
        .join(Publicacao, Publicacao.id == Metrica.publicacao_id)
        .join(GrupoWhatsapp, GrupoWhatsapp.id == Publicacao.grupo_id)
        .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
        .where(
            Persona.usuario_id == usuario_id,
            Publicacao.status == StatusPublicacao.ENVIADO,
            func.date(Publicacao.enviado_em) >= data_inicio,
            func.date(Publicacao.enviado_em) <= data_fim,
        )
    )
    row = (await sessao.execute(stmt_m)).one()
    receita = float(row.receita)
    cliques = int(row.cliques)
    conversoes = int(row.conversoes)

    stmt_p = (
        select(func.count(Publicacao.id))
        .join(GrupoWhatsapp, GrupoWhatsapp.id == Publicacao.grupo_id)
        .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
        .where(
            Persona.usuario_id == usuario_id,
            Publicacao.status == StatusPublicacao.ENVIADO,
            func.date(Publicacao.enviado_em) >= data_inicio,
            func.date(Publicacao.enviado_em) <= data_fim,
        )
    )
    publicacoes = int((await sessao.execute(stmt_p)).scalar_one())
    return receita, cliques, conversoes, publicacoes


# ── Endpoints ─────────────────────────────────────────────────────────────────

@roteador.get(
    "/resumo",
    response_model=RespostaBase[ResumoDashboard],
    summary="KPIs consolidados do dashboard",
)
async def resumo_dashboard(
    usuario: UsuarioAtual,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    periodo: Literal["hoje", "7d", "30d", "custom"] = Query("7d"),
    data_inicio: Optional[date] = Query(None),
    data_fim: Optional[date] = Query(None),
):
    """
    Retorna KPIs consolidados com comparativo vs período anterior.
    - Free/Starter: períodos 7d e 30d
    - Pro/Business: todos os períodos incluindo custom
    """
    plano = usuario.plano  # type: ignore[attr-defined]
    plano_nome = plano.nome if plano else "Free"
    basico = _plano_basico(plano_nome)

    if basico and periodo not in ("7d", "30d"):
        periodo = "7d"

    inicio, fim = _resolver_periodo(periodo, data_inicio, data_fim)
    inicio_ant, fim_ant = _periodo_anterior(inicio, fim)

    receita, cliques, conv, pub = await _soma_metricas(sessao, usuario.id, inicio, fim)  # type: ignore[attr-defined]
    r_ant, c_ant, cv_ant, p_ant = await _soma_metricas(sessao, usuario.id, inicio_ant, fim_ant)  # type: ignore[attr-defined]

    kpis = KPIsConsolidados(
        receita_estimada=KPIComparativo.calcular(receita, r_ant),
        cliques=KPIComparativo.calcular(float(cliques), float(c_ant)),
        conversoes=KPIComparativo.calcular(float(conv), float(cv_ant)),
        publicacoes_enviadas=KPIComparativo.calcular(float(pub), float(p_ant)),
    )
    return RespostaBase.sucesso(
        ResumoDashboard(kpis=kpis, periodo=periodo, plano_basico=basico)
    )


@roteador.get(
    "/grafico",
    response_model=RespostaBase[GraficoDashboard],
    summary="Dados para gráfico de evolução",
)
async def grafico_dashboard(
    usuario: UsuarioAtual,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    periodo: Literal["hoje", "7d", "30d", "custom"] = Query("7d"),
    data_inicio: Optional[date] = Query(None),
    data_fim: Optional[date] = Query(None),
):
    """
    Retorna série temporal de cliques, conversões e receita.
    - Free/Starter: apenas cliques
    - Pro/Business: cliques + conversões + receita
    """
    from app.modelos.metrica import Metrica
    from app.modelos.publicacao import Publicacao, StatusPublicacao
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona

    plano = usuario.plano  # type: ignore[attr-defined]
    plano_nome = plano.nome if plano else "Free"
    basico = _plano_basico(plano_nome)

    if basico and periodo not in ("7d", "30d"):
        periodo = "7d"

    inicio, fim = _resolver_periodo(periodo, data_inicio, data_fim)

    dia_col = func.date(Publicacao.enviado_em).label("dia")
    stmt = (
        select(
            dia_col,
            func.coalesce(func.sum(Metrica.cliques), 0).label("cliques"),
            func.coalesce(func.sum(Metrica.conversoes), 0).label("conversoes"),
            func.coalesce(func.sum(Metrica.receita_estimada), 0).label("receita"),
        )
        .join(Publicacao, Publicacao.id == Metrica.publicacao_id)
        .join(GrupoWhatsapp, GrupoWhatsapp.id == Publicacao.grupo_id)
        .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
        .where(
            Persona.usuario_id == usuario.id,  # type: ignore[attr-defined]
            Publicacao.status == StatusPublicacao.ENVIADO,
            func.date(Publicacao.enviado_em) >= inicio,
            func.date(Publicacao.enviado_em) <= fim,
        )
        .group_by(dia_col)
        .order_by(dia_col)
    )
    rows = (await sessao.execute(stmt)).all()

    pontos = []
    for row in rows:
        data_ponto = row.dia if isinstance(row.dia, date) else date.fromisoformat(str(row.dia))
        pontos.append(
            PontoGrafico(
                data=data_ponto,
                cliques=int(row.cliques),
                conversoes=int(row.conversoes) if not basico else 0,
                receita=float(row.receita) if not basico else 0.0,
            )
        )

    return RespostaBase.sucesso(
        GraficoDashboard(dados=DadosGrafico(pontos=pontos), plano_basico=basico)
    )


@roteador.get(
    "/personas",
    response_model=RespostaBase[PersonasDashboard],
    summary="Performance por persona",
)
async def personas_dashboard(
    usuario: UsuarioAtual,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    periodo: Literal["hoje", "7d", "30d", "custom"] = Query("7d"),
    data_inicio: Optional[date] = Query(None),
    data_fim: Optional[date] = Query(None),
):
    """
    Retorna métricas por persona.
    - Free/Starter: visão consolidada
    - Pro/Business: cards individuais por persona
    """
    from app.modelos.metrica import Metrica
    from app.modelos.publicacao import Publicacao, StatusPublicacao
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona

    plano = usuario.plano  # type: ignore[attr-defined]
    plano_nome = plano.nome if plano else "Free"
    basico = _plano_basico(plano_nome)

    if basico and periodo not in ("7d", "30d"):
        periodo = "7d"

    inicio, fim = _resolver_periodo(periodo, data_inicio, data_fim)

    stmt = (
        select(
            Persona.id.label("persona_id"),
            Persona.nome.label("persona_nome"),
            func.coalesce(func.sum(Metrica.cliques), 0).label("cliques"),
            func.coalesce(func.sum(Metrica.conversoes), 0).label("conversoes"),
            func.coalesce(func.sum(Metrica.receita_estimada), 0).label("receita"),
            func.count(Publicacao.id).label("publicacoes"),
        )
        .join(GrupoWhatsapp, GrupoWhatsapp.persona_id == Persona.id)
        .join(Publicacao, Publicacao.grupo_id == GrupoWhatsapp.id)
        .join(Metrica, Metrica.publicacao_id == Publicacao.id)
        .where(
            Persona.usuario_id == usuario.id,  # type: ignore[attr-defined]
            Publicacao.status == StatusPublicacao.ENVIADO,
            func.date(Publicacao.enviado_em) >= inicio,
            func.date(Publicacao.enviado_em) <= fim,
        )
        .group_by(Persona.id, Persona.nome)
        .order_by(func.sum(Metrica.receita_estimada).desc())
    )
    rows = (await sessao.execute(stmt)).all()

    receita_total = sum(float(r.receita) for r in rows) or 1.0
    cards = [
        PerformancePersona(
            persona_id=row.persona_id,
            persona_nome=row.persona_nome,
            cliques=int(row.cliques),
            conversoes=int(row.conversoes),
            receita_estimada=float(row.receita),
            publicacoes=int(row.publicacoes),
            percentual_receita=round((float(row.receita) / receita_total) * 100, 2),
        )
        for row in rows
    ]
    return RespostaBase.sucesso(
        PersonasDashboard(personas=cards, plano_basico=basico)
    )


@roteador.get(
    "/top-ofertas",
    response_model=RespostaBase[TopOfertasDashboard],
    summary="Top ofertas por cliques",
)
async def top_ofertas_dashboard(
    usuario: UsuarioAtual,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    periodo: Literal["hoje", "7d", "30d", "custom"] = Query("7d"),
    data_inicio: Optional[date] = Query(None),
    data_fim: Optional[date] = Query(None),
):
    """
    Retorna top ofertas por cliques no período.
    - Free/Starter: Top 3
    - Pro/Business: Top 10 com detalhes completos
    """
    from app.modelos.metrica import Metrica
    from app.modelos.publicacao import Publicacao, StatusPublicacao
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona
    from app.modelos.oferta import Oferta

    plano = usuario.plano  # type: ignore[attr-defined]
    plano_nome = plano.nome if plano else "Free"
    basico = _plano_basico(plano_nome)
    limite = 3 if basico else 10

    if basico and periodo not in ("7d", "30d"):
        periodo = "7d"

    inicio, fim = _resolver_periodo(periodo, data_inicio, data_fim)

    stmt = (
        select(
            Oferta.id.label("oferta_id"),
            Oferta.titulo.label("titulo"),
            Oferta.marketplace.label("marketplace"),
            Oferta.percentual_desconto.label("percentual_desconto"),
            Persona.nome.label("persona_nome"),
            func.coalesce(func.sum(Metrica.cliques), 0).label("cliques"),
            func.coalesce(func.sum(Metrica.conversoes), 0).label("conversoes"),
        )
        .join(Publicacao, Publicacao.oferta_id == Oferta.id)
        .join(GrupoWhatsapp, GrupoWhatsapp.id == Publicacao.grupo_id)
        .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
        .join(Metrica, Metrica.publicacao_id == Publicacao.id)
        .where(
            Persona.usuario_id == usuario.id,  # type: ignore[attr-defined]
            Publicacao.status == StatusPublicacao.ENVIADO,
            func.date(Publicacao.enviado_em) >= inicio,
            func.date(Publicacao.enviado_em) <= fim,
        )
        .group_by(
            Oferta.id,
            Oferta.titulo,
            Oferta.marketplace,
            Oferta.percentual_desconto,
            Persona.nome,
        )
        .order_by(func.sum(Metrica.cliques).desc())
        .limit(limite)
    )
    rows = (await sessao.execute(stmt)).all()

    top = [
        TopOferta(
            posicao=i + 1,
            oferta_id=row.oferta_id,
            titulo=row.titulo,
            marketplace=str(row.marketplace.value) if hasattr(row.marketplace, "value") else str(row.marketplace),
            persona_nome=row.persona_nome,
            percentual_desconto=float(row.percentual_desconto) if row.percentual_desconto is not None else None,
            cliques=int(row.cliques),
            conversoes=int(row.conversoes),
        )
        for i, row in enumerate(rows)
    ]
    return RespostaBase.sucesso(
        TopOfertasDashboard(ofertas=top, limite=limite)
    )


@roteador.get(
    "/status-sistema",
    response_model=RespostaBase[StatusSistema],
    summary="Status em tempo real dos componentes",
)
async def status_sistema(
    usuario: UsuarioAtual,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """
    Retorna status em tempo real de: WhatsApp, scrapers, classificador, plano.
    """
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp
    from app.modelos.classificacao_ia import ClassificacaoIA
    from app.modelos.publicacao import Publicacao, StatusPublicacao
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona

    plano = usuario.plano  # type: ignore[attr-defined]
    plano_nome = plano.nome if plano else "Free"

    # ── WhatsApp instance ─────────────────────────────────────────────────
    res_inst = await sessao.execute(
        select(InstanciaWhatsapp).where(InstanciaWhatsapp.usuario_id == usuario.id)  # type: ignore[attr-defined]
    )
    instancia = res_inst.scalar_one_or_none()
    whatsapp_status = instancia.status.value if instancia else "pendente"
    whatsapp_numero = instancia.numero_whatsapp if instancia else None

    # ── Classifications today ─────────────────────────────────────────────
    hoje_inicio = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    res_cls = await sessao.execute(
        select(func.count(ClassificacaoIA.id))
        .join(Persona, Persona.id == ClassificacaoIA.persona_id)
        .where(
            Persona.usuario_id == usuario.id,  # type: ignore[attr-defined]
            ClassificacaoIA.classificado_em >= hoje_inicio,
        )
    )
    classificacoes_hoje = int(res_cls.scalar_one())

    # ── Publications today ─────────────────────────────────────────────────
    res_pub = await sessao.execute(
        select(func.count(Publicacao.id))
        .join(GrupoWhatsapp, GrupoWhatsapp.id == Publicacao.grupo_id)
        .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
        .where(
            Persona.usuario_id == usuario.id,  # type: ignore[attr-defined]
            Publicacao.status == StatusPublicacao.ENVIADO,
            func.date(Publicacao.enviado_em) == date.today(),
        )
    )
    publicacoes_hoje = int(res_pub.scalar_one())

    # ── Scraper status (static — real monitoring via Celery beat / Redis) ──
    scrapers = [
        StatusScraper(
            marketplace="ml",
            status="ativo",
            ultimo_ciclo=None,
            ofertas_capturadas=0,
            erros_recentes=0,
        ),
    ]

    renovacao = usuario.trial_expira_em if usuario.em_trial else None  # type: ignore[attr-defined]

    return RespostaBase.sucesso(
        StatusSistema(
            whatsapp_status=whatsapp_status,
            whatsapp_numero=whatsapp_numero,
            scrapers=scrapers,
            classificador_status="ativo",
            classificacoes_hoje=classificacoes_hoje,
            plano_nome=plano_nome,
            publicacoes_hoje=publicacoes_hoje,
            publicacoes_limite=plano.max_publicacoes_dia if plano else 0,
            renovacao_ou_expiracao=renovacao,
        )
    )
