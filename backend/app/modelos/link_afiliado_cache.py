"""
Módulo: modelos/link_afiliado_cache.py
Tabela: links_afiliado_cache
Domínio: Cache de links de afiliado gerados por usuário.

Cada linha representa um link de afiliado já gerado para um produto específico
por um usuário específico. O link é reutilizado para evitar chamadas repetidas
à API de afiliados (economia de recursos e respeito aos rate limits).

Política de reuso: o link é reutilizado enquanto estiver presente nesta tabela.
Não há TTL automático — links Shopee têm validade longa por natureza.
"""
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

if TYPE_CHECKING:
    from app.modelos.usuario import Usuario


class LinkAfiliadoCache(Base, ModeloBase):
    """
    Tabela: links_afiliado_cache
    Link de afiliado gerado por usuário para um produto externo.
    Unicidade por (usuario_id, marketplace, produto_externo_id).
    """

    __tablename__ = "links_afiliado_cache"

    __table_args__ = (
        UniqueConstraint(
            "usuario_id", "marketplace", "produto_externo_id",
            name="uq_link_cache_usuario_marketplace_produto",
        ),
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário proprietário do link",
    )

    marketplace: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="Marketplace: shopee | ml | amazon",
    )

    produto_externo_id: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="ID do produto na plataforma externa (ex: shopee_product_id)",
    )

    link: Mapped[str] = mapped_column(
        String(2000),
        nullable=False,
        comment="URL de afiliado gerada pela API",
    )

    gerado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Momento em que o link foi gerado",
    )

    # ── Relacionamentos ────────────────────────────────────────────────────────
    usuario: Mapped["Usuario"] = relationship("Usuario", lazy="raise")
