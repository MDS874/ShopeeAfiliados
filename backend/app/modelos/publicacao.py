"""
Módulo: modelos/publicacao.py
Tabela: publicacoes
Domínio: Processamento (registro de envios)
Registro de cada mensagem enviada ou agendada para um grupo WhatsApp.
DEDUPLICAÇÃO: Combinação única (oferta_id, grupo_id) — verificada antes do envio.
"""
import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

if TYPE_CHECKING:
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.oferta import Oferta
    from app.modelos.classificacao_ia import ClassificacaoIA
    from app.modelos.metrica import Metrica


class StatusPublicacao(str, enum.Enum):
    """Status do ciclo de vida de uma publicação."""
    PENDENTE = "pendente"   # Aguardando envio
    ENVIADO = "enviado"     # Enviado com sucesso via Evolution API
    FALHOU = "falhou"       # Falha no envio — registrado para reprocessamento


class Publicacao(Base, ModeloBase):
    """
    Tabela: publicacoes
    Registra cada mensagem enviada a um grupo WhatsApp.
    A constraint única (oferta_id, grupo_id) evita publicação duplicada.
    O campo mensagem_gerada contém a mensagem final formatada pelo Gemini.
    """

    __tablename__ = "publicacoes"
    __table_args__ = (
        UniqueConstraint(
            "oferta_id", "grupo_id",
            name="uq_publicacao_oferta_grupo",
        ),
    )

    grupo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grupos_whatsapp.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Grupo WhatsApp destino da mensagem",
    )

    oferta_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ofertas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Oferta publicada",
    )

    classificacao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("classificacoes_ia.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Classificação IA que originou esta publicação",
    )

    mensagem_gerada: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Mensagem final formatada pelo Gemini, pronta para envio",
    )

    link_afiliado: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="URL com tracking de afiliado gerada no momento da publicação",
    )

    status: Mapped[StatusPublicacao] = mapped_column(
        Enum(StatusPublicacao, name="status_publicacao", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=StatusPublicacao.PENDENTE,
        comment="Estado do envio: pendente | enviado | falhou",
    )

    enviado_em: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp do envio bem-sucedido via Evolution API",
    )

    agendado_para: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp de envio programado (se agendado)",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    grupo: Mapped["GrupoWhatsapp"] = relationship(
        "GrupoWhatsapp",
        back_populates="publicacoes",
    )
    oferta: Mapped["Oferta"] = relationship(
        "Oferta",
        back_populates="publicacoes",
    )
    classificacao: Mapped["ClassificacaoIA"] = relationship(
        "ClassificacaoIA",
        back_populates="publicacoes",
    )
    metrica: Mapped[Optional["Metrica"]] = relationship(
        "Metrica",
        back_populates="publicacao",
        uselist=False,
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<Publicacao id={self.id} "
            f"status={self.status} "
            f"grupo_id={self.grupo_id}>"
        )
