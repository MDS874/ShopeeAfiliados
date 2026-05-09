"""Add features_permitidas to planos + seed por plano

Revision ID: 0016_features_permitidas
Revises: 20260417_0015_capturas_shopee
Create Date: 2026-05-07

Adiciona coluna features_permitidas (ARRAY de texto) à tabela planos.
Popula com os valores corretos por plano:
  - Free/Starter: sem features de coleta avançada
  - Pro/Business/Enterprise: todas as features
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = "0016_features_permitidas"
down_revision = "0015_capturas_shopee"
branch_labels = None
depends_on = None

# Features disponíveis por plano
_FEATURES_POR_PLANO: dict[str, list[str]] = {
    "Free":       [],
    "Starter":    ["scraping_shopee_auto"],
    "Pro":        ["scraping_shopee_auto", "coleta_shopee_por_ids", "clonagem_grupos"],
    "Business":   ["scraping_shopee_auto", "coleta_shopee_por_ids", "clonagem_grupos"],
    "Enterprise": ["scraping_shopee_auto", "coleta_shopee_por_ids", "clonagem_grupos"],
}


def upgrade() -> None:
    # 1. Adicionar coluna com default vazio
    op.add_column(
        "planos",
        sa.Column(
            "features_permitidas",
            postgresql.ARRAY(sa.String()),
            nullable=False,
            server_default="{}",
            comment="Features habilitadas: ['scraping_shopee_auto', 'coleta_shopee_por_ids', 'clonagem_grupos']",
        ),
    )

    # 2. Atualizar cada plano com suas features
    conn = op.get_bind()
    for nome_plano, features in _FEATURES_POR_PLANO.items():
        # Formata como literal PostgreSQL: ARRAY['val1','val2'] ou '{}'
        if features:
            array_literal = "{" + ",".join(features) + "}"
        else:
            array_literal = "{}"

        conn.execute(
            sa.text(
                "UPDATE planos SET features_permitidas = :features WHERE nome = :nome"
            ),
            {"features": array_literal, "nome": nome_plano},
        )


def downgrade() -> None:
    op.drop_column("planos", "features_permitidas")
