"""
Testes — ScraperMercadoLivre e normalização de ofertas.
"""
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modulos.scraper.mercado_livre import ScraperMercadoLivre


# ─── Fixtures ───────────────────────────────────────────────────────────────

def _item_busca_fake(item_id: str = "MLB123456") -> dict:
    """Item simples retornado pelo endpoint de busca ML."""
    return {
        "id": item_id,
        "title": "Smartphone Samsung Galaxy A55 128GB",
        "price": 1299.90,
        "original_price": 1799.90,
        "category_id": "MLB1051",
        "permalink": f"https://www.mercadolivre.com.br/p/{item_id}",
        "thumbnail": "https://http2.mlstatic.com/D_NQ_NP_123456-MLB1.jpg",
        "sold_quantity": 1500,
        "attributes": [
            {"id": "BRAND", "value_name": "Samsung"},
            {"id": "ITEM_CONDITION", "value_name": "Novo"},
        ],
    }


def _item_detalhe_fake(item_id: str = "MLB123456") -> dict:
    """Item retornado pelo endpoint /items/{id} — contém mais dados."""
    base = _item_busca_fake(item_id)
    base.update({
        "pictures": [
            {"secure_url": "https://http2.mlstatic.com/D_NQ_NP_123456-MLB1-O.jpg"},
        ],
        "reviews": {"rating_average": 4.7, "total": 342},
        "sold_quantity": 1500,
    })
    return base


# ─── Testes: normalizar_oferta ───────────────────────────────────────────────

def test_normalizar_oferta_dados_completos():
    """Normalização deve calcular percentual de desconto e extrair categoria."""
    scraper = ScraperMercadoLivre()
    resultado = scraper.normalizar_oferta(_item_busca_fake(), _item_detalhe_fake())

    assert resultado is not None
    assert resultado["marketplace"] == "ml"
    assert resultado["id_produto_externo"] == "MLB123456"
    assert resultado["titulo"] == "Smartphone Samsung Galaxy A55 128GB"
    assert resultado["preco_atual"] == 1299.90
    assert resultado["preco_original"] == 1799.90
    # Desconto: (1799.90 - 1299.90) / 1799.90 * 100 ≈ 27.78
    assert resultado["percentual_desconto"] is not None
    assert resultado["percentual_desconto"] > 25.0
    assert "MLB1051" in resultado["categorias"]
    assert resultado["nota_media"] == 4.7
    assert resultado["quantidade_avaliacoes"] == 342
    assert resultado["quantidade_vendas"] == 1500
    assert resultado["url_imagem"].endswith("-O.jpg")


def test_normalizar_oferta_sem_preco_original():
    """Sem preço original não deve calcular percentual."""
    scraper = ScraperMercadoLivre()
    item = _item_busca_fake()
    item.pop("original_price", None)
    resultado = scraper.normalizar_oferta(item)

    assert resultado is not None
    assert resultado["percentual_desconto"] is None
    assert resultado["preco_original"] is None


def test_normalizar_oferta_dados_insuficientes():
    """Item sem preço deve retornar None."""
    scraper = ScraperMercadoLivre()
    item = {"id": "MLB999", "title": "Produto sem preço"}
    resultado = scraper.normalizar_oferta(item)
    assert resultado is None


def test_tem_desconto_real_suficiente():
    """Oferta com desconto >= 10% deve passar."""
    scraper = ScraperMercadoLivre()
    oferta = scraper.normalizar_oferta(_item_busca_fake(), _item_detalhe_fake())
    assert oferta is not None
    assert scraper._tem_desconto_real(oferta) is True


def test_tem_desconto_real_insuficiente():
    """Oferta sem desconto suficiente deve falhar."""
    scraper = ScraperMercadoLivre()
    oferta = {
        "preco_atual": 190.0,
        "preco_original": 200.0,
        "percentual_desconto": 5.0,
    }
    assert scraper._tem_desconto_real(oferta) is False


# ─── Testes: scraper_ofertas (mock HTTP) ────────────────────────────────────

@pytest.mark.asyncio
async def test_scraper_ofertas_mock_http():
    """
    Scraping completo com respostas HTTP mockadas.
    Verifica que apenas itens com desconto real são retornados.
    """
    item = _item_busca_fake("MLB001")
    item_sem_desconto = {
        "id": "MLB002",
        "title": "Outro produto",
        "price": 100.0,
        "original_price": 105.0,  # apenas 5% de desconto
        "category_id": "MLB1051",
        "permalink": "https://mercadolivre.com.br/p/MLB002",
        "thumbnail": "",
    }

    async def _mock_get(url, params=None):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        if "/search" in url:
            resp.json.return_value = {"results": [item, item_sem_desconto]}
        else:
            # /items/{id}
            if "MLB001" in url:
                resp.json.return_value = _item_detalhe_fake("MLB001")
            else:
                resp.json.return_value = item_sem_desconto
        return resp

    mock_cliente = AsyncMock()
    mock_cliente.get = _mock_get
    mock_cliente.aclose = AsyncMock()

    scraper = ScraperMercadoLivre()
    scraper._cliente = mock_cliente

    # Usar apenas 1 categoria para simplificar
    with patch(
        "app.modulos.scraper.mercado_livre.CATEGORIAS_PADRAO",
        ["MLB1051"],
    ):
        from app.modulos.scraper.mercado_livre import CATEGORIAS_PADRAO
        resultado = await scraper.scraper_ofertas(categorias=["MLB1051"], limite=10)

    # Apenas MLB001 tem desconto >= 10%
    assert len(resultado) == 1
    assert resultado[0]["id_produto_externo"] == "MLB001"
