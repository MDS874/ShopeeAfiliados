"""Cria tabela persona_health para score de saúde das personas

Revision ID: 0022_persona_health
Revises: 0021_pre_rejected_log
Create Date: 2026-05-09

Score de saúde (0–100) calculado diariamente para cada persona:
  health_score = (taxa_aprovacao_ia × 60) + ((1 - taxa_pre_rejeicao) × 40)

Status:
  - saudavel: score ≥ 60
  - atencao:  35 ≤ score < 60
  - critico:  score < 35
  - sem_dados: nenhum produto analisado na janela
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0022_persona_health"
down_revision = "0021_pre_rejected_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "persona_health",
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
        ),
        sa.Column(
            "persona_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="Persona avaliada",
        ),
        sa.Column(
            "health_score",
            sa.Float(),
            nullable=False,
            server_default="0.0",
            comment="Score 0–100",
        ),
        sa.Column(
            "taxa_aprovacao_ia",
            sa.Float(),
            nullable=False,
            server_default="0.0",
        ),
        sa.Column(
            "taxa_pre_rejeicao",
            sa.Float(),
            nullable=False,
            server_default="0.0",
        ),
        sa.Column(
            "total_analisados",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="sem_dados",
            comment="saudavel | atencao | critico | sem_dados",
        ),
        sa.Column(
            "janela_dias",
            sa.Integer(),
            nullable=False,
            server_default="30",
        ),
        sa.Column(
            "calculado_em",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Timestamp do último cálculo",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("persona_id", name="uq_persona_health_persona"),
        sa.ForeignKeyConstraint(
            ["persona_id"],
            ["personas.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_persona_health_persona_id", "persona_health", ["persona_id"])
    op.create_index(
        "ix_persona_health_critico",
        "persona_health",
        ["status"],
        postgresql_where=sa.text("status = 'critico'"),
    )


def downgrade() -> None:
    op.drop_index("ix_persona_health_critico", table_name="persona_health")
    op.drop_index("ix_persona_health_persona_id", table_name="persona_health")
    op.drop_table("persona_health")
