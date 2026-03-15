"""
Configurações do Scraper Service — lidas de variáveis de ambiente.
"""
import os
from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracoes(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Segurança ─────────────────────────────────────────────────────────────
    # Chave compartilhada com o backend para autenticar chamadas internas.
    # Gere com: python -c "import secrets; print(secrets.token_hex(32))"
    scraper_api_key: str = ""

    # ── Mercado Livre OAuth2 ──────────────────────────────────────────────────
    ml_client_id: str = ""
    ml_client_secret: str = ""
    # URL pública HTTPS do scraper no Oracle (ex: https://meu-dominio.com)
    # O callback registrado no ML Developer deve ser: {ml_public_url}/auth/ml/callback
    ml_public_url: str = "http://localhost:9000"

    # ── Token storage ─────────────────────────────────────────────────────────
    # Caminho do arquivo onde o token ML fica persistido na VM Oracle
    ml_token_path: str = "/data/ml_token.json"

    # ── Servidor ──────────────────────────────────────────────────────────────
    port: int = 9000
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def obter_configuracoes() -> Configuracoes:
    return Configuracoes()
