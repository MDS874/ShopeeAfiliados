"""Tabela analises_envio_manual — base para relatório diário de melhoria de personas.

Revision ID: 0028_analise_envio_manual
Revises: 0027_add_verificacao_usuario
Create Date: 2026-05-11
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "0028_analise_envio_manual"
down_revision = "0027_add_verificacao_usuario"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analises_envio_manual",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "send_queue_id",
            sa.BigInteger,
            sa.ForeignKey("send_queue.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
            comment="Item da fila de envio manual que originou esta análise",
        ),
        sa.Column(
            "produto_id",
            UUID(as_uuid=True),
            sa.ForeignKey("produtos_shopee.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "persona_id",
            UUID(as_uuid=True),
            sa.ForeignKey("personas.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "usuario_id",
            UUID(as_uuid=True),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        # Por que não passou no automático?
        sa.Column(
            "motivo_nao_automatico",
            sa.String(50),
            nullable=True,
            comment="Código do motivo: pre_rejected_category | pre_rejected_commission | sem_analise | baixo_score",
        ),
        sa.Column(
            "score_pre_filtro",
            sa.Numeric(5, 4),
            nullable=True,
            comment="Score calculado pelo pré-filtro (se disponível)",
        ),
        sa.Column(
            "threshold_pre_filtro",
            sa.Numeric(5, 4),
            nullable=True,
            comment="Threshold usado no pré-filtro no momento da análise",
        ),
        sa.Column(
            "comissao_produto",
            sa.Numeric(5, 2),
            nullable=True,
            comment="Comissão % do produto no momento do envio",
        ),
        sa.Column(
            "comissao_minima_persona",
            sa.Numeric(5, 2),
            nullable=True,
            comment="Comissão mínima exigida pela persona",
        ),
        # Sugestões geradas
        sa.Column(
            "sugestoes",
            JSONB,
            nullable=True,
            comment="Lista de sugestões de melhoria da persona geradas pela análise",
        ),
        sa.Column(
            "relatorio_gerado",
            sa.Boolean,
            nullable=False,
            server_default="false",
            comment="Se o relatório já foi gerado para este item",
        ),
        sa.Column(
            "analisado_em",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Quando a análise foi executada",
        ),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )

    # Índice para busca eficiente por usuário + data (para job diário)
    op.create_index(
        "ix_analises_envio_manual_usuario_nao_analisado",
        "analises_envio_manual",
        ["usuario_id", "relatorio_gerado"],
    )


def downgrade() -> None:
    op.drop_index("ix_analises_envio_manual_usuario_nao_analisado", table_name="analises_envio_manual")
    op.drop_table("analises_envio_manual")
