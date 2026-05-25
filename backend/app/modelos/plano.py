"""
Módulo: modelos/plano.py
Tabela: planos
Domínio: Gestão de usuários e planos
Contém os planos disponíveis (Free, Starter, Pro, Business, Enterprise)
com todos os limites operacionais que regem o comportamento do sistema.
"""
import uuid
from typing import Optional

from sqlalchemy import Boolean, Numeric, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modelos.base import Base, ModeloBase


class Plano(Base, ModeloBase):
    """
    Tabela: planos
    Define os limites de cada plano contratado.
    -1 em campos inteiros = ilimitado (apenas Business/Enterprise).
    """

    __tablename__ = "planos"

    nome: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Nome do plano: Free, Starter, Pro, Business, Enterprise",
    )

    preco_mensal: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Valor em reais por mês (0.00 para Free)",
    )

    max_personas: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Máximo de personas permitidas (-1 = ilimitado)",
    )

    max_grupos_por_persona: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Máximo de grupos por persona (-1 = ilimitado)",
    )

    marketplaces_permitidos: Mapped[list[str]] = mapped_column(
        ARRAY(String),
        nullable=False,
        comment="Lista de marketplaces permitidos: ['ml', 'amazon', 'shopee']",
    )

    features_permitidas: Mapped[list[str]] = mapped_column(
        ARRAY(String),
        nullable=False,
        server_default="{}",
        comment="Features habilitadas: ['scraping_shopee_auto', 'coleta_shopee_por_ids', 'clonagem_grupos']",
    )

    max_publicacoes_dia: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Limite de publicações por dia (-1 = ilimitado)",
    )

    duracao_trial_dias: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
        comment="Dias de trial gratuito (7 para Free, 0 para demais)",
    )

    nivel_monitoramento: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        comment="Nível de acesso ao monitoramento: 0=sem acesso, 1=Ouro(global), 2=Ruby(compartilhado), 3=Diamante(privado)",
    )

    stripe_price_id: Mapped[Optional[str]] = mapped_column(
        String(200),
        unique=True,
        nullable=True,
        comment="ID do Price no Stripe (None para Free/Enterprise custom)",
    )

    ativo: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Plano disponível para novos usuários",
    )

    def __repr__(self) -> str:
        return f"<Plano id={self.id} nome={self.nome} preco={self.preco_mensal}>"

    @property
    def ilimitado(self) -> bool:
        """Verifica se o plano tem recursos ilimitados (Business/Enterprise)."""
        return self.max_personas == -1

    def verificar_limite_personas(self, atual: int) -> bool:
        """True se ainda pode criar mais personas."""
        return self.max_personas == -1 or atual < self.max_personas

    def verificar_limite_grupos(self, atual: int) -> bool:
        """True se ainda pode criar mais grupos por persona."""
        return self.max_grupos_por_persona == -1 or atual < self.max_grupos_por_persona

    def verificar_limite_publicacoes(self, publicacoes_hoje: int) -> bool:
        """True se ainda pode publicar hoje."""
        return self.max_publicacoes_dia == -1 or publicacoes_hoje < self.max_publicacoes_dia

    def permite_marketplace(self, marketplace: str) -> bool:
        """True se o marketplace informado está permitido no plano."""
        return marketplace in self.marketplaces_permitidos

    def permite_feature(self, feature: str) -> bool:
        """True se a feature está disponível neste plano."""
        return feature in (self.features_permitidas or [])
