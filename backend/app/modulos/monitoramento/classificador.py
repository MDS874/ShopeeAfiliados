"""
Módulo: modulos/monitoramento/classificador.py

Classifica URLs de mensagens WhatsApp por marketplace e extrai o ID do produto.

Marketplaces suportados:
  - Shopee: shopee.com.br, s.shopee.com.br, shp.ee
  - Mercado Livre: mercadolivre.com.br, meli.la (short URL)
  - Amazon: amazon.com.br, amzn.to (short URL)
  - Outro: qualquer outra URL com domínio identificável

Retorno:
  classificar_link(url) -> (marketplace: str, produto_id: str | None)
"""
import re
from urllib.parse import urlparse

# ── Domínios por marketplace ──────────────────────────────────────────────────

_SHOPEE_DOMAINS = frozenset([
    "shopee.com.br",
    "s.shopee.com.br",
    "shp.ee",
    "shopee.com",
    "shopee.sg",
])

_ML_DOMAINS = frozenset([
    "mercadolivre.com.br",
    "mercadolibre.com.br",
    "mercadolibre.com",
    "produto.mercadolivre.com.br",
    "meli.la",
    "mercadolibre.org",
])

_AMAZON_DOMAINS = frozenset([
    "amazon.com.br",
    "amazon.com",
    "amzn.to",
    "amzn.com",
])

# ── Regex de extração de ID de produto ───────────────────────────────────────

# Shopee: /product/{shopId}/{itemId} ou /{slug}-i.{shopId}.{itemId}
_SHOPEE_ITEM_RE = re.compile(
    r"(?:"
    r"i\.(\d+)\.(\d+)"          # i.{shopId}.{itemId}
    r"|/product/\d+/(\d+)"      # /product/{shopId}/{itemId}
    r"|[-/](\d{10,12})\b"       # último bloco de 10-12 dígitos no path
    r")"
)

# ML: MLB-{number} ou MLB{number} em qualquer lugar da URL
_ML_ITEM_RE = re.compile(r"MLB[-]?(\d+)", re.IGNORECASE)

# Amazon: /dp/{ASIN} ou /gp/product/{ASIN} – ASIN tem 10 chars alfanuméricos
_AMAZON_ASIN_RE = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})", re.IGNORECASE)


# ── Função principal ──────────────────────────────────────────────────────────

def _extrair_dominio(url: str) -> str:
    """Retorna o hostname sem 'www.' prefix, ou '' em caso de erro."""
    try:
        host = urlparse(url).hostname or ""
        return host.removeprefix("www.")
    except Exception:
        return ""


def classificar_link(url: str) -> tuple[str, str | None]:
    """
    Classifica uma URL por marketplace e tenta extrair o ID do produto.

    Args:
        url: URL completa a classificar.

    Returns:
        Tupla (marketplace, produto_id) onde:
          - marketplace: 'shopee' | 'ml' | 'amazon' | 'outro'
          - produto_id: string do ID ou None se não identificável
    """
    dominio = _extrair_dominio(url)

    if dominio in _SHOPEE_DOMAINS:
        m = _SHOPEE_ITEM_RE.search(url)
        if m:
            # Grupo 2 = itemId de i.shopId.itemId; grupo 3 = /product/X/itemId; grupo 4 = bloco final
            produto_id = m.group(2) or m.group(3) or m.group(4)
        else:
            produto_id = None
        return "shopee", produto_id

    if dominio in _ML_DOMAINS:
        m = _ML_ITEM_RE.search(url)
        produto_id = m.group(1) if m else None
        return "ml", produto_id

    if dominio in _AMAZON_DOMAINS:
        m = _AMAZON_ASIN_RE.search(url)
        produto_id = m.group(1) if m else None
        return "amazon", produto_id

    # Qualquer outra URL (outros sites ou encurtadores desconhecidos)
    return "outro", None


def eh_link_produto(url: str) -> bool:
    """
    Heurística rápida: retorna True se a URL parece ser de um produto
    de um marketplace conhecido (excluindo 'outro').
    """
    marketplace, _ = classificar_link(url)
    return marketplace != "outro"
