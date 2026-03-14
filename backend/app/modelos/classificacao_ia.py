"""
Módulo: modelos/classificacao_ia.py
Tabela: classificacoes_ia
Domínio: Processamento (resultado Gemini)
Resultado da avaliação do Gemini para uma combinação oferta + persona.
Chave única: (oferta_id, persona_id) — uma classificação por par.
"""
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

if TYPE_CHECKING:
    from app.modelos.oferta import Oferta
    from app.modelos.persona import Persona
    from app.modelos.publicacao import Publicacao


class ClassificacaoIA(Base, ModeloBase):
    """
    Tabela: classificacoes_ia
    Resultado da chamada ao Gemini para avaliar uma oferta para uma persona específica.
    Index único (oferta_id, persona_id) evita reclassificação desnecessária.
    """

    __tablename__ = "classificacoes_ia"
    __table_args__ = (
        UniqueConstraint("oferta_id", "persona_id", name="uq_classificacao_oferta_persona"),
    )

    oferta_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ofertas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Oferta avaliada",
    )

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Persona avaliada",
    )

    pontuacao: Mapped[float] = mapped_column(
        Numeric(4, 2),
        nullable=False,
        comment="Pontuação de 0.0 a 10.0 atribuída pelo Gemini",
    )

    aprovado: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        comment="True se pontuacao >= persona.pontuacao_minima",
    )

    motivo: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Justificativa do Gemini para a pontuação",
    )

    destaque_principal: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Gancho principal para usar na geração da mensagem",
    )

    classificado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Timestamp da classificação",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    oferta: Mapped["Oferta"] = relationship(
        "Oferta",
        back_populates="classificacoes",
    )
    persona: Mapped["Persona"] = relationship(
        "Persona",
        back_populates="classificacoes",
    )
    publicacoes: Mapped[list["Publicacao"]] = relationship(
        "Publicacao",
        back_populates="classificacao",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<ClassificacaoIA id={self.id} "
            f"pontuacao={self.pontuacao} "
            f"aprovado={self.aprovado}>"
        )
