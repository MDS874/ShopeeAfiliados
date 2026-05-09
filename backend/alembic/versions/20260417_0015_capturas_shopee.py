"""
Migration: Integração capturas Shopee — produtos_clonados expandido

Revision ID: 0015_capturas_shopee
Revises: 0014_monitoramento_capturas
Create Date: 2026-04-17

Altera produtos_clonados:
  - Adiciona produto_shopee_id UUID NULL FK -> produtos_shopee.id
  - Adiciona índice único parcial (usuario_id, url_original) para deduplicação
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "0015_capturas_shopee"
down_revision: Union[str, None] = "0014_monitoramento_capturas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Coluna produto_shopee_id em produtos_clonados
    op.add_column(
        "produtos_clonados",
        sa.Column(
            "produto_shopee_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_produtos_clonados_produto_shopee_id",
        "produtos_clonados",
        "produtos_shopee",
        ["produto_shopee_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_produtos_clonados_produto_shopee_id",
        "produtos_clonados",
        ["produto_shopee_id"],
    )
    # Índice parcial de dedup por (usuario_id, url_original)
    op.create_index(
        "uq_produto_clonado_usuario_url",
        "produtos_clonados",
        ["usuario_id", "url_original"],
        unique=True,
        postgresql_where=sa.text("url_original IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_produto_clonado_usuario_url", table_name="produtos_clonados")
    op.drop_index("ix_produtos_clonados_produto_shopee_id", table_name="produtos_clonados")
    op.drop_constraint("fk_produtos_clonados_produto_shopee_id", "produtos_clonados", type_="foreignkey")
    op.drop_column("produtos_clonados", "produto_shopee_id")
