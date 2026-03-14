"""
Testes — ScraperAmazon: AWS Sig V4, normalizar_oferta, scraper_ofertas.
"""
import asyncio
import hashlib
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modulos.scraper.amazon import (
    ScraperAmazon,
    _build_auth_headers,
    _get_signature_key,
    _sign,
)


# ─── Fixtures ────────────────────────────────────────────────────────────────

def _item_amazon_com_desconto(asin: str = "B0CV5BPQWJ") -> dict:
    """Item válido com desconto >= 10%."""
    return {
        "ASIN": asin,
        "DetailPageURL": f"https://www.amazon.com.br/dp/{asin}",
        "ItemInfo": {"Title": {"DisplayValue": "Fone Bluetooth Sony WH-1000XM5"}},
        "Images": {
            "Primary": {
                "Medium": {"URL": f"https://images-na.ssl-images-amazon.com/{asin}.jpg"}
            }
        },
        "Offers": {
            "Listings": [
                {
                    "Price": {"Amount": 1299.90, "Currency": "BRL"},
                    "SavingBasis": {"Amount": 1699.90, "Currency": "BRL"},
                }
            ]
        },
    }


def _item_amazon_sem_desconto(asin: str = "B0TEST001") -> dict:
    """Item sem desconto (preco_atual == preco_original)."""
    return {
        "ASIN": asin,
        "DetailPageURL": f"https://www.amazon.com.br/dp/{asin}",
        "ItemInfo": {"Title": {"DisplayValue": "Produto Sem Desconto"}},
        "Images": {"Primary": {"Medium": {"URL": f"https://img.amazon.com/{asin}.jpg"}}},
        "Offers": {
            "Listings": [
                {
                    "Price": {"Amount": 500.0, "Currency": "BRL"},
                    "SavingBasis": {"Amount": 500.0, "Currency": "BRL"},
                }
            ]
        },
    }


def _item_sem_preco() -> dict:
    return {
        "ASIN": "B0NOPRICE",
        "DetailPageURL": "https://www.amazon.com.br/dp/B0NOPRICE",
        "ItemInfo": {"Title": {"DisplayValue": "Sem Preço"}},
        "Images": {"Primary": {"Medium": {"URL": ""}}},
        "Offers": {"Listings": []},
    }


# ─── Tests: funções de assinatura ────────────────────────────────────────────

def test_sign_retorna_bytes():
    resultado = _sign(b"chave_secreta", "mensagem_de_teste")
    assert isinstance(resultado, bytes)
    assert len(resultado) == 32  # HMAC-SHA256 = 32 bytes


def test_get_signature_key_deterministica():
    """Mesma chave + data → mesmo resultado."""
    k1 = _get_signature_key("minha_chave_secreta", "20240101")
    k2 = _get_signature_key("minha_chave_secreta", "20240101")
    assert k1 == k2


def test_get_signature_key_difere_por_data():
    k1 = _get_signature_key("chave", "20240101")
    k2 = _get_signature_key("chave", "20240102")
    assert k1 != k2


def test_build_auth_headers_campos_presentes():
    headers = _build_auth_headers(
        access_key="AKIATEST",
        secret_key="secrettest",
        payload_str='{"test": "payload"}',
        amz_target="com.amazon.paapi5.v1.ProductAdvertisingAPIv1.SearchItems",
    )
    assert "Authorization" in headers
    assert headers["Authorization"].startswith("AWS4-HMAC-SHA256")
    assert "X-Amz-Date" in headers
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert "AKIATEST" in headers["Authorization"]


# ─── Tests: normalizar_oferta ────────────────────────────────────────────────

def test_normalizar_oferta_com_desconto():
    """Item com desconto ≥ 10% deve ser normalizado corretamente."""
    scraper = ScraperAmazon("key", "secret", "tag-20")
    resultado = scraper.normalizar_oferta(_item_amazon_com_desconto())

    assert resultado is not None
    assert resultado["titulo"] == "Fone Bluetooth Sony WH-1000XM5"
    assert resultado["preco_atual"] == 1299.90
    assert resultado["preco_original"] == 1699.90
    assert resultado["desconto_percentual"] > 10.0
    assert resultado["marketplace"] == "amazon"
    assert resultado["id_externo"] == "B0CV5BPQWJ"
    assert "amazon.com.br" in resultado["url_produto"]


def test_normalizar_oferta_sem_desconto_retorna_none():
    """Desconto < 10% → None."""
    scraper = ScraperAmazon("key", "secret", "tag-20")
    resultado = scraper.normalizar_oferta(_item_amazon_sem_desconto())
    assert resultado is None


def test_normalizar_oferta_sem_preco_retorna_none():
    """Item sem listings → None."""
    scraper = ScraperAmazon("key", "secret", "tag-20")
    resultado = scraper.normalizar_oferta(_item_sem_preco())
    assert resultado is None


def test_normalizar_oferta_item_invalido():
    """Dict completamente vazio não deve levantar exceção."""
    scraper = ScraperAmazon("key", "secret", "tag-20")
    resultado = scraper.normalizar_oferta({})
    assert resultado is None


# ─── Tests: scraper_ofertas ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_scraper_ofertas_retorna_lista():
    """scraper_ofertas deve retornar lista respeitando o limite."""
    scraper = ScraperAmazon("key", "secret", "tag-20")
    item1 = _item_amazon_com_desconto("B0001")
    item2 = _item_amazon_com_desconto("B0002")

    resposta_fake = MagicMock()
    resposta_fake.status_code = 200
    resposta_fake.raise_for_status = MagicMock()
    resposta_fake.json.return_value = {
        "SearchResult": {"Items": [item1, item2]}
    }

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=resposta_fake)

    with patch("httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
        with patch("asyncio.sleep", new_callable=AsyncMock):
            resultado = await scraper.scraper_ofertas(keywords=["eletronicos"], limite=5)

    assert isinstance(resultado, list)
    assert len(resultado) <= 5
    assert all(r["marketplace"] == "amazon" for r in resultado)


@pytest.mark.asyncio
async def test_scraper_ofertas_ignora_erros_http():
    """Erro HTTP em uma keyword não deve interromper as demais."""
    import httpx

    scraper = ScraperAmazon("key", "secret", "tag-20")

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=httpx.ReadTimeout("timeout"))

    with patch("httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
        with patch("asyncio.sleep", new_callable=AsyncMock):
            resultado = await scraper.scraper_ofertas(keywords=["teste"], limite=10)

    assert isinstance(resultado, list)
    assert len(resultado) == 0


@pytest.mark.asyncio
async def test_scraper_ofertas_respeita_limite():
    """Não deve retornar mais itens que o limite mesmo com muitos resultados."""
    scraper = ScraperAmazon("key", "secret", "tag-20")
    itens = [_item_amazon_com_desconto(f"B{i:04d}") for i in range(20)]

    resposta_fake = MagicMock()
    resposta_fake.status_code = 200
    resposta_fake.raise_for_status = MagicMock()
    resposta_fake.json.return_value = {"SearchResult": {"Items": itens}}

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=resposta_fake)

    with patch("httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
        with patch("asyncio.sleep", new_callable=AsyncMock):
            resultado = await scraper.scraper_ofertas(keywords=["teste"], limite=3)

    assert len(resultado) <= 3
