"""
Módulo: modelos/usuario.py
Tabela: usuarios
Domínio: Gestão de usuários e planos
Usuário autenticado da plataforma. Vinculado a um plano e a um cliente no Stripe.
"""
import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase

if TYPE_CHECKING:
    from app.modelos.plano import Plano
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp
    from app.modelos.conta_afiliado import ContaAfiliado
    from app.modelos.persona import Persona


class StatusUsuario(str, enum.Enum):
    """Status possíveis de um usuário na plataforma."""
    ATIVO = "ativo"
    SUSPENSO = "suspenso"
    CANCELADO = "cancelado"


class Usuario(Base, ModeloBase):
    """
    Tabela: usuarios
    Representa um influenciador cadastrado na plataforma.
    Possui FK para planos, integração com Stripe e controle de trial.
    """

    __tablename__ = "usuarios"

    nome: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        comment="Nome completo do usuário",
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
        comment="Email de acesso — único na plataforma",
    )

    telefone: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment="Telefone do usuário (WhatsApp)",
    )

    senha_hash: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Hash bcrypt da senha — NUNCA armazenar senha em texto plano",
    )

    verificado: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
        comment="True após confirmar o código de verificação",
    )

    codigo_verificacao: Mapped[Optional[str]] = mapped_column(
        String(6),
        nullable=True,
        comment="Código de 6 dígitos para verificação de conta",
    )

    plano_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("planos.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Plano contratado atual",
    )

    stripe_cliente_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        unique=True,
        nullable=True,
        comment="ID do customer no Stripe (cus_...)",
    )

    stripe_assinatura_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        unique=True,
        nullable=True,
        comment="ID da assinatura ativa no Stripe (sub_...)",
    )

    status: Mapped[StatusUsuario] = mapped_column(
        Enum(StatusUsuario, name="status_usuario", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=StatusUsuario.ATIVO,
        comment="Status da conta: ativo | suspenso | cancelado",
    )

    trial_expira_em: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Data/hora de expiração do trial Free (D+7 do cadastro)",
    )

    perfil_admin: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
        comment="True apenas para administradores da plataforma",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    plano: Mapped[Optional["Plano"]] = relationship(
        "Plano",
        lazy="selectin",
    )
    instancia_whatsapp: Mapped[Optional["InstanciaWhatsapp"]] = relationship(
        "InstanciaWhatsapp",
        back_populates="usuario",
        uselist=False,
        lazy="select",
    )
    contas_afiliado: Mapped[list["ContaAfiliado"]] = relationship(
        "ContaAfiliado",
        back_populates="usuario",
        lazy="select",
    )
    personas: Mapped[list["Persona"]] = relationship(
        "Persona",
        back_populates="usuario",
        lazy="select",
    )

    def __repr__(self) -> str:
        return f"<Usuario id={self.id} email={self.email} status={self.status}>"

    @property
    def em_trial(self) -> bool:
        """True se o usuário ainda está no periodo de trial Free."""
        from datetime import timezone
        if self.trial_expira_em is None:
            return False
        return datetime.now(timezone.utc) < self.trial_expira_em
