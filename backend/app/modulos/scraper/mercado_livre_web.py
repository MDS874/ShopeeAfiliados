"""
Módulo: modulos/scraper/mercado_livre_web.py
Responsabilidade: Web scraper de ofertas do Mercado Livre (fallback).

Quando a API oficial retorna 403 (PolicyAgent), este módulo
coleta ofertas diretamente das páginas web do Mercado Livre,
extraindo dados estruturados de JSON-LD e elementos HTML.

Fluxo:
  1. Buscar HTML de lista.mercadolivre.com.br/{query}
     ou www.mercadolivre.com.br/ofertas
  2. Extrair produtos do JSON-LD (@graph → Product)
  3. Extrair URLs dos produtos (/p/MLB...) do HTML
  4. Casar JSON-LD com URLs por título
  5. Normalizar para o schema da tabela 'ofertas'
"""
import asyncio
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.scraper.mercado_livre_web")

# Headers para simular navegador real
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
}

# Queries padrão para buscar ofertas em categorias populares
QUERIES_PADRAO = [
    "celular smartphone",
    "notebook",
    "fone de ouvido bluetooth",
    "smart tv",
    "tablet",
    "aspirador robo",
    "air fryer",
    "smartwatch",
]

# Desconto mínimo para considerar (%)
DESCONTO_MINIMO_PCT = 10


class ScraperMercadoLivreWeb:
    """
    Web scraper para o Mercado Livre.
    Extrai produtos das páginas de busca/ofertas sem depender da API oficial.
    """

    def __init__(self) -> None:
        self._cliente: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "ScraperMercadoLivreWeb":
        self._cliente = httpx.AsyncClient(
            timeout=30.0,
            headers=_BROWSER_HEADERS,
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *args) -> None:
        if self._cliente:
            await self._cliente.aclose()

    # ── Busca por query ───────────────────────────────────────────────────────

    async def _buscar_html(self, url: str) -> str:
        """Faz GET na URL e retorna o HTML."""
        assert self._cliente
        resp = await self._cliente.get(url)
        resp.raise_for_status()
        html = resp.text
        logger.info(
            "HTML recebido",
            extra={
                "url": url,
                "status": resp.status_code,
                "tamanho": len(html),
                "tem_json_ld": "application/ld+json" in html,
                "tem_poly_card": "poly-card" in html,
                "content_encoding": resp.headers.get("content-encoding", "none"),
            },
        )
        return html

    async def _buscar_query(self, query: str, limite: int = 50) -> list[dict]:
        """
        Busca produtos por query no Mercado Livre e retorna lista normalizada.
        """
        # URL de busca do ML
        query_encoded = query.replace(" ", "-")
        url = f"https://lista.mercadolivre.com.br/{query_encoded}"
        logger.info("Buscando ML web", extra={"url": url})

        try:
            html = await self._buscar_html(url)
        except Exception as exc:
            logger.warning("Erro ao buscar ML web", extra={"query": query, "erro": str(exc)})
            return []

        return self._extrair_produtos(html, limite)

    async def _buscar_ofertas(self, limite: int = 50) -> list[dict]:
        """Busca a página de ofertas do dia."""
        url = "https://www.mercadolivre.com.br/ofertas"
        logger.info("Buscando ML ofertas do dia")

        try:
            html = await self._buscar_html(url)
        except Exception as exc:
            logger.warning("Erro ao buscar ofertas ML", extra={"erro": str(exc)})
            return []

        return self._extrair_produtos(html, limite)

    # ── Extração de dados ─────────────────────────────────────────────────────

    def _extrair_produtos(self, html: str, limite: int) -> list[dict]:
        """
        Extrai produtos do HTML combinando:
        - JSON-LD com dados estruturados (nome, preço, imagem, rating)
        - Links de produto (/p/MLB...) para URLs
        """
        import json as json_mod

        # 1. Extrair produtos do JSON-LD
        json_ld_products = self._extrair_json_ld(html, json_mod)

        # 2. Extrair URLs de produtos
        url_map = self._extrair_urls_produtos(html)

        # 3. Extrair preço original do HTML (às vezes disponível no poly-card)
        precos_originais = self._extrair_precos_originais(html)

        # 4. Combinar dados
        ofertas = []
        for produto in json_ld_products[:limite]:
            nome = produto.get("name", "")
            oferta = self._normalizar_produto_web(
                produto,
                url_map.get(self._normalizar_titulo(nome)),
                precos_originais.get(self._normalizar_titulo(nome)),
            )
            if oferta:
                ofertas.append(oferta)

        return ofertas

    def _extrair_json_ld(self, html: str, json_mod) -> list[dict]:
        """Extrai produtos do JSON-LD embedded no HTML."""
        pattern = r'<script[^>]*type="application/ld\+json"[^>]*>(.+?)</script>'
        matches = re.findall(pattern, html, re.S)
        products = []

        for ld_text in matches:
            try:
                data = json_mod.loads(ld_text)
            except Exception:
                continue

            if isinstance(data, dict) and "@graph" in data:
                for item in data["@graph"]:
                    if item.get("@type") == "Product":
                        products.append(item)

        logger.info("JSON-LD: %d produtos encontrados", len(products))
        return products

    def _extrair_urls_produtos(self, html: str) -> dict[str, str]:
        """
        Extrai URLs de produtos do HTML.
        Retorna dict: titulo_normalizado → url
        """
        # Links com /p/MLB... são produto
        links = re.findall(
            r'href="(https://www\.mercadolivre\.com\.br/[^"]*?/p/MLB\d+[^"]*)"',
            html,
        )
        # Deduplica mantendo ordem
        seen = set()
        unique_links = []
        for link in links:
            # Limpa &amp; e fragmentos
            clean = link.split("#")[0].replace("&amp;", "&")
            if clean not in seen:
                seen.add(clean)
                unique_links.append(clean)

        # Mapeia por slug (parte legível da URL)
        url_map: dict[str, str] = {}
        for url in unique_links:
            # Extrai o slug: /samsung-galaxy-a06-5g.../p/MLB...
            m = re.match(
                r"https://www\.mercadolivre\.com\.br/([^/]+)/p/MLB",
                url,
            )
            if m:
                slug = m.group(1).lower().replace("-", " ")
                url_map[slug] = url

        logger.debug("URLs de produtos extraídas: %d", len(url_map))
        return url_map

    def _extrair_precos_originais(self, html: str) -> dict[str, float]:
        """
        Tenta extrair preços originais (riscados) do HTML.
        Retorna dict: titulo_normalizado → preco_original
        """
        # Padrão: <s class="...price...">R$ X.XXX</s> ou similar
        # Isso é complexo no HTML do ML, retornamos vazio por enquanto
        # Futuramente pode ser melhorado com BeautifulSoup
        return {}

    @staticmethod
    def _normalizar_titulo(titulo: str) -> str:
        """Normaliza título para matching entre JSON-LD e URLs."""
        # Remove caracteres especiais, lowercase, múltiplos espaços → 1
        resultado = re.sub(r"[^a-záàâãéèêíïóôõúüç0-9\s]", "", titulo.lower())
        resultado = re.sub(r"\s+", " ", resultado).strip()
        return resultado

    def _normalizar_produto_web(
        self,
        json_ld: dict,
        url_produto: Optional[str],
        preco_original: Optional[float],
    ) -> Optional[dict]:
        """
        Normaliza um produto do JSON-LD para o schema da tabela 'ofertas'.
        """
        nome = json_ld.get("name", "")
        offers = json_ld.get("offers", {})
        preco_atual = offers.get("price")
        image = json_ld.get("image")
        rating_data = json_ld.get("aggregateRating", {})

        if not nome or not preco_atual:
            return None

        preco_atual = float(preco_atual)

        # Se não temos URL do produto, construir uma genérica
        if not url_produto:
            url_produto = self._construir_url_busca(nome)

        # Extrair MLB ID da URL se possível
        item_id = None
        if url_produto:
            m = re.search(r"/p/(MLB\d+)", url_produto)
            if m:
                item_id = m.group(1)

        if not item_id:
            # Gerar um ID baseado no nome (para upsert)
            import hashlib
            item_id = "MLBW" + hashlib.md5(nome.encode()).hexdigest()[:10]

        # Calcular desconto
        percentual = None
        if preco_original and preco_original > preco_atual:
            percentual = (preco_original - preco_atual) / preco_original * 100

        # Rating
        nota_media = None
        if rating_data.get("ratingValue"):
            try:
                nota_media = float(rating_data["ratingValue"])
            except (ValueError, TypeError):
                pass

        qtd_avaliacoes = None
        if rating_data.get("reviewCount"):
            try:
                qtd_avaliacoes = int(rating_data["reviewCount"])
            except (ValueError, TypeError):
                pass

        return {
            "marketplace": "ml",
            "id_produto_externo": str(item_id),
            "titulo": str(nome)[:500],
            "descricao": None,
            "categorias": ["web-scraping"],
            "preco_atual": round(preco_atual, 2),
            "preco_original": round(preco_original, 2) if preco_original else None,
            "percentual_desconto": round(percentual, 2) if percentual else None,
            "nota_media": round(nota_media, 2) if nota_media else None,
            "quantidade_avaliacoes": qtd_avaliacoes,
            "quantidade_vendas": None,
            "url_produto": url_produto,
            "url_imagem": image,
            "capturado_em": datetime.now(timezone.utc),
            "valido_ate": datetime.now(timezone.utc) + timedelta(hours=24),
        }

    @staticmethod
    def _construir_url_busca(nome: str) -> str:
        """Constrói URL de busca do ML a partir do nome do produto."""
        slug = re.sub(r"[^a-záàâãéèêíïóôõúüç0-9\s]", "", nome.lower())
        slug = re.sub(r"\s+", "-", slug.strip())
        return f"https://lista.mercadolivre.com.br/{slug}"

    # ── Coleta principal ──────────────────────────────────────────────────────

    async def scraper_ofertas(
        self,
        queries: Optional[list[str]] = None,
        limite: int = 20,
        incluir_ofertas_dia: bool = True,
    ) -> list[dict]:
        """
        Coleta ofertas do Mercado Livre via web scraping.

        Args:
            queries: Lista de termos de busca. None = usa QUERIES_PADRAO.
            limite: Máximo de ofertas por query.
            incluir_ofertas_dia: Se True, também busca a página de ofertas do dia.

        Returns:
            Lista de dicts normalizados para upsert na tabela 'ofertas'.
        """
        assert self._cliente, "Use como context manager: async with ScraperMercadoLivreWeb() as s:"
        todas_ofertas: list[dict] = []
        ids_vistos: set[str] = set()

        # 1. Ofertas do dia
        if incluir_ofertas_dia:
            ofertas_dia = await self._buscar_ofertas(limite=limite)
            for oferta in ofertas_dia:
                oid = oferta["id_produto_externo"]
                if oid not in ids_vistos:
                    ids_vistos.add(oid)
                    todas_ofertas.append(oferta)
            logger.info("Ofertas do dia: %d produtos", len(ofertas_dia))
            await asyncio.sleep(1)  # Throttle

        # 2. Busca por queries
        qs = queries or QUERIES_PADRAO
        for query in qs:
            try:
                resultados = await self._buscar_query(query, limite=limite)
                novos = 0
                for oferta in resultados:
                    oid = oferta["id_produto_externo"]
                    if oid not in ids_vistos:
                        ids_vistos.add(oid)
                        todas_ofertas.append(oferta)
                        novos += 1
                logger.info(
                    "Busca ML web",
                    extra={"query": query, "resultados": len(resultados), "novos": novos},
                )
            except Exception as exc:
                logger.warning(
                    "Erro na busca ML web",
                    extra={"query": query, "erro": str(exc)},
                )
            await asyncio.sleep(1.5)  # Throttle entre queries

        logger.info(
            "Web scraping ML concluído",
            extra={"total_ofertas": len(todas_ofertas), "queries": len(qs)},
        )
        return todas_ofertas
