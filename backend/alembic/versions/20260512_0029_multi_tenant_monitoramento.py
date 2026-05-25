"""Multi-tenant WhatsApp: instancia master, visibilidade grupos, nivel monitoramento plano.

Revision ID: 0029_multi_tenant_monitoramento
Revises: 0028_analise_envio_manual
Create Date: 2026-05-12

Mudanças:
1. instancias_whatsapp.is_master (bool, default False) — instância master do admin
2. planos.nivel_monitoramento (int, default 1) — 0=sem monitoramento, 1=global, 2=ruby, 3=diamante
3. grupos_monitorados_auto.visibilidade (enum) — global | ruby | diamante
4. mensagens_capturadas.visibilidade (enum) — global | ruby | diamante
5. Seed: atualiza nivel_monitoramento dos planos existentes
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0029_multi_tenant_monitoramento"
down_revision = "0028_analise_envio_manual"
branch_labels = None
depends_on = None

_VISIBILIDADE_ENUM = sa.Enum(
    "global", "ruby", "diamante",
    name="visibilidade_monitoramento_enum",
    create_type=True,
)


def upgrade() -> None:
    # 1. Criar o tipo enum de visibilidade
    _VISIBILIDADE_ENUM.create(op.get_bind(), checkfirst=True)

    # 2. instancias_whatsapp.is_master
    op.add_column(
        "instancias_whatsapp",
        sa.Column(
            "is_master",
            sa.Boolean,
            nullable=False,
            server_default="false",
            comment="True = instância master do admin para monitoramento global",
        ),
    )

    # 3. planos.nivel_monitoramento
    op.add_column(
        "planos",
        sa.Column(
            "nivel_monitoramento",
            sa.Integer,
            nullable=False,
            server_default="1",
            comment="Nível de acesso ao monitoramento: 0=sem acesso, 1=Ouro(global), 2=Ruby(global+grupos compartilhados), 3=Diamante(global+grupos privados)",
        ),
    )

    # 4. grupos_monitorados_auto.visibilidade
    op.add_column(
        "grupos_monitorados_auto",
        sa.Column(
            "visibilidade",
            sa.Enum(
                "global", "ruby", "diamante",
                name="visibilidade_monitoramento_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="ruby",
            comment="Visibilidade das capturas: global=todos, ruby=nivel>=1, diamante=somente dono",
        ),
    )

    # 5. mensagens_capturadas.visibilidade
    op.add_column(
        "mensagens_capturadas",
        sa.Column(
            "visibilidade",
            sa.Enum(
                "global", "ruby", "diamante",
                name="visibilidade_monitoramento_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="ruby",
            comment="Visibilidade herdada do grupo de origem",
        ),
    )

    # 6. Seed: atualizar nivel_monitoramento dos planos existentes
    op.execute(sa.text("UPDATE planos SET nivel_monitoramento = 0 WHERE nome = 'Free'"))
    op.execute(sa.text("UPDATE planos SET nivel_monitoramento = 1 WHERE nome = 'Starter'"))
    op.execute(sa.text("UPDATE planos SET nivel_monitoramento = 2 WHERE nome = 'Pro'"))
    op.execute(sa.text("UPDATE planos SET nivel_monitoramento = 3 WHERE nome IN ('Business', 'Enterprise')"))


def downgrade() -> None:
    op.drop_column("mensagens_capturadas", "visibilidade")
    op.drop_column("grupos_monitorados_auto", "visibilidade")
    op.drop_column("planos", "nivel_monitoramento")
    op.drop_column("instancias_whatsapp", "is_master")
    _VISIBILIDADE_ENUM.drop(op.get_bind(), checkfirst=True)
