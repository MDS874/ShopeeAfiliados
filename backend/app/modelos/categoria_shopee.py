"""
Modelos de Categoria Shopee — estrutura normalizada em 3 tabelas.
"""
from sqlalchemy import Column, Integer, BigInteger, String, Text, ForeignKey
from sqlalchemy.orm import relationship
from app.modelos.base import Base


class CategoriaShopee(Base):
    """Categoria principal (Level 1)."""
    __tablename__ = "categorias_shopee"

    id = Column(Integer, primary_key=True, index=True)
    categoria = Column(String(200), nullable=False, index=True)

    subcategorias = relationship("SubCategoriaShopee", back_populates="categoria_rel", lazy="select")

    def __repr__(self):
        return f"<CategoriaShopee(id={self.id}, categoria='{self.categoria}')>"


class SubCategoriaShopee(Base):
    """Subcategoria (Level 2)."""
    __tablename__ = "sub_categorias_shopee"

    id = Column(BigInteger, primary_key=True, index=True)
    subcategoria = Column(Text, nullable=False, index=True)
    idcategoria = Column(BigInteger, ForeignKey("categorias_shopee.id"), nullable=False, index=True)

    categoria_rel = relationship("CategoriaShopee", back_populates="subcategorias")
    niveis3 = relationship("Nivel3CategoriaShopee", back_populates="subcategoria_rel", lazy="select")

    def __repr__(self):
        return f"<SubCategoriaShopee(id={self.id}, subcategoria='{self.subcategoria}')>"


class Nivel3CategoriaShopee(Base):
    """Nível 3 de categoria."""
    __tablename__ = "nivel3_categorias_shopee"

    id = Column(BigInteger, primary_key=True, index=True)
    nivel3 = Column(Text, nullable=False, index=True)
    idsubcategoria = Column(BigInteger, ForeignKey("sub_categorias_shopee.id"), nullable=False, index=True)

    subcategoria_rel = relationship("SubCategoriaShopee", back_populates="niveis3")

    def __repr__(self):
        return f"<Nivel3CategoriaShopee(id={self.id}, nivel3='{self.nivel3}')>"
