"""
Módulo: modelos/grupo_pendente.py
Tabela: grupos_pendentes
Domínio: Grupos WhatsApp criados mas ainda não vinculados a uma persona.
Persiste os grupos no banco para que não desapareçam ao recarregar a página.
Quando o usuário vincula o grupo a uma persona, o registro é movido para
grupos_whatsapp e removido desta tabela.
"""
import uuid
from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

if TYPE_CHECKING:
    from app.modelos.usuario import Usuario


class GrupoPendente(Base, ModeloBase):
    """
    Tabela: grupos_pendentes
    Grupo WhatsApp criado pelo usuário mas que ainda não foi vinculado
    a nenhuma persona. Registrado aqui para persistência entre reloads.
    """

    __tablename__ = "grupos_pendentes"

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário que criou o grupo",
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

    # ── Relacionamento ────────────────────────────────────────────────────
    usuario: Mapped["Usuario"] = relationship(
        "Usuario",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<GrupoPendente id={self.id} "
            f"nome={self.nome} "
            f"jid={self.id_grupo_whatsapp}>"
        )
