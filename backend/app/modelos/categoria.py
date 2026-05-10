"""
Modelos da Taxonomia Canônica de Categorias.
Store-agnostic: independente de loja, funciona com Shopee, Amazon, Magalu etc.
"""
from sqlalchemy import Column, Integer, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from app.modelos.base import Base


class Categoria(Base):
    """
    Categoria canônica — dois níveis: macro (parent_id=NULL) e folha (parent_id=macro.id).
    São ~16 macros e ~65 folhas, visíveis para o usuário final.
    """
    __tablename__ = "categorias"

    id = Column(Integer, primary_key=True)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    nome = Column(String(200), nullable=False)
    parent_id = Column(Integer, ForeignKey("categorias.id"), nullable=True, index=True)
    ordem = Column(Integer, default=0, nullable=False)

    parent = relationship(
        "Categoria",
        remote_side=[id],
        foreign_keys=[parent_id],
    )
    filhas = relationship(
        "Categoria",
        foreign_keys=[parent_id],
        back_populates="parent",
        lazy="select",
    )
    lojas = relationship("CategoriaLoja", back_populates="categoria", lazy="select")

    def __repr__(self) -> str:
        return f"<Categoria(id={self.id}, slug='{self.slug}')>"


class CategoriaLoja(Base):
    """
    Mapeamento: ID canônico → ID externo de uma loja específica.
    Permite adicionar novas lojas (Amazon, Magalu etc.) sem alterar a taxonomia.
    """
    __tablename__ = "categorias_lojas"

    id = Column(Integer, primary_key=True, autoincrement=True)
    categoria_id = Column(Integer, ForeignKey("categorias.id"), nullable=False, index=True)
    loja = Column(String(50), nullable=False, index=True)   # 'shopee', 'amazon', 'magalu'
    id_externo = Column(String(100), nullable=False)         # ID numérico ou string da loja

    categoria = relationship("Categoria", back_populates="lojas")

    __table_args__ = (
        UniqueConstraint("loja", "id_externo", name="uq_categorias_lojas_loja_externo"),
    )

    def __repr__(self) -> str:
        return f"<CategoriaLoja(cat={self.categoria_id}, loja='{self.loja}', ext='{self.id_externo}')>"
