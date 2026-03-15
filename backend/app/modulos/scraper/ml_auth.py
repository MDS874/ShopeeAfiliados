"""
Módulo: modulos/scraper/ml_auth.py
Responsabilidade: Gerenciar access_token OAuth2 do Mercado Livre.

Fluxo OAuth2 do ML:
  1. Gerar URL de autorização → usuário autoriza no browser
  2. ML redireciona com ?code=TG-xxx
  3. Trocar code por access_token + refresh_token
  4. Renovar automaticamente quando expirar (6h de validade)

Alternativa (Server-Side / client_credentials):
  - Usado quando se tem APP_ID + SECRET_KEY sem precisar de login de usuário
  - Acesso limitado a endpoints públicos, mas suficiente para Search API

Docs: https://developers.mercadolivre.com.br/pt_br/autenticacao-e-autorizacao
"""
import asyncio
import logging
import time
from pathlib import Path
from typing import Optional

import httpx

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.scraper.ml_auth")

ML_AUTH_URL = "https://auth.mercadolivre.com.br/authorization"
ML_TOKEN_URL = "https://api.mercadolibre.com/oauth/token"

# Cache em memória do token (process-level)
_token_cache: dict = {
    "access_token": None,
    "refresh_token": None,
    "expires_at": 0,
}

# Arquivo para persistir refresh_token entre restarts
_TOKEN_FILE = Path(__file__).parent / ".ml_token_cache.json"


def _carregar_token_disco() -> None:
    """Carrega token do disco se existir."""
    global _token_cache
    if _TOKEN_FILE.exists():
        try:
            import json
            data = json.loads(_TOKEN_FILE.read_text(encoding="utf-8"))
            _token_cache.update(data)
            logger.info("Token ML carregado do cache em disco")
        except Exception:
            logger.debug("Falha ao carregar cache de token ML do disco")


def _salvar_token_disco() -> None:
    """Persiste token no disco."""
    try:
        import json
        _TOKEN_FILE.write_text(json.dumps(_token_cache), encoding="utf-8")
    except Exception:
        logger.debug("Falha ao salvar cache de token ML no disco")


def gerar_url_autorizacao() -> str:
    """
    Gera URL para o usuário autorizar o app no ML.
    O usuário deve abrir esta URL no browser, autorizar,
    e depois informar o 'code' retornado na URL de callback.
    """
    cfg = obter_configuracoes()
    if not cfg.ml_client_id:
        raise ValueError("ML_CLIENT_ID não configurado no .env")
    return (
        f"{ML_AUTH_URL}"
        f"?response_type=code"
        f"&client_id={cfg.ml_client_id}"
        f"&redirect_uri={cfg.ml_redirect_uri}"
    )


async def trocar_code_por_token(code: str) -> dict:
    """
    Troca o authorization code por access_token + refresh_token.
    Chamado uma única vez após o usuário autorizar.
    """
    global _token_cache
    cfg = obter_configuracoes()

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            ML_TOKEN_URL,
            json={
                "grant_type": "authorization_code",
                "client_id": cfg.ml_client_id,
                "client_secret": cfg.ml_client_secret,
                "code": code,
                "redirect_uri": cfg.ml_redirect_uri,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    logger.info("Resposta ML token: %s", {k: v for k, v in data.items() if k != "access_token"})

    _token_cache = {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", ""),
        "expires_at": time.time() + data.get("expires_in", 21600),
    }
    _salvar_token_disco()
    logger.info("Token ML obtido via authorization_code")
    return _token_cache


async def _renovar_token() -> str:
    """Renova access_token usando refresh_token."""
    global _token_cache
    cfg = obter_configuracoes()

    refresh = _token_cache.get("refresh_token")
    if not refresh:
        raise ValueError(
            "Nenhum refresh_token ML disponível. "
            "Execute o fluxo de autorização primeiro: GET /ofertas/ml/auth-url"
        )

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            ML_TOKEN_URL,
            json={
                "grant_type": "refresh_token",
                "client_id": cfg.ml_client_id,
                "client_secret": cfg.ml_client_secret,
                "refresh_token": refresh,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    _token_cache = {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", refresh),
        "expires_at": time.time() + data.get("expires_in", 21600),
    }
    _salvar_token_disco()
    logger.info("Token ML renovado via refresh_token")
    return _token_cache["access_token"]


async def obter_access_token() -> Optional[str]:
    """
    Retorna access_token válido do ML.
    - Se ainda não expirou, retorna do cache
    - Se expirou mas tem refresh_token, renova automaticamente
    - Se não tem nenhum token, retorna None (precisa autorizar)
    """
    global _token_cache

    # Tenta carregar do disco na primeira chamada
    if not _token_cache.get("access_token"):
        _carregar_token_disco()

    token = _token_cache.get("access_token")
    if not token:
        return None

    # Margem de 5 minutos antes de expirar
    if time.time() >= _token_cache.get("expires_at", 0) - 300:
        try:
            return await _renovar_token()
        except Exception as exc:
            logger.warning(f"Falha ao renovar token ML: {exc}")
            _token_cache["access_token"] = None
            return None

    return token


def token_disponivel() -> bool:
    """Verifica rapidamente se há um token disponível (sem renovar)."""
    if not _token_cache.get("access_token"):
        _carregar_token_disco()
    return bool(_token_cache.get("access_token"))


def limpar_token() -> None:
    """Remove token do cache e disco."""
    global _token_cache
    _token_cache = {"access_token": None, "refresh_token": None, "expires_at": 0}
    if _TOKEN_FILE.exists():
        _TOKEN_FILE.unlink()
    logger.info("Cache de token ML limpo")
