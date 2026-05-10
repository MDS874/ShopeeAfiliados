"""
Módulo: modelos/pre_rejected_log.py
Tabela: pre_rejected_log
Domínio: Auditoria de produtos rejeitados no pré-filtro

Registra cada rejeição antes da IA para permitir:
- Análise de falsos negativos (produtos bons rejeitados pelo pré-filtro)
- Amostragem aleatória para revisão manual (amostra_auditoria=True)
- Calibração do threshold adaptativo por persona
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, Float, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modelos.base import Base, ModeloBase


class PreRejectedLog(Base, ModeloBase):
    """
    Tabela: pre_rejected_log
    Registro estruturado de produtos rejeitados pelo pré-filtro.
    """

    __tablename__ = "pre_rejected_log"

    # ── Produto ───────────────────────────────────────────────────────────
    produto_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="ID do produto Shopee (nullable: produto pode não ter UUID no momento da rejeição)",
    )

    produto_nome: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Nome do produto no momento da rejeição",
    )

    produto_categoria_ids: Mapped[Optional[list[int]]] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="IDs de categoria Shopee do produto",
    )

    produto_tags: Mapped[Optional[list[str]]] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="Tags do produto",
    )

    # ── Persona ───────────────────────────────────────────────────────────
    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Persona que rejeitou o produto",
    )

    # ── Scores / threshold ────────────────────────────────────────────────
    score_calculado: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        comment="Score calculado pelo pré-filtro no momento da rejeição",
    )

    threshold_usado: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.45,
        comment="Threshold da persona no momento da rejeição",
    )

    keyword_match_ratio: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
        comment="Proporção de keywords encontradas no nome (0.0–1.0)",
    )

    # ── Motivo ────────────────────────────────────────────────────────────
    motivo_rejeicao: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Código do motivo da rejeição (ex: pre_rejected_category)",
    )

    detalhes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Descrição detalhada do motivo (ex: '1/3 keywords encontradas')",
    )

    # ── Auditoria ─────────────────────────────────────────────────────────
    auditado: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Flag de controle: True quando o registro foi revisado manualmente",
    )

    amostra_auditoria: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="True para ~15% dos registros — marcados para revisão aleatória",
    )

    def __repr__(self) -> str:
        return (
            f"<PreRejectedLog id={self.id} "
            f"persona_id={self.persona_id} "
            f"motivo={self.motivo_rejeicao} "
            f"score={self.score_calculado}>"
        )
