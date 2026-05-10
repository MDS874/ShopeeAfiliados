"""
Módulo: modelos/persona_health.py
Tabela: persona_health
Domínio: Saúde/qualidade da configuração de cada persona

Calculado diariamente pelo job disparar_calcular_persona_health.
Cada persona tem no máximo 1 registro (upsert por persona_id).
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modelos.base import Base, ModeloBase


class PersonaHealth(Base, ModeloBase):
    """
    Tabela: persona_health
    Snapshot diário da saúde de uma persona com base na janela dos últimos 30 dias.
    """

    __tablename__ = "persona_health"
    __table_args__ = (
        UniqueConstraint("persona_id", name="uq_persona_health_persona"),
    )

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Persona avaliada",
    )

    health_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        comment="Score de saúde 0–100: (taxa_aprovacao_ia × 60) + ((1 - taxa_pre_rejeicao) × 40)",
    )

    taxa_aprovacao_ia: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        comment="Proporção de itens aprovados pela IA dentre os que passaram no pré-filtro",
    )

    taxa_pre_rejeicao: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        comment="Proporção de itens rejeitados no pré-filtro sobre o total",
    )

    total_analisados: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de produtos analisados na janela (pré-aprovados + pré-rejeitados)",
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="sem_dados",
        comment="saudavel (≥60) | atencao (35–59) | critico (<35) | sem_dados",
    )

    janela_dias: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=30,
        comment="Janela de análise em dias",
    )

    calculado_em: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Último cálculo (sobrescrito no upsert)",
    )

    def __repr__(self) -> str:
        return (
            f"<PersonaHealth persona_id={self.persona_id} "
            f"score={self.health_score} status={self.status}>"
        )
