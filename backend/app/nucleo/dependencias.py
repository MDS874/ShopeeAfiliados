"""
Módulo: nucleo/dependencias.py
Dependências FastAPI reutilizáveis em todos os endpoints autenticados.

Uso:
    from app.nucleo.dependencias import UsuarioAtual

    @roteador.get("/me")
    async def meu_perfil(usuario: UsuarioAtual):
        return usuario
"""
import logging
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.seguranca import verificar_token

logger = logging.getLogger("afiliadoia.dependencias")

# Aponta para o endpoint de login OAuth2 — usado pelo Swagger UI
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login/form")


async def obter_usuario_atual(
    token: Annotated[str, Depends(oauth2_scheme)],
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """
    Dependência FastAPI que extrai e valida o JWT, carregando o usuário do banco.

    Retorna instância de Usuario com plano carregado via lazy='selectin'.
    Lança HTTP 401 se o token for inválido, expirado ou o usuário não existir.
    Lança HTTP 403 se a conta estiver suspensa ou cancelada.
    """
    # Import local para evitar ciclo de importação
    from app.modelos.usuario import Usuario, StatusUsuario

    credenciais_excecao = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido ou expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = verificar_token(token)
        usuario_id_str: str | None = payload.get("sub")
        if not usuario_id_str:
            raise credenciais_excecao
        usuario_id = UUID(usuario_id_str)
    except (JWTError, ValueError):
        raise credenciais_excecao

    resultado = await sessao.execute(select(Usuario).where(Usuario.id == usuario_id))
    usuario = resultado.scalar_one_or_none()

    if usuario is None:
        raise credenciais_excecao

    if usuario.status == StatusUsuario.CANCELADO:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conta cancelada. Entre em contato com o suporte.",
        )

    if usuario.status == StatusUsuario.SUSPENSO:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conta suspensa por inadimplência. Regularize para continuar.",
        )

    return usuario


# Alias tipado para uso nos endpoints
UsuarioAtual = Annotated["object", Depends(obter_usuario_atual)]


async def exigir_admin(
    usuario: Annotated["object", Depends(obter_usuario_atual)],
):
    """
    Dependência que exige que o usuário autenticado seja administrador.
    Lança HTTP 403 se ``perfil_admin`` for False.
    """
    if not getattr(usuario, "perfil_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito a administradores.",
        )
    return usuario


AdminAtual = Annotated["object", Depends(exigir_admin)]
