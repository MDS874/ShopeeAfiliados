"""
Scraper do Mercado Livre via API oficial (OAuth2).
Adaptado do backend para rodar no microserviço Oracle.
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
    "MLB1000",  # Eletrônicos (geral)
    "MLB1246",  # Eletrodomésticos
    "MLB1574",  # Esportes e Fitness
    "MLB1132",  # Moda e Vestuário
    "MLB1144",  # Beleza e Cuidado Pessoal
]

DESCONTO_MINIMO_PCT = 10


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

    async def _buscar_categoria(self, categoria_id: str, limite: int) -> list[dict]:
        assert self._cliente
        try:
            resp = await self._cliente.get(
                "/sites/MLB/search",
                params={
                    "category": categoria_id,
                    "sort": "relevance",
                    "discount": DESCONTO_MINIMO_PCT,
                    "limit": min(limite, 50),
                },
            )
            resp.raise_for_status()
            return resp.json().get("results", [])
        except httpx.HTTPStatusError as exc:
            logger.warning("Erro HTTP categoria=%s status=%s", categoria_id, exc.response.status_code)
            return []
        except httpx.RequestError as exc:
            logger.warning("Erro de rede categoria=%s erro=%s", categoria_id, exc)
            return []

    async def _enriquecer_item(self, item_id: str) -> Optional[dict]:
        assert self._cliente
        try:
            resp = await self._cliente.get(f"/items/{item_id}")
            resp.raise_for_status()
            return resp.json()
        except Exception:
            return None

    def _normalizar(self, item: dict, detalhe: Optional[dict]) -> Optional[dict]:
        d = detalhe or item
        item_id = item.get("id")
        titulo = item.get("title")
        preco_atual = item.get("price") or d.get("price")
        url_produto = item.get("permalink") or d.get("permalink")

        if not all([item_id, titulo, preco_atual, url_produto]):
            return None

        preco_original = item.get("original_price") or d.get("original_price")
        percentual = None
        if preco_original and float(preco_original) > 0:
            percentual = (float(preco_original) - float(preco_atual)) / float(preco_original) * 100
            if percentual < DESCONTO_MINIMO_PCT:
                return None

        cat = d.get("category_id") or item.get("category_id")
        categorias = [cat] if cat else ["outros"]

        url_imagem = None
        imgs = d.get("pictures", [])
        if imgs:
            url_imagem = imgs[0].get("secure_url") or imgs[0].get("url")
        elif item.get("thumbnail"):
            url_imagem = item["thumbnail"].replace("-I.jpg", "-F.jpg")

        reviews = d.get("reviews", {})
        nota_media = reviews.get("rating_average") if reviews else None
        qtd_avaliacoes = reviews.get("total") if reviews else None

        return {
            "marketplace": "ml",
            "id_produto_externo": str(item_id),
            "titulo": str(titulo)[:500],
            "descricao": None,
            "categorias": categorias,
            "preco_atual": round(float(preco_atual), 2),
            "preco_original": round(float(preco_original), 2) if preco_original else None,
            "percentual_desconto": round(percentual, 2) if percentual else None,
            "nota_media": round(float(nota_media), 2) if nota_media else None,
            "quantidade_avaliacoes": int(qtd_avaliacoes) if qtd_avaliacoes else None,
            "quantidade_vendas": d.get("sold_quantity"),
            "url_produto": str(url_produto),
            "url_imagem": url_imagem,
            "capturado_em": datetime.now(timezone.utc).isoformat(),
            "valido_ate": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
        }

    async def scraper_ofertas(
        self,
        categorias: Optional[list[str]] = None,
        limite: int = 50,
    ) -> list[dict]:
        assert self._cliente
        cats = categorias or CATEGORIAS_PADRAO
        ofertas: list[dict] = []

        for cat_id in cats:
            itens = await self._buscar_categoria(cat_id, limite)
            logger.info("API ML categoria=%s itens=%s", cat_id, len(itens))

            for i in range(0, len(itens), 5):
                lote = itens[i:i + 5]
                detalhes = await asyncio.gather(
                    *[self._enriquecer_item(item["id"]) for item in lote],
                    return_exceptions=True,
                )
                for item, det in zip(lote, detalhes):
                    if isinstance(det, Exception):
                        det = None
                    norm = self._normalizar(item, det)
                    if norm:
                        ofertas.append(norm)
                await asyncio.sleep(0.2)  # respeita rate-limit

        logger.info("API ML concluída total=%s", len(ofertas))
        return ofertas
