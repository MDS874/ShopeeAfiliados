"""
Módulo: esquemas/admin.py
Responsabilidade: Schemas Pydantic para os endpoints de administração.
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


# ── Usuário (visão admin) ─────────────────────────────────────────────────────

class AdminPersonaResumo(BaseModel):
    """Persona resumida para listagem admin."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    ativa: bool
    total_grupos: int = 0
    criado_em: datetime


class AdminGrupoResumo(BaseModel):
    """Grupo resumido para listagem admin."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    id_grupo_whatsapp: str
    membros_estimados: Optional[int]
    ativo: bool
    criado_em: datetime


class AdminPlanoResumo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    preco_mensal: float


class AdminUsuarioLista(BaseModel):
    """Usuário na listagem de admin."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    email: str
    status: str
    perfil_admin: bool
    plano: Optional[AdminPlanoResumo]
    total_personas: int = 0
    total_grupos: int = 0
    em_trial: bool
    trial_expira_em: Optional[datetime]
    criado_em: datetime


class AdminUsuarioDetalhe(BaseModel):
    """Detalhe completo de um usuário para visualização admin."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    email: str
    status: str
    perfil_admin: bool
    plano: Optional[AdminPlanoResumo]
    stripe_cliente_id: Optional[str]
    stripe_assinatura_id: Optional[str]
    em_trial: bool
    trial_expira_em: Optional[datetime]
    criado_em: datetime
    personas: list[AdminPersonaResumo] = []


# ── Dashboard gerencial ───────────────────────────────────────────────────────

class AdminKPIs(BaseModel):
    """KPIs gerenciais do sistema inteiro."""
    total_usuarios: int
    usuarios_ativos: int
    usuarios_trial: int
    total_personas: int
    total_grupos: int
    total_publicacoes: int
    publicacoes_hoje: int
    total_ofertas: int
    receita_estimada_total: float
    # Novos campos
    total_produtos_shopee: int
    analises_ia_hoje: int
    instancias_conectadas: int
    usuarios_com_credenciais_shopee: int


class AdminUsuariosPorPlano(BaseModel):
    plano: str
    quantidade: int


class AdminPublicacoesPorDia(BaseModel):
    data: str
    quantidade: int


class AdminUsuariosPorDia(BaseModel):
    data: str
    quantidade: int


class AdminDashboardGerencial(BaseModel):
    """Dashboard gerencial consolidado."""
    kpis: AdminKPIs
    usuarios_por_plano: list[AdminUsuariosPorPlano]
    cadastros_por_dia: list[AdminUsuariosPorDia]
    publicacoes_por_dia: list[AdminPublicacoesPorDia]

# ── Feature Flags ──────────────────────────────────────────────────────────────

class FeatureFlag(BaseModel):
    nome: str
    descricao: str
    ativo: bool


class AtualizarFeatureFlag(BaseModel):
    ativo: bool
