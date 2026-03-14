"""
Módulo: modulos/scraper/amazon.py
Responsabilidade: Scraper de ofertas da Amazon via PA API v5 com AWS Sig V4.
Rate limit: 1 req/seg (default); sobe com volume de vendas.
Docs: https://webservices.amazon.com/paapi5/documentation/
"""
import asyncio
import hashlib
import hmac
import json
import time
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.scraper.amazon")

_HOST = "webservices.amazon.com.br"
_ENDPOINT = f"https://{_HOST}/paapi5/searchitems"
_SERVICE = "ProductAdvertisingAPI"
_REGION = "us-east-1"
_DESCONTO_MINIMO_PCT = 10.0

_KEYWORDS_PADRAO = [
    "eletrônico promoção",
    "informática oferta",
    "smartphone desconto",
    "eletrodoméstico black friday",
    "fone de ouvido bluetooth",
    "console videogame",
]


# ── AWS Signature V4 ──────────────────────────────────────────────────────────

def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signature_key(secret_key: str, date_stamp: str) -> bytes:
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, _REGION)
    k_service = _sign(k_region, _SERVICE)
    k_signing = _sign(k_service, "aws4_request")
    return k_signing


def _build_auth_headers(
    access_key: str,
    secret_key: str,
    payload_str: str,
    amz_target: str,
) -> dict:
    """Retorna dict de headers com Authorization + x-amz-date assinados."""
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")

    payload_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()

    canonical_headers = (
        f"content-encoding:amz-1.0\n"
        f"content-type:application/json; charset=utf-8\n"
        f"host:{_HOST}\n"
        f"x-amz-date:{amz_date}\n"
        f"x-amz-target:{amz_target}\n"
    )
    signed_headers = "content-encoding;content-type;host;x-amz-date;x-amz-target"

    canonical_request = "\n".join([
        "POST",
        "/paapi5/searchitems",
        "",
        canonical_headers,
        signed_headers,
        payload_hash,
    ])

    credential_scope = f"{date_stamp}/{_REGION}/{_SERVICE}/aws4_request"
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256",
        amz_date,
        credential_scope,
        hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
    ])

    signing_key = _get_signature_key(secret_key, date_stamp)
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    auth = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )
    return {
        "Content-Encoding": "amz-1.0",
        "Content-Type": "application/json; charset=utf-8",
        "Host": _HOST,
        "X-Amz-Date": amz_date,
        "X-Amz-Target": amz_target,
        "Authorization": auth,
    }


# ── Scraper ───────────────────────────────────────────────────────────────────

class ScraperAmazon:
    """
    Scraper para Amazon Brasil usando PA API v5.
    Usa AWS Signature V4 via httpx (sem SDK paapi5).
    """

    def __init__(self, access_key: str, secret_key: str, partner_tag: str) -> None:
        self.access_key = access_key
        self.secret_key = secret_key
        self.partner_tag = partner_tag

    async def scraper_ofertas(
        self,
        keywords: Optional[list[str]] = None,
        limite: int = 50,
    ) -> list[dict]:
        """
        Busca itens com desconto por keywords.
        Respeita rate limit de 1 req/seg entre chamadas.
        """
        termos = keywords or _KEYWORDS_PADRAO
        resultados: list[dict] = []

        async with httpx.AsyncClient(timeout=30.0) as cliente:
            for termo in termos:
                if len(resultados) >= limite:
                    break
                try:
                    itens = await self._buscar_keyword(cliente, termo)
                    for item in itens:
                        oferta = self.normalizar_oferta(item)
                        if oferta:
                            resultados.append(oferta)
                        if len(resultados) >= limite:
                            break
                except Exception as exc:
                    logger.warning("Erro ao buscar keyword '%s': %s", termo, exc)
                finally:
                    await asyncio.sleep(1.0)  # rate-limit: 1 req/seg

        logger.info("ScraperAmazon: %d ofertas coletadas", len(resultados))
        return resultados

    async def _buscar_keyword(
        self, cliente: httpx.AsyncClient, keyword: str
    ) -> list[dict]:
        payload = {
            "Keywords": keyword,
            "PartnerTag": self.partner_tag,
            "PartnerType": "Associates",
            "Marketplace": "www.amazon.com.br",
            "SearchIndex": "All",
            "ItemCount": 10,
            "Resources": [
                "Images.Primary.Medium",
                "ItemInfo.Title",
                "Offers.Listings.Price",
                "Offers.Listings.SavingBasis",
                "Offers.Listings.DeliveryInfo.IsPrimeEligible",
            ],
        }
        payload_str = json.dumps(payload)
        headers = _build_auth_headers(
            self.access_key,
            self.secret_key,
            payload_str,
            "com.amazon.paapi5.v1.ProductAdvertisingAPIv1.SearchItems",
        )
        resp = await cliente.post(_ENDPOINT, content=payload_str, headers=headers)
        resp.raise_for_status()
        dados = resp.json()
        return dados.get("SearchResult", {}).get("Items", [])

    def normalizar_oferta(self, item_amazon: dict) -> Optional[dict]:
        """
        Normaliza item da PA API para o schema interno de 'ofertas'.
        Retorna None se preço indisponível ou desconto abaixo do mínimo.
        """
        try:
            titulo = (
                item_amazon.get("ItemInfo", {})
                .get("Title", {})
                .get("DisplayValue", "")
            )
            asin = item_amazon.get("ASIN", "")
            detail_url = item_amazon.get("DetailPageURL", "")
            imagem = (
                item_amazon.get("Images", {})
                .get("Primary", {})
                .get("Medium", {})
                .get("URL", "")
            )

            listings = item_amazon.get("Offers", {}).get("Listings", [])
            if not listings:
                return None

            listing = listings[0]
            preco_info = listing.get("Price", {})
            preco_atual = preco_info.get("Amount")
            preco_original_info = listing.get("SavingBasis", {})
            preco_original = preco_original_info.get("Amount")

            if preco_atual is None:
                return None

            if preco_original and preco_original > preco_atual:
                desconto_pct = round((1 - preco_atual / preco_original) * 100, 1)
            else:
                preco_original = preco_atual
                desconto_pct = 0.0

            if desconto_pct < _DESCONTO_MINIMO_PCT:
                return None

            return {
                "titulo": titulo,
                "descricao": f"ASIN: {asin}",
                "preco_original": float(preco_original),
                "preco_atual": float(preco_atual),
                "desconto_percentual": desconto_pct,
                "url_produto": detail_url,
                "url_imagem": imagem,
                "marketplace": "amazon",
                "id_externo": asin,
            }
        except Exception as exc:
            logger.debug("Falha ao normalizar item Amazon: %s", exc)
            return None
