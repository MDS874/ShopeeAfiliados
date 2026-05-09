"""
Migration: Add categoria_ids column to produtos_shopee
Data: 2026-04-15
Descrição: Adiciona campo categoria_ids (INTEGER[]) para armazenar todos os IDs
           de categoria retornados pela Shopee (productCatIds), corrigindo o bug
           onde apenas o primeiro ID era salvo.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0013_add_categoria_ids'
down_revision: Union[str, None] = '0012_fix_send_queue_column'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Adiciona coluna categoria_ids e migra dados existentes."""
    op.add_column(
        'produtos_shopee',
        sa.Column(
            'categoria_ids',
            postgresql.ARRAY(sa.Integer()),
            nullable=False,
            server_default='{}',
            comment='Todos os IDs de categoria retornados pela Shopee (productCatIds)',
        ),
    )
    # Migra dados existentes: converte categoria (string) para categoria_ids (array)
    op.execute("""
        UPDATE produtos_shopee
        SET categoria_ids = ARRAY[categoria::integer]
        WHERE categoria IS NOT NULL AND categoria ~ '^[0-9]+$'
    """)


def downgrade() -> None:
    """Remove coluna categoria_ids."""
    op.drop_column('produtos_shopee', 'categoria_ids')
