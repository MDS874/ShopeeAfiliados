"""
API: Categorias Shopee
Endpoints para consulta de categorias hierárquicas Shopee (estrutura normalizada em 3 tabelas).
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.modelos.categoria_shopee import CategoriaShopee, SubCategoriaShopee, Nivel3CategoriaShopee
from app.esquemas.comum import RespostaBase


roteador = APIRouter(prefix="/categorias-shopee", tags=["categorias-shopee"])


@roteador.get("", response_model=RespostaBase[List[dict]])
async def listar_categorias(
    categoria: Optional[str] = None,
    subcategoria: Optional[str] = None,
    sessao: AsyncSession = Depends(obter_sessao)
):
    """
    Lista categorias Shopee com filtros opcionais.
    Retorna hierarquia completa: categoria → subcategoria → nivel3.
    """
    # Busca categorias L1 (com filtro opcional)
    q_cat = select(CategoriaShopee)
    if categoria:
        q_cat = q_cat.where(CategoriaShopee.categoria == categoria)
    q_cat = q_cat.order_by(CategoriaShopee.categoria)
    res_cat = await sessao.execute(q_cat)
    cats = res_cat.scalars().all()

    dados = []
    for cat in cats:
        # Busca subcategorias desta categoria
        q_sub = select(SubCategoriaShopee).where(SubCategoriaShopee.idcategoria == cat.id)
        if subcategoria:
            q_sub = q_sub.where(SubCategoriaShopee.subcategoria == subcategoria)
        q_sub = q_sub.order_by(SubCategoriaShopee.subcategoria)
        res_sub = await sessao.execute(q_sub)
        subs = res_sub.scalars().all()

        if subcategoria and not subs:
            continue

        for sub in subs:
            # Busca nivel3 desta subcategoria
            res_n3 = await sessao.execute(
                select(Nivel3CategoriaShopee)
                .where(Nivel3CategoriaShopee.idsubcategoria == sub.id)
                .order_by(Nivel3CategoriaShopee.nivel3)
            )
            niveis3 = res_n3.scalars().all()

            if niveis3:
                for n3 in niveis3:
                    dados.append({
                        "id": n3.id,
                        "categoria": cat.categoria,
                        "subcategoria": sub.subcategoria,
                        "nivel3": n3.nivel3,
                        "id_categoria": cat.id,
                        "id_subcategoria": sub.id,
                    })
            else:
                dados.append({
                    "id": sub.id,
                    "categoria": cat.categoria,
                    "subcategoria": sub.subcategoria,
                    "nivel3": None,
                    "id_categoria": cat.id,
                    "id_subcategoria": sub.id,
                })

        if not subs:
            dados.append({
                "id": cat.id,
                "categoria": cat.categoria,
                "subcategoria": None,
                "nivel3": None,
                "id_categoria": cat.id,
                "id_subcategoria": None,
            })

    return RespostaBase(dados=dados, mensagem=f"{len(dados)} categorias encontradas")


@roteador.get("/categorias", response_model=RespostaBase[List[dict]])
async def listar_categorias_principais(
    sessao: AsyncSession = Depends(obter_sessao)
):
    """Retorna lista de categorias principais (Level 1)."""
    resultado = await sessao.execute(
        select(CategoriaShopee).order_by(CategoriaShopee.categoria)
    )
    cats = resultado.scalars().all()
    dados = [{"id": c.id, "categoria": c.categoria} for c in cats]
    return RespostaBase(dados=dados, mensagem=f"{len(dados)} categorias")


@roteador.get("/subcategorias", response_model=RespostaBase[List[dict]])
async def listar_subcategorias(
    id_categoria: int = Query(..., description="ID da categoria principal"),
    sessao: AsyncSession = Depends(obter_sessao)
):
    """Retorna subcategorias (Level 2) de uma categoria principal pelo seu ID."""
    resultado = await sessao.execute(
        select(SubCategoriaShopee)
        .where(SubCategoriaShopee.idcategoria == id_categoria)
        .order_by(SubCategoriaShopee.subcategoria)
    )
    subs = resultado.scalars().all()
    dados = [{"id": s.id, "subcategoria": s.subcategoria, "id_categoria": s.idcategoria} for s in subs]
    return RespostaBase(dados=dados, mensagem=f"{len(dados)} subcategorias")


@roteador.get("/niveis3", response_model=RespostaBase[List[dict]])
async def listar_niveis3(
    id_subcategoria: int = Query(..., description="ID da subcategoria"),
    sessao: AsyncSession = Depends(obter_sessao)
):
    """Retorna níveis 3 de uma subcategoria pelo seu ID."""
    resultado = await sessao.execute(
        select(Nivel3CategoriaShopee)
        .where(Nivel3CategoriaShopee.idsubcategoria == id_subcategoria)
        .order_by(Nivel3CategoriaShopee.nivel3)
    )
    niveis = resultado.scalars().all()
    dados = [{"id": n.id, "nivel3": n.nivel3, "id_subcategoria": n.idsubcategoria} for n in niveis]
    return RespostaBase(dados=dados, mensagem=f"{len(dados)} níveis 3")
