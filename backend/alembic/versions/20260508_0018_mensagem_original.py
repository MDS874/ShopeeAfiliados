"""Adiciona coluna mensagem_original a produtos_shopee

Revision ID: 0018_mensagem_original
Revises: 0017_origem_produto
Create Date: 2026-05-08

Armazena o texto original da mensagem WhatsApp que originou o produto
(somente para produtos de monitoramento), permitindo que o prompt Gemini
use o contexto original na geração da oferta.
"""
from alembic import op
import sqlalchemy as sa

revision = "0018_mensagem_original"
down_revision = "0017_origem_produto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "produtos_shopee",
        sa.Column(
            "mensagem_original",
            sa.Text(),
            nullable=True,
            comment="Texto original da mensagem WhatsApp de monitoramento (quando disponível)",
        ),
    )


def downgrade() -> None:
    op.drop_column("produtos_shopee", "mensagem_original")
