"""
Módulo: esquemas/oferta.py
Responsabilidade: Schemas Pydantic para o recurso de ofertas classificadas.
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class OfertaResposta(BaseModel):
    """Dados de uma oferta capturada pelo scraper."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    marketplace: str
    titulo: str
    categorias: list[str]
    preco_atual: float
    preco_original: Optional[float] = None
    percentual_desconto: Optional[float] = None
    nota_media: Optional[float] = None
    quantidade_avaliacoes: Optional[int] = None
    quantidade_vendas: Optional[int] = None
    url_produto: str
    url_imagem: Optional[str] = None
    capturado_em: datetime
    valido_ate: Optional[datetime] = None


class ClassificacaoResposta(BaseModel):
    """Resultado da classificação Gemini para um par oferta+persona."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    oferta_id: uuid.UUID
    persona_id: uuid.UUID
    pontuacao: float = Field(ge=0.0, le=10.0)
    aprovado: bool
    motivo: Optional[str] = None
    destaque_principal: Optional[str] = None
    classificado_em: datetime


class OfertaClassificadaResposta(BaseModel):
    """Oferta com classificação IA para uma persona específica."""
    model_config = ConfigDict(from_attributes=True)

    oferta: OfertaResposta
    classificacao: ClassificacaoResposta
