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

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from pydantic import BaseModel, Field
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
    AtualizarFeatureFlag,
    FeatureFlag,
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

    # ── Novos KPIs ─────────────────────────────────────────────────────────
    from app.modelos.produto_shopee import ProdutoShopee
    from app.modelos.classificacao_ia import ClassificacaoIA
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
    from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum

    total_produtos_shopee = (
        await sessao.execute(select(func.count(ProdutoShopee.id)))
    ).scalar() or 0

    analises_ia_hoje = (
        await sessao.execute(
            select(func.count(ClassificacaoIA.id))
            .where(cast(ClassificacaoIA.classificado_em, Date) == hoje)
        )
    ).scalar() or 0

    instancias_conectadas = (
        await sessao.execute(
            select(func.count(InstanciaWhatsapp.id))
            .where(InstanciaWhatsapp.status == StatusInstancia.CONECTADO)
        )
    ).scalar() or 0

    usuarios_com_credenciais_shopee = (
        await sessao.execute(
            select(func.count(ContaAfiliado.id))
            .where(ContaAfiliado.marketplace == MarketplaceEnum.SHOPEE)
        )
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
        total_produtos_shopee=int(total_produtos_shopee),
        analises_ia_hoje=int(analises_ia_hoje),
        instancias_conectadas=int(instancias_conectadas),
        usuarios_com_credenciais_shopee=int(usuarios_com_credenciais_shopee),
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


# ── GET /admin/flags ─────────────────────────────────────────────────────────

@roteador.get(
    "/flags",
    response_model=RespostaBase[list[FeatureFlag]],
    summary="Listar feature flags do sistema (admin)",
)
async def listar_flags(_admin: AdminAtual):
    from app.nucleo.flags import list_flags
    flags = [FeatureFlag(**f) for f in list_flags()]
    return RespostaBase.sucesso(flags)


# ── PATCH /admin/flags/{nome} ────────────────────────────────────────────────

@roteador.patch(
    "/flags/{nome}",
    response_model=RespostaBase[FeatureFlag],
    summary="Habilitar ou desabilitar uma feature flag (admin)",
)
async def atualizar_flag(_admin: AdminAtual, nome: str, corpo: AtualizarFeatureFlag):
    from app.nucleo.flags import set_flag, get_flag, list_flags, CATALOGO
    if nome not in CATALOGO:
        raise HTTPException(status_code=404, detail=f"Flag '{nome}' não encontrada")
    set_flag(nome, corpo.ativo)
    flags = {f["nome"]: f for f in list_flags()}
    return RespostaBase.sucesso(FeatureFlag(**flags[nome]))


# ── POST /admin/importar-ids-shopee ──────────────────────────────────────────


class ImportarIdsResposta(RespostaBase):
    pass


@roteador.post(
    "/importar-ids-shopee",
    response_model=RespostaBase[dict],
    summary="Importar produtos Shopee por lista de IDs (admin)",
)
async def importar_ids_shopee(
    _admin: AdminAtual,
    arquivo: UploadFile = File(..., description="Arquivo .txt ou .json com lista de item IDs"),
):
    """
    Recebe um arquivo cujo conteúdo é uma lista de item IDs da Shopee
    (formato Python list literal ou JSON array, ex: ['123', '456']).
    Enfileira a tarefa tarefa_importar_ids_shopee para buscar cada produto
    individualmente na API de afiliados e salvá-lo no banco.
    """
    import ast
    import json as _json

    conteudo = await arquivo.read()
    texto = conteudo.decode("utf-8", errors="replace").strip()

    item_ids: list[str] = []
    try:
        # Tenta JSON array primeiro
        parsed = _json.loads(texto)
        if isinstance(parsed, list):
            item_ids = [str(x).strip() for x in parsed if str(x).strip()]
    except _json.JSONDecodeError:
        try:
            # Tenta literal Python (ex: ['123', '456'])
            parsed = ast.literal_eval(texto)
            if isinstance(parsed, list):
                item_ids = [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass

    if not item_ids:
        raise HTTPException(
            status_code=422,
            detail="Não foi possível extrair IDs do arquivo. Use uma lista como ['id1', 'id2'] ou [\"id1\", \"id2\"].",
        )

    from app.workers.shopee.tasks import tarefa_importar_ids_shopee
    tarefa_importar_ids_shopee.delay(item_ids)

    logger.info(
        "Importação de %d IDs Shopee enfileirada pelo admin",
        len(item_ids),
        extra={"total": len(item_ids)},
    )
    return RespostaBase.sucesso({"enfileirados": len(item_ids)})


import re as _re


@roteador.post(
    "/importar-ids-shopee-lista",
    response_model=RespostaBase[dict],
    summary="Importar produtos Shopee por IDs em texto (admin)",
)
async def importar_ids_shopee_lista(
    _admin: AdminAtual,
    payload: dict,
):
    """
    Recebe um JSON com campo ``ids`` contendo uma lista de item IDs numéricos da Shopee.
    Apenas dígitos são aceitos — qualquer valor não numérico é rejeitado (proteção contra injection).
    """
    raw_ids = payload.get("ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        raise HTTPException(status_code=422, detail="Campo 'ids' deve ser uma lista não vazia.")

    item_ids: list[str] = []
    for raw in raw_ids:
        val = str(raw).strip()
        if not _re.fullmatch(r"\d+", val):
            raise HTTPException(
                status_code=422,
                detail=f"ID inválido '{val}': apenas dígitos são permitidos.",
            )
        item_ids.append(val)

    if not item_ids:
        raise HTTPException(status_code=422, detail="Nenhum ID válido encontrado na lista.")

    from app.workers.shopee.tasks import tarefa_importar_ids_shopee
    tarefa_importar_ids_shopee.delay(item_ids)

    logger.info(
        "Importação de %d IDs Shopee (via texto) enfileirada pelo admin",
        len(item_ids),
        extra={"total": len(item_ids)},
    )
    return RespostaBase.sucesso({"enfileirados": len(item_ids)})


# ── Sessões WhatsApp ──────────────────────────────────────────────────────────

class AdminSessaoWhatsApp(BaseModel):
    """Dados de uma instância WhatsApp para o painel admin."""
    id: UUID
    usuario_id: UUID
    usuario_nome: str
    usuario_email: str
    numero_whatsapp: Optional[str]
    status: str
    is_master: bool
    criado_em: datetime
    dias_ativo: int
    warming_override_dias: Optional[int]
    nivel_warming: int           # dias efetivos usados no cálculo (override ou real)
    limite_diario: int           # mensagens/dia no nível atual
    label_nivel: str             # rótulo legível, ex: "Semana 2 — Aquecendo"
    grupos_monitorados: int
    grupos_envio: int

    model_config = {"from_attributes": True}


class AtualizarWarmingReq(BaseModel):
    warming_override_dias: Optional[int] = Field(
        None,
        ge=0,
        description="Dias equivalentes de warming (0-999). None remove o override.",
    )


def _label_warming(dias: int) -> tuple[int, str]:
    """Retorna (limite_diario, label) para um dado número de dias de warming."""
    if dias <= 7:
        return 20, "Semana 1 — Iniciante (20 msg/dia)"
    elif dias <= 14:
        return 50, "Semana 2 — Aquecendo (50 msg/dia)"
    elif dias <= 21:
        return 100, "Semana 3 — Normal (100 msg/dia)"
    elif dias <= 30:
        return 200, "Semana 4 — Estabelecido (200 msg/dia)"
    else:
        return 500, "Mês 2+ — Aquecido (500 msg/dia)"


@roteador.get(
    "/sessoes-whatsapp",
    response_model=RespostaBase[list[AdminSessaoWhatsApp]],
    summary="Listar todas as sessões WhatsApp (admin)",
)
async def listar_sessoes_whatsapp(
    _admin: AdminAtual,
    sessao: AsyncSession = Depends(obter_sessao),
):
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp
    from app.modelos.usuario import Usuario
    from app.modelos.produto_shopee import GrupoMonitorado, GrupoCampanha, GrupoWhatsAppCampanha

    agora = datetime.now(timezone.utc)

    # Contagem de grupos monitorados por usuário
    sq_monitorados = (
        select(
            GrupoMonitorado.usuario_id,
            func.count(GrupoMonitorado.group_jid).label("total"),
        )
        .group_by(GrupoMonitorado.usuario_id)
        .subquery()
    )

    # Contagem de grupos de envio (GrupoWhatsAppCampanha) por usuário
    sq_envio = (
        select(
            GrupoCampanha.usuario_id,
            func.count(GrupoWhatsAppCampanha.id).label("total"),
        )
        .join(GrupoWhatsAppCampanha, GrupoWhatsAppCampanha.campanha_id == GrupoCampanha.id)
        .group_by(GrupoCampanha.usuario_id)
        .subquery()
    )

    res = await sessao.execute(
        select(
            InstanciaWhatsapp,
            Usuario.nome.label("usuario_nome"),
            Usuario.email.label("usuario_email"),
            func.coalesce(sq_monitorados.c.total, 0).label("grupos_monitorados"),
            func.coalesce(sq_envio.c.total, 0).label("grupos_envio"),
        )
        .join(Usuario, Usuario.id == InstanciaWhatsapp.usuario_id)
        .outerjoin(sq_monitorados, sq_monitorados.c.usuario_id == InstanciaWhatsapp.usuario_id)
        .outerjoin(sq_envio, sq_envio.c.usuario_id == InstanciaWhatsapp.usuario_id)
        .order_by(InstanciaWhatsapp.criado_em.desc())
    )
    rows = res.all()

    resultado = []
    for inst, usuario_nome, usuario_email, grupos_monitorados, grupos_envio in rows:
        dias_ativo = max(1, (agora - inst.criado_em).days) if inst.criado_em else 1
        nivel_warming = inst.warming_override_dias if inst.warming_override_dias is not None else dias_ativo
        limite_diario, label_nivel = _label_warming(nivel_warming)

        resultado.append(AdminSessaoWhatsApp(
            id=inst.id,
            usuario_id=inst.usuario_id,
            usuario_nome=usuario_nome,
            usuario_email=usuario_email,
            numero_whatsapp=inst.numero_whatsapp,
            status=inst.status.value if hasattr(inst.status, "value") else inst.status,
            is_master=inst.is_master,
            criado_em=inst.criado_em,
            dias_ativo=dias_ativo,
            warming_override_dias=inst.warming_override_dias,
            nivel_warming=nivel_warming,
            limite_diario=limite_diario,
            label_nivel=label_nivel,
            grupos_monitorados=int(grupos_monitorados),
            grupos_envio=int(grupos_envio),
        ))

    return RespostaBase.sucesso(resultado)


@roteador.patch(
    "/sessoes-whatsapp/{instancia_id}/warming",
    response_model=RespostaBase[AdminSessaoWhatsApp],
    summary="Atualizar nível de warming de uma sessão WhatsApp (admin)",
)
async def atualizar_warming_sessao(
    instancia_id: UUID,
    corpo: AtualizarWarmingReq,
    _admin: AdminAtual,
    sessao: AsyncSession = Depends(obter_sessao),
):
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp
    from app.modelos.usuario import Usuario
    from app.modelos.produto_shopee import GrupoMonitorado, GrupoCampanha, GrupoWhatsAppCampanha

    res_inst = await sessao.execute(
        select(InstanciaWhatsapp).where(InstanciaWhatsapp.id == instancia_id)
    )
    inst = res_inst.scalar_one_or_none()
    if not inst:
        raise HTTPException(status_code=404, detail="Sessão não encontrada")

    inst.warming_override_dias = corpo.warming_override_dias
    await sessao.commit()
    await sessao.refresh(inst)

    agora = datetime.now(timezone.utc)

    res_usuario = await sessao.execute(
        select(Usuario.nome, Usuario.email).where(Usuario.id == inst.usuario_id)
    )
    usuario_row = res_usuario.one()

    sq_monitorados = (
        select(func.count(GrupoMonitorado.group_jid))
        .where(GrupoMonitorado.usuario_id == inst.usuario_id)
        .scalar_subquery()
    )
    sq_envio = (
        select(func.count(GrupoWhatsAppCampanha.id))
        .join(GrupoCampanha, GrupoWhatsAppCampanha.campanha_id == GrupoCampanha.id)
        .where(GrupoCampanha.usuario_id == inst.usuario_id)
        .scalar_subquery()
    )
    res_counts = await sessao.execute(select(sq_monitorados, sq_envio))
    grupos_monitorados, grupos_envio = res_counts.one()

    dias_ativo = max(1, (agora - inst.criado_em).days) if inst.criado_em else 1
    nivel_warming = inst.warming_override_dias if inst.warming_override_dias is not None else dias_ativo
    limite_diario, label_nivel = _label_warming(nivel_warming)

    logger.info(
        "Warming override atualizado pelo admin",
        extra={
            "instancia_id": str(instancia_id),
            "warming_override_dias": corpo.warming_override_dias,
            "nivel_warming": nivel_warming,
            "limite_diario": limite_diario,
        },
    )

    return RespostaBase.sucesso(AdminSessaoWhatsApp(
        id=inst.id,
        usuario_id=inst.usuario_id,
        usuario_nome=usuario_row.nome,
        usuario_email=usuario_row.email,
        numero_whatsapp=inst.numero_whatsapp,
        status=inst.status.value if hasattr(inst.status, "value") else inst.status,
        is_master=inst.is_master,
        criado_em=inst.criado_em,
        dias_ativo=dias_ativo,
        warming_override_dias=inst.warming_override_dias,
        nivel_warming=nivel_warming,
        limite_diario=limite_diario,
        label_nivel=label_nivel,
        grupos_monitorados=int(grupos_monitorados or 0),
        grupos_envio=int(grupos_envio or 0),
    ))
