"""
Migration: Integração Shopee — tabelas de produtos, campanhas e monitoramento.

Revision ID: 0006_shopee
Revises: 0005_grupos_pendentes
Create Date: 2026-04-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_shopee"
down_revision: Union[str, None] = "0005_grupos_pendentes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    # ── Enums novos ───────────────────────────────────────────────────────
    for enum_name, values in (
        ("status_produto_shopee", ["pendente", "aprovado", "rejeitado", "enviado"]),
        ("status_grupo_campanha", ["aberto", "cheio", "criando"]),
        ("status_conversao_produto", ["pendente", "sucesso", "erro"]),
    ):
        enum = postgresql.ENUM(*values, name=enum_name, create_type=False)
        enum.create(bind, checkfirst=True)

    # ── shopee_categorias ─────────────────────────────────────────────────
    op.create_table(
        "shopee_categorias",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False,
                  comment="ID da categoria na Shopee"),
        sa.Column("categoria", sa.String(100), nullable=False),
        sa.Column("subcategoria", sa.String(100), nullable=True),
        sa.Column("nivel3", sa.String(100), nullable=True),
        sa.Column("tag", sa.String(50), nullable=False, index=True,
                  comment="Tag normalizada interna"),
    )

    # ── produtos_shopee ───────────────────────────────────────────────────
    op.create_table(
        "produtos_shopee",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("shopee_product_id", sa.String(100), nullable=False, unique=True),
        sa.Column("nome", sa.String(500), nullable=False),
        sa.Column("url_imagem", sa.String(1000), nullable=True),
        sa.Column("preco_original", sa.Numeric(12, 2), nullable=True),
        sa.Column("preco_com_desconto", sa.Numeric(12, 2), nullable=False),
        sa.Column("percentual_desconto", sa.Numeric(5, 2), nullable=True),
        sa.Column("percentual_comissao", sa.Numeric(5, 2), nullable=False),
        sa.Column("valor_comissao", sa.Numeric(10, 2), nullable=True),
        sa.Column("link_afiliado", sa.String(1000), nullable=True),
        sa.Column("categoria", sa.String(200), nullable=True),
        sa.Column("avaliacao", sa.Numeric(3, 2), nullable=True),
        sa.Column("quantidade_vendida", sa.Integer(), nullable=True),
        sa.Column("tags", postgresql.ARRAY(sa.String()), nullable=False, server_default="{}"),
        sa.Column("status", postgresql.ENUM(
            "pendente", "aprovado", "rejeitado", "enviado",
            name="status_produto_shopee", create_type=False,
        ), nullable=False, server_default="pendente"),
        sa.Column("buscado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    op.create_index("ix_produtos_shopee_status", "produtos_shopee", ["status"])
    op.create_index("ix_produtos_shopee_shopee_product_id", "produtos_shopee", ["shopee_product_id"])

    # ── analises_produto_persona ──────────────────────────────────────────
    op.create_table(
        "analises_produto_persona",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("produto_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("produtos_shopee.id", ondelete="CASCADE"), nullable=False),
        sa.Column("persona_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("personas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relevante", sa.Boolean(), nullable=False),
        sa.Column("pontuacao_relevancia", sa.Numeric(4, 2), nullable=False),
        sa.Column("justificativa", sa.Text(), nullable=True),
        sa.Column("texto_gerado", sa.Text(), nullable=True),
        sa.Column("gerado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.UniqueConstraint("produto_id", "persona_id", name="uq_analise_produto_persona"),
    )
    op.create_index("ix_analises_produto_persona_produto_id", "analises_produto_persona", ["produto_id"])
    op.create_index("ix_analises_produto_persona_persona_id", "analises_produto_persona", ["persona_id"])

    # ── grupos_campanha ───────────────────────────────────────────────────
    op.create_table(
        "grupos_campanha",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("persona_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("personas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nome", sa.String(200), nullable=False),
        sa.Column("max_membros_por_grupo", sa.Integer(), nullable=False, server_default="250"),
        sa.Column("horario_inicio_envio", sa.Time(), nullable=True),
        sa.Column("horario_fim_envio", sa.Time(), nullable=True),
        sa.Column("max_envios_por_dia", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    op.create_index("ix_grupos_campanha_usuario_id", "grupos_campanha", ["usuario_id"])
    op.create_index("ix_grupos_campanha_persona_id", "grupos_campanha", ["persona_id"])

    # ── grupos_whatsapp_campanha ──────────────────────────────────────────
    op.create_table(
        "grupos_whatsapp_campanha",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("campanha_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("grupos_campanha.id", ondelete="CASCADE"), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("nome_exibicao", sa.String(300), nullable=True),
        sa.Column("id_grupo_whatsapp", sa.String(200), nullable=True, unique=True),
        sa.Column("status", postgresql.ENUM(
            "aberto", "cheio", "criando",
            name="status_grupo_campanha", create_type=False,
        ), nullable=False, server_default="aberto"),
        sa.Column("total_membros", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("envios_hoje", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    op.create_index("ix_grupos_whatsapp_campanha_campanha_id", "grupos_whatsapp_campanha", ["campanha_id"])
    op.create_index("ix_grupos_whatsapp_campanha_id_grupo", "grupos_whatsapp_campanha", ["id_grupo_whatsapp"])

    # ── historico_envios ──────────────────────────────────────────────────
    op.create_table(
        "historico_envios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("grupo_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("grupos_whatsapp_campanha.id", ondelete="CASCADE"), nullable=False),
        sa.Column("produto_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("produtos_shopee.id", ondelete="CASCADE"), nullable=False),
        sa.Column("enviado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.UniqueConstraint("grupo_id", "produto_id", name="uq_envio_grupo_produto"),
    )

    # ── grupos_monitorados ────────────────────────────────────────────────
    op.create_table(
        "grupos_monitorados",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("instancia_evolution_id", sa.String(200), nullable=False),
        sa.Column("group_jid", sa.String(200), nullable=False),
        sa.Column("nome_grupo", sa.String(300), nullable=True),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("capturar_todas_mensagens", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    op.create_index("ix_grupos_monitorados_usuario_id", "grupos_monitorados", ["usuario_id"])
    op.create_index("ix_grupos_monitorados_group_jid", "grupos_monitorados", ["group_jid"])

    # ── mensagens_monitoradas ─────────────────────────────────────────────
    op.create_table(
        "mensagens_monitoradas",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("group_jid", sa.String(200), nullable=False),
        sa.Column("nome_grupo", sa.String(300), nullable=True),
        sa.Column("sender_jid", sa.String(200), nullable=True),
        sa.Column("texto_mensagem", sa.Text(), nullable=True),
        sa.Column("urls_encontradas", postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column("urls_shopee", postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column("tem_link_shopee", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("recebida_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dia_semana", sa.SmallInteger(), nullable=True),
        sa.Column("hora_do_dia", sa.SmallInteger(), nullable=True),
        sa.Column("processada", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.create_index("ix_mensagens_monitoradas_usuario_id", "mensagens_monitoradas", ["usuario_id"])
    op.create_index("ix_mensagens_monitoradas_group_jid", "mensagens_monitoradas", ["group_jid"])
    op.create_index("ix_mensagens_monitoradas_recebida_em", "mensagens_monitoradas", ["recebida_em"])
    op.create_index("ix_mensagens_monitoradas_tem_link", "mensagens_monitoradas", ["tem_link_shopee"])

    # ── produtos_clonados ─────────────────────────────────────────────────
    op.create_table(
        "produtos_clonados",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mensagem_id", sa.BigInteger(),
                  sa.ForeignKey("mensagens_monitoradas.id", ondelete="SET NULL"), nullable=True),
        sa.Column("url_original", sa.Text(), nullable=False),
        sa.Column("url_afiliado", sa.Text(), nullable=True),
        sa.Column("item_id", sa.BigInteger(), nullable=True),
        sa.Column("nome_produto", sa.Text(), nullable=True),
        sa.Column("status_conversao", postgresql.ENUM(
            "pendente", "sucesso", "erro",
            name="status_conversao_produto", create_type=False,
        ), nullable=False, server_default="pendente"),
        sa.Column("erro_conversao", sa.Text(), nullable=True),
        sa.Column("pontuacao_flash", sa.Numeric(10, 4), nullable=True),
        sa.Column("enviado_para_grupos", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    op.create_index("ix_produtos_clonados_usuario_id", "produtos_clonados", ["usuario_id"])
    op.create_index("ix_produtos_clonados_mensagem_id", "produtos_clonados", ["mensagem_id"])


def downgrade() -> None:
    op.drop_table("produtos_clonados")
    op.drop_table("mensagens_monitoradas")
    op.drop_table("grupos_monitorados")
    op.drop_table("historico_envios")
    op.drop_table("grupos_whatsapp_campanha")
    op.drop_table("grupos_campanha")
    op.drop_table("analises_produto_persona")
    op.drop_table("produtos_shopee")
    op.drop_table("shopee_categorias")

    bind = op.get_bind()
    for name in ("status_produto_shopee", "status_grupo_campanha", "status_conversao_produto"):
        postgresql.ENUM(name=name, create_type=False).drop(bind, checkfirst=True)
