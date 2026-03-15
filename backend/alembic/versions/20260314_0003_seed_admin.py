"""Seed: promover mdes874@gmail.com a admin

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-14
"""
from alembic import op

revision = "0003_seed_admin"
down_revision = "0002_seed_planos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE usuarios
        SET perfil_admin = true
        WHERE email = 'mdes874@gmail.com'
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE usuarios
        SET perfil_admin = false
        WHERE email = 'mdes874@gmail.com'
        """
    )
