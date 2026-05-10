"""
Módulo: modelos/persona.py
Tabela: personas
Domínio: Configuração de personas
Representa o perfil de audiência criado pelo usuário para segmentar ofertas.
Limite de personas por plano verificado via middleware antes da criação.
"""
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modelos.base import Base, ModeloBase, MixinIsolamentoUsuario

if TYPE_CHECKING:
    from app.modelos.usuario import Usuario
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.classificacao_ia import ClassificacaoIA


class Persona(Base, ModeloBase, MixinIsolamentoUsuario):
    """
    Tabela: personas
    Perfil de audiência que define quais ofertas são relevantes e como comunicá-las.
    Usado pelo Gemini como contexto para classificação e geração de mensagens.
    """

    __tablename__ = "personas"

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuário criador da persona",
    )

    nome: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Nome da persona (ex: Gamer Tech, Mãe Dona de Casa)",
    )

    descricao_perfil: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Descrição detalhada do público — enviada ao Gemini como contexto",
    )

    categorias_interesse: Mapped[list[str]] = mapped_column(
        ARRAY(String),
        nullable=False,
        comment="Categorias de produto de interesse — usado no pré-filtro",
    )

    estilo_linguagem: Mapped[dict | None] = mapped_column(
        MutableDict.as_mutable(JSONB),
        nullable=True,
        comment="Seletores de estilo de linguagem: tom, linguagem, abordagem, energia, emoji (0–10 cada)",
    )

    pontuacao_minima: Mapped[float] = mapped_column(
        Numeric(3, 1),
        nullable=False,
        default=6.0,
        comment="Pontuação mínima (0-10) para aprovar oferta para esta persona",
    )

    min_comissao: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=5.0,
        comment="Comissão mínima (%) aceita para esta persona no pré-filtro",
    )

    fetch_profile: Mapped[dict | None] = mapped_column(
        MutableDict.as_mutable(JSONB),
        nullable=True,
        comment="Perfil opcional de busca: category_ids, keywords e min_commission override",
    )

    pre_filter_threshold: Mapped[float] = mapped_column(
        Numeric(5, 4),
        nullable=False,
        default=0.45,
        server_default="0.45",
        comment="Threshold adaptativo do pré-filtro (default 0.45, ajustado automaticamente após análise de IA)",
    )

    ativa: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Se a persona está ativa para receber ofertas",
    )

    # ── Relacionamentos ───────────────────────────────────────────────────
    usuario: Mapped["Usuario"] = relationship(
        "Usuario",
        back_populates="personas",
    )
    grupos: Mapped[list["GrupoWhatsapp"]] = relationship(
        "GrupoWhatsapp",
        back_populates="persona",
        lazy="select",
    )
    classificacoes: Mapped[list["ClassificacaoIA"]] = relationship(
        "ClassificacaoIA",
        back_populates="persona",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<Persona id={self.id} "
            f"nome={self.nome} "
            f"ativa={self.ativa}>"
        )

    def categoria_relevante(self, categorias_oferta: list[str]) -> bool:
        """
        Pré-filtro: verifica se há intersecção entre categorias da persona
        e categorias da oferta. Evita chamadas desnecessárias ao Gemini.
        """
        proprias = {c.lower() for c in self.categorias_interesse}
        oferta = {c.lower() for c in categorias_oferta}
        return bool(proprias & oferta)

    def min_comissao_efetiva(self) -> float:
        """
        Regra de negócio:
          effective_min_commission = max(persona.min_comissao, fetch_profile.min_commission se existir)
        """
        base = float(self.min_comissao or 0.0)
        if isinstance(self.fetch_profile, dict):
            override = self.fetch_profile.get("min_commission")
            if override is not None:
                try:
                    return max(base, float(override))
                except (TypeError, ValueError):
                    return base
        return base
