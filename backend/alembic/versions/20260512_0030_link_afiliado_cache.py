"""Cache de links de afiliado: cria tabela links_afiliado_cache.

Revision ID: 0030_link_afiliado_cache
Revises: 0029_multi_tenant_monitoramento
Create Date: 2026-05-12

Mudanças:
1. Cria tabela links_afiliado_cache (usuario_id, marketplace, produto_externo_id, link, gerado_em)
2. Unicidade por (usuario_id, marketplace, produto_externo_id)
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0030_link_afiliado_cache"
down_revision = "0029_multi_tenant_monitoramento"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "links_afiliado_cache",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "usuario_id",
            UUID(as_uuid=True),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("marketplace", sa.String(20), nullable=False),
        sa.Column("produto_externo_id", sa.String(200), nullable=False),
        sa.Column("link", sa.String(2000), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "gerado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_index(
        "ix_links_afiliado_cache_usuario_id",
        "links_afiliado_cache",
        ["usuario_id"],
    )

    op.create_unique_constraint(
        "uq_link_cache_usuario_marketplace_produto",
        "links_afiliado_cache",
        ["usuario_id", "marketplace", "produto_externo_id"],
    )


def downgrade() -> None:
    op.drop_table("links_afiliado_cache")
