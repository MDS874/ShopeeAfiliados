"""
Módulo: api/ofertas.py
Responsabilidade: Endpoints para consultar ofertas classificadas pelo Gemini.
Retorna apenas ofertas filtradas para as personas do usuário autenticado.
"""
import uuid
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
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
    # Verificar propriedade via JOIN com personas do usuário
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
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Classificação não encontrada")

    return RespostaBase.sucesso(
        OfertaClassificadaResposta(
            oferta=OfertaResposta.model_validate(cls.oferta),
            classificacao=ClassificacaoResposta.model_validate(cls),
        )
    )
