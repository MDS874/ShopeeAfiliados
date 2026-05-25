"""Adiciona warming_override_dias à tabela instancias_whatsapp.

Revision ID: 0032_instancia_warming_override
Revises: 0031_status_expirado
Create Date: 2026-05-13

Mudanças:
1. Adiciona coluna opcional warming_override_dias em instancias_whatsapp
   Quando preenchida pelo admin, substitui o cálculo automático baseado em
   data de criação da instância para definir o nível de cadenciamento.
"""

import sqlalchemy as sa
from alembic import op

revision = "0032_instancia_warming_override"
down_revision = "0031_status_expirado"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "instancias_whatsapp",
        sa.Column(
            "warming_override_dias",
            sa.Integer(),
            nullable=True,
            comment="Override manual do nível de warming (em dias equivalentes). Quando definido pelo admin, substitui o cálculo automático.",
        ),
    )


def downgrade() -> None:
    op.drop_column("instancias_whatsapp", "warming_override_dias")
