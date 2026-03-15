"""Add porta_host column to instancias_whatsapp

Revision ID: 0004
Revises: 0003_seed_admin
Create Date: 2026-03-15
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_add_porta_host"
down_revision = "0003_seed_admin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "instancias_whatsapp",
        sa.Column(
            "porta_host",
            sa.Integer(),
            nullable=True,
            unique=True,
            comment="Porta publicada no host para acessar a Evolution API do container",
        ),
    )


def downgrade() -> None:
    op.drop_column("instancias_whatsapp", "porta_host")
