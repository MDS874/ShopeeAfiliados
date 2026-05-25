"""
Módulo: modelos/instancia_whatsapp.py
Tabela: instancias_whatsapp
Domínio: Configuração WhatsApp
Representa a instância Evolution API provisionada via Docker SDK por usuário.
Uma instância por usuário criada no onboarding.
"""
import enum
import uuid
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase, MixinIsolamentoUsuario

if TYPE_CHECKING:
    from app.modelos.usuario import Usuario


class StatusInstancia(str, enum.Enum):
    """Status de conexão da instância WhatsApp."""
    PENDENTE = "pendente"       # Container criado, aguardando scan do QR Code
    CONECTADO = "conectado"     # Número vinculado e operacional
    DESCONECTADO = "desconectado"  # Perdeu conexão — requer re-scan


class InstanciaWhatsapp(Base, ModeloBase, MixinIsolamentoUsuario):
    """
    Tabela: instancias_whatsapp
    Container Docker Evolution API dedicado por usuário.
    Nome do container: evolution_{usuario_id}
    Rede Docker: afiliadoia_rede
    Token: UUID v4 gerado no provisionamento, armazenado em texto (não é credencial de afiliado).
    """

    __tablename__ = "instancias_whatsapp"

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # Uma instância por usuário
        index=True,
        comment="Usuário proprietário da instância",
    )

    container_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        unique=True,
        nullable=True,
        comment="ID do container Docker (retornado pelo Docker SDK)",
    )

    porta_host: Mapped[Optional[int]] = mapped_column(
        Integer,
        unique=True,
        nullable=True,
        comment="Porta publicada no host para acessar a Evolution API do container",
    )

    numero_whatsapp: Mapped[Optional[str]] = mapped_column(
        String(20),
        unique=True,
        nullable=True,
        comment="Número WhatsApp conectado (ex: 5511999999999)",
    )

    token_api: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Token UUID v4 de autenticação da Evolution API",
    )

    is_master: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
        comment="True = instância master do admin para monitoramento global",
    )

    warming_override_dias: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Override manual do nível de warming (em dias equivalentes). Quando definido pelo admin, substitui o cálculo automático baseado na data de criação.",
    )

    status: Mapped[StatusInstancia] = mapped_column(
        Enum(StatusInstancia, name="status_instancia", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=StatusInstancia.PENDENTE,
        comment="Estado de conexão: pendente | conectado | desconectado",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    usuario: Mapped["Usuario"] = relationship(
        "Usuario",
        back_populates="instancia_whatsapp",
    )

    def __repr__(self) -> str:
        return (
            f"<InstanciaWhatsapp id={self.id} "
            f"usuario_id={self.usuario_id} "
            f"status={self.status}>"
        )

    @property
    def nome_container(self) -> str:
        """Nome do container Docker conforme especificação."""
        return f"evolution_{self.usuario_id}"
