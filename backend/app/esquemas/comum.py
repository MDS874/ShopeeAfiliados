"""
Módulo: esquemas/comum.py
Responsabilidade: Schemas Pydantic compartilhados por toda a API.
Define o envelope de resposta padrão: { "dados": ..., "erro": null }
e helpers de paginação.
"""
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class RespostaBase(BaseModel, Generic[T]):
    """
    Envelope de resposta padrão da API AfiliadoIA.
    Toda resposta retorna { "dados": ..., "erro": null } OU { "dados": null, "erro": "..." }
    """

    model_config = ConfigDict(from_attributes=True)

    dados: Optional[T] = None
    erro: Optional[str] = None

    @classmethod
    def sucesso(cls, dados: T) -> "RespostaBase[T]":
        return cls(dados=dados, erro=None)

    @classmethod
    def falha(cls, mensagem: str) -> "RespostaBase[None]":
        return cls(dados=None, erro=mensagem)


class PaginacaoParams(BaseModel):
    """Parâmetros de paginação compartilhados por todos os endpoints de listagem."""

    pagina: int = Field(default=1, ge=1, description="Página atual (começa em 1)")
    por_pagina: int = Field(
        default=20, ge=1, le=100, description="Itens por página (máx 100)"
    )

    @property
    def offset(self) -> int:
        return (self.pagina - 1) * self.por_pagina


class RespostaPaginada(BaseModel, Generic[T]):
    """Resposta paginada com metadados de navegação."""

    model_config = ConfigDict(from_attributes=True)

    itens: list[T]
    total: int
    pagina: int
    por_pagina: int
    total_paginas: int

    @classmethod
    def criar(
        cls,
        itens: list[T],
        total: int,
        pagina: int,
        por_pagina: int,
    ) -> "RespostaPaginada[T]":
        total_paginas = max(1, -(-total // por_pagina))  # ceil sem math
        return cls(
            itens=itens,
            total=total,
            pagina=pagina,
            por_pagina=por_pagina,
            total_paginas=total_paginas,
        )


class ErroHTTP(BaseModel):
    """Schema de erro HTTP padrão."""
    detalhe: str
    codigo: Optional[str] = None
