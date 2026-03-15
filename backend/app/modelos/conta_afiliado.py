"""
Módulo: modelos/conta_afiliado.py
Tabela: contas_afiliado
Domínio: Configuração de afiliados
Armazena credenciais criptografadas de afiliado por marketplace.
SEGURANÇA CRÍTICA: O campo 'credenciais' é SEMPRE armazenado criptografado (Fernet/AES-256).
Nunca descriptografar para leitura — apenas no momento de uso (geração de link).
"""
import enum
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase, MixinIsolamentoUsuario

if TYPE_CHECKING:
    from app.modelos.usuario import Usuario


class MarketplaceEnum(str, enum.Enum):
    """Marketplaces suportados pela plataforma."""
    MERCADO_LIVRE = "ml"
    AMAZON = "amazon"
    SHOPEE = "shopee"


class StatusContaAfiliado(str, enum.Enum):
    """Status da conta de afiliado."""
    ATIVO = "ativo"
    EXPIRADO = "expirado"
    INVALIDO = "invalido"


class ContaAfiliado(Base, ModeloBase, MixinIsolamentoUsuario):
    """
    Tabela: contas_afiliado
    Uma conta por marketplace por usuário.
    As credenciais (tokens, access keys) são armazenadas como JSON criptografado
    usando Fernet. Use app.nucleo.seguranca.descriptografar_credenciais() SOMENTE
    no momento de gerar o link de afiliado — nunca persistir o valor em memória.
    """

    __tablename__ = "contas_afiliado"

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário proprietário da conta de afiliado",
    )

    marketplace: Mapped[MarketplaceEnum] = mapped_column(
        Enum(MarketplaceEnum, name="marketplace_enum", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        comment="Plataforma: ml | amazon | shopee",
    )

    id_afiliado: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="ID do programa de afiliado na plataforma (ex: store_id do ML)",
    )

    credenciais: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment=(
            "CRIPTOGRAFADO com Fernet. "
            "Estrutura após descriptografia: {'access_token': '...', 'secret_key': '...'}. "
            "NUNCA armazenar ou logar o valor descriptografado."
        ),
    )

    status: Mapped[StatusContaAfiliado] = mapped_column(
        Enum(StatusContaAfiliado, name="status_conta_afiliado", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=StatusContaAfiliado.ATIVO,
        comment="Status: ativo | expirado | invalido",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    usuario: Mapped["Usuario"] = relationship(
        "Usuario",
        back_populates="contas_afiliado",
    )

    def __repr__(self) -> str:
        return (
            f"<ContaAfiliado id={self.id} "
            f"marketplace={self.marketplace} "
            f"status={self.status}>"
        )
