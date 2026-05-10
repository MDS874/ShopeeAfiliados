"""
Módulo: api/personas.py
Responsabilidade: CRUD de personas e grupos WhatsApp.
Valida limites do plano antes de criação (HTTP 402 se limite atingido).
"""
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.esquemas.comum import RespostaBase, RespostaPaginada
from app.esquemas.persona import (
    GrupoCriar, GrupoAtualizar, GrupoResposta,
    PersonaAtualizar, PersonaCriar, PersonaResposta, PersonaHealthResposta,
)

roteador = APIRouter()
logger = logging.getLogger("afiliadoia.personas")


# ── Schema para identificação de categorias ───────────────────────────

class IdentificarCategoriasEntrada(BaseModel):
    nome: str
    descricao_perfil: str
    categorias_interesse: list[str] = []


# ── Helper: garantir ownership ────────────────────────────────────────

async def _obter_persona_do_usuario(persona_id: UUID, usuario_id: UUID, sessao: AsyncSession):
    from app.modelos.persona import Persona
    resultado = await sessao.execute(
        select(Persona).where(Persona.id == persona_id, Persona.usuario_id == usuario_id)
    )
    persona = resultado.scalar_one_or_none()
    if not persona:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona não encontrada.")
    return persona


async def _obter_grupo_da_persona(grupo_id: UUID, persona_id: UUID, sessao: AsyncSession):
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    resultado = await sessao.execute(
        select(GrupoWhatsapp).where(
            GrupoWhatsapp.id == grupo_id,
            GrupoWhatsapp.persona_id == persona_id,
        )
    )
    grupo = resultado.scalar_one_or_none()
    if not grupo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo não encontrado.")
    return grupo


# ── Identificação de categorias via IA ────────────────────────────────

@roteador.post(
    "/identificar-categorias",
    response_model=RespostaBase[dict],
    summary="Identificar categorias Shopee relevantes para a persona via IA (3 etapas)",
)
async def identificar_categorias_ia(
    dados: IdentificarCategoriasEntrada,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Realiza 3 chamadas ao Gemini para identificar as categorias Shopee mais relevantes
    para o perfil da persona, refinando progressivamente: L1 → L2 → L3.
    Retorna category_ids no mesmo formato usado por fetch_category_ids da persona.
    """
    from app.modulos.classificador.identificador_categorias import identificar_categorias_ia as _identificar

    persona_dict = {
        "nome": dados.nome,
        "descricao_perfil": dados.descricao_perfil,
        "categorias_interesse": dados.categorias_interesse,
    }

    try:
        resultado = await _identificar(persona_dict, sessao)
        return RespostaBase.sucesso(resultado)
    except Exception as exc:
        logger.error("Erro ao identificar categorias via IA: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Erro ao consultar IA: {str(exc)}",
        )


# ── Personas ───────────────────────────────────────────────────────────────

@roteador.get(
    "",
    response_model=RespostaBase[RespostaPaginada[PersonaResposta]],
    summary="Listar personas do usuário",
)
async def listar_personas(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
    usuario=Depends(obter_usuario_atual),
):
    """Lista todas as personas do usuário autenticado, com paginação."""
    from app.modelos.persona import Persona
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    offset = (pagina - 1) * por_pagina

    # Total
    total = await sessao.scalar(
        select(func.count(Persona.id)).where(Persona.usuario_id == usuario.id)
    )

    # Dados paginados
    resultado = await sessao.execute(
        select(Persona)
        .where(Persona.usuario_id == usuario.id)
        .order_by(Persona.criado_em.desc())
        .offset(offset)
        .limit(por_pagina)
    )
    personas = resultado.scalars().all()

    # Contar grupos por persona
    itens = []
    for p in personas:
        total_grupos = await sessao.scalar(
            select(func.count(GrupoWhatsapp.id)).where(
                GrupoWhatsapp.persona_id == p.id,
                GrupoWhatsapp.ativo == True,
            )
        )
        item = PersonaResposta.model_validate(p)
        item.total_grupos = total_grupos or 0
        itens.append(item)

    paginado = RespostaPaginada[PersonaResposta].criar(
        itens=itens,
        total=total or 0,
        pagina=pagina,
        por_pagina=por_pagina,
    )
    return RespostaBase.sucesso(paginado)


@roteador.post(
    "",
    response_model=RespostaBase[PersonaResposta],
    status_code=status.HTTP_201_CREATED,
    summary="Criar persona",
    responses={402: {"description": "Limite de personas do plano atingido"}},
)
async def criar_persona(
    dados: PersonaCriar,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Cria nova persona. Retorna HTTP 402 se o limite do plano for atingido.
    """
    from app.modelos.persona import Persona

    plano = usuario.plano
    if not plano:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuário sem plano ativo.")

    # Verificar limite
    if plano.max_personas != -1:
        total_atual = await sessao.scalar(
            select(func.count(Persona.id)).where(
                Persona.usuario_id == usuario.id,
                Persona.ativa == True,
            )
        )
        if (total_atual or 0) >= plano.max_personas:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Limite de {plano.max_personas} persona(s) atingido. Faça upgrade do plano.",
            )

    nova_persona = Persona(
        usuario_id=usuario.id,
        nome=dados.nome,
        descricao_perfil=dados.descricao_perfil,
        categorias_interesse=dados.categorias_interesse,
        estilo_linguagem=dados.estilo_linguagem.model_dump(),
        pontuacao_minima=dados.pontuacao_minima,
        min_comissao=dados.min_comissao,
        fetch_profile=dados.fetch_profile.model_dump() if dados.fetch_profile else None,
    )
    sessao.add(nova_persona)
    await sessao.commit()
    await sessao.refresh(nova_persona)

    logger.info("Persona criada", extra={"persona_id": str(nova_persona.id), "usuario_id": str(usuario.id)})
    resposta = PersonaResposta.model_validate(nova_persona)
    resposta.total_grupos = 0
    return RespostaBase.sucesso(resposta)


@roteador.get(
    "/{persona_id}",
    response_model=RespostaBase[PersonaResposta],
    summary="Obter persona por ID",
)
async def obter_persona(
    persona_id: UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna dados completos de uma persona. Garante isolamento por usuario_id."""
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    persona = await _obter_persona_do_usuario(persona_id, usuario.id, sessao)
    total_grupos = await sessao.scalar(
        select(func.count(GrupoWhatsapp.id)).where(
            GrupoWhatsapp.persona_id == persona.id,
            GrupoWhatsapp.ativo == True,
        )
    )
    resposta = PersonaResposta.model_validate(persona)
    resposta.total_grupos = total_grupos or 0
    return RespostaBase.sucesso(resposta)


@roteador.patch(
    "/{persona_id}",
    response_model=RespostaBase[PersonaResposta],
    summary="Atualizar persona",
)
async def atualizar_persona(
    persona_id: UUID,
    dados: PersonaAtualizar,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Atualiza campos da persona. Apenas campos enviados são alterados."""
    persona = await _obter_persona_do_usuario(persona_id, usuario.id, sessao)

    from sqlalchemy.orm.attributes import flag_modified

    campos = dados.model_dump(exclude_unset=True)
    for campo, valor in campos.items():
        if campo in ("fetch_profile", "estilo_linguagem") and isinstance(valor, dict):
            setattr(persona, campo, valor)
            flag_modified(persona, campo)
        else:
            setattr(persona, campo, valor)
            if campo == "fetch_profile":
                flag_modified(persona, "fetch_profile")

    await sessao.commit()
    await sessao.refresh(persona)

    resposta = PersonaResposta.model_validate(persona)
    return RespostaBase.sucesso(resposta)


@roteador.delete(
    "/{persona_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desativar persona",
)
async def desativar_persona(
    persona_id: UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Desativa a persona (soft delete — mantém histórico de publicações)."""
    persona = await _obter_persona_do_usuario(persona_id, usuario.id, sessao)
    persona.ativa = False
    await sessao.commit()


# ── Grupos WhatsApp ──────────────────────────────────────────────────────

@roteador.get(
    "/{persona_id}/grupos",
    response_model=RespostaBase[list[GrupoResposta]],
    summary="Listar grupos de uma persona",
)
async def listar_grupos(
    persona_id: UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    apenas_ativos: bool = Query(True),
):
    """Lista grupos vinculados à persona. Por padrão retorna apenas grupos ativos."""
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    await _obter_persona_do_usuario(persona_id, usuario.id, sessao)  # valida ownership

    query = select(GrupoWhatsapp).where(GrupoWhatsapp.persona_id == persona_id)
    if apenas_ativos:
        query = query.where(GrupoWhatsapp.ativo == True)
    query = query.order_by(GrupoWhatsapp.criado_em.desc())

    resultado = await sessao.execute(query)
    grupos = resultado.scalars().all()

    dados = [GrupoResposta.model_validate(g) for g in grupos]
    return RespostaBase.sucesso(dados)


@roteador.post(
    "/{persona_id}/grupos",
    response_model=RespostaBase[GrupoResposta],
    status_code=status.HTTP_201_CREATED,
    summary="Vincular grupo WhatsApp à persona",
    responses={402: {"description": "Limite de grupos por persona atingido"}},
)
async def vincular_grupo(
    persona_id: UUID,
    dados: GrupoCriar,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Vincula grupo WhatsApp à persona.
    Retorna HTTP 402 se o limite de grupos por persona for atingido.
    """
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    persona = await _obter_persona_do_usuario(persona_id, usuario.id, sessao)
    plano = usuario.plano

    # Verificar limite de grupos por persona
    if plano and plano.max_grupos_por_persona != -1:
        total_grupos = await sessao.scalar(
            select(func.count(GrupoWhatsapp.id)).where(
                GrupoWhatsapp.persona_id == persona_id,
                GrupoWhatsapp.ativo == True,
            )
        )
        if (total_grupos or 0) >= plano.max_grupos_por_persona:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Limite de {plano.max_grupos_por_persona} grupo(s) por persona atingido.",
            )

    novo_grupo = GrupoWhatsapp(
        persona_id=persona.id,
        id_grupo_whatsapp=dados.id_grupo_whatsapp,
        nome=dados.nome,
        membros_estimados=dados.membros_estimados,
    )
    sessao.add(novo_grupo)
    await sessao.commit()
    await sessao.refresh(novo_grupo)

    return RespostaBase.sucesso(GrupoResposta.model_validate(novo_grupo))


@roteador.patch(
    "/{persona_id}/grupos/{grupo_id}",
    response_model=RespostaBase[GrupoResposta],
    summary="Atualizar grupo",
)
async def atualizar_grupo(
    persona_id: UUID,
    grupo_id: UUID,
    dados: GrupoAtualizar,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Atualiza nome, membros_estimados ou status ativo do grupo."""
    await _obter_persona_do_usuario(persona_id, usuario.id, sessao)  # valida ownership
    grupo = await _obter_grupo_da_persona(grupo_id, persona_id, sessao)

    campos = dados.model_dump(exclude_unset=True)
    for campo, valor in campos.items():
        setattr(grupo, campo, valor)

    await sessao.commit()
    await sessao.refresh(grupo)
    return RespostaBase.sucesso(GrupoResposta.model_validate(grupo))


@roteador.delete(
    "/{persona_id}/grupos/{grupo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desvincular grupo da persona",
)
async def desvincular_grupo(
    persona_id: UUID,
    grupo_id: UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Desativa o grupo (soft delete)."""
    await _obter_persona_do_usuario(persona_id, usuario.id, sessao)
    grupo = await _obter_grupo_da_persona(grupo_id, persona_id, sessao)
    grupo.ativo = False
    await sessao.commit()


# ── Persona Health ─────────────────────────────────────────────────────────────

@roteador.get(
    "/{persona_id}/health",
    response_model=RespostaBase[PersonaHealthResposta],
    summary="Obter health score da persona",
)
async def obter_persona_health(
    persona_id: UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna o score de saúde mais recente da persona.

    O score é calculado diariamente (job das 03h) com base nos últimos 30 dias:
      - ``health_score``: 0–100
      - ``status``: ``saudavel`` (≥60) | ``atencao`` (35–59) | ``critico`` (<35) | ``sem_dados``

    Status ``critico`` indica que a persona está rejeitando quase tudo ou a IA
    está reprovando a maioria — o usuário deve revisar categorias e keywords.
    """
    from app.modelos.persona_health import PersonaHealth

    await _obter_persona_do_usuario(persona_id, usuario.id, sessao)

    res = await sessao.execute(
        select(PersonaHealth).where(PersonaHealth.persona_id == persona_id)
    )
    health = res.scalar_one_or_none()

    if not health:
        # Retorna sem_dados enquanto o job ainda não rodou
        return RespostaBase.sucesso(
            PersonaHealthResposta(
                persona_id=persona_id,
                health_score=0.0,
                taxa_aprovacao_ia=0.0,
                taxa_pre_rejeicao=0.0,
                total_analisados=0,
                status="sem_dados",
                janela_dias=30,
                calculado_em=None,
            )
        )

    return RespostaBase.sucesso(PersonaHealthResposta.model_validate(health))
