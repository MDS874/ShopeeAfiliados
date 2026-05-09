"""
0008 categorias shopee

Revision ID: 0008_categorias_shopee
Revises: 0007_persona_fetch_profile
Create Date: 2026-04-13

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0008_categorias_shopee'
down_revision = '0007_persona_fetch_profile'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Cria tabela categorias_shopee para armazenar hierarquia de categorias Shopee.
    """
    op.create_table(
        'categorias_shopee',
        sa.Column('id', sa.Integer(), primary_key=True, index=True, nullable=False, comment='ID oficial da categoria Shopee'),
        sa.Column('categoria', sa.String(200), nullable=False, index=True, comment='Categoria principal'),
        sa.Column('subcategoria', sa.String(200), nullable=False, index=True, comment='Subcategoria'),
        sa.Column('nivel3', sa.String(200), nullable=True, index=True, comment='Nível 3 (opcional)'),
    )


def downgrade() -> None:
    """
    Remove tabela categorias_shopee.
    """
    op.drop_table('categorias_shopee')
