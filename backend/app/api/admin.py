"""
Módulo: api/admin.py
Responsabilidade: Endpoints de administração.
Todos os endpoints exigem ``perfil_admin = True``.

Rotas:
  GET  /admin/usuarios              — Listar todos os usuários
  GET  /admin/usuarios/{id}         — Detalhe de um usuário (com personas e grupos)
  GET  /admin/dashboard             — Dashboard gerencial do sistema
"""
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, cast, Date, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import AdminAtual
from app.esquemas.comum import RespostaBase
from app.esquemas.admin import (
    AdminDashboardGerencial,
    AdminGrupoResumo,
    AdminKPIs,
    AdminPersonaResumo,
    AdminPlanoResumo,
    AdminPublicacoesPorDia,
    AdminUsuarioDetalhe,
    AdminUsuarioLista,
    AdminUsuariosPorDia,
    AdminUsuariosPorPlano,
)

logger = logging.getLogger("afiliadoia.api.admin")

roteador = APIRouter()


# ── Utilitários ────────────────────────────────────────────────────────────────

def _plano_resumo(plano) -> Optional[AdminPlanoResumo]:
    if plano is None:
        return None
    return AdminPlanoResumo(id=plano.id, nome=plano.nome, preco_mensal=float(plano.preco_mensal))


# ── GET /admin/usuarios ───────────────────────────────────────────────────────

@roteador.get(
    "/usuarios",
    response_model=RespostaBase[list[AdminUsuarioLista]],
    summary="Listar todos os usuários (admin)",
)
async def listar_usuarios(
    _admin: AdminAtual,
    sessao: AsyncSession = Depends(obter_sessao),
    busca: Optional[str] = Query(None, description="Filtrar por nome ou email"),
    status_filtro: Optional[str] = Query(None, alias="status", description="Filtrar por status"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(50, ge=1, le=200),
):
    from app.modelos.usuario import Usuario
    from app.modelos.persona import Persona
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    # Sub-queries para contagem
    sq_personas = (
        select(Persona.usuario_id, func.count(Persona.id).label("total_personas"))
        .group_by(Persona.usuario_id)
        .subquery()
    )
    sq_grupos = (
        select(
            Persona.usuario_id,
            func.count(GrupoWhatsapp.id).label("total_grupos"),
        )
        .join(GrupoWhatsapp, GrupoWhatsapp.persona_id == Persona.id)
        .group_by(Persona.usuario_id)
        .subquery()
    )

    query = (
        select(
            Usuario,
            func.coalesce(sq_personas.c.total_personas, 0).label("total_personas"),
            func.coalesce(sq_grupos.c.total_grupos, 0).label("total_grupos"),
        )
        .outerjoin(sq_personas, sq_personas.c.usuario_id == Usuario.id)
        .outerjoin(sq_grupos, sq_grupos.c.usuario_id == Usuario.id)
        .options(selectinload(Usuario.plano))
    )

    if busca:
        like = f"%{busca}%"
        query = query.where(
            (Usuario.nome.ilike(like)) | (Usuario.email.ilike(like))
        )

    if status_filtro:
        query = query.where(Usuario.status == status_filtro)

    query = query.order_by(Usuario.criado_em.desc())
    query = query.offset((pagina - 1) * por_pagina).limit(por_pagina)

    resultado = await sessao.execute(query)
    rows = resultado.all()

    usuarios = []
    for usuario, total_personas, total_grupos in rows:
        usuarios.append(
            AdminUsuarioLista(
                id=usuario.id,
                nome=usuario.nome,
                email=usuario.email,
                status=usuario.status.value if hasattr(usuario.status, "value") else usuario.status,
                perfil_admin=usuario.perfil_admin,
                plano=_plano_resumo(usuario.plano),
                total_personas=total_personas,
                total_grupos=total_grupos,
                em_trial=usuario.em_trial,
                trial_expira_em=usuario.trial_expira_em,
                criado_em=usuario.criado_em,
            )
        )

    return RespostaBase.sucesso(usuarios)


# ── GET /admin/usuarios/{id} ──────────────────────────────────────────────────

@roteador.get(
    "/usuarios/{usuario_id}",
    response_model=RespostaBase[AdminUsuarioDetalhe],
    summary="Detalhe de um usuário (admin)",
)
async def obter_usuario(
    usuario_id: UUID,
    _admin: AdminAtual,
    sessao: AsyncSession = Depends(obter_sessao),
):
    from app.modelos.usuario import Usuario
    from app.modelos.persona import Persona
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    resultado = await sessao.execute(
        select(Usuario)
        .where(Usuario.id == usuario_id)
        .options(
            selectinload(Usuario.plano),
            selectinload(Usuario.personas).selectinload(Persona.grupos),
        )
    )
    usuario = resultado.scalar_one_or_none()

    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado")

    personas_resp = []
    for p in usuario.personas:
        grupos = getattr(p, "grupos", []) or []
        personas_resp.append(
            AdminPersonaResumo(
                id=p.id,
                nome=p.nome,
                ativa=p.ativa,
                total_grupos=len(grupos),
                criado_em=p.criado_em,
            )
        )

    detalhe = AdminUsuarioDetalhe(
        id=usuario.id,
        nome=usuario.nome,
        email=usuario.email,
        status=usuario.status.value if hasattr(usuario.status, "value") else usuario.status,
        perfil_admin=usuario.perfil_admin,
        plano=_plano_resumo(usuario.plano),
        stripe_cliente_id=usuario.stripe_cliente_id,
        stripe_assinatura_id=usuario.stripe_assinatura_id,
        em_trial=usuario.em_trial,
        trial_expira_em=usuario.trial_expira_em,
        criado_em=usuario.criado_em,
        personas=personas_resp,
    )

    return RespostaBase.sucesso(detalhe)


# ── GET /admin/usuarios/{id}/personas ─────────────────────────────────────────

@roteador.get(
    "/usuarios/{usuario_id}/personas",
    response_model=RespostaBase[list[AdminPersonaResumo]],
    summary="Personas de um usuário (admin)",
)
async def listar_personas_usuario(
    usuario_id: UUID,
    _admin: AdminAtual,
    sessao: AsyncSession = Depends(obter_sessao),
):
    from app.modelos.persona import Persona
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    resultado = await sessao.execute(
        select(Persona)
        .where(Persona.usuario_id == usuario_id)
        .options(selectinload(Persona.grupos))
        .order_by(Persona.criado_em.desc())
    )
    personas = resultado.scalars().all()

    resp = []
    for p in personas:
        grupos = getattr(p, "grupos", []) or []
        resp.append(
            AdminPersonaResumo(
                id=p.id,
                nome=p.nome,
                ativa=p.ativa,
                total_grupos=len(grupos),
                criado_em=p.criado_em,
            )
        )

    return RespostaBase.sucesso(resp)


# ── GET /admin/usuarios/{id}/grupos ───────────────────────────────────────────

@roteador.get(
    "/usuarios/{usuario_id}/grupos",
    response_model=RespostaBase[list[AdminGrupoResumo]],
    summary="Grupos de um usuário (admin)",
)
async def listar_grupos_usuario(
    usuario_id: UUID,
    _admin: AdminAtual,
    sessao: AsyncSession = Depends(obter_sessao),
):
    from app.modelos.persona import Persona
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    resultado = await sessao.execute(
        select(GrupoWhatsapp)
        .join(Persona, GrupoWhatsapp.persona_id == Persona.id)
        .where(Persona.usuario_id == usuario_id)
        .order_by(GrupoWhatsapp.criado_em.desc())
    )
    grupos = resultado.scalars().all()

    resp = [
        AdminGrupoResumo(
            id=g.id,
            nome=g.nome,
            id_grupo_whatsapp=g.id_grupo_whatsapp,
            membros_estimados=g.membros_estimados,
            ativo=g.ativo,
            criado_em=g.criado_em,
        )
        for g in grupos
    ]

    return RespostaBase.sucesso(resp)


# ── GET /admin/dashboard ──────────────────────────────────────────────────────

@roteador.get(
    "/dashboard",
    response_model=RespostaBase[AdminDashboardGerencial],
    summary="Dashboard gerencial (admin)",
)
async def dashboard_gerencial(
    _admin: AdminAtual,
    sessao: AsyncSession = Depends(obter_sessao),
    dias: int = Query(30, ge=1, le=365, description="Janela de dias para gráficos"),
):
    from app.modelos.usuario import Usuario, StatusUsuario
    from app.modelos.persona import Persona
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.publicacao import Publicacao
    from app.modelos.oferta import Oferta
    from app.modelos.metrica import Metrica
    from app.modelos.plano import Plano

    agora = datetime.now(timezone.utc)
    hoje = agora.date()
    inicio = hoje - timedelta(days=dias)

    # ── KPIs ──────────────────────────────────────────────
    total_usuarios = (await sessao.execute(select(func.count(Usuario.id)))).scalar() or 0

    usuarios_ativos = (
        await sessao.execute(
            select(func.count(Usuario.id)).where(Usuario.status == StatusUsuario.ATIVO)
        )
    ).scalar() or 0

    usuarios_trial = (
        await sessao.execute(
            select(func.count(Usuario.id)).where(
                Usuario.trial_expira_em.isnot(None),
                Usuario.trial_expira_em > agora,
            )
        )
    ).scalar() or 0

    total_personas = (await sessao.execute(select(func.count(Persona.id)))).scalar() or 0
    total_grupos = (await sessao.execute(select(func.count(GrupoWhatsapp.id)))).scalar() or 0
    total_publicacoes = (await sessao.execute(select(func.count(Publicacao.id)))).scalar() or 0

    publicacoes_hoje = (
        await sessao.execute(
            select(func.count(Publicacao.id)).where(
                cast(Publicacao.criado_em, Date) == hoje
            )
        )
    ).scalar() or 0

    total_ofertas = (await sessao.execute(select(func.count(Oferta.id)))).scalar() or 0

    receita_total = (
        await sessao.execute(select(func.coalesce(func.sum(Metrica.receita_estimada), 0)))
    ).scalar() or 0

    kpis = AdminKPIs(
        total_usuarios=total_usuarios,
        usuarios_ativos=usuarios_ativos,
        usuarios_trial=usuarios_trial,
        total_personas=total_personas,
        total_grupos=total_grupos,
        total_publicacoes=total_publicacoes,
        publicacoes_hoje=publicacoes_hoje,
        total_ofertas=total_ofertas,
        receita_estimada_total=float(receita_total),
    )

    # ── Usuários por plano ─────────────────────────────────
    res_planos = await sessao.execute(
        select(
            func.coalesce(Plano.nome, "Sem plano").label("plano"),
            func.count(Usuario.id).label("qtd"),
        )
        .outerjoin(Plano, Usuario.plano_id == Plano.id)
        .group_by(Plano.nome)
        .order_by(func.count(Usuario.id).desc())
    )
    usuarios_por_plano = [
        AdminUsuariosPorPlano(plano=row.plano, quantidade=row.qtd)
        for row in res_planos.all()
    ]

    # ── Cadastros por dia ──────────────────────────────────
    res_cadastros = await sessao.execute(
        select(
            cast(Usuario.criado_em, Date).label("dia"),
            func.count(Usuario.id).label("qtd"),
        )
        .where(cast(Usuario.criado_em, Date) >= inicio)
        .group_by("dia")
        .order_by("dia")
    )
    cadastros_por_dia = [
        AdminUsuariosPorDia(data=str(row.dia), quantidade=row.qtd)
        for row in res_cadastros.all()
    ]

    # ── Publicações por dia ────────────────────────────────
    res_pubs = await sessao.execute(
        select(
            cast(Publicacao.criado_em, Date).label("dia"),
            func.count(Publicacao.id).label("qtd"),
        )
        .where(cast(Publicacao.criado_em, Date) >= inicio)
        .group_by("dia")
        .order_by("dia")
    )
    publicacoes_por_dia = [
        AdminPublicacoesPorDia(data=str(row.dia), quantidade=row.qtd)
        for row in res_pubs.all()
    ]

    dashboard = AdminDashboardGerencial(
        kpis=kpis,
        usuarios_por_plano=usuarios_por_plano,
        cadastros_por_dia=cadastros_por_dia,
        publicacoes_por_dia=publicacoes_por_dia,
    )

    return RespostaBase.sucesso(dashboard)
