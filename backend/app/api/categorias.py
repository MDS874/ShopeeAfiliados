"""
API: Categorias Canônicas
Endpoints para consulta da taxonomia canônica store-agnostic.
"""
from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.modelos.categoria import Categoria
from app.esquemas.comum import RespostaBase

roteador = APIRouter(prefix="/categorias", tags=["Categorias"])


@roteador.get("", response_model=RespostaBase[List[dict]])
async def listar_categorias(
    sessao: AsyncSession = Depends(obter_sessao),
):
    """Lista todas as categorias canônicas (macros + folhas) ordenadas."""
    res = await sessao.execute(
        select(Categoria).order_by(Categoria.parent_id.nulls_first(), Categoria.ordem, Categoria.nome)
    )
    cats = res.scalars().all()
    dados = [
        {
            "id": c.id,
            "slug": c.slug,
            "nome": c.nome,
            "parent_id": c.parent_id,
            "ordem": c.ordem,
            "is_macro": c.parent_id is None,
        }
        for c in cats
    ]
    return RespostaBase(dados=dados, mensagem=f"{len(dados)} categorias")


@roteador.get("/macros", response_model=RespostaBase[List[dict]])
async def listar_macros(
    sessao: AsyncSession = Depends(obter_sessao),
):
    """Lista somente as macrocategorias (nível raiz)."""
    res = await sessao.execute(
        select(Categoria)
        .where(Categoria.parent_id.is_(None))
        .order_by(Categoria.ordem, Categoria.nome)
    )
    macros = res.scalars().all()
    dados = [{"id": m.id, "slug": m.slug, "nome": m.nome, "ordem": m.ordem} for m in macros]
    return RespostaBase(dados=dados, mensagem=f"{len(dados)} macros")


@roteador.get("/folhas", response_model=RespostaBase[List[dict]])
async def listar_folhas(
    sessao: AsyncSession = Depends(obter_sessao),
):
    """Lista somente as categorias folha (selecionáveis pelo usuário)."""
    res = await sessao.execute(
        select(Categoria)
        .where(Categoria.parent_id.isnot(None))
        .order_by(Categoria.parent_id, Categoria.ordem, Categoria.nome)
    )
    folhas = res.scalars().all()
    dados = [
        {"id": f.id, "slug": f.slug, "nome": f.nome, "parent_id": f.parent_id, "ordem": f.ordem}
        for f in folhas
    ]
    return RespostaBase(dados=dados, mensagem=f"{len(dados)} folhas")
