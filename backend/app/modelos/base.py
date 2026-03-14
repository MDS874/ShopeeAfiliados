"""
Módulo: modelos/base.py
Responsabilidade: Base declarativa do SQLAlchemy e mixins compartilhados.
Todas as tabelas herdam de ModeloBase para garantir UUID como PK e campos comuns.
ISOLAMENTO: MixinIsolamentoUsuario garante que queries sempre filtrem por usuario_id.
"""
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, MappedColumn, mapped_column


class Base(DeclarativeBase):
    """Classe base declarativa do SQLAlchemy 2.0."""
    pass


class ModeloBase:
    """
    Mixin com campos comuns a TODAS as tabelas.
    - id: UUID v4 como chave primária
    - criado_em: timestamp com timezone da criação (imutável)
    Todas as tabelas devem herdar de Base + ModeloBase.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )


class MixinIsolamentoUsuario:
    """
    Mixin de segurança que força o filtro por usuario_id em queries.
    Garante que nenhum endpoint retorne dados de outro usuário.
    Uso: Chamar .por_usuario(sessao, usuario_id) em vez de session.query(Modelo).
    """

    @classmethod
    def por_usuario(
        cls,
        sessao: Any,
        usuario_id: uuid.UUID,
    ) -> Any:
        """
        Retorna query base já filtrada pelo usuario_id.
        OBRIGATÓRIO usar este método em todos os SELECTs que retornam dados do usuário.
        Args:
            sessao: AsyncSession do SQLAlchemy
            usuario_id: UUID do usuário autenticado (extraído do JWT)
        """
        from sqlalchemy import select
        return select(cls).where(cls.usuario_id == usuario_id)
