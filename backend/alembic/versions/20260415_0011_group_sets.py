"""
Migration: Conjuntos de grupos (group_sets) para escalar audiência automaticamente

Revision ID: 0011_group_sets
Revises: 0010_fila_envio
Create Date: 2026-04-15
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_group_sets"
down_revision: Union[str, None] = "0010_fila_envio"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── group_sets ────────────────────────────────────────────────────────
    op.create_table(
        "group_sets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("persona_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("personas.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("photo_url", sa.Text(), nullable=True),
        sa.Column("max_members_per_group", sa.Integer(), nullable=False, server_default="250"),
        sa.Column("redirect_slug", sa.String(100), nullable=False, unique=True, index=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.CheckConstraint("max_members_per_group <= 900", name="ck_max_members_per_group"),
    )

    # ── Adicionar campo group_set_id em grupos_campanha ──────────────────
    op.add_column(
        "grupos_campanha",
        sa.Column("group_set_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("group_sets.id", ondelete="SET NULL"), nullable=True, index=True),
    )

    # ── Adicionar campo is_current em grupos_whatsapp_campanha ───────────
    op.add_column(
        "grupos_whatsapp_campanha",
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default="true",
                  comment="Se este é o grupo atual (com vagas) do conjunto"),
    )
    op.add_column(
        "grupos_whatsapp_campanha",
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True,
                  comment="Última vez que contagem de membros foi verificada"),
    )

    # ── Tabela de histórico de verificações de grupos ────────────────────
    op.create_table(
        "group_member_checks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("whatsapp_group_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("grupos_whatsapp_campanha.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("member_count", sa.Integer(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    op.create_index("ix_group_member_checks_checked_at", "group_member_checks", ["checked_at"])


def downgrade() -> None:
    op.drop_index("ix_group_member_checks_checked_at", "group_member_checks")
    op.drop_table("group_member_checks")
    op.drop_column("grupos_whatsapp_campanha", "last_checked_at")
    op.drop_column("grupos_whatsapp_campanha", "is_current")
    op.drop_column("grupos_campanha", "group_set_id")
    op.drop_table("group_sets")
