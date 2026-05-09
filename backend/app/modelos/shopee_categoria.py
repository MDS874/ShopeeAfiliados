"""
Módulo: modelos/shopee_categoria.py
Tabela: shopee_categorias
Domínio: Classificação de produtos Shopee
Mapeamento de IDs de categoria Shopee para tags internas do sistema.
Populado via seed CSV — não gerenciado por usuário.
"""
from typing import Optional

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.modelos.base import Base


class ShopeeCategoria(Base):
    """
    Tabela: shopee_categorias
    Mapeamento de categorias Shopee → tags internas.
    ID é o próprio ID de categoria da Shopee (INTEGER, não UUID).
    """

    __tablename__ = "shopee_categorias"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        nullable=False,
        comment="ID da categoria na Shopee",
    )

    categoria: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Categoria principal (ex: Moda)",
    )

    subcategoria: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Subcategoria (ex: Roupas Femininas)",
    )

    nivel3: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Terceiro nível de categoria (ex: Camisetas)",
    )

    tag: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Tag normalizada interna (ex: moda, games, tecnologia)",
    )
