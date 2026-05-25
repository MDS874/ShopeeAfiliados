"""
Adiciona campos de verificação de conta ao usuário:
- telefone
- verificado
- codigo_verificacao

Revisão: 0027_add_verificacao_usuario
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0027_add_verificacao_usuario"
down_revision: Union[str, None] = "0026_taxonomia_canonica"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("telefone", sa.String(20), nullable=True, comment="Telefone do usuário (WhatsApp)"))
    op.add_column("usuarios", sa.Column("verificado", sa.Boolean(), nullable=False, server_default="false", comment="True após confirmar o código de verificação"))
    op.add_column("usuarios", sa.Column("codigo_verificacao", sa.String(6), nullable=True, comment="Código de 6 dígitos para verificação de conta"))


def downgrade() -> None:
    op.drop_column("usuarios", "codigo_verificacao")
    op.drop_column("usuarios", "verificado")
    op.drop_column("usuarios", "telefone")
