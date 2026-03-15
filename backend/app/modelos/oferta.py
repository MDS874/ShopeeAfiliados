"""
Módulo: modelos/oferta.py
Tabela: ofertas
Domínio: Processamento (armazenamento global)
Representa um produto capturado pelo scraper.
IMPORTANTE: Ofertas são armazenadas UMA ÚNICA VEZ globalmente (não por usuário).
A segmentação por usuário acontece via classificacoes_ia (oferta + persona).
"""
import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

# Reexportar para uso em outros módulos
from app.modelos.conta_afiliado import MarketplaceEnum


class Oferta(Base, ModeloBase):
    """
    Tabela: ofertas
    Produto capturado pelo scraper — armazenado globalmente.
    Índice único em (marketplace, id_produto_externo) para evitar duplicatas.
    A relevância para cada persona é determinada pela classificação IA.
    """

    __tablename__ = "ofertas"
    __table_args__ = (
        UniqueConstraint("marketplace", "id_produto_externo", name="uq_oferta_marketplace_produto"),
    )

    marketplace: Mapped[MarketplaceEnum] = mapped_column(
        Enum(MarketplaceEnum, name="marketplace_enum", values_callable=lambda obj: [e.value for e in obj], create_type=False),
        nullable=False,
        index=True,
        comment="Origem da oferta: ml | amazon | shopee",
    )

    id_produto_externo: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="ID do produto na plataforma de origem",
    )

    titulo: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Título do produto conforme scraped",
    )

    descricao: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Descrição do produto",
    )

    categorias: Mapped[list[str]] = mapped_column(
        ARRAY(String),
        nullable=False,
        comment="Categorias do produto — usado no pré-filtro de personas",
    )

    preco_atual: Mapped[float] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        comment="Preço com desconto",
    )

    preco_original: Mapped[Optional[float]] = mapped_column(
        Numeric(12, 2),
        nullable=True,
        comment="Preço original sem desconto",
    )

    percentual_desconto: Mapped[Optional[float]] = mapped_column(
        Numeric(5, 2),
        nullable=True,
        comment="Percentual de desconto calculado",
    )

    nota_media: Mapped[Optional[float]] = mapped_column(
        Numeric(3, 2),
        nullable=True,
        comment="Nota média dos compradores (0.0 a 5.0)",
    )

    quantidade_avaliacoes: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Quantidade total de avaliações",
    )

    quantidade_vendas: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Quantidade de vendas registradas",
    )

    url_produto: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="URL original do produto na plataforma",
    )

    url_imagem: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="URL da imagem principal do produto",
    )

    capturado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Timestamp da captura pelo scraper",
    )

    valido_ate: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Expiração estimada da oferta",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    classificacoes: Mapped[list["ClassificacaoIA"]] = relationship(  # type: ignore[name-defined]
        "ClassificacaoIA",
        back_populates="oferta",
        lazy="select",
    )
    publicacoes: Mapped[list["Publicacao"]] = relationship(  # type: ignore[name-defined]
        "Publicacao",
        back_populates="oferta",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<Oferta id={self.id} "
            f"marketplace={self.marketplace} "
            f"titulo={self.titulo[:40]}>"
        )
