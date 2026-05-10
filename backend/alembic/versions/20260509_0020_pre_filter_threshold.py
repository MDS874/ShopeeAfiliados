"""Adiciona campo pre_filter_threshold às personas

Revision ID: 0020_pre_filter_threshold
Revises: 0019_cupom_campos
Create Date: 2026-05-09

Adiciona coluna pre_filter_threshold à tabela personas para suportar
threshold adaptativo por persona no pré-filtro de produtos.

Default: 0.45 (mesmo valor do threshold fixo anterior).
O valor é ajustado automaticamente após cada análise de IA pelo
worker_ai via ajustar_threshold_persona().
"""
from alembic import op
import sqlalchemy as sa

revision = "0020_pre_filter_threshold"
down_revision = "0019_cupom_campos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "personas",
        sa.Column(
            "pre_filter_threshold",
            sa.Numeric(precision=5, scale=4),
            nullable=False,
            server_default="0.45",
            comment="Threshold adaptativo do pré-filtro (0.25–0.65, default 0.45)",
        ),
    )


def downgrade() -> None:
    op.drop_column("personas", "pre_filter_threshold")
