"""Adiciona campos de mensagem ao produtos_clonados para rastreio de cupons

Revision ID: 0019_cupom_campos
Revises: 0018_mensagem_original
Create Date: 2026-05-08

Adiciona mensagem_original e mensagem_gerada em produtos_clonados para:
- Armazenar a mensagem capturada do grupo de origem (cupons)
- Armazenar a mensagem personalizada pelo Gemini após processamento
- Permitir que a Lista de Envio exiba os cupons enviados
"""
from alembic import op
import sqlalchemy as sa

revision = "0019_cupom_campos"
down_revision = "0018_mensagem_original"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "produtos_clonados",
        sa.Column(
            "mensagem_original",
            sa.Text(),
            nullable=True,
            comment="Texto original da mensagem WhatsApp de monitoramento",
        ),
    )
    op.add_column(
        "produtos_clonados",
        sa.Column(
            "mensagem_gerada",
            sa.Text(),
            nullable=True,
            comment="Mensagem personalizada pelo Gemini pronta para envio",
        ),
    )


def downgrade() -> None:
    op.drop_column("produtos_clonados", "mensagem_gerada")
    op.drop_column("produtos_clonados", "mensagem_original")
