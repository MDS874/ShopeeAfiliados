"""
Módulo: nucleo/seguranca.py
Responsabilidade: Todos os utilitários de segurança da plataforma.
  - Hashing de senha com bcrypt
  - Geração e validação de JWT
  - Criptografia/descriptografia de credenciais de afiliado (Fernet/AES-256)
  - Geração de tokens aleatórios seguros
IMPORTANTE: Nunca logar valores descriptografados. Nunca expor em respostas de API.
"""
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.nucleo.config import obter_configuracoes

logger = logging.getLogger("afiliadoia.seguranca")
_cfg = obter_configuracoes()

# ── Bcrypt ────────────────────────────────────────────────────────────────────
_contexto_crypt = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hashear_senha(senha: str) -> str:
    """Gera hash bcrypt da senha informada."""
    return _contexto_crypt.hash(senha)


def verificar_senha(senha_plana: str, senha_hash: str) -> bool:
    """Verifica se senha corresponde ao hash armazenado."""
    return _contexto_crypt.verify(senha_plana, senha_hash)


# ── JWT ───────────────────────────────────────────────────────────────────────
def criar_token_acesso(dados: dict[str, Any]) -> str:
    """
    Gera JWT de acesso com expiração configurada.
    Args:
        dados: Payload do token. Deve conter ao menos 'sub' (usuario_id).
    Returns:
        JWT assinado como string.
    """
    payload = dados.copy()
    expira_em = datetime.now(timezone.utc) + timedelta(
        minutes=_cfg.jwt_expiration_minutes
    )
    payload.update({"exp": expira_em, "tipo": "acesso"})

    return jwt.encode(payload, _cfg.jwt_secret_key, algorithm=_cfg.jwt_algorithm)


def verificar_token(token: str) -> dict[str, Any]:
    """
    Valida e decodifica um JWT.
    Raises:
        JWTError: Se o token for inválido ou expirado.
    Returns:
        Payload decodificado.
    """
    try:
        payload = jwt.decode(
            token, _cfg.jwt_secret_key, algorithms=[_cfg.jwt_algorithm]
        )
        if payload.get("tipo") != "acesso":
            raise JWTError("Tipo de token inválido")
        return payload
    except JWTError:
        raise


# ── Fernet (criptografia de credenciais de afiliado) ─────────────────────────
def _obter_fernet() -> Fernet:
    """Instancia Fernet com a chave do ambiente. Nunca cachear a chave diretamente."""
    try:
        return Fernet(_cfg.encryption_key.encode())
    except Exception as exc:
        logger.error("Falha ao inicializar Fernet: chave inválida", exc_info=False)
        raise ValueError("ENCRYPTION_KEY inválida ou ausente") from exc


def criptografar_credenciais(dados: str) -> str:
    """
    Criptografa dados sensíveis (credenciais de afiliado) usando Fernet (AES-128-CBC + HMAC).
    Args:
        dados: String JSON com credenciais em texto plano.
    Returns:
        Token Fernet criptografado como string (base64 URL-safe).
    IMPORTANTE: O valor retornado pode ser armazenado no banco. Nunca logar o input.
    """
    fernet = _obter_fernet()
    return fernet.encrypt(dados.encode()).decode()


def descriptografar_credenciais(token_criptografado: str) -> str:
    """
    Descriptografa credenciais de afiliado.
    Usar SOMENTE no momento de uso — nunca persistir em memória.
    Args:
        token_criptografado: Token Fernet armazenado no banco.
    Returns:
        String JSON com credenciais descriptografadas.
    Raises:
        InvalidToken: Se o token for inválido ou corrompido.
    IMPORTANTE: Nunca logar o valor retornado.
    """
    try:
        fernet = _obter_fernet()
        return fernet.decrypt(token_criptografado.encode()).decode()
    except InvalidToken as exc:
        logger.error("Falha ao descriptografar credencial — token inválido")
        raise ValueError("Credencial inválida ou corrompida") from exc


# ── Tokens aleatórios seguros ─────────────────────────────────────────────────
def gerar_token_api() -> str:
    """Gera UUID v4 como token de autenticação para instâncias Evolution API."""
    return str(uuid.uuid4())


def gerar_token_seguro(tamanho: int = 32) -> str:
    """Gera token hexadecimal aleatório criptograficamente seguro."""
    return secrets.token_hex(tamanho)
