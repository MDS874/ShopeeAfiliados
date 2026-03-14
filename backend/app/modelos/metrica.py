"""
Módulo: modelos/metrica.py
Tabela: metricas
Domínio: Processamento (cliques/conversões)
Rastreamento de performance de cada publicação.
Atualizado periodicamente via sincronização com APIs de afiliado.
"""
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

if TYPE_CHECKING:
    from app.modelos.publicacao import Publicacao


class Metrica(Base, ModeloBase):
    """
    Tabela: metricas
    Uma linha de métricas por publicação.
    Atualizada periodicamente via job do APScheduler que consulta
    as APIs de afiliado de cada marketplace.
    """

    __tablename__ = "metricas"

    publicacao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("publicacoes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # Uma métrica por publicação
        index=True,
        comment="Publicação referenciada",
    )

    cliques: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de cliques no link de afiliado",
    )

    conversoes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de vendas confirmadas via link",
    )

    receita_estimada: Mapped[float] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=0.00,
        comment="Comissão estimada em R$ com base nas conversões",
    )

    ultima_atualizacao: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Última sincronização com a API do marketplace",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    publicacao: Mapped["Publicacao"] = relationship(
        "Publicacao",
        back_populates="metrica",
    )

    def __repr__(self) -> str:
        return (
            f"<Metrica id={self.id} "
            f"cliques={self.cliques} "
            f"conversoes={self.conversoes} "
            f"receita={self.receita_estimada}>"
        )
