"""
Módulo: nucleo/flags.py
Responsabilidade: Feature flags persistidas no Redis (DB 0).

Chave Redis: feature:<nome_flag>  →  "1" (ativo) | "0" (inativo)
Se a chave não existe, retorna o valor padrão definido em DEFAULTS.

Dois níveis de controle:
  1. Kill switch global (get_flag) — admin desativa para toda a plataforma.
  2. Controle por plano (feature_liberada) — verifica plano do usuário.
"""
import logging
from typing import TYPE_CHECKING, Optional

import redis as redis_lib

from app.nucleo.config import obter_configuracoes

if TYPE_CHECKING:
    from app.modelos.plano import Plano

logger = logging.getLogger("afiliadoia.flags")

# ── Catálogo de flags ──────────────────────────────────────────────────────────

CATALOGO: dict[str, dict] = {
    "scraping_shopee_auto": {
        "descricao": "Busca automática de ofertas Shopee por categorias das personas",
        "padrao": True,
    },
    "coleta_shopee_por_ids": {
        "descricao": "Coleta de produtos Shopee por IDs inseridos manualmente / clonagem de grupos",
        "padrao": True,
    },
    "clonagem_grupos": {
        "descricao": "Monitoramento automático de grupos WhatsApp para captura de produtos",
        "padrao": True,
    },
}

_PREFIXO = "feature:"


# ── Cliente Redis (lazy singleton síncrono) ────────────────────────────────────

_redis: Optional[redis_lib.Redis] = None


def _get_redis() -> redis_lib.Redis:
    global _redis
    if _redis is None:
        cfg = obter_configuracoes()
        _redis = redis_lib.from_url(cfg.redis_url, decode_responses=True, socket_timeout=2)
    return _redis


# ── API pública ────────────────────────────────────────────────────────────────


def get_flag(nome: str) -> bool:
    """Retorna True se a flag está ativa. Usa o valor padrão se não existir no Redis."""
    if nome not in CATALOGO:
        raise KeyError(f"Flag desconhecida: {nome}")
    try:
        valor = _get_redis().get(f"{_PREFIXO}{nome}")
        if valor is None:
            return CATALOGO[nome]["padrao"]
        return valor == "1"
    except Exception as exc:
        logger.warning("Erro ao ler flag '%s' do Redis: %s — usando padrão", nome, exc)
        return CATALOGO[nome]["padrao"]


def set_flag(nome: str, ativo: bool) -> None:
    """Define o valor de uma flag no Redis."""
    if nome not in CATALOGO:
        raise KeyError(f"Flag desconhecida: {nome}")
    try:
        _get_redis().set(f"{_PREFIXO}{nome}", "1" if ativo else "0")
        logger.info("Flag '%s' definida como %s", nome, "ativo" if ativo else "inativo")
    except Exception as exc:
        logger.error("Erro ao salvar flag '%s' no Redis: %s", nome, exc)
        raise


def list_flags() -> list[dict]:
    """Retorna todas as flags do catálogo com seus valores atuais."""
    resultado = []
    for nome, meta in CATALOGO.items():
        resultado.append({
            "nome": nome,
            "descricao": meta["descricao"],
            "ativo": get_flag(nome),
        })
    return resultado


# ── Controle combinado (kill switch + plano) ───────────────────────────────────

def feature_liberada(feature: str, plano: "Plano | None") -> tuple[bool, str]:
    """
    Verifica se uma feature está disponível para o usuário.

    Retorna (liberada: bool, motivo: str).
    Motivos possíveis:
      - "ok"                  → feature liberada
      - "feature_em_manutencao" → kill switch global ativo
      - "plano_nao_permite"   → plano do usuário não inclui esta feature
    """
    # 1. Kill switch global — admin pode desativar para toda a plataforma
    if not get_flag(feature):
        return False, "feature_em_manutencao"

    # 2. Verificação por plano
    if plano is None or not plano.permite_feature(feature):
        return False, "plano_nao_permite"

    return True, "ok"
