"""
Módulo: nucleo/config.py
Responsabilidade: Configuração centralizada via variáveis de ambiente.
Usa Pydantic Settings para validação automática e tipagem forte.
"""
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Procura .env no diretório backend/ e também na raiz do projeto (../)
_ENV_FILES = tuple(
    p for p in (Path(".env"), Path("../.env")) if p.exists()
) or (".env",)


class Configuracoes(BaseSettings):
    """Todas as configurações da aplicação lidas do ambiente."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8-sig",  # utf-8-sig ignora BOM automaticamente
        case_sensitive=False,
        extra="ignore",
    )

    # ── Geral ─────────────────────────────────────────────
    ambiente: str = "development"
    log_level: str = "INFO"

    # ── Banco de Dados ────────────────────────────────────
    database_url: str
    database_url_sync: str

    # ── Redis / Celery ────────────────────────────────────
    redis_url: str = "redis://cache:6379/0"
    celery_broker_url: str = "redis://cache:6379/1"
    celery_result_backend: str = "redis://cache:6379/2"

    # ── JWT ───────────────────────────────────────────────
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 1440  # 24 horas

    # ── Criptografia ─────────────────────────────────────
    encryption_key: str  # Fernet key base64

    # ── Stripe ────────────────────────────────────────────
    stripe_secret_key: str
    stripe_webhook_secret: str
    stripe_publishable_key: str
    stripe_price_id_starter: str = ""
    stripe_price_id_pro: str = ""
    stripe_price_id_business: str = ""

    # ── Google Gemini ─────────────────────────────────────
    gemini_api_key: str
    gemini_model: str = "gemini-2.5-flash"

    # ── Mercado Livre OAuth2 ──────────────────────────────
    ml_client_id: str = ""
    ml_client_secret: str = ""
    ml_redirect_uri: str = "https://localhost:8000/auth/ml/callback"

    # ── Shopee Afiliados ──────────────────────────────────
    shopee_app_id: str = ""
    shopee_secret_key: str = ""
    shopee_mock: bool = False
    shopee_base_url: str = "https://open-api.affiliate.shopee.com.br"
    shopee_fetch_interval_minutes: int = 60
    shopee_max_produtos_por_busca: int = 100
    shopee_comissao_minima: float = 5.0
    shopee_delay_envio_segundos: int = 30

    # ── Scraper Service ───────────────────────────────────
    scraper_url: str = "http://localhost:9000"    # Chave compartilhada para autenticar chamadas backend→scraper (header X-API-Key)
    scraper_api_key: str = ""
    # ── Evolution API ─────────────────────────────────────
    evolution_api_base_url: str = "http://localhost:8080"
    # Chave global da Evolution API (AUTHENTICATION_API_KEY do container)
    evolution_api_key: str = "changeme_evolution_global_key"
    docker_network: str = "afiliadoia_rede"

    # ── E-mail ────────────────────────────────────────────
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_remetente: str = "noreply@afiliadoia.com"

    # ── Admin / 2FA ───────────────────────────────────────
    admin_email: str = ""
    admin_2fa_secret: str = ""

    # ── CORS ──────────────────────────────────────────────
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parsear_cors(cls, v: str) -> str:
        return v

    def get_cors_lista(self) -> List[str]:
        """Retorna CORS origins como lista."""
        return [origem.strip() for origem in self.cors_origins.split(",")]

    @property
    def em_producao(self) -> bool:
        return self.ambiente == "production"


@lru_cache(maxsize=1)
def obter_configuracoes() -> Configuracoes:
    """Singleton das configurações — carregado uma única vez."""
    return Configuracoes()
