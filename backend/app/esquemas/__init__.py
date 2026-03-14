"""Schemas Pydantic — AfiliadoIA"""
from app.esquemas.comum import RespostaBase, RespostaPaginada, PaginacaoParams
from app.esquemas.usuario import (
    RegistroUsuario, LoginUsuario, TokenResposta,
    UsuarioResposta, PlanoResumido, PlanoCompleto,
)
from app.esquemas.persona import (
    PersonaCriar, PersonaAtualizar, PersonaResposta,
    GrupoCriar, GrupoAtualizar, GrupoResposta,
)

__all__ = [
    "RespostaBase", "RespostaPaginada", "PaginacaoParams",
    "RegistroUsuario", "LoginUsuario", "TokenResposta",
    "UsuarioResposta", "PlanoResumido", "PlanoCompleto",
    "PersonaCriar", "PersonaAtualizar", "PersonaResposta",
    "GrupoCriar", "GrupoAtualizar", "GrupoResposta",
]

