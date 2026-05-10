"""Cria tabela click_events para rastreamento de cliques em links afiliados

Revision ID: 0024_click_events
Revises: 0023_resultado_graduado
Create Date: 2026-05-09

Registra cliques e compras em links de afiliado enviados via WhatsApp.
Alimenta o feedback loop que reforça category_ids e tags nas personas.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0024_click_events"
down_revision = "0023_resultado_graduado"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "click_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="PK UUID v4",
        ),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
            comment="Timestamp do evento (UTC)",
        ),
        sa.Column(
            "produto_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="Produto que recebeu o clique",
        ),
        sa.Column(
            "persona_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="Persona cuja mensagem gerou o clique",
        ),
        sa.Column(
            "usuario_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="Usuário dono da persona",
        ),
        sa.Column(
            "acao",
            sa.String(10),
            nullable=False,
            server_default="clique",
            comment="clique | compra",
        ),
        sa.Column(
            "referencia",
            sa.String(255),
            nullable=True,
            comment="Parâmetro UTM ou shortcode rastreado",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["produto_id"], ["produtos_shopee.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["persona_id"],  ["personas.id"],        ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["usuario_id"],  ["usuarios.id"],        ondelete="CASCADE"),
    )
    op.create_index("ix_click_events_produto_id",  "click_events", ["produto_id"])
    op.create_index("ix_click_events_persona_id",  "click_events", ["persona_id"])
    op.create_index("ix_click_events_usuario_id",  "click_events", ["usuario_id"])
    op.create_index("ix_click_events_criado_em",   "click_events", ["criado_em"])


def downgrade() -> None:
    op.drop_index("ix_click_events_criado_em",  table_name="click_events")
    op.drop_index("ix_click_events_usuario_id", table_name="click_events")
    op.drop_index("ix_click_events_persona_id", table_name="click_events")
    op.drop_index("ix_click_events_produto_id", table_name="click_events")
    op.drop_table("click_events")
