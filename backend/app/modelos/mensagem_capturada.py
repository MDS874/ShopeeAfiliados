"""
Módulo: modelos/mensagem_capturada.py
Tabela: mensagens_capturadas

Armazena cada mensagem com link de produto encontrada nos grupos
monitorados, já classificada por marketplace.

Unicidade por (usuario_id, msg_id) evita duplicatas mesmo que o
worker processe a mesma mensagem em ciclos sobrepostos.
"""
import enum
import uuid
from typing import Optional

from sqlalchemy import BigInteger, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modelos.base import Base, ModeloBase, MixinIsolamentoUsuario


class MarketplaceCaptura(str, enum.Enum):
    """Marketplace identificado na mensagem capturada."""
    SHOPEE = "shopee"
    ML = "ml"
    AMAZON = "amazon"
    OUTRO = "outro"


class VisibilidadeCaptura(str, enum.Enum):
    """Visibilidade da captura, herdada do grupo de origem."""
    GLOBAL = "global"      # Captura do admin master — visível para todos
    RUBY = "ruby"          # Captura de usuário Ruby — visível para todos com acesso
    DIAMANTE = "diamante"  # Captura de usuário Diamante — somente o próprio usuário


class MensagemCapturada(Base, ModeloBase, MixinIsolamentoUsuario):
    """
    Tabela: mensagens_capturadas
    Uma linha por link de produto detectado em um grupo monitorado.
    O campo 'marketplace' é classificado automaticamente pelo worker.
    """

    __tablename__ = "mensagens_capturadas"
    __table_args__ = (
        UniqueConstraint("usuario_id", "msg_id", name="uq_mensagem_capturada"),
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário proprietário do monitoramento",
    )

    grupo_jid: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        comment="JID do grupo de origem",
    )

    grupo_nome: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Nome do grupo no momento da captura",
    )

    marketplace: Mapped[MarketplaceCaptura] = mapped_column(
        Enum(
            MarketplaceCaptura,
            name="marketplace_captura_enum",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        nullable=False,
        index=True,
        comment="Marketplace detectado no link: shopee | ml | amazon | outro",
    )

    msg_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        comment="ID da mensagem no Evolution API (chave de deduplica​ção)",
    )

    produto_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="ID do produto extraído da URL (quando identificável)",
    )

    link: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Primeiro link de produto encontrado na mensagem",
    )

    texto: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        comment="Texto completo da mensagem",
    )

    thumbnail: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Thumbnail JPEG em base64 (quando disponível na mensagem)",
    )

    timestamp_msg: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        index=True,
        comment="Unix timestamp original da mensagem no WhatsApp",
    )

    visibilidade: Mapped[VisibilidadeCaptura] = mapped_column(
        Enum(
            VisibilidadeCaptura,
            name="visibilidade_monitoramento_enum",
            values_callable=lambda obj: [e.value for e in obj],
            create_type=False,
        ),
        nullable=False,
        default=VisibilidadeCaptura.RUBY,
        comment="Visibilidade herdada do grupo de origem",
    )
