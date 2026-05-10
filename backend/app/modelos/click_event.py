"""
Módulo: modelos/click_event.py
Tabela: click_events
Domínio: Rastreamento de cliques e compras em links de afiliado

Registrado quando um usuário clica (ou compra via) um link enviado no WhatsApp.
Alimenta o feedback loop que reforça category_ids e tags nas personas.
"""
import enum
import uuid
from typing import Optional

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modelos.base import Base, ModeloBase


class TipoEvento(str, enum.Enum):
    CLIQUE  = "clique"   # usuário clicou no link
    COMPRA  = "compra"   # usuário confirmou compra (peso maior no feedback)


class ClickEvent(Base, ModeloBase):
    """
    Tabela: click_events
    Cada linha = um clique ou compra rastreado em um link afiliado enviado via WhatsApp.
    """

    __tablename__ = "click_events"

    produto_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("produtos_shopee.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Produto que recebeu o clique",
    )

    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Persona cuja mensagem gerou o clique",
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário dono da persona",
    )

    acao: Mapped[TipoEvento] = mapped_column(
        Enum(TipoEvento, name="tipo_evento", values_callable=lambda o: [e.value for e in o]),
        nullable=False,
        default=TipoEvento.CLIQUE,
        comment="Tipo de interação: clique ou compra",
    )

    referencia: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Parâmetro UTM ou shortcode do link rastreado",
    )

    def __repr__(self) -> str:
        return (
            f"<ClickEvent id={self.id} "
            f"acao={self.acao} "
            f"produto_id={self.produto_id} "
            f"persona_id={self.persona_id}>"
        )
