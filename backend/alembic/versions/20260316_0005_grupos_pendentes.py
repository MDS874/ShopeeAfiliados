"""Criar tabela grupos_pendentes

Revision ID: 0005_grupos_pendentes
Revises: 0004_add_porta_host
Create Date: 2026-03-16
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0005_grupos_pendentes"
down_revision = "0004_add_porta_host"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "grupos_pendentes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column(
            "usuario_id",
            UUID(as_uuid=True),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
            comment="Usuário que criou o grupo",
        ),
        sa.Column(
            "id_grupo_whatsapp",
            sa.String(255),
            nullable=False,
            comment="ID do grupo no WhatsApp (ex: 120363XXXXXX@g.us)",
        ),
        sa.Column(
            "nome",
            sa.String(200),
            nullable=False,
            comment="Nome do grupo para exibição no dashboard",
        ),
        sa.Column(
            "membros_estimados",
            sa.Integer(),
            nullable=True,
            comment="Quantidade estimada de membros do grupo",
        ),
    )


def downgrade() -> None:
    op.drop_table("grupos_pendentes")
