"""
Módulo: api/autenticacao.py
Responsabilidade: Endpoints de autenticação — registro e login.
"""
import logging
import os
import random
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.seguranca import criar_token_acesso, hashear_senha, verificar_senha
from app.esquemas.comum import RespostaBase
from app.esquemas.usuario import LoginUsuario, RegistroUsuario, TokenResposta, VerificacaoUsuario
from pydantic import BaseModel, EmailStr as _EmailStr

class _ReenviarInput(BaseModel):
    email: _EmailStr

roteador = APIRouter()
logger = logging.getLogger("afiliadoia.auth")

_PLANO_FREE_NOME = "Free"
_CODIGOS_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "codigos_verificacao.txt")


async def _autenticar_usuario(email: str, senha: str, sessao: AsyncSession):
    """
    Verifica credenciais e retorna o usuário se válido.
    Raises HTTPException 401 se inválido.
    """
    from app.modelos.usuario import Usuario, StatusUsuario

    resultado = await sessao.execute(select(Usuario).where(Usuario.email == email))
    usuario = resultado.scalar_one_or_none()

    if not usuario or not verificar_senha(senha, usuario.senha_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if usuario.status == StatusUsuario.CANCELADO:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conta cancelada. Entre em contato com o suporte.",
        )

    return usuario


def _gerar_token(usuario_id: str) -> TokenResposta:
    from app.nucleo.config import obter_configuracoes
    cfg = obter_configuracoes()
    token = criar_token_acesso({"sub": usuario_id})
    return TokenResposta(
        access_token=token,
        tipo_token="bearer",
        expira_em=cfg.jwt_expiration_minutes * 60,
    )


@roteador.post(
    "/registrar",
    status_code=status.HTTP_201_CREATED,
    summary="Criar nova conta — gera código de verificação",
)
async def registrar(
    dados: RegistroUsuario,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """
    Cria nova conta no plano Free com trial de 7 dias.
    Não exige cartão de crédito. Retorna token JWT imediatamente.
    """
    from app.modelos.usuario import Usuario, StatusUsuario
    from app.modelos.plano import Plano

    # 1. Verificar se e-mail já está em uso
    existente = await sessao.execute(select(Usuario).where(Usuario.email == dados.email))
    if existente.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="E-mail já cadastrado",
        )

    # 2. Buscar plano Free
    plano_resultado = await sessao.execute(
        select(Plano).where(Plano.nome == _PLANO_FREE_NOME, Plano.ativo == True)
    )
    plano = plano_resultado.scalar_one_or_none()
    if not plano:
        logger.error("Plano Free não encontrado no banco de dados")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sistema em manutenção. Tente novamente em instantes.",
        )

    # 3. Calcular expiração do trial
    trial_expira = (
        datetime.now(timezone.utc) + timedelta(days=plano.duracao_trial_dias)
        if plano.duracao_trial_dias > 0
        else None
    )

    # 4. Criar usuário
    from app.nucleo.config import obter_configuracoes as _cfg_fn
    _cfg_reg = _cfg_fn()
    eh_admin = bool(_cfg_reg.admin_email and dados.email.lower() == _cfg_reg.admin_email.lower())

    codigo = f"{random.randint(0, 999999):06d}"

    novo_usuario = Usuario(
        nome=dados.nome,
        email=dados.email,
        telefone=dados.telefone,
        senha_hash=hashear_senha(dados.senha),
        plano_id=plano.id,
        status=StatusUsuario.ATIVO,
        trial_expira_em=trial_expira,
        perfil_admin=eh_admin,
        verificado=False,
        codigo_verificacao=codigo,
    )
    sessao.add(novo_usuario)
    await sessao.commit()
    await sessao.refresh(novo_usuario)

    # Gravar código em arquivo para consulta manual
    _registrar_codigo_em_arquivo(dados.email, codigo)

    logger.info("Novo usuário registrado aguardando verificação", extra={"usuario_id": str(novo_usuario.id)})

    return RespostaBase.sucesso({"mensagem": "Conta criada. Verifique o código enviado.", "email": dados.email})


@roteador.post(
    "/login",
    response_model=RespostaBase[TokenResposta],
    summary="Autenticar e obter token JWT",
)
async def login(
    dados: LoginUsuario,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """Autentica o usuário e retorna token JWT de acesso."""
    usuario = await _autenticar_usuario(dados.email, dados.senha, sessao)
    token_resposta = _gerar_token(str(usuario.id))
    return RespostaBase.sucesso(token_resposta)


@roteador.post(
    "/login/form",
    response_model=TokenResposta,
    include_in_schema=False,
)
async def login_form(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """Endpoint OAuth2 para compatibilidade com Swagger UI (usa username como e-mail)."""
    usuario = await _autenticar_usuario(form.username, form.password, sessao)
    token_resposta = _gerar_token(str(usuario.id))
    return {
        "access_token": token_resposta.access_token,
        "token_type": "bearer",
        "tipo_token": "bearer",
        "expira_em": token_resposta.expira_em,
    }


def _registrar_codigo_em_arquivo(email: str, codigo: str) -> None:
    """Grava código de verificação em arquivo texto para consulta manual."""
    try:
        caminho = os.path.abspath(_CODIGOS_FILE)
        with open(caminho, "a", encoding="utf-8") as f:
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            f.write(f"[{ts}] {email} -> {codigo}\n")
        logger.info("Código gravado em arquivo", extra={"arquivo": caminho})
    except Exception as exc:
        logger.warning("Não foi possível gravar código em arquivo: %s", exc)


@roteador.post(
    "/verificar",
    response_model=RespostaBase[TokenResposta],
    summary="Verificar código de 6 dígitos e ativar conta",
)
async def verificar(
    dados: VerificacaoUsuario,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """Valida código de verificação, marca conta como verificada e retorna JWT."""
    from app.modelos.usuario import Usuario

    resultado = await sessao.execute(select(Usuario).where(Usuario.email == dados.email))
    usuario = resultado.scalar_one_or_none()

    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado")

    if usuario.verificado:
        # Já verificado — apenas retorna token
        return RespostaBase.sucesso(_gerar_token(str(usuario.id)))

    if usuario.codigo_verificacao != dados.codigo:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código inválido")

    usuario.verificado = True
    usuario.codigo_verificacao = None
    await sessao.commit()

    logger.info("Usuário verificado", extra={"usuario_id": str(usuario.id)})
    return RespostaBase.sucesso(_gerar_token(str(usuario.id)))


@roteador.post(
    "/reenviar-codigo",
    summary="Reenviar código de verificação",
)
async def reenviar_codigo(
    dados: _ReenviarInput,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """Gera novo código de verificação para o e-mail informado."""
    from app.modelos.usuario import Usuario

    resultado = await sessao.execute(select(Usuario).where(Usuario.email == dados.email))
    usuario = resultado.scalar_one_or_none()

    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado")

    if usuario.verificado:
        return RespostaBase.sucesso({"mensagem": "Conta já verificada"})

    codigo = f"{random.randint(0, 999999):06d}"
    usuario.codigo_verificacao = codigo
    await sessao.commit()

    _registrar_codigo_em_arquivo(dados.email, codigo)
    return RespostaBase.sucesso({"mensagem": "Novo código gerado. Verifique o arquivo codigos_verificacao.txt"})

