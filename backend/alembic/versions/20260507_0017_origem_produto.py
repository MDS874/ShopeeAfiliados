"""Adiciona coluna origem a produtos_shopee

Revision ID: 0017_origem_produto
Revises: 0016_features_permitidas
Create Date: 2026-05-07

Adiciona campo origem (ENUM: api | monitoramento | manual) à tabela produtos_shopee.
Produtos existentes recebem valor padrão 'api'.
"""
from alembic import op
import sqlalchemy as sa

revision = "0017_origem_produto"
down_revision = "0016_features_permitidas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'origem_produto') THEN
                CREATE TYPE origem_produto AS ENUM ('api', 'monitoramento', 'manual');
            END IF;
        END$$;
    """)

    op.add_column(
        "produtos_shopee",
        sa.Column(
            "origem",
            sa.Enum("api", "monitoramento", "manual", name="origem_produto"),
            nullable=False,
            server_default="api",
        ),
    )

    op.create_index("ix_produtos_shopee_origem", "produtos_shopee", ["origem"])


def downgrade() -> None:
    op.drop_index("ix_produtos_shopee_origem", table_name="produtos_shopee")
    op.drop_column("produtos_shopee", "origem")
