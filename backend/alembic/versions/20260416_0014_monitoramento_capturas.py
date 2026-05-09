"""
Migration: Monitoramento automático de grupos — tabelas de captura

Revision ID: 0014_monitoramento_capturas
Revises: 0013_add_categoria_ids
Create Date: 2026-04-16

Cria:
  - grupos_monitorados_auto: grupos WhatsApp externos que o usuário quer monitorar
  - mensagens_capturadas: mensagens com links de produto já classificadas

Enum novo:
  - marketplace_captura_enum: shopee | ml | amazon | outro
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014_monitoramento_capturas"
down_revision: Union[str, None] = "0013_add_categoria_ids"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    # ── Enum marketplace_captura_enum ─────────────────────────────────────
    marketplace_captura_enum = postgresql.ENUM(
        "shopee", "ml", "amazon", "outro",
        name="marketplace_captura_enum",
        create_type=False,
    )
    marketplace_captura_enum.create(bind, checkfirst=True)

    # ── grupos_monitorados_auto ────────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS grupos_monitorados_auto (
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            criado_em TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            usuario_id UUID NOT NULL,
            grupo_jid VARCHAR(255) NOT NULL,
            grupo_nome VARCHAR(500) NOT NULL,
            ativo BOOLEAN DEFAULT true NOT NULL,
            ultimo_msg_timestamp BIGINT,
            PRIMARY KEY (id),
            CONSTRAINT uq_grupo_monitorado_auto UNIQUE (usuario_id, grupo_jid),
            FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_grupos_monitorados_auto_usuario_id
        ON grupos_monitorados_auto (usuario_id)
    """)

    # ── mensagens_capturadas ──────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS mensagens_capturadas (
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            criado_em TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            usuario_id UUID NOT NULL,
            grupo_jid VARCHAR(255) NOT NULL,
            grupo_nome VARCHAR(500) NOT NULL,
            marketplace marketplace_captura_enum NOT NULL,
            msg_id VARCHAR(255) NOT NULL,
            produto_id VARCHAR(255),
            link TEXT NOT NULL,
            texto TEXT NOT NULL DEFAULT '',
            thumbnail TEXT,
            timestamp_msg BIGINT NOT NULL DEFAULT 0,
            PRIMARY KEY (id),
            CONSTRAINT uq_mensagem_capturada UNIQUE (usuario_id, msg_id),
            FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_mensagens_capturadas_usuario_id ON mensagens_capturadas (usuario_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_mensagens_capturadas_grupo_jid ON mensagens_capturadas (grupo_jid)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_mensagens_capturadas_marketplace ON mensagens_capturadas (marketplace)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_mensagens_capturadas_timestamp_msg ON mensagens_capturadas (timestamp_msg)")


def downgrade() -> None:
    op.drop_table("mensagens_capturadas")
    op.drop_table("grupos_monitorados_auto")
    op.execute("DROP TYPE IF EXISTS marketplace_captura_enum")

