"""Cria tabela pre_rejected_log para auditoria de produtos rejeitados no pré-filtro

Revision ID: 0021_pre_rejected_log
Revises: 0020_pre_filter_threshold
Create Date: 2026-05-09

Registra cada rejeição do pré-filtro com:
- Dados do produto e da persona no momento da rejeição
- Score calculado, threshold usado e keyword_match_ratio
- Motivo e detalhes da rejeição
- Flags de auditoria (auditado, amostra_auditoria)
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0021_pre_rejected_log"
down_revision = "0020_pre_filter_threshold"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pre_rejected_log",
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
            comment="Timestamp da rejeição (UTC)",
        ),
        sa.Column(
            "produto_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment="ID do produto Shopee",
        ),
        sa.Column(
            "produto_nome",
            sa.Text(),
            nullable=False,
            comment="Nome do produto no momento da rejeição",
        ),
        sa.Column(
            "produto_categoria_ids",
            postgresql.ARRAY(sa.String()),
            nullable=True,
            comment="IDs de categoria Shopee do produto",
        ),
        sa.Column(
            "produto_tags",
            postgresql.ARRAY(sa.String()),
            nullable=True,
            comment="Tags do produto",
        ),
        sa.Column(
            "persona_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="Persona que rejeitou o produto",
        ),
        sa.Column(
            "score_calculado",
            sa.Float(),
            nullable=False,
            server_default="0.0",
            comment="Score calculado pelo pré-filtro",
        ),
        sa.Column(
            "threshold_usado",
            sa.Float(),
            nullable=False,
            server_default="0.45",
            comment="Threshold da persona no momento da rejeição",
        ),
        sa.Column(
            "keyword_match_ratio",
            sa.Float(),
            nullable=True,
            comment="Proporção de keywords encontradas (0.0–1.0)",
        ),
        sa.Column(
            "motivo_rejeicao",
            sa.String(100),
            nullable=False,
            comment="Código do motivo da rejeição",
        ),
        sa.Column(
            "detalhes",
            sa.Text(),
            nullable=True,
            comment="Descrição detalhada do motivo",
        ),
        sa.Column(
            "auditado",
            sa.Boolean(),
            nullable=False,
            server_default="false",
            comment="True quando revisado manualmente",
        ),
        sa.Column(
            "amostra_auditoria",
            sa.Boolean(),
            nullable=False,
            server_default="false",
            comment="True para ~15% dos registros marcados para revisão",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["persona_id"],
            ["personas.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_pre_rejected_log_produto_id", "pre_rejected_log", ["produto_id"])
    op.create_index("ix_pre_rejected_log_persona_id", "pre_rejected_log", ["persona_id"])
    op.create_index(
        "ix_pre_rejected_log_amostra",
        "pre_rejected_log",
        ["amostra_auditoria"],
        postgresql_where=sa.text("amostra_auditoria = true AND auditado = false"),
    )


def downgrade() -> None:
    op.drop_index("ix_pre_rejected_log_amostra", table_name="pre_rejected_log")
    op.drop_index("ix_pre_rejected_log_persona_id", table_name="pre_rejected_log")
    op.drop_index("ix_pre_rejected_log_produto_id", table_name="pre_rejected_log")
    op.drop_table("pre_rejected_log")
