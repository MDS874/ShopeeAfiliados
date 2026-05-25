"""
Módulo: esquemas/usuario.py
Responsabilidade: Schemas Pydantic para usuários, autenticação e planos.
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ── Autenticação ──────────────────────────────────────────────────────────────

class RegistroUsuario(BaseModel):
    """Input para criação de novo usuário (cadastro free)."""
    nome: str = Field(min_length=2, max_length=150)
    email: EmailStr
    telefone: str = Field(min_length=8, max_length=20, description="Telefone/WhatsApp")
    senha: str = Field(min_length=8, max_length=128, description="Mínimo 8 caracteres")


class VerificacaoUsuario(BaseModel):
    """Input para verificar código de 6 dígitos."""
    email: EmailStr
    codigo: str = Field(min_length=6, max_length=6)


class LoginUsuario(BaseModel):
    """Input para autenticação."""
    email: EmailStr
    senha: str


class TokenResposta(BaseModel):
    """Resposta do endpoint de login."""
    access_token: str
    tipo_token: str = "bearer"
    expira_em: int = Field(description="Segundos até expiração")


# ── Plano ─────────────────────────────────────────────────────────────────────

class PlanoResumido(BaseModel):
    """Representação resumida do plano para inclusão na resposta do usuário."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    preco_mensal: float
    max_personas: int
    max_grupos_por_persona: int
    marketplaces_permitidos: list[str]
    max_publicacoes_dia: int
    duracao_trial_dias: int
    nivel_monitoramento: int = 1


class PlanoCompleto(PlanoResumido):
    """Representação completa do plano."""
    stripe_price_id: Optional[str]
    ativo: bool
    criado_em: datetime


# ── Usuário ───────────────────────────────────────────────────────────────────

class UsuarioResposta(BaseModel):
    """Dados do usuário retornados pela API (NUNCA inclui senha_hash)."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    email: str
    status: str
    perfil_admin: bool = False
    plano: Optional[PlanoResumido]
    trial_expira_em: Optional[datetime]
    em_trial: bool
    criado_em: datetime


class UsuarioAtualizar(BaseModel):
    """Input para atualização de dados do usuário."""
    nome: Optional[str] = Field(None, min_length=2, max_length=150)
    senha_atual: Optional[str] = None
    senha_nova: Optional[str] = Field(None, min_length=8, max_length=128)


# ── Limite de plano ───────────────────────────────────────────────────────────

class LimitePlanoResposta(BaseModel):
    """Status de uso dos limites do plano do usuário."""
    plano_nome: str
    personas_usadas: int
    personas_max: int
    publicacoes_hoje: int
    publicacoes_max_dia: int
    marketplaces_disponiveis: list[str]
    features_disponiveis: list[str]
    trial_ativo: bool
    trial_expira_em: Optional[datetime]
