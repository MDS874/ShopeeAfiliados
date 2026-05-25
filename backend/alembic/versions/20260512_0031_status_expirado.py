"""Adiciona valor 'expirado' ao enum status_produto_shopee.

Revision ID: 0031_status_expirado
Revises: 0030_link_afiliado_cache
Create Date: 2026-05-12

Mudanças:
1. Adiciona 'expirado' ao tipo enum status_produto_shopee no PostgreSQL
"""

from alembic import op

revision = "0031_status_expirado"
down_revision = "0030_link_afiliado_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # PostgreSQL requires ALTER TYPE to add enum values
    op.execute("ALTER TYPE status_produto_shopee ADD VALUE IF NOT EXISTS 'expirado'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values; this is a no-op
    pass
