"""
Módulo: modulos/classificador/shopee_tags.py
Responsabilidade: Classificação de produtos Shopee por categoria → tags semânticas.
Tags são usadas para match com personas (faixas de renda, interesses etc.).
"""
from __future__ import annotations

from typing import Sequence

# ── Mapeamento nome de categoria Shopee → tags internas ──────────────────────
# Derivação automática de tags a partir do nome da categoria (campo `categoria`
# e `subcategoria` da tabela categorias_shopee).
_CATEGORIA_NOME_TAGS: dict[str, list[str]] = {
    "Saúde": ["saude", "bem-estar"],
    "Acessórios de Moda": ["moda", "acessorios"],
    "Eletrodomésticos": ["eletrodomesticos", "casa"],
    "Roupas Masculinas": ["moda-masculina", "roupas", "moda"],
    "Sapatos Masculinos": ["calcados", "moda-masculina", "moda"],
    "Celulares e Dispositivos": ["celular", "smartphone", "tecnologia", "eletronicos"],
    "Viagens e Bagagens": ["viagem", "bagagem"],
    "Bolsas Femininas": ["bolsa", "moda-feminina", "acessorios"],
    "Roupas Femininas": ["moda-feminina", "roupas", "moda"],
    "Sapatos Femininos": ["calcados", "moda-feminina", "moda"],
    "Bolsas Masculinas": ["bolsa", "moda-masculina", "acessorios"],
    "Relógios": ["relogio", "moda", "tecnologia"],
    "Áudio": ["audio", "musica", "tecnologia", "eletronicos"],
    "Alimentos e Bebidas": ["alimentos", "bebida", "comida"],
    "Beleza": ["beleza", "cosmeticos", "feminino"],
    "Animais Domésticos": ["pets", "animais"],
    "Mãe e Bebê": ["bebe", "maternidade", "kids"],
    "Moda Infantil": ["moda-infantil", "kids", "roupas"],
    "Jogos e Consoles": ["games", "gamer", "console", "eletronicos"],
    "Câmeras e Drones": ["camera", "drone", "fotografia", "tecnologia"],
    "Casa e Decoração": ["casa", "decoracao"],
    "Casa e Construção": ["casa", "construcao", "decoracao"],
    "Esportes e Lazer": ["esportes", "fitness", "lazer"],
    "Esportes e Atividades ao Ar Livre": ["esportes", "fitness", "lazer", "outdoor"],
    "Papelaria": ["papelaria", "educacao"],
    "Brinquedos e Hobbies": ["brinquedos", "hobbies", "lazer", "kids"],
    "Hobbies e Coleções": ["hobbies", "colecao", "lazer"],
    "Livros e Revistas": ["livros", "leitura", "educacao"],
    "Computadores e Acessórios": ["informatica", "computador", "tecnologia", "eletronicos"],
    "Acessórios para Veículos": ["automotivo", "carro"],
    "Automóveis": ["automotivo", "carro"],
    "Motocicletas": ["automotivo", "moto"],
    # Subcategorias comuns
    "Tablets": ["tablet", "tecnologia", "eletronicos"],
    "Smartphones": ["celular", "smartphone", "tecnologia", "eletronicos"],
    "Smartwatches e Pulseiras Inteligentes": ["smartwatch", "relogio", "tecnologia"],
    "Fones de Ouvido": ["audio", "fone", "tecnologia"],
    "Caixas de Som": ["audio", "musica", "tecnologia"],
    "Notebooks": ["notebook", "informatica", "tecnologia", "eletronicos"],
    "Periféricos para Computador": ["informatica", "tecnologia", "gamer"],
    "Mouse": ["mouse", "informatica", "tecnologia", "gamer"],
    "Teclados": ["teclado", "informatica", "tecnologia", "gamer"],
    "Power Banks": ["carregador", "tecnologia", "eletronicos"],
    "Carregadores e Cabos": ["carregador", "tecnologia", "eletronicos"],
    "Consoles de Jogos": ["games", "gamer", "console", "eletronicos"],
    "Jogos para PC e Consoles": ["games", "gamer", "eletronicos"],
    "Acessórios para Games": ["games", "gamer", "tecnologia"],
    "Equipamento Fitness": ["fitness", "academia", "esportes"],
    "Suplementos": ["suplementos", "saude", "fitness"],
    "Maquiagem": ["maquiagem", "beleza", "feminino"],
    "Cuidados com a Pele": ["skincare", "beleza", "saude"],
    "Perfumes": ["perfume", "beleza"],
}

# ── Mapeamento legado (IDs antigos) + IDs raiz atuais ────────────────────────
TAG_MAP: dict[int, list[str]] = {
    # IDs raiz Shopee Brasil (formato atual 1xxxxx)
    100001: ["saude", "bem-estar"],
    100009: ["moda", "acessorios"],
    100010: ["eletrodomesticos", "casa"],
    100011: ["moda-masculina", "roupas", "moda"],
    100012: ["calcados", "moda-masculina", "moda"],
    100013: ["celular", "smartphone", "tecnologia", "eletronicos"],
    100015: ["viagem", "bagagem"],
    100016: ["bolsa", "moda-feminina", "acessorios"],
    100017: ["moda-feminina", "roupas", "moda"],
    100532: ["calcados", "moda-feminina", "moda"],
    100533: ["bolsa", "moda-masculina", "acessorios"],
    100534: ["relogio", "moda", "tecnologia"],
    100535: ["audio", "musica", "tecnologia", "eletronicos"],
    100629: ["alimentos", "bebida", "comida"],
    100630: ["beleza", "cosmeticos", "feminino"],
    100631: ["pets", "animais"],
    100632: ["bebe", "maternidade", "kids"],
    100633: ["moda-infantil", "kids", "roupas"],
    100634: ["games", "gamer", "console", "eletronicos"],
    100635: ["camera", "drone", "fotografia", "tecnologia"],
    100636: ["casa", "construcao", "decoracao"],
    100637: ["esportes", "fitness", "lazer"],
    100638: ["papelaria", "educacao"],
    100639: ["brinquedos", "hobbies", "lazer"],
    100643: ["livros", "leitura", "educacao"],
    100644: ["informatica", "computador", "tecnologia", "eletronicos"],
    102187: ["automotivo", "carro"],
    # Subcategorias comuns
    100072: ["tablet", "tecnologia", "eletronicos"],
    100075: ["carregador", "tecnologia", "eletronicos"],
    100287: ["carregador", "tecnologia", "eletronicos"],
}


def classificar_produto(cat_ids: Sequence[int | str]) -> list[str]:
    """
    Retorna lista de tags semânticas para um produto dado seus IDs de categoria.
    Usa TAG_MAP estático; para cobertura completa use classificar_produto_db.
    """
    tags: list[str] = []
    visto: set[str] = set()

    for raw_id in cat_ids:
        try:
            cat_id = int(raw_id)
        except (TypeError, ValueError):
            continue

        for tag in TAG_MAP.get(cat_id) or []:
            if tag not in visto:
                visto.add(tag)
                tags.append(tag)

    return tags


async def classificar_produto_db(cat_ids: Sequence[int | str], sessao) -> list[str]:
    """
    Versão assíncrona que deriva tags a partir de:
    1. TAG_MAP estático (IDs conhecidos)
    2. shopee_categorias (tags manuais cadastradas pelo usuário)
    3. Hierarquia normalizada: categorias_shopee / sub_categorias_shopee / nivel3_categorias_shopee
    """
    from sqlalchemy import select
    from app.modelos.shopee_categoria import ShopeeCategoria
    from app.modelos.categoria_shopee import CategoriaShopee, SubCategoriaShopee, Nivel3CategoriaShopee

    ids_int = []
    for raw_id in cat_ids:
        try:
            ids_int.append(int(raw_id))
        except (TypeError, ValueError):
            pass

    tags: set[str] = set(classificar_produto(ids_int))

    if not ids_int:
        return list(tags)

    # 1. Tags manuais da tabela shopee_categorias
    res_manual = await sessao.execute(
        select(ShopeeCategoria).where(ShopeeCategoria.id.in_(ids_int))
    )
    for reg in res_manual.scalars().all():
        if reg.tag:
            tags.add(reg.tag)

    # 2. Derivação automática via hierarquia normalizada
    # Verifica L1 (categorias_shopee)
    res_l1 = await sessao.execute(
        select(CategoriaShopee).where(CategoriaShopee.id.in_(ids_int))
    )
    for cat in res_l1.scalars().all():
        for tag in _CATEGORIA_NOME_TAGS.get(cat.categoria, []):
            tags.add(tag)

    # Verifica L2 (sub_categorias_shopee)
    res_l2 = await sessao.execute(
        select(SubCategoriaShopee).where(SubCategoriaShopee.id.in_(ids_int))
    )
    for sub in res_l2.scalars().all():
        for tag in _CATEGORIA_NOME_TAGS.get(sub.subcategoria, []):
            tags.add(tag)

    # Verifica L3 (nivel3_categorias_shopee)
    res_l3 = await sessao.execute(
        select(Nivel3CategoriaShopee).where(Nivel3CategoriaShopee.id.in_(ids_int))
    )
    for n3 in res_l3.scalars().all():
        for tag in _CATEGORIA_NOME_TAGS.get(n3.nivel3, []):
            tags.add(tag)

    return list(tags)
