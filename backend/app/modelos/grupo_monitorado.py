"""
Módulo: modelos/grupo_monitorado.py
Tabela: grupos_monitorados

Armazena quais grupos WhatsApp externos cada usuário quer monitorar
automaticamente (busca de mensagens com links de produtos).

O campo `ultimo_msg_timestamp` é o checkpoint: o worker só processa
mensagens com timestamp > este valor para evitar reprocessamento.
"""
import uuid
from typing import Optional

from sqlalchemy import BigInteger, Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modelos.base import Base, ModeloBase, MixinIsolamentoUsuario


class GrupoMonitoradoAuto(Base, ModeloBase, MixinIsolamentoUsuario):
    """
    Tabela: grupos_monitorados_auto
    Registro de um grupo WhatsApp externo que o usuário ativou para monitoramento automático.
    Unicidade por (usuario_id, grupo_jid).
    """

    __tablename__ = "grupos_monitorados_auto"
    __table_args__ = (
        UniqueConstraint("usuario_id", "grupo_jid", name="uq_grupo_monitorado_auto"),
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário que ativou o monitoramento",
    )

    grupo_jid: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="JID do grupo no Evolution (ex: 120363...@g.us)",
    )

    grupo_nome: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Nome do grupo no momento da ativação",
    )

    ativo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="True = será processado pelo worker a cada ciclo",
    )

    ultimo_msg_timestamp: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        nullable=True,
        default=None,
        comment=(
            "Unix timestamp da última mensagem processada. "
            "O worker busca apenas mensagens com timestamp > este valor."
        ),
    )
