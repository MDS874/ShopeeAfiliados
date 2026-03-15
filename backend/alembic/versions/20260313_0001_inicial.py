"""
Migração inicial — Criação de todas as 10 tabelas do AfiliadoIA.
Conforme especificação da seção 3 do documento técnico.
Todas as PKs são UUID. Timestamps com timezone.
Nomes de tabelas e colunas em português.

Revisão: 0001_inicial
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_inicial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ─────────────────────────────────────────────────────────────────────
    # Enums PostgreSQL — criados explicitamente antes das tabelas
    # ─────────────────────────────────────────────────────────────────────
    _status_usuario = postgresql.ENUM(
        "ativo", "suspenso", "cancelado", name="status_usuario", create_type=False
    )
    _status_instancia = postgresql.ENUM(
        "pendente", "conectado", "desconectado", name="status_instancia", create_type=False
    )
    _marketplace_enum = postgresql.ENUM(
        "ml", "amazon", "shopee", name="marketplace_enum", create_type=False
    )
    _status_conta_afiliado = postgresql.ENUM(
        "ativo", "expirado", "invalido", name="status_conta_afiliado", create_type=False
    )
    _status_publicacao = postgresql.ENUM(
        "pendente", "enviado", "falhou", name="status_publicacao", create_type=False
    )

    # Criar tipos (idempotente)
    for t in (_status_usuario, _status_instancia, _marketplace_enum, _status_conta_afiliado, _status_publicacao):
        t.create(op.get_bind(), checkfirst=True)

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: planos
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "planos",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("nome", sa.String(100), nullable=False),
        sa.Column("preco_mensal", sa.Numeric(10, 2), nullable=False),
        sa.Column("max_personas", sa.Integer, nullable=False),
        sa.Column("max_grupos_por_persona", sa.Integer, nullable=False),
        sa.Column(
            "marketplaces_permitidos",
            postgresql.ARRAY(sa.String),
            nullable=False,
        ),
        sa.Column("max_publicacoes_dia", sa.Integer, nullable=False),
        sa.Column("duracao_trial_dias", sa.Integer, server_default="0", nullable=False),
        sa.Column("stripe_price_id", sa.String(255), unique=True, nullable=True),
        sa.Column("ativo", sa.Boolean, server_default="true", nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_planos_ativo", "planos", ["ativo"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: usuarios
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "usuarios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("nome", sa.String(150), nullable=False),
        sa.Column("email", sa.String(255), unique=True, nullable=False),
        sa.Column("senha_hash", sa.Text, nullable=False),
        sa.Column(
            "plano_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("planos.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("stripe_cliente_id", sa.String(255), unique=True, nullable=True),
        sa.Column("stripe_assinatura_id", sa.String(255), unique=True, nullable=True),
        sa.Column(
            "status",
            _status_usuario,
            nullable=False,
            server_default="ativo",
        ),
        sa.Column("trial_expira_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("perfil_admin", sa.Boolean, server_default="false", nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_usuarios_email", "usuarios", ["email"])
    op.create_index("ix_usuarios_plano_id", "usuarios", ["plano_id"])
    op.create_index("ix_usuarios_status", "usuarios", ["status"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: instancias_whatsapp
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "instancias_whatsapp",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "usuario_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("container_id", sa.String(255), unique=True, nullable=True),
        sa.Column("numero_whatsapp", sa.String(20), unique=True, nullable=True),
        sa.Column("token_api", sa.Text, nullable=False),
        sa.Column(
            "status",
            _status_instancia,
            nullable=False,
            server_default="pendente",
        ),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_instancias_usuario_id", "instancias_whatsapp", ["usuario_id"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: contas_afiliado
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "contas_afiliado",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "usuario_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "marketplace",
            _marketplace_enum,
            nullable=False,
        ),
        sa.Column("id_afiliado", sa.String(255), nullable=False),
        sa.Column("credenciais", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "status",
            _status_conta_afiliado,
            nullable=False,
            server_default="ativo",
        ),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_contas_afiliado_usuario_id", "contas_afiliado", ["usuario_id"])
    op.create_index("ix_contas_afiliado_marketplace", "contas_afiliado", ["marketplace"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: personas
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "personas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "usuario_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nome", sa.String(100), nullable=False),
        sa.Column("descricao_perfil", sa.Text, nullable=False),
        sa.Column("categorias_interesse", postgresql.ARRAY(sa.String), nullable=False),
        sa.Column("tom_de_voz", sa.Text, nullable=False),
        sa.Column("pontuacao_minima", sa.Numeric(3, 1), nullable=False, server_default="6.0"),
        sa.Column("ativa", sa.Boolean, server_default="true", nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_personas_usuario_id", "personas", ["usuario_id"])
    op.create_index("ix_personas_ativa", "personas", ["ativa"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: grupos_whatsapp
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "grupos_whatsapp",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "persona_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("personas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("id_grupo_whatsapp", sa.String(255), nullable=False),
        sa.Column("nome", sa.String(200), nullable=False),
        sa.Column("membros_estimados", sa.Integer, nullable=True),
        sa.Column("ativo", sa.Boolean, server_default="true", nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_grupos_persona_id", "grupos_whatsapp", ["persona_id"])
    op.create_index("ix_grupos_ativo", "grupos_whatsapp", ["ativo"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: ofertas
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "ofertas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "marketplace",
            _marketplace_enum,
            nullable=False,
        ),
        sa.Column("id_produto_externo", sa.String(255), nullable=False),
        sa.Column("titulo", sa.Text, nullable=False),
        sa.Column("descricao", sa.Text, nullable=True),
        sa.Column("categorias", postgresql.ARRAY(sa.String), nullable=False),
        sa.Column("preco_atual", sa.Numeric(12, 2), nullable=False),
        sa.Column("preco_original", sa.Numeric(12, 2), nullable=True),
        sa.Column("percentual_desconto", sa.Numeric(5, 2), nullable=True),
        sa.Column("nota_media", sa.Numeric(3, 2), nullable=True),
        sa.Column("quantidade_avaliacoes", sa.Integer, nullable=True),
        sa.Column("quantidade_vendas", sa.Integer, nullable=True),
        sa.Column("url_produto", sa.Text, nullable=False),
        sa.Column("url_imagem", sa.Text, nullable=True),
        sa.Column("capturado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valido_ate", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("marketplace", "id_produto_externo", name="uq_oferta_marketplace_produto"),
    )
    op.create_index("ix_ofertas_marketplace", "ofertas", ["marketplace"])
    op.create_index("ix_ofertas_capturado_em", "ofertas", ["capturado_em"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: classificacoes_ia
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "classificacoes_ia",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "oferta_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ofertas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "persona_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("personas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("pontuacao", sa.Numeric(4, 2), nullable=False),
        sa.Column("aprovado", sa.Boolean, nullable=False),
        sa.Column("motivo", sa.Text, nullable=True),
        sa.Column("destaque_principal", sa.Text, nullable=True),
        sa.Column("classificado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("oferta_id", "persona_id", name="uq_classificacao_oferta_persona"),
    )
    op.create_index("ix_classif_oferta_id", "classificacoes_ia", ["oferta_id"])
    op.create_index("ix_classif_persona_id", "classificacoes_ia", ["persona_id"])
    op.create_index("ix_classif_aprovado", "classificacoes_ia", ["aprovado"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: publicacoes
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "publicacoes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "grupo_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("grupos_whatsapp.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "oferta_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ofertas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "classificacao_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("classificacoes_ia.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("mensagem_gerada", sa.Text, nullable=False),
        sa.Column("link_afiliado", sa.Text, nullable=False),
        sa.Column(
            "status",
            _status_publicacao,
            nullable=False,
            server_default="pendente",
        ),
        sa.Column("enviado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agendado_para", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("oferta_id", "grupo_id", name="uq_publicacao_oferta_grupo"),
    )
    op.create_index("ix_publicacoes_grupo_id", "publicacoes", ["grupo_id"])
    op.create_index("ix_publicacoes_oferta_id", "publicacoes", ["oferta_id"])
    op.create_index("ix_publicacoes_status", "publicacoes", ["status"])
    op.create_index("ix_publicacoes_enviado_em", "publicacoes", ["enviado_em"])

    # ─────────────────────────────────────────────────────────────────────
    # Tabela: metricas
    # ─────────────────────────────────────────────────────────────────────
    op.create_table(
        "metricas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "publicacao_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("publicacoes.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("cliques", sa.Integer, server_default="0", nullable=False),
        sa.Column("conversoes", sa.Integer, server_default="0", nullable=False),
        sa.Column("receita_estimada", sa.Numeric(12, 2), server_default="0.00", nullable=False),
        sa.Column("ultima_atualizacao", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_metricas_publicacao_id", "metricas", ["publicacao_id"])


def downgrade() -> None:
    # Remover na ordem inversa das dependências de FK
    op.drop_table("metricas")
    op.drop_table("publicacoes")
    op.drop_table("classificacoes_ia")
    op.drop_table("ofertas")
    op.drop_table("grupos_whatsapp")
    op.drop_table("personas")
    op.drop_table("contas_afiliado")
    op.drop_table("instancias_whatsapp")
    op.drop_table("usuarios")
    op.drop_table("planos")

    # Remover enums
    op.execute("DROP TYPE IF EXISTS status_publicacao")
    op.execute("DROP TYPE IF EXISTS status_conta_afiliado")
    op.execute("DROP TYPE IF EXISTS marketplace_enum")
    op.execute("DROP TYPE IF EXISTS status_instancia")
    op.execute("DROP TYPE IF EXISTS status_usuario")
