"""
Gerenciamento de token OAuth2 do Mercado Livre para o Scraper Service.

Fluxo:
  1. GET /auth/ml/iniciar   → redireciona o admin para a tela de autorização do ML
  2. ML redireciona para GET /auth/ml/callback?code=TG-xxx
  3. Este módulo troca o code por access_token + refresh_token
  4. Tokens ficam persistidos em arquivo JSON no disco da VM Oracle
  5. Antes de cada uso, verifica expiração e renova automaticamente
"""
import json
import logging
import time
from pathlib import Path
from typing import Optional

import httpx

from app.config import obter_configuracoes

logger = logging.getLogger("scraper.auth_ml")

ML_AUTH_URL = "https://auth.mercadolivre.com.br/authorization"
ML_TOKEN_URL = "https://api.mercadolibre.com/oauth/token"

# Cache em memória (evita leitura de disco a cada chamada)
_cache: dict = {
    "access_token": None,
    "refresh_token": None,
    "expires_at": 0.0,
}


# ── Persistência ──────────────────────────────────────────────────────────────

def _caminho_token() -> Path:
    return Path(obter_configuracoes().ml_token_path)


def carregar_token() -> None:
    """Carrega token do disco para o cache em memória."""
    global _cache
    p = _caminho_token()
    if p.exists():
        try:
            _cache.update(json.loads(p.read_text(encoding="utf-8")))
            logger.info("Token ML carregado do disco")
        except Exception as exc:
            logger.warning("Falha ao carregar token ML do disco: %s", exc)


def salvar_token() -> None:
    """Persiste cache em memória no disco."""
    p = _caminho_token()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(_cache), encoding="utf-8")
    except Exception as exc:
        logger.warning("Falha ao salvar token ML no disco: %s", exc)


# ── OAuth2 flow ───────────────────────────────────────────────────────────────

def gerar_url_autorizacao() -> str:
    """Gera URL para autorização do app no painel do usuário ML."""
    cfg = obter_configuracoes()
    if not cfg.ml_client_id:
        raise ValueError("ML_CLIENT_ID não configurado")
    redirect_uri = f"{cfg.ml_public_url}/auth/ml/callback"
    return (
        f"{ML_AUTH_URL}"
        f"?response_type=code"
        f"&client_id={cfg.ml_client_id}"
        f"&redirect_uri={redirect_uri}"
    )


async def trocar_code_por_token(code: str) -> dict:
    """Troca authorization_code por access_token + refresh_token. Chame apenas uma vez."""
    global _cache
    cfg = obter_configuracoes()
    redirect_uri = f"{cfg.ml_public_url}/auth/ml/callback"

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            ML_TOKEN_URL,
            json={
                "grant_type": "authorization_code",
                "client_id": cfg.ml_client_id,
                "client_secret": cfg.ml_client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    _cache = {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", ""),
        "expires_at": time.time() + data.get("expires_in", 21600) - 300,  # 5min de margem
    }
    salvar_token()
    logger.info("Token ML obtido via authorization_code e salvo no disco")
    return {"status": "ok", "expires_in": data.get("expires_in", 21600)}


async def _renovar_token() -> None:
    """Usa refresh_token para obter novo access_token."""
    global _cache
    cfg = obter_configuracoes()

    refresh = _cache.get("refresh_token")
    if not refresh:
        raise RuntimeError("Nenhum refresh_token disponível. Faça autorização via /auth/ml/iniciar")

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

    _cache = {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", _cache["refresh_token"]),
        "expires_at": time.time() + data.get("expires_in", 21600) - 300,
    }
    salvar_token()
    logger.info("Token ML renovado via refresh_token")


async def obter_access_token() -> Optional[str]:
    """
    Retorna um access_token válido, renovando automaticamente se necessário.
    Retorna None se nenhum token estiver configurado.
    """
    global _cache

    # Carregar do disco se cache em memória estiver vazio
    if not _cache["access_token"]:
        carregar_token()

    if not _cache["access_token"]:
        return None

    # Renovar se expirado
    if time.time() >= _cache["expires_at"]:
        try:
            await _renovar_token()
        except Exception as exc:
            logger.error("Falha ao renovar token ML: %s", exc)
            return None

    return _cache["access_token"]


def token_disponivel() -> bool:
    """Verifica (sem await) se há token em cache."""
    if not _cache["access_token"]:
        carregar_token()
    return bool(_cache.get("access_token"))


def status_token() -> dict:
    """Retorna status do token para o endpoint /auth/ml/status."""
    if not _cache["access_token"]:
        carregar_token()

    if not _cache.get("access_token"):
        return {"configurado": False, "valido": False, "expira_em": None}

    expirado = time.time() >= _cache.get("expires_at", 0)
    segundos_restantes = max(0, int(_cache.get("expires_at", 0) - time.time()))
    return {
        "configurado": True,
        "valido": not expirado,
        "expira_em_segundos": segundos_restantes,
        "expira_em_minutos": segundos_restantes // 60,
    }
