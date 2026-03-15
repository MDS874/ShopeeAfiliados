"""
Scraper do Mercado Livre via API oficial (OAuth2).

Endpoints utilizados (todos públicos com token de usuário autenticado):
  - GET /highlights/MLB            → itens em destaque patrocinados pelo ML
  - GET /sites/MLB/search          → busca por categoria
  - GET /items/{id}                → detalhes do item (opcional)

Endpoints que NÃO usamos (são APIs de VENDEDOR, não de afiliado):
  - /seller-promotions/...         → gerenciar promoções do PRÓPRIO vendedor
  - /sites/MLB/search?discount=N   → parâmetro não disponível para todos os apps (403)
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

logger = logging.getLogger("scraper.mercado_livre_api")

ML_API_BASE = "https://api.mercadolibre.com"

CATEGORIAS_PADRAO = [
    "MLB1051",  # Celulares e Telefones
    "MLB1648",  # Computadores e Periféricos
    "MLB3697",  # TV e Vídeo
    "MLB1246",  # Eletrodomésticos
    "MLB1574",  # Esportes e Fitness
    "MLB1132",  # Moda e Vestuário
    "MLB1144",  # Beleza e Cuidado Pessoal
    "MLB1000",  # Eletrônicos (geral)
]

DESCONTO_MINIMO_PCT = 5  # filtro aplicado localmente via original_price


class ScraperMercadoLivreAPI:
    """Coleta ofertas via API oficial do ML usando OAuth2."""

    def __init__(self, access_token: str) -> None:
        self.access_token = access_token
        self._cliente: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "ScraperMercadoLivreAPI":
        self._cliente = httpx.AsyncClient(
            base_url=ML_API_BASE,
            timeout=30.0,
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "User-Agent": "AfiliadoIA-Scraper/1.0",
            },
        )
        return self

    async def __aexit__(self, *args) -> None:
        if self._cliente:
            await self._cliente.aclose()

    # ── Highlights — itens em destaque patrocinados pelo ML ──────────────────

    async def _buscar_highlights(self, limite: int) -> list[dict]:
        """
        GET /highlights/MLB
        Retorna os itens que o próprio ML promove na home e campanhas.
        Esta é a fonte correta de 'ofertas' para afiliados — sem precisar de
        PROMOTION_ID de vendedor específico.
        """
        assert self._cliente
        try:
            resp = await self._cliente.get(
                "/highlights/MLB",
                params={"limit": min(limite, 50)},
            )
            resp.raise_for_status()
            data = resp.json()
            # A resposta pode vir em {"content": [...]} ou {"results": [...]}
            itens = data.get("content") or data.get("results") or []
            logger.info("Highlights ML: %s itens", len(itens))
            return itens
        except httpx.HTTPStatusError as exc:
            logger.warning("Highlights ML erro HTTP status=%s body=%s",
                           exc.response.status_code, exc.response.text[:300])
            return []
        except httpx.RequestError as exc:
            logger.warning("Highlights ML erro de rede: %s", exc)
            return []

    # ── Busca por categoria ───────────────────────────────────────────────────

    async def _buscar_categoria(self, categoria_id: str, limite: int) -> list[dict]:
        """
        GET /sites/MLB/search?category=...&sort=relevance
        Busca pública — sem parâmetro &discount= que causa 403.
        O filtro de desconto mínimo é aplicado localmente via original_price.
        """
        assert self._cliente
        try:
            resp = await self._cliente.get(
                "/sites/MLB/search",
                params={
                    "category": categoria_id,
                    "sort": "relevance",
                    "limit": min(limite, 50),
                },
            )
            resp.raise_for_status()
            resultados = resp.json().get("results", [])
            logger.info("Busca categoria=%s resultados=%s", categoria_id, len(resultados))
            return resultados
        except httpx.HTTPStatusError as exc:
            logger.warning("Busca categoria=%s erro HTTP status=%s body=%s",
                           categoria_id, exc.response.status_code, exc.response.text[:300])
            return []
        except httpx.RequestError as exc:
            logger.warning("Busca categoria=%s erro de rede: %s", categoria_id, exc)
            return []

    # ── Normalização ─────────────────────────────────────────────────────────

    def _normalizar(self, item: dict) -> Optional[dict]:
        """Normaliza item da API para o schema da tabela ofertas."""
        item_id = item.get("id")
        titulo = item.get("title")
        preco_atual = item.get("price")
        url_produto = item.get("permalink")

        if not all([item_id, titulo, preco_atual, url_produto]):
            return None

        preco_original = item.get("original_price")
        percentual = None
        if preco_original and float(preco_original) > float(preco_atual):
            percentual = (float(preco_original) - float(preco_atual)) / float(preco_original) * 100
            if percentual < DESCONTO_MINIMO_PCT:
                return None  # desconto abaixo do mínimo, descarta
        # Sem original_price = aceita mesmo assim (highlight pode não ter o campo)

        cat = item.get("category_id")
        categorias = [cat] if cat else ["outros"]

        # Thumbnail já vem no resultado de busca — sem chamada extra por item
        url_imagem = item.get("thumbnail")
        if url_imagem:
            url_imagem = url_imagem.replace("-I.jpg", "-F.jpg")

        return {
            "marketplace": "ml",
            "id_produto_externo": str(item_id),
            "titulo": str(titulo)[:500],
            "descricao": None,
            "categorias": categorias,
            "preco_atual": round(float(preco_atual), 2),
            "preco_original": round(float(preco_original), 2) if preco_original else None,
            "percentual_desconto": round(percentual, 2) if percentual else None,
            "nota_media": None,
            "quantidade_avaliacoes": None,
            "quantidade_vendas": item.get("sold_quantity"),
            "url_produto": str(url_produto),
            "url_imagem": url_imagem,
            "capturado_em": datetime.now(timezone.utc).isoformat(),
            "valido_ate": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
        }

    # ── Coleta principal ──────────────────────────────────────────────────────

    async def scraper_ofertas(
        self,
        categorias: Optional[list[str]] = None,
        limite: int = 50,
    ) -> list[dict]:
        assert self._cliente
        ofertas: list[dict] = []
        ids_vistos: set[str] = set()

        # 1. Highlights — melhor fonte de ofertas reais promovidas pelo ML
        highlights = await self._buscar_highlights(limite)
        for item in highlights:
            norm = self._normalizar(item)
            if norm and norm["id_produto_externo"] not in ids_vistos:
                ids_vistos.add(norm["id_produto_externo"])
                ofertas.append(norm)
        logger.info("Após highlights: %s ofertas", len(ofertas))

        # 2. Busca por categorias — complementa com itens com desconto
        cats = categorias or CATEGORIAS_PADRAO
        for cat_id in cats:
            itens = await self._buscar_categoria(cat_id, limite)
            for item in itens:
                norm = self._normalizar(item)
                if norm and norm["id_produto_externo"] not in ids_vistos:
                    ids_vistos.add(norm["id_produto_externo"])
                    ofertas.append(norm)
            await asyncio.sleep(0.2)  # respeita rate-limit ML

        logger.info("API ML coleta concluída total=%s (desconto mínimo=%s%%)",
                    len(ofertas), DESCONTO_MINIMO_PCT)
        return ofertas
