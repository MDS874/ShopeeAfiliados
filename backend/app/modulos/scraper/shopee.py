"""
Módulo: modulos/scraper/shopee.py
Responsabilidade: Scraper de ofertas da Shopee via Playwright.
Shopee não possui API pública oficial para afiliados no Brasil.
Abordagem: Playwright headless com anti-bot (delays, UA natural).
"""
import asyncio
import json
import random
from typing import Optional

from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.scraper.shopee")

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]
_DESCONTO_MINIMO_PCT = 10.0
_URL_FLASH_SALE = "https://shopee.com.br/flash_sale"
_URL_BUSCA = "https://shopee.com.br/search?keyword={keyword}&sortBy=price&order=asc"

_CATEGORIAS_PADRAO = [
    "eletrônicos",
    "celulares",
    "eletrodomésticos",
    "informática",
    "casa e decoração",
]


class ScraperShopee:
    """
    Scraper para Shopee via Playwright headless.
    Playwright é instanciado por chamada (stateless) para evitar leaks.
    """

    async def scraper_ofertas(
        self,
        categorias: Optional[list[str]] = None,
        limite: int = 50,
    ) -> list[dict]:
        """
        Captura ofertas com desconto da Shopee.
        Tenta flash-sale primeiro, fallback para busca por categoria.
        """
        termos = categorias or _CATEGORIAS_PADRAO
        resultados: list[dict] = []

        from playwright.async_api import async_playwright  # import lazy — evita erro de env sem chromium

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            contexto = await browser.new_context(
                user_agent=random.choice(_USER_AGENTS),
                viewport={"width": 1280, "height": 800},
                locale="pt-BR",
            )

            # Tenta flash sale
            try:
                itens = await self._raspar_flash_sale(contexto, limite)
                resultados.extend(itens)
            except Exception as exc:
                logger.warning("Flash sale indisponível, usando busca: %s", exc)

            # Complementa com busca por categoria se necessário
            for termo in termos:
                if len(resultados) >= limite:
                    break
                try:
                    itens = await self._raspar_busca(contexto, termo, limite - len(resultados))
                    resultados.extend(itens)
                except Exception as exc:
                    logger.warning("Erro na busca Shopee '%s': %s", termo, exc)
                await asyncio.sleep(random.uniform(2.0, 5.0))

            await browser.close()

        logger.info("ScraperShopee: %d ofertas coletadas", len(resultados))
        return resultados[:limite]

    async def _raspar_flash_sale(self, contexto, limite: int) -> list[dict]:
        """Raspa a página de flash sale da Shopee."""
        page = await contexto.new_page()
        try:
            await page.goto(_URL_FLASH_SALE, wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(random.uniform(1.5, 3.0))

            # Aguarda cards de produto
            await page.wait_for_selector("[data-sqe='item']", timeout=10000)

            items_raw = await page.evaluate("""() => {
                const cards = Array.from(document.querySelectorAll('[data-sqe="item"]'));
                return cards.slice(0, 30).map(card => {
                    const nameEl = card.querySelector('[class*="name"]') ||
                                   card.querySelector('[class*="title"]');
                    const priceEl = card.querySelector('[class*="price"]:not([class*="origin"])');
                    const origEl  = card.querySelector('[class*="origin"]');
                    const imgEl   = card.querySelector('img');
                    const linkEl  = card.querySelector('a');
                    return {
                        titulo:        nameEl ? nameEl.innerText.trim() : null,
                        preco_str:     priceEl ? priceEl.innerText.trim() : null,
                        original_str:  origEl  ? origEl.innerText.trim()  : null,
                        url_imagem:    imgEl   ? (imgEl.src || imgEl.dataset.src || '') : '',
                        url_produto:   linkEl  ? linkEl.href : '',
                    };
                });
            }""")

            resultados = []
            for raw in items_raw:
                oferta = self.normalizar_oferta(raw)
                if oferta:
                    resultados.append(oferta)
            return resultados
        finally:
            await page.close()

    async def _raspar_busca(self, contexto, keyword: str, limite: int) -> list[dict]:
        """Raspa a página de busca por keyword."""
        url = _URL_BUSCA.format(keyword=keyword.replace(" ", "+"))
        page = await contexto.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(random.uniform(1.5, 3.5))

            # Scroll leve para carregar mais itens
            await page.evaluate("window.scrollTo(0, 600)")
            await asyncio.sleep(random.uniform(0.5, 1.5))

            await page.wait_for_selector("[data-sqe='item']", timeout=10000)

            items_raw = await page.evaluate("""() => {
                const cards = Array.from(document.querySelectorAll('[data-sqe="item"]'));
                return cards.slice(0, 20).map(card => {
                    const nameEl  = card.querySelector('[data-sqe="name"]') ||
                                    card.querySelector('[class*="name"]');
                    const priceEl = card.querySelector('[class*="price--current"]') ||
                                    card.querySelector('[class*="cheapest"]');
                    const origEl  = card.querySelector('[class*="price--before"]') ||
                                    card.querySelector('[class*="origin"]');
                    const imgEl   = card.querySelector('img');
                    const linkEl  = card.querySelector('a');
                    return {
                        titulo:       nameEl  ? nameEl.innerText.trim() : null,
                        preco_str:    priceEl ? priceEl.innerText.trim() : null,
                        original_str: origEl  ? origEl.innerText.trim() : null,
                        url_imagem:   imgEl   ? (imgEl.src || imgEl.dataset.src || '') : '',
                        url_produto:  linkEl  ? linkEl.href : '',
                    };
                });
            }""")

            resultados = []
            for raw in items_raw:
                oferta = self.normalizar_oferta(raw)
                if oferta:
                    resultados.append(oferta)
                    if len(resultados) >= limite:
                        break
            return resultados
        finally:
            await page.close()

    @staticmethod
    def _parse_preco(texto: Optional[str]) -> Optional[float]:
        """Converte 'R$ 1.234,56' → 1234.56, ou None."""
        if not texto:
            return None
        limpo = texto.replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".").strip()
        try:
            return float(limpo)
        except ValueError:
            return None

    def normalizar_oferta(self, item_shopee: dict) -> Optional[dict]:
        """
        Normaliza dados scraped para o schema interno de 'ofertas'.
        Retorna None se dados insuficientes ou desconto abaixo do mínimo.
        """
        titulo = item_shopee.get("titulo")
        if not titulo:
            return None

        preco_atual = self._parse_preco(item_shopee.get("preco_str"))
        if not preco_atual or preco_atual <= 0:
            return None

        preco_original = self._parse_preco(item_shopee.get("original_str"))
        if preco_original and preco_original > preco_atual:
            desconto_pct = round((1 - preco_atual / preco_original) * 100, 1)
        else:
            preco_original = preco_atual
            desconto_pct = 0.0

        if desconto_pct < _DESCONTO_MINIMO_PCT:
            return None

        url_produto = item_shopee.get("url_produto", "")

        return {
            "titulo": titulo,
            "descricao": f"Oferta Shopee — {titulo[:80]}",
            "preco_original": preco_original,
            "preco_atual": preco_atual,
            "desconto_percentual": desconto_pct,
            "url_produto": url_produto,
            "url_imagem": item_shopee.get("url_imagem", ""),
            "marketplace": "shopee",
            "id_externo": url_produto.split("/")[-1] or titulo[:30],
        }
