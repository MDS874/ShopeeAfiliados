"""
Módulo: modelos/produto_shopee.py
Tabelas: produtos_shopee, analises_produto_persona,
         grupos_campanha, grupos_whatsapp_campanha,
         historico_envio, mensagens_monitoradas, produtos_clonados
Domínio: Ofertas Shopee — busca, análise, envio e monitoramento
"""
import enum
import uuid
from datetime import datetime, time, timezone
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase, MixinIsolamentoUsuario

if TYPE_CHECKING:
    from app.modelos.persona import Persona
    from app.modelos.usuario import Usuario


# ── Enums ─────────────────────────────────────────────────────────────────────


class StatusProduto(str, enum.Enum):
    PENDENTE = "pendente"
    APROVADO = "aprovado"
    REJEITADO = "rejeitado"
    ENVIADO = "enviado"
    EXPIRADO = "expirado"


class StatusGrupo(str, enum.Enum):
    ABERTO = "aberto"
    CHEIO = "cheio"
    CRIANDO = "criando"


class StatusConversao(str, enum.Enum):
    PENDENTE = "pendente"
    SUCESSO = "sucesso"
    ERRO = "erro"


class StatusFilaEnvio(str, enum.Enum):
    """Status de um item na fila de envio."""
    PENDING = "pending"
    GENERATING = "generating"
    READY = "ready"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"


class OrigemProduto(str, enum.Enum):
    """Como o produto chegou à plataforma."""
    API = "api"                     # Coleta automática via API Shopee
    MONITORAMENTO = "monitoramento" # Capturado em grupo WhatsApp
    MANUAL = "manual"               # Inserido manualmente pelo usuário


class OrigemMatch(str, enum.Enum):
    """Origem da compatibilidade produto × persona."""
    AUTO = "auto"     # Detectado automaticamente pelo sistema
    MANUAL = "manual"  # Adicionado manualmente pelo usuário


class ResultadoGraduado(str, enum.Enum):
    """Resultado graduado da análise de IA por intensidade de relevância."""
    APROVADO_ALTO  = "aprovado_alto"   # pontuacao >= 7.5 → envia imediatamente
    APROVADO_MEDIO = "aprovado_medio"  # pontuacao >= 5.0 → envia no próximo ciclo
    APROVADO_BAIXO = "aprovado_baixo"  # pontuacao >= 3.5 → acumula batch semanal
    REJEITADO_IA   = "rejeitado_ia"    # pontuacao < 3.5


# ── Produto Shopee ─────────────────────────────────────────────────────────────


class ProdutoShopee(Base, ModeloBase):
    """
    Tabela: produtos_shopee
    Produto capturado via API de afiliados Shopee.
    Armazenado globalmente — a segmentação por persona é feita via AnaliseProdutoPersona.
    Índice único em shopee_product_id evita duplicatas.
    """

    __tablename__ = "produtos_shopee"

    shopee_product_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
        index=True,
        comment="ID único do produto na Shopee",
    )

    nome: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Título do produto",
    )

    url_imagem: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="URL da imagem principal do produto",
    )

    preco_original: Mapped[Optional[float]] = mapped_column(
        Numeric(12, 2),
        nullable=True,
        comment="Preço sem desconto",
    )

    preco_com_desconto: Mapped[float] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        comment="Preço com desconto aplicado",
    )

    percentual_desconto: Mapped[Optional[float]] = mapped_column(
        Numeric(5, 2),
        nullable=True,
        comment="Percentual de desconto (%)",
    )

    percentual_comissao: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        comment="Taxa de comissão do afiliado (%)",
    )

    valor_comissao: Mapped[Optional[float]] = mapped_column(
        Numeric(10, 2),
        nullable=True,
        comment="Valor de comissão em R$",
    )

    link_afiliado: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Link de afiliado direto para compra",
    )

    categoria: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        comment="Categoria principal Shopee (primeiro ID retornado)",
    )

    categoria_ids: Mapped[list[int]] = mapped_column(
        ARRAY(Integer),
        nullable=False,
        default=list,
        comment="Todos os IDs de categoria retornados pela Shopee (productCatIds)",
    )

    categoria_canonica_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        index=True,
        comment="ID da categoria canônica (store-agnostic, FK → categorias.id)",
    )

    avaliacao: Mapped[Optional[float]] = mapped_column(
        Numeric(3, 2),
        nullable=True,
        comment="Avaliação do produto (1.0 a 5.0)",
    )

    quantidade_vendida: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Quantidade vendida",
    )

    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String),
        nullable=False,
        default=list,
        comment="Tags normalizadas para pré-filtro de personas",
    )

    status: Mapped[StatusProduto] = mapped_column(
        Enum(StatusProduto, name="status_produto_shopee", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=StatusProduto.PENDENTE,
        index=True,
        comment="Status de processamento",
    )

    buscado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Quando o produto foi capturado",
    )

    expira_em: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Quando a oferta expira",
    )

    origem: Mapped[OrigemProduto] = mapped_column(
        Enum(OrigemProduto, name="origem_produto", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=OrigemProduto.API,
        server_default=OrigemProduto.API.value,
        index=True,
        comment="Como o produto chegou: api | monitoramento | manual",
    )

    mensagem_original: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Texto original da mensagem WhatsApp de monitoramento (quando disponível)",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    analises: Mapped[list["AnaliseProdutoPersona"]] = relationship(
        "AnaliseProdutoPersona",
        back_populates="produto",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# ── Análise Produto × Persona ──────────────────────────────────────────────────


class AnaliseProdutoPersona(Base, ModeloBase):
    """
    Tabela: analises_produto_persona
    Resultado da análise Gemini para um produto específico em relação a uma persona.
    Constraint única (produto_id, persona_id) evita reanálise desnecessária.
    """

    __tablename__ = "analises_produto_persona"
    __table_args__ = (
        UniqueConstraint("produto_id", "persona_id", name="uq_analise_produto_persona"),
    )

    produto_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("produtos_shopee.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Produto analisado",
    )

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Persona alvo da análise",
    )

    relevante: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        comment="Gemini considerou o produto relevante para a persona?",
    )

    pontuacao_relevancia: Mapped[float] = mapped_column(
        Numeric(4, 2),
        nullable=False,
        comment="Pontuação de relevância (0.0 a 10.0)",
    )

    justificativa: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Justificativa do Gemini para a pontuação",
    )

    texto_gerado: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Mensagem pronta para envio no WhatsApp",
    )

    gerado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Timestamp da análise",
    )

    origin: Mapped[OrigemMatch] = mapped_column(
        Enum(OrigemMatch, name="origem_match", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=OrigemMatch.AUTO,
        comment="Origem da análise: auto (sistema) ou manual (usuário)",
    )

    resultado_graduado: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment=(
            "Resultado graduado da IA: aprovado_alto (≥7.5) | "
            "aprovado_medio (≥5.0) | aprovado_baixo (≥3.5) | rejeitado_ia (<3.5)"
        ),
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    produto: Mapped["ProdutoShopee"] = relationship(
        "ProdutoShopee",
        back_populates="analises",
    )


# ── Conjunto de Grupos (GroupSet) ──────────────────────────────────────────────


class GroupSet(Base, ModeloBase, MixinIsolamentoUsuario):
    """
    Tabela: group_sets
    Conjunto de grupos WhatsApp que escalam automaticamente conforme número de membros.
    Um conjunto representa uma audiência e pode ter múltiplos grupos físicos.
    
    Lógica de escalabilidade:
    1. Ao atingir 90% do max_members_per_group, criar novo grupo automaticamente
    2. Link de redirecionamento (/r/{slug}) sempre aponta para grupo com vagas
    3. Grupos anteriores continuam recebendo mensagens mas não novos membros
    """

    __tablename__ = "group_sets"

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário proprietário do conjunto",
    )

    persona_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Persona vinculada (opcional)",
    )

    name: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        comment="Nome do conjunto (ex: Comunidade Tech Lovers)",
    )

    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Descrição do grupo para novos membros",
    )

    photo_url: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="URL da foto do grupo",
    )

    max_members_per_group: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=250,
        comment="Máximo de membros por grupo físico (máx. absoluto: 900)",
    )

    redirect_slug: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
        index=True,
        comment="Slug único para link de redirecionamento (ex: tech-lovers)",
    )

    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Se o conjunto está ativo",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    usuario: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[usuario_id])
    persona: Mapped[Optional["Persona"]] = relationship("Persona", foreign_keys=[persona_id])

    @property
    def redirect_url(self) -> str:
        """URL completa de redirecionamento."""
        return f"/r/{self.redirect_slug}"

    def __repr__(self) -> str:
        return f"<GroupSet id={self.id} name={self.name} slug={self.redirect_slug}>"


# ── Grupo de Campanha ──────────────────────────────────────────────────────────


class GrupoCampanha(Base, ModeloBase, MixinIsolamentoUsuario):
    """
    Tabela: grupos_campanha
    Conjunto de grupos WhatsApp vinculados a uma persona para envio de ofertas.
    Define horários e limites de envio por dia.
    """

    __tablename__ = "grupos_campanha"

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário dono da campanha",
    )

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Persona vinculada a este conjunto de grupos",
    )

    group_set_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_sets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Conjunto de grupos (nova arquitetura escalável)",
    )

    nome: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Nome da campanha (ex: Gabriel Gamer - Campanha Principal)",
    )

    max_membros_por_grupo: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=250,
        comment="Máximo de membros antes de criar novo grupo",
    )

    horario_inicio_envio: Mapped[Optional[time]] = mapped_column(
        Time,
        nullable=True,
        comment="Horário mínimo para envio (ex: 08:00)",
    )

    horario_fim_envio: Mapped[Optional[time]] = mapped_column(
        Time,
        nullable=True,
        comment="Horário máximo para envio (ex: 22:00)",
    )

    max_envios_por_dia: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
        comment="Limite de envios por dia por grupo",
    )

    ativo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Campanha ativa para envios?",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    grupos: Mapped[list["GrupoWhatsAppCampanha"]] = relationship(
        "GrupoWhatsAppCampanha",
        back_populates="campanha",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    persona: Mapped["Persona"] = relationship("Persona", foreign_keys=[persona_id])
    usuario: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[usuario_id])
    group_set: Mapped[Optional["GroupSet"]] = relationship("GroupSet", foreign_keys=[group_set_id])


# ── Grupo WhatsApp Campanha (Group) ───────────────────────────────────────────


class GrupoWhatsAppCampanha(Base, ModeloBase):
    """
    Tabela: grupos_whatsapp_campanha
    Grupo WhatsApp individual dentro de uma campanha.
    Rastreia membros e envios por dia para controle de limites.
    """

    __tablename__ = "grupos_whatsapp_campanha"

    campanha_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grupos_campanha.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Campanha à qual este grupo pertence",
    )

    numero: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        comment="Número sequencial do grupo dentro da campanha",
    )

    nome_exibicao: Mapped[Optional[str]] = mapped_column(
        String(300),
        nullable=True,
        comment="Nome de exibição do grupo (ex: Gabriel Gamer #1)",
    )

    id_grupo_whatsapp: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        unique=True,
        index=True,
        comment="JID do grupo no WhatsApp (ex: 123456@g.us)",
    )

    status: Mapped[StatusGrupo] = mapped_column(
        Enum(StatusGrupo, name="status_grupo_campanha", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=StatusGrupo.ABERTO,
        comment="Status do grupo: aberto | cheio | criando",
    )

    is_current: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Se é o grupo atual para novos membros (group_sets)",
    )

    last_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Última verificação de contagem de membros",
    )

    total_membros: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Número atual de membros",
    )

    envios_hoje: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Envios realizados hoje (resetado diariamente)",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    campanha: Mapped["GrupoCampanha"] = relationship(
        "GrupoCampanha",
        back_populates="grupos",
    )

    historico_envios: Mapped[list["HistoricoEnvio"]] = relationship(
        "HistoricoEnvio",
        back_populates="grupo",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# ── Histórico de Envio ─────────────────────────────────────────────────────────


class HistoricoEnvio(Base, ModeloBase):
    """
    Tabela: historico_envios
    Registro de cada envio de oferta para um grupo — evita reenvios duplicados.
    """

    __tablename__ = "historico_envios"
    __table_args__ = (
        UniqueConstraint("grupo_id", "produto_id", name="uq_envio_grupo_produto"),
    )

    grupo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grupos_whatsapp_campanha.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    produto_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("produtos_shopee.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    enviado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Timestamp do envio",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    grupo: Mapped["GrupoWhatsAppCampanha"] = relationship(
        "GrupoWhatsAppCampanha",
        back_populates="historico_envios",
    )


# ── Verificação de Membros de Grupo ───────────────────────────────────────────


class GroupMemberCheck(Base):
    """
    Tabela: group_member_checks
    Histórico de verificações de número de membros em grupos WhatsApp.
    Usado para monitorar crescimento e decidir quando criar novos grupos.
    """

    __tablename__ = "group_member_checks"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    whatsapp_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grupos_whatsapp_campanha.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Grupo WhatsApp verificado",
    )

    member_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Número de membros neste checkpoint",
    )

    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Timestamp da verificação",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    grupo: Mapped["GrupoWhatsAppCampanha"] = relationship(
        "GrupoWhatsAppCampanha",
    )

    def __repr__(self) -> str:
        return f"<GroupMemberCheck grupo_id={self.whatsapp_group_id} count={self.member_count}>"


# ── Mensagem Monitorada ────────────────────────────────────────────────────────


class GrupoMonitorado(Base):
    """
    Tabela: grupos_monitorados
    Grupos WhatsApp sendo monitorados para captura de links Shopee.
    """

    __tablename__ = "grupos_monitorados"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
        nullable=False,
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário dono do monitoramento",
    )

    instancia_evolution_id: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Nome do container Evolution API (ex: evolution_<uuid>)",
    )

    group_jid: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
        comment="JID do grupo no WhatsApp",
    )

    nome_grupo: Mapped[Optional[str]] = mapped_column(
        String(300),
        nullable=True,
        comment="Nome do grupo",
    )

    ativo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Monitoramento ativo?",
    )

    capturar_todas_mensagens: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Capturar mensagens sem link Shopee também?",
    )

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Data de início do monitoramento",
    )

    mensagens: Mapped[list["MensagemMonitorada"]] = relationship(
        "MensagemMonitorada",
        back_populates="grupo_monitorado",
        cascade="all, delete-orphan",
        passive_deletes=True,
        foreign_keys="MensagemMonitorada.group_jid",
        primaryjoin="GrupoMonitorado.group_jid == MensagemMonitorada.group_jid",
    )


class MensagemMonitorada(Base):
    """
    Tabela: mensagens_monitoradas
    Mensagens capturadas via webhook da Evolution API em grupos monitorados.
    """

    __tablename__ = "mensagens_monitoradas"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        nullable=False,
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    group_jid: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
        comment="JID do grupo de origem",
    )

    nome_grupo: Mapped[Optional[str]] = mapped_column(
        String(300),
        nullable=True,
    )

    sender_jid: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        comment="JID de quem enviou a mensagem",
    )

    texto_mensagem: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    urls_encontradas: Mapped[Optional[list[str]]] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="Todas as URLs extraídas da mensagem",
    )

    urls_shopee: Mapped[Optional[list[str]]] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="URLs Shopee detectadas na mensagem",
    )

    tem_link_shopee: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
    )

    recebida_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

    dia_semana: Mapped[Optional[int]] = mapped_column(
        SmallInteger,
        nullable=True,
        comment="Dia da semana (0=seg, 6=dom)",
    )

    hora_do_dia: Mapped[Optional[int]] = mapped_column(
        SmallInteger,
        nullable=True,
        comment="Hora do dia (0-23)",
    )

    processada: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    grupo_monitorado: Mapped[Optional["GrupoMonitorado"]] = relationship(
        "GrupoMonitorado",
        back_populates="mensagens",
        foreign_keys=[group_jid],
        primaryjoin="MensagemMonitorada.group_jid == GrupoMonitorado.group_jid",
    )

    produtos_clonados: Mapped[list["ProdutoClonado"]] = relationship(
        "ProdutoClonado",
        back_populates="mensagem_origem",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ProdutoClonado(Base):
    """
    Tabela: produtos_clonados
    Produto Shopee detectado em mensagem de grupo monitorado.
    URL convertida para link de afiliado.
    """

    __tablename__ = "produtos_clonados"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        nullable=False,
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    mensagem_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("mensagens_monitoradas.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    url_original: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="URL Shopee original da mensagem",
    )

    url_afiliado: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="URL convertida para link de afiliado",
    )

    item_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        nullable=True,
        comment="ID do item Shopee extraído da URL",
    )

    nome_produto: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    status_conversao: Mapped[StatusConversao] = mapped_column(
        Enum(StatusConversao, name="status_conversao_produto", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=StatusConversao.PENDENTE,
    )

    erro_conversao: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    pontuacao_flash: Mapped[Optional[float]] = mapped_column(
        Numeric(10, 4),
        nullable=True,
        comment="Score calculado para priorização de envio",
    )

    enviado_para_grupos: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    produto_shopee_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("produtos_shopee.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="ProdutoShopee gerado a partir desta captura",
    )

    mensagem_original: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Texto original da mensagem WhatsApp de monitoramento",
    )

    mensagem_gerada: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Mensagem personalizada pelo Gemini pronta para envio",
    )

    mensagem_origem: Mapped[Optional["MensagemMonitorada"]] = relationship(
        "MensagemMonitorada",
        back_populates="produtos_clonados",
    )

    produto_shopee: Mapped[Optional["ProdutoShopee"]] = relationship(
        "ProdutoShopee",
        foreign_keys=[produto_shopee_id],
    )


# ── Fila de Envio com Cadenciamento Anti-Spam ─────────────────────────────────


class SendQueue(Base):
    """
    Tabela: send_queue
    Fila de envio de produtos para grupos WhatsApp com cadenciamento anti-spam.
    Cada item representa um produto que precisa ser enviado para uma campanha específica.
    """

    __tablename__ = "send_queue"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        nullable=False,
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grupos_campanha.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Campanha que receberá o produto",
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário proprietário (isolamento multi-tenant)",
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("produtos_shopee.id", ondelete="CASCADE"),
        nullable=False,
        comment="Produto a ser enviado",
    )

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        comment="Persona para qual o produto foi aprovado",
    )

    origin: Mapped[OrigemMatch] = mapped_column(
        Enum(OrigemMatch, name="origem_match", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=OrigemMatch.AUTO,
        comment="Origem: auto (sistema) ou manual (usuário)",
    )

    status: Mapped[StatusFilaEnvio] = mapped_column(
        Enum(StatusFilaEnvio, name="status_fila_envio", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=StatusFilaEnvio.PENDING,
        index=True,
        comment="Status do item na fila",
    )

    affiliate_url: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Link de afiliado gerado com credenciais do cliente",
    )

    generated_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Mensagem gerada pelo Gemini pronta para envio",
    )

    gemini_prompt_used: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Prompt enviado ao Gemini (para auditoria)",
    )

    scheduled_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Timestamp mínimo para processar este item",
    )

    prioridade_envio: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
        index=True,
        comment=(
            "Prioridade de envio: 10=ALTO (aprovado_alto), "
            "5=MEDIO (aprovado_medio), 1=BAIXO (aprovado_baixo). "
            "Worker ordena por prioridade DESC."
        ),
    )

    sent_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Quando foi enviado",
    )

    error_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Mensagem de erro se falhou",
    )

    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Número de tentativas de reenvio",
    )

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return (
            f"<SendQueue id={self.id} "
            f"status={self.status} "
            f"product_id={self.product_id}>"
        )


# ── Controle de Análise Automática ────────────────────────────────────────────


class AnalysisControl(Base):
    """
    Tabela: analysis_control
    Singleton (apenas 1 registro com id=1) para controlar a última análise automática.
    Usado pelo job persona_matcher para saber quais produtos já foram analisados.
    """

    __tablename__ = "analysis_control"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        nullable=False,
    )

    last_analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Timestamp da última análise automática executada",
    )

    products_analyzed: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de produtos analisados na última execução",
    )

    matches_found: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de matches encontrados na última execução",
    )

    def __repr__(self) -> str:
        return (
            f"<AnalysisControl last_analyzed_at={self.last_analyzed_at} "
            f"products_analyzed={self.products_analyzed}>"
        )


# ── Análise de Envio Manual ────────────────────────────────────────────────────


class AnaliseEnvioManual(Base):
    """
    Tabela: analises_envio_manual
    Registra análises diárias dos produtos enviados manualmente para identificar
    por que não foram enviados automaticamente e gerar sugestões de melhoria de persona.

    Constraint de segurança: sugestões nunca recomendam reduzir comissão mínima abaixo de 3%.
    """

    __tablename__ = "analises_envio_manual"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="PK UUID gerado automaticamente",
    )

    send_queue_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("send_queue.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Item da fila de envio manual que originou esta análise",
    )

    produto_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("produtos_shopee.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    motivo_nao_automatico: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment=(
            "Código do motivo: pre_rejected_category | pre_rejected_commission | "
            "sem_analise | baixo_score | rejeitado_ia"
        ),
    )

    score_pre_filtro: Mapped[Optional[float]] = mapped_column(
        Numeric(5, 4),
        nullable=True,
        comment="Score calculado pelo pré-filtro (se disponível)",
    )

    threshold_pre_filtro: Mapped[Optional[float]] = mapped_column(
        Numeric(5, 4),
        nullable=True,
        comment="Threshold usado no pré-filtro no momento da análise",
    )

    comissao_produto: Mapped[Optional[float]] = mapped_column(
        Numeric(5, 2),
        nullable=True,
        comment="Comissão % do produto no momento do envio",
    )

    comissao_minima_persona: Mapped[Optional[float]] = mapped_column(
        Numeric(5, 2),
        nullable=True,
        comment="Comissão mínima exigida pela persona",
    )

    # Lista de sugestões geradas — nunca recomendam reduzir comissão mínima abaixo de 3%
    sugestoes: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        comment=(
            "Lista de sugestões de melhoria da persona. "
            "Cada item: {tipo, descricao, campo_afetado, valor_sugerido}. "
            "NUNCA sugerir min_comissao < 3%."
        ),
    )

    relatorio_gerado: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Se o relatório já foi gerado para este item",
    )

    analisado_em: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Quando a análise foi executada",
    )

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return (
            f"<AnaliseEnvioManual id={self.id} "
            f"produto_id={self.produto_id} "
            f"motivo={self.motivo_nao_automatico}>"
        )
