"""
Módulo: modulos/scraper/shopee.py
Responsabilidade: Integração com Shopee Affiliate Open API (GraphQL).
Autenticação: SHA256(AppId + Timestamp + Payload + Secret)
Endpoint: POST https://open-api.affiliate.shopee.com.br/graphql

Baseado na implementação testada e funcional do HostCollectShopee.
Use SHOPEE_MOCK=true no .env para dados mock durante desenvolvimento.
"""
import asyncio
import hashlib
import json
import random
import re
import time
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.scraper.shopee")
_cfg = obter_configuracoes()

_GRAPHQL_URL = "https://open-api.affiliate.shopee.com.br/graphql"

# Categorias Level 1 da Shopee BR — IDs oficiais
_CATS_L1_BR: dict[int, str] = {
    100001: "Celulares e Dispositivos",
    100006: "Computadores e Acessórios",
    100013: "Eletrodomésticos",
    100018: "Câmeras e Drones",
    100022: "Áudio",
    100030: "Jogos e Consoles",
    100035: "Beleza",
    100041: "Saúde",
    100046: "Roupas Femininas",
    100054: "Roupas Masculinas",
    100060: "Sapatos",
    100068: "Bolsas e Acessórios",
    100091: "Esportes e Lazer",
    100109: "Brinquedos e Hobbies",
    100154: "Alimentos e Bebidas",
    100195: "Animais Domésticos",
    100535: "Viagens e Bagagens",
    100578: "Casa e Construção",
    100630: "Mãe e Bebê",
    100634: "Livros",
    100636: "Papelaria",
    100638: "Automóveis",
    100640: "Motocicletas",
    100645: "Hobbies e Coleções",
}

# Mapa reverso: nome → ID para API (compatível com _CATS_L1_BR)
_CATS_L1_BY_NAME: dict[str, int] = {nome: id_ for id_, nome in _CATS_L1_BR.items()}


def resolver_cat_nomes_para_ids(nomes: list[str]) -> list[int]:
    """Converte nomes de categorias L1 para IDs usados no parâmetro productCatId da API."""
    result = [_CATS_L1_BY_NAME[n] for n in nomes if n in _CATS_L1_BY_NAME]
    unknown = [n for n in nomes if n not in _CATS_L1_BY_NAME]
    if unknown:
        logger.warning("Categorias sem mapeamento para API Shopee: %s", unknown)
    return result


# %d = page, %d = productCatId
_PRODUCT_OFFER_QUERY = """
{
  productOfferV2(page: %d, productCatId: %d, sortType: 1, isAMSOffer: true) {
    nodes {
      itemId
      productName
      commissionRate
      commission
      price
      priceMin
      priceMax
      priceDiscountRate
      sales
      imageUrl
      offerLink
      productLink
      productCatIds
      ratingStar
      shopId
      shopName
      periodStartTime
      periodEndTime
    }
    pageInfo {
      page
      limit
      hasNextPage
    }
  }
}"""


# ── Retry helpers ─────────────────────────────────────────────────────────────

def _is_retryable(exc: BaseException) -> bool:
    """Returns True for transient HTTP errors worth retrying."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429, 500, 502, 503, 504)
    return isinstance(exc, (httpx.ConnectError, httpx.TimeoutException))


# ── Shopee Service ────────────────────────────────────────────────────────────

class ShopeeService:
    """
    Integration with the Shopee Affiliate Open API (Brazil) via GraphQL.
    Docs: https://affiliate.shopee.com.br/open_api/document
    Signature: SHA256(AppId + Timestamp + Payload + Secret)
    """

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=30.0)

    def _auth_headers(self, payload_str: str) -> dict[str, str]:
        """
        Generates auth headers per Shopee spec:
        signature = SHA256(AppId + Timestamp + Payload + Secret)
        """
        ts = int(time.time())
        factor = f"{_cfg.shopee_app_id}{ts}{payload_str}{_cfg.shopee_secret_key}"
        sign = hashlib.sha256(factor.encode("utf-8")).hexdigest()
        return {
            "Authorization": f"SHA256 Credential={_cfg.shopee_app_id}, Timestamp={ts}, Signature={sign}",
            "Content-Type": "application/json",
        }

    def _salvar_debug_chamada(self, payload_str: str, pagina: int = 0) -> None:
        """Salva o payload enviado à API Shopee em /tmp/shopee_debug.json para análise."""
        debug_path = "/tmp/shopee_debug.json"
        try:
            entrada = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "pagina": pagina,
                "url": _GRAPHQL_URL,
                "method": "POST",
                "payload": json.loads(payload_str),
            }
            with open(debug_path, "w", encoding="utf-8") as f:
                json.dump(entrada, f, ensure_ascii=False, indent=2)
            logger.debug("Debug Shopee salvo em %s (página %d)", debug_path, pagina)
        except Exception as exc:
            logger.warning("Falha ao salvar debug Shopee: %s", exc)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception(_is_retryable),
        reraise=True,
    )
    async def _graphql(self, query: str, pagina: int = 0) -> dict:
        payload = {"query": query}
        payload_str = json.dumps(payload, separators=(",", ":"))
        headers = self._auth_headers(payload_str)
        response = await self._client.post(_GRAPHQL_URL, content=payload_str, headers=headers)
        response.raise_for_status()
        data = response.json()
        if "errors" in data:
            raise RuntimeError(f"Shopee GraphQL error: {data['errors']}")
        self._salvar_debug_chamada(payload_str, pagina)
        return data

    async def _fetch_categoria(
        self,
        cat_id: int,
        cat_nome: str,
        max_por_cat: int,
        min_commission: float,
    ) -> list[dict]:
        """Coleta até max_por_cat produtos de uma única categoria L1."""
        products: list[dict] = []
        pagina = 0

        while len(products) < max_por_cat:
            pagina += 1
            query = _PRODUCT_OFFER_QUERY % (pagina, cat_id)
            try:
                data = await self._graphql(query, pagina=pagina)
            except Exception as exc:
                logger.warning("[%s] Erro na página %d: %s — abortando categoria", cat_nome, pagina, exc)
                await asyncio.sleep(10)  # backoff em rate limit
                break

            offer_data = data.get("data", {}).get("productOfferV2", {})
            nodes = offer_data.get("nodes", [])
            page_info = offer_data.get("pageInfo", {})

            if not nodes:
                break

            for item in nodes:
                commission = float(item.get("commissionRate", 0)) * 100
                if commission >= min_commission:
                    products.append(item)

            if not page_info.get("hasNextPage", False):
                break

            await asyncio.sleep(1.5)  # respeita rate limit entre páginas

        logger.info("[%s] %d produtos coletados (%d páginas)", cat_nome, len(products), pagina)
        return products

    async def fetch_top_offers(
        self,
        limit: int = 100,
        min_commission: float = 0.0,
        cat_ids_api: list[int] | None = None,
    ) -> list[dict]:
        """
        Coleta ofertas iterando pelas categorias L1 fornecidas (ou todas, se None).
        Respeita rate limit com delay entre páginas (1.5s) e entre categorias (5s).
        Returns raw GraphQL nodes.
        """
        if _cfg.shopee_mock:
            return self._mock_offers(limit=limit, min_commission=min_commission)

        cats = {cid: _CATS_L1_BR.get(cid, str(cid)) for cid in cat_ids_api} if cat_ids_api else _CATS_L1_BR
        max_por_cat = max(20, limit // len(cats))
        ids_vistos: set[str] = set()
        all_products: list[dict] = []

        for i, (cat_id, cat_nome) in enumerate(cats.items()):
            if len(all_products) >= limit:
                break
            logger.info("Iniciando categoria %d/%d: %s (cat_id=%d)", i + 1, len(cats), cat_nome, cat_id)
            produtos_cat = await self._fetch_categoria(cat_id, cat_nome, max_por_cat, min_commission)
            for p in produtos_cat:
                item_id = str(p.get("itemId", ""))
                if item_id and item_id not in ids_vistos:
                    ids_vistos.add(item_id)
                    all_products.append(p)
            if i < len(cats) - 1:
                await asyncio.sleep(5)  # pausa entre categorias

        logger.info("Coleta por categorias concluída: %d produtos únicos (limit=%d)", len(all_products), limit)
        return all_products[:limit]

    @staticmethod
    def _mock_offers(limit: int, min_commission: float) -> list[dict]:
        """Retorna dados mock para desenvolvimento."""
        names = [
            "Mouse Gamer RGB 6400 DPI",
            "Vestido Floral Verão 2026",
            "Air Fryer 5L Digital",
            "Teclado Mecânico RGB",
            "Smartwatch Esportivo",
            "Kit Skincare Completo",
            "Fone Bluetooth Premium",
            "Mochila Notebook 15.6",
        ]
        products: list[dict] = []
        for i in range(min(limit, 20)):
            commission = round(random.uniform(max(5.0, min_commission), 15.0), 2) / 100  # como decimal
            original = round(random.uniform(50, 500), 2)
            discount = round(random.uniform(10, 60), 2) / 100  # como decimal
            discounted = round(original * (1 - discount), 2)
            
            products.append({
                "itemId": f"mock_{i}_{int(time.time())}",
                "productName": random.choice(names),
                "commissionRate": commission,
                "commission": round(discounted * commission, 4),
                "price": discounted,
                "priceMin": discounted,
                "priceMax": original,
                "priceDiscountRate": discount,
                "sales": random.randint(100, 50000),
                "imageUrl": f"https://picsum.photos/seed/{i}/400/400",
                "offerLink": f"https://s.shopee.com.br/mock{i}",
                "productLink": f"https://shopee.com.br/product/{i}/mock",
                "productCatIds": [random.choice([10001, 20101, 30002, 40001])],
                "ratingStar": round(random.uniform(3.5, 5.0), 1),
                "shopId": f"shop_{i}",
                "shopName": f"Loja Mock {i}",
                "periodStartTime": None,
                "periodEndTime": None,
            })
        return products

    async def close(self) -> None:
        await self._client.aclose()


# ── Public API (compatibilidade com o resto do sistema) ──────────────────────

async def buscar_todas_ofertas(
    max_produtos: int = 100,
    min_comissao: float = 0.0,
    cat_ids_api: list[int] | None = None,
) -> list[dict[str, Any]]:
    """
    Busca ofertas da Shopee nas categorias especificadas (ou todas, se cat_ids_api=None).

    Args:
        max_produtos: Limite máximo de produtos por execução
        min_comissao: Comissão mínima em % (ex: 5.0 = 5%)
        cat_ids_api: IDs de categoria L1 para filtrar (productCatId). None = todas.

    Returns:
        Lista de dicts de produtos Shopee (raw GraphQL nodes)
    """
    service = ShopeeService()
    try:
        return await service.fetch_top_offers(
            limit=max_produtos,
            min_commission=min_comissao,
            cat_ids_api=cat_ids_api,
        )
    finally:
        await service.close()


async def buscar_ofertas_por_categorias(
    max_por_categoria: int = 1000,
    min_comissao: float = 0.0,
    cat_ids_api: list[int] | None = None,
):
    """
    Async generator: yields (cat_nome, [products]) uma categoria L1 por vez.
    Permite ao chamador salvar/processar cada lote de forma incremental,
    evitando acumular todos os produtos em memória antes de persistir.
    """
    cats = {cid: _CATS_L1_BR.get(cid, str(cid)) for cid in cat_ids_api} if cat_ids_api else _CATS_L1_BR
    service = ShopeeService()
    try:
        for i, (cat_id, cat_nome) in enumerate(cats.items()):
            logger.info(
                "Buscando categoria %d/%d: %s (cat_id=%d)", i + 1, len(cats), cat_nome, cat_id
            )
            produtos = await service._fetch_categoria(cat_id, cat_nome, max_por_categoria, min_comissao)
            yield cat_nome, produtos
            if i < len(cats) - 1:
                await asyncio.sleep(5)
    finally:
        await service.close()


def normalizar_produto(node: dict[str, Any]) -> dict[str, Any]:
    """
    Normaliza o dict bruto da API Shopee para o formato do modelo ProdutoShopee.

    Args:
        node: Dict bruto retornado pela query GraphQL

    Returns:
        Dict normalizado pronto para criar ProdutoShopee
    """
    preco_raw = node.get("price") or node.get("priceMin") or 0
    preco = float(preco_raw) if preco_raw else 0.0

    preco_max_raw = node.get("priceMax") or preco_raw
    preco_max = float(preco_max_raw) if preco_max_raw else 0.0

    commission_rate = float(node.get("commissionRate") or 0)
    percentual_comissao = commission_rate * 100 if commission_rate <= 1 else commission_rate

    expira_em: Optional[datetime] = None
    period_end = node.get("periodEndTime")
    if period_end:
        try:
            expira_em = datetime.fromtimestamp(int(period_end), tz=timezone.utc)
        except (ValueError, TypeError, OSError):
            pass

    return {
        "shopee_product_id": str(node.get("itemId", "")),
        "nome": (node.get("productName") or "")[:500],
        "url_imagem": node.get("imageUrl"),
        "preco_original": preco_max if preco_max > preco else None,
        "preco_com_desconto": preco,
        "percentual_desconto": float(node.get("priceDiscountRate") or 0),
        "percentual_comissao": percentual_comissao,
        "valor_comissao": float(node.get("commission") or 0),
        "link_afiliado": node.get("offerLink") or node.get("productLink"),
        "categoria": str(node.get("productCatIds")[0]) if node.get("productCatIds") else None,
        "categoria_ids": [int(c) for c in (node.get("productCatIds") or []) if c],
        "avaliacao": float(node.get("ratingStar") or 0) or None,
        "quantidade_vendida": int(node.get("sales") or 0) or None,
        "expira_em": expira_em,
        "buscado_em": datetime.now(timezone.utc),
        "tags": [],  # preenchido pelo classificador
    }


# ── Resolução de URLs encurtadas e busca por item ID ─────────────────────────

# Regex para extrair (shop_id, item_id) da URL final da Shopee
# Suporta:  /product/shop_id/item_id?...
#           /-i.shop_id.item_id  (slug format)
#           /{username}/shop_id/item_id  (ex: shopee.com.br/opaanlp/123456/789)
_SHOPEE_ITEM_URL_RE = re.compile(
    r"(?:"
    r"/product/(\d+)/(\d+)"
    r"|[/-]i\.(\d+)\.(\d+)"
    r"|/[^/\d][^/]*/([1-9]\d{3,})/(\d+)"
    r")",
    re.IGNORECASE,
)

# GraphQL query para buscar produto por itemId + shopId
_PRODUCT_BY_ITEM_QUERY = """
{
  productOfferV2(itemId: "%s", shopId: "%s") {
    nodes {
      itemId
      shopId
      productName
      commissionRate
      commission
      price
      priceMin
      priceMax
      priceDiscountRate
      sales
      imageUrl
      offerLink
      productLink
      productCatIds
      ratingStar
      shopName
      periodStartTime
      periodEndTime
    }
    pageInfo { page limit hasNextPage }
  }
}"""


async def resolver_url_shopee(url: str) -> tuple[str | None, str | None]:
    """
    Segue o redirecionamento de uma URL encurtada Shopee e extrai (item_id, shop_id).

    Retorna (item_id, shop_id) ou (None, None) em caso de falha.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(url)
            final_url = str(resp.url)
    except Exception as exc:
        logger.warning("resolver_url_shopee: erro ao seguir URL %s: %s", url, exc)
        return None, None

    m = _SHOPEE_ITEM_URL_RE.search(final_url)
    if not m:
        logger.debug("resolver_url_shopee: padrão não encontrado em %s", final_url)
        return None, None

    # Grupos 1+2 → /product/shopId/itemId  |  Grupos 3+4 → -i.shopId.itemId  |  Grupos 5+6 → /{user}/shopId/itemId
    shop_id = m.group(1) or m.group(3) or m.group(5)
    item_id = m.group(2) or m.group(4) or m.group(6)
    return item_id, shop_id


async def buscar_produto_por_item_id(item_id: str, shop_id: str) -> dict | None:
    """
    Busca um produto específico na API de afiliados Shopee usando itemId + shopId.

    Retorna o node normalizado (mesmo formato de normalizar_produto) ou None.
    """
    service = ShopeeService()
    try:
        query = _PRODUCT_BY_ITEM_QUERY % (item_id, shop_id)
        try:
            data = await service._graphql(query)
            nodes = data.get("data", {}).get("productOfferV2", {}).get("nodes", [])
        except Exception:
            # API pode não suportar filtro por itemId — tenta sem shopId
            query_sem_shop = _PRODUCT_BY_ITEM_QUERY % (item_id, "")
            try:
                data = await service._graphql(query_sem_shop)
                nodes = data.get("data", {}).get("productOfferV2", {}).get("nodes", [])
            except Exception as exc2:
                logger.warning("buscar_produto_por_item_id: API falhou para %s: %s", item_id, exc2)
                return None

        for node in nodes:
            if str(node.get("itemId", "")) == str(item_id):
                return normalizar_produto(node)
        # Retorna o primeiro se não achou o exato (pode ter retornado outros)
        if nodes:
            return normalizar_produto(nodes[0])
        return None
    finally:
        await service.close()


# ── generateShortLink — converte URL Shopee em link afiliado curto ────────────

_GENERATE_SHORT_LINK_MUTATION = """
mutation {
  generateShortLink(input: {originUrl: "%s"}) {
    shortLink
    longLink
  }
}"""


async def gerar_link_curto_graphql(
    origin_url: str,
    app_id: str,
    secret_key: str,
) -> str | None:
    """
    Converte uma URL Shopee (produto, categoria, cupom, etc.) em link afiliado
    curto usando o `generateShortLink` GraphQL mutation com as credenciais
    fornecidas (do cliente afiliado).

    Args:
        origin_url: URL Shopee original (produto, cupom ou qualquer página)
        app_id: App ID do afiliado Shopee
        secret_key: Secret Key do afiliado Shopee

    Returns:
        URL curta de afiliado ou None se a chamada falhar
    """
    query = _GENERATE_SHORT_LINK_MUTATION % origin_url.replace('"', '\\"')
    payload = {"query": query}
    payload_str = json.dumps(payload, separators=(",", ":"))

    ts = int(time.time())
    factor = f"{app_id}{ts}{payload_str}{secret_key}"
    sign = hashlib.sha256(factor.encode("utf-8")).hexdigest()
    headers = {
        "Authorization": f"SHA256 Credential={app_id}, Timestamp={ts}, Signature={sign}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                _GRAPHQL_URL, content=payload_str, headers=headers
            )
            response.raise_for_status()
            data = response.json()

        if "errors" in data:
            logger.warning(
                "gerar_link_curto_graphql: erro GraphQL %s para %s", data["errors"], origin_url
            )
            return None

        short_link = (
            data.get("data", {})
            .get("generateShortLink", {})
            .get("shortLink")
        )
        return short_link or None
    except Exception as exc:
        logger.warning(
            "gerar_link_curto_graphql: falha ao gerar link curto para %s: %s",
            origin_url,
            exc,
        )
        return None

