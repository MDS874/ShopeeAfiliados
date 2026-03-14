"""
Módulo: modelos/grupo_whatsapp.py
Tabela: grupos_whatsapp
Domínio: Configuração de grupos
Representa um grupo WhatsApp vinculado a uma persona.
Limite de grupos por persona verificado via middleware antes da criação.
"""
import uuid
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

if TYPE_CHECKING:
    from app.modelos.persona import Persona
    from app.modelos.publicacao import Publicacao


class GrupoWhatsapp(Base, ModeloBase):
    """
    Tabela: grupos_whatsapp
    Um grupo WhatsApp vinculado a UMA persona.
    O id_grupo_whatsapp é o identificador interno do grupo na Evolution API.
    Mensagens são enviadas para este grupo via publicador.
    """

    __tablename__ = "grupos_whatsapp"

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Persona à qual este grupo está vinculado",
    )

    id_grupo_whatsapp: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="ID do grupo no WhatsApp (ex: 120363XXXXXX@g.us)",
    )

    nome: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Nome do grupo para exibição no dashboard",
    )

    membros_estimados: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Quantidade estimada de membros do grupo",
    )

    ativo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Se o grupo recebe publicações automatizadas",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    persona: Mapped["Persona"] = relationship(
        "Persona",
        back_populates="grupos",
    )
    publicacoes: Mapped[list["Publicacao"]] = relationship(
        "Publicacao",
        back_populates="grupo",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<GrupoWhatsapp id={self.id} "
            f"nome={self.nome} "
            f"ativo={self.ativo}>"
        )
