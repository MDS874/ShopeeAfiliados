"""
Migration: adiciona min_comissao e fetch_profile em personas.

Revision ID: 0007_persona_fetch_profile
Revises: 0006_shopee
Create Date: 2026-04-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_persona_fetch_profile"
down_revision: Union[str, None] = "0006_shopee"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "personas",
        sa.Column(
            "min_comissao",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="5.0",
            comment="Comissão mínima (%) aceita para esta persona no pré-filtro",
        ),
    )
    op.add_column(
        "personas",
        sa.Column(
            "fetch_profile",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Perfil opcional de busca: category_ids, keywords e min_commission override",
        ),
    )


def downgrade() -> None:
    op.drop_column("personas", "fetch_profile")
    op.drop_column("personas", "min_comissao")
