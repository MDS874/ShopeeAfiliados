"""
Migration: Fila de envio com cadenciamento anti-spam

Revision ID: 0010_fila_envio
Revises: 0009_seed_categorias_shopee
Create Date: 2026-04-15
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_fila_envio"
down_revision: Union[str, None] = "0009_seed_categorias_shopee"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    # ── Enum para status da fila ──────────────────────────────────────────
    status_fila_enum = postgresql.ENUM(
        "pending", "generating", "ready", "sending", "sent", "failed",
        name="status_fila_envio",
        create_type=False,
    )
    status_fila_enum.create(bind, checkfirst=True)

    # ── Enum para origem (auto/manual) ────────────────────────────────────
    origem_match_enum = postgresql.ENUM(
        "auto", "manual",
        name="origem_match",
        create_type=False,
    )
    origem_match_enum.create(bind, checkfirst=True)

    # ── send_queue ────────────────────────────────────────────────────────
    op.create_table(
        "send_queue",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("grupos_campanha.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("produtos_shopee.id", ondelete="CASCADE"), nullable=False),
        sa.Column("persona_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("personas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("origin", postgresql.ENUM(
            "auto", "manual",
            name="origem_match", create_type=False,
        ), nullable=False, server_default="auto"),
        sa.Column("status", postgresql.ENUM(
            "pending", "generating", "ready", "sending", "sent", "failed",
            name="status_fila_envio", create_type=False,
        ), nullable=False, server_default="pending"),
        sa.Column("affiliate_url", sa.Text(), nullable=True),
        sa.Column("generated_message", sa.Text(), nullable=True),
        sa.Column("gemini_prompt_used", sa.Text(), nullable=True),
        sa.Column("scheduled_after", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    
    op.create_index("ix_send_queue_status", "send_queue", ["status", "scheduled_after"])
    op.create_index("ix_send_queue_campaign", "send_queue", ["campaign_id", "status"])
    op.create_index("ix_send_queue_user", "send_queue", ["user_id", "status"])
    
    # ── analysis_control ──────────────────────────────────────────────────
    op.create_table(
        "analysis_control",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("last_analyzed_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("products_analyzed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matches_found", sa.Integer(), nullable=False, server_default="0"),
    )
    
    # Inserir registro inicial
    op.execute("INSERT INTO analysis_control (id) VALUES (1)")
    
    # ── Adicionar campo origin em analises_produto_persona ───────────────
    op.add_column(
        "analises_produto_persona",
        sa.Column("origin", postgresql.ENUM(
            "auto", "manual",
            name="origem_match", create_type=False,
        ), nullable=False, server_default="auto"),
    )


def downgrade() -> None:
    op.drop_column("analises_produto_persona", "origin")
    op.drop_table("analysis_control")
    op.drop_index("ix_send_queue_user", "send_queue")
    op.drop_index("ix_send_queue_campaign", "send_queue")
    op.drop_index("ix_send_queue_status", "send_queue")
    op.drop_table("send_queue")
    
    bind = op.get_bind()
    postgresql.ENUM(name="status_fila_envio").drop(bind, checkfirst=True)
    postgresql.ENUM(name="origem_match").drop(bind, checkfirst=True)
