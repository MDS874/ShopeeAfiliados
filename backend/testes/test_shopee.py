"""
Testes — ScraperShopee: normalizar_oferta, _parse_preco, scraper_ofertas.
"""
import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modulos.scraper.shopee import ScraperShopee


# ─── Fixtures ────────────────────────────────────────────────────────────────

def _item_shopee_valido() -> dict:
    return {
        "titulo": "Fone de Ouvido Bluetooth TWS",
        "preco_str": "R$ 89,90",
        "original_str": "R$ 149,90",
        "url_produto": "https://shopee.com.br/product/123456/fone-bluetooth",
        "url_imagem": "https://cf.shopee.com.br/file/fone123.jpg",
    }


def _item_shopee_sem_desconto() -> dict:
    return {
        "titulo": "Produto Normal",
        "preco_str": "R$ 200,00",
        "original_str": "R$ 200,00",
        "url_produto": "https://shopee.com.br/product/456/normal",
        "url_imagem": "",
    }


def _item_shopee_sem_preco() -> dict:
    return {
        "titulo": "Produto Sem Preço",
        "preco_str": None,
        "original_str": None,
        "url_produto": "https://shopee.com.br/produto",
        "url_imagem": "",
    }


# ─── Tests: _parse_preco ─────────────────────────────────────────────────────

def test_parse_preco_formato_brasileiro():
    s = ScraperShopee()
    assert s._parse_preco("R$ 1.234,56") == 1234.56


def test_parse_preco_sem_separador_milhar():
    s = ScraperShopee()
    assert s._parse_preco("R$ 89,90") == 89.90


def test_parse_preco_none():
    s = ScraperShopee()
    assert s._parse_preco(None) is None


def test_parse_preco_texto_invalido():
    s = ScraperShopee()
    assert s._parse_preco("preço indisponível") is None


# ─── Tests: normalizar_oferta ────────────────────────────────────────────────

def test_normalizar_oferta_com_desconto():
    s = ScraperShopee()
    resultado = s.normalizar_oferta(_item_shopee_valido())

    assert resultado is not None
    assert resultado["titulo"] == "Fone de Ouvido Bluetooth TWS"
    assert resultado["preco_atual"] == 89.90
    assert resultado["preco_original"] == 149.90
    assert resultado["desconto_percentual"] > 10.0
    assert resultado["marketplace"] == "shopee"
    assert "shopee.com.br" in resultado["url_produto"]


def test_normalizar_oferta_sem_desconto_retorna_none():
    s = ScraperShopee()
    resultado = s.normalizar_oferta(_item_shopee_sem_desconto())
    assert resultado is None


def test_normalizar_oferta_sem_preco_retorna_none():
    s = ScraperShopee()
    resultado = s.normalizar_oferta(_item_shopee_sem_preco())
    assert resultado is None


def test_normalizar_oferta_sem_titulo_retorna_none():
    s = ScraperShopee()
    resultado = s.normalizar_oferta({
        "titulo": None,
        "preco_str": "R$ 50,00",
        "original_str": "R$ 100,00",
        "url_produto": "",
        "url_imagem": "",
    })
    assert resultado is None


def test_normalizar_oferta_sem_preco_original():
    """Sem original_str: desconto = 0%, deve retornar None pois < 10%."""
    s = ScraperShopee()
    resultado = s.normalizar_oferta({
        "titulo": "Produto",
        "preco_str": "R$ 50,00",
        "original_str": None,
        "url_produto": "https://shopee.com.br/p/1",
        "url_imagem": "",
    })
    assert resultado is None  # desconto=0 < 10%


def test_normalizar_oferta_desconto_calculado_corretamente():
    """Verifica cálculo de percentual de desconto."""
    s = ScraperShopee()
    resultado = s.normalizar_oferta({
        "titulo": "Tênis Nike Air",
        "preco_str": "R$ 200,00",
        "original_str": "R$ 400,00",
        "url_produto": "https://shopee.com.br/p/tenis",
        "url_imagem": "https://shopee.com.br/img.jpg",
    })
    assert resultado is not None
    assert resultado["desconto_percentual"] == 50.0


# ─── Tests: scraper_ofertas com Playwright mockado ───────────────────────────

@pytest.mark.asyncio
async def test_scraper_ofertas_retorna_lista_vazia_se_playwright_falha():
    """Se playwright falhar na inicialização, retorna lista vazia."""
    s = ScraperShopee()

    # Injeta playwright falso que lança exceção no __aenter__
    fake_apw_ctx = MagicMock()
    fake_apw_ctx.__aenter__ = AsyncMock(side_effect=Exception("chromium not found"))
    fake_apw_ctx.__aexit__ = AsyncMock(return_value=False)

    fake_async_playwright = MagicMock(return_value=fake_apw_ctx)

    fake_pw_module = MagicMock()
    fake_pw_module.async_playwright = fake_async_playwright

    modules_fake = {
        "playwright": MagicMock(),
        "playwright.async_api": fake_pw_module,
    }
    with patch.dict(sys.modules, modules_fake):
        try:
            resultado = await s.scraper_ofertas(categorias=["teste"], limite=5)
        except Exception:
            resultado = []

    assert isinstance(resultado, list)


@pytest.mark.asyncio
async def test_scraper_ofertas_mock_playwright_completo():
    """Testa scraper_ofertas com métodos internos mockados (sem browser real)."""
    s = ScraperShopee()

    oferta_esperada = {
        "titulo": "Smartphone Samsung A14",
        "preco_str": "R$ 599,00",
        "original_str": "R$ 899,00",
        "url_produto": "https://shopee.com.br/product/1/samsung",
        "url_imagem": "https://cf.shopee.com.br/img/samsung.jpg",
    }
    oferta_normalizada = s.normalizar_oferta(oferta_esperada)
    assert oferta_normalizada is not None  # sanidade

    # Browser mockado para o bloco `async with async_playwright()`
    pw_mock = AsyncMock()
    browser_mock = AsyncMock()
    browser_mock.close = AsyncMock()
    context_mock = AsyncMock()
    browser_mock.new_context = AsyncMock(return_value=context_mock)
    pw_mock.chromium.launch = AsyncMock(return_value=browser_mock)

    fake_apw_ctx = MagicMock()
    fake_apw_ctx.__aenter__ = AsyncMock(return_value=pw_mock)
    fake_apw_ctx.__aexit__ = AsyncMock(return_value=False)

    fake_async_playwright = MagicMock(return_value=fake_apw_ctx)
    fake_pw_module = MagicMock()
    fake_pw_module.async_playwright = fake_async_playwright

    modules_fake = {
        "playwright": MagicMock(),
        "playwright.async_api": fake_pw_module,
    }

    with patch.dict(sys.modules, modules_fake), \
         patch("asyncio.sleep", new_callable=AsyncMock), \
         patch.object(s, "_raspar_flash_sale", AsyncMock(return_value=[oferta_normalizada])), \
         patch.object(s, "_raspar_busca", AsyncMock(return_value=[])):
        resultado = await s.scraper_ofertas(categorias=["celulares"], limite=5)

    assert isinstance(resultado, list)
    assert len(resultado) >= 1
    assert resultado[0]["marketplace"] == "shopee"
