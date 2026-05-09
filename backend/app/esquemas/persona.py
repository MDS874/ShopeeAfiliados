"""
Módulo: esquemas/persona.py
Responsabilidade: Schemas Pydantic para personas e grupos WhatsApp.
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class FetchProfile(BaseModel):
    """Perfil opcional de busca/filtro avançado por persona."""

    category_ids: list[int] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    min_commission: Optional[float] = Field(default=None, ge=0.0, le=100.0)


# ── Persona ───────────────────────────────────────────────────────────────────

class PersonaCriar(BaseModel):
    """Input para criação de persona."""
    nome: str = Field(min_length=2, max_length=100)
    descricao_perfil: str = Field(min_length=20, max_length=2000)
    categorias_interesse: list[str] = Field(min_length=1, max_length=20)
    tom_de_voz: str = Field(min_length=10, max_length=500)
    pontuacao_minima: float = Field(default=6.0, ge=0.0, le=10.0)
    min_comissao: float = Field(default=5.0, ge=0.0, le=100.0)
    fetch_profile: Optional[FetchProfile] = None


class PersonaAtualizar(BaseModel):
    """Input para atualização parcial de persona."""
    nome: Optional[str] = Field(None, min_length=2, max_length=100)
    descricao_perfil: Optional[str] = Field(None, min_length=20, max_length=2000)
    categorias_interesse: Optional[list[str]] = None
    tom_de_voz: Optional[str] = Field(None, min_length=10, max_length=500)
    pontuacao_minima: Optional[float] = Field(None, ge=0.0, le=10.0)
    min_comissao: Optional[float] = Field(None, ge=0.0, le=100.0)
    fetch_profile: Optional[FetchProfile] = None
    ativa: Optional[bool] = None


class PersonaResposta(BaseModel):
    """Representação de persona retornada pela API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    descricao_perfil: str
    categorias_interesse: list[str]
    tom_de_voz: str
    pontuacao_minima: float
    min_comissao: float
    fetch_profile: Optional[FetchProfile] = None
    ativa: bool
    criado_em: datetime
    total_grupos: Optional[int] = None


# ── Grupo WhatsApp ────────────────────────────────────────────────────────────

class GrupoCriar(BaseModel):
    """Input para vincular grupo WhatsApp a uma persona."""
    id_grupo_whatsapp: str = Field(min_length=5, max_length=255)
    nome: str = Field(min_length=2, max_length=200)
    membros_estimados: Optional[int] = Field(None, ge=0)


class GrupoAtualizar(BaseModel):
    """Input para atualização de grupo."""
    nome: Optional[str] = Field(None, min_length=2, max_length=200)
    membros_estimados: Optional[int] = Field(None, ge=0)
    ativo: Optional[bool] = None


class GrupoResposta(BaseModel):
    """Representação de grupo retornado pela API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    persona_id: uuid.UUID
    id_grupo_whatsapp: str
    nome: str
    membros_estimados: Optional[int]
    ativo: bool
    criado_em: datetime
