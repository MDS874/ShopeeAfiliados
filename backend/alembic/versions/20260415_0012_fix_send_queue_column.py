"""
Migration: Fix send_queue created_at -> criado_em
Data: 2026-04-15
Descrição: Renomeia coluna created_at para criado_em para seguir padrão do projeto
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0012_fix_send_queue_column'
down_revision: Union[str, None] = '0011_group_sets'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Renomeia created_at para criado_em."""
    op.alter_column('send_queue', 'created_at', new_column_name='criado_em')


def downgrade() -> None:
    """Reverte para created_at."""
    op.alter_column('send_queue', 'criado_em', new_column_name='created_at')
