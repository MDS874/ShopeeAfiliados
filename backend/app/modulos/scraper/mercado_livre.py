"""
Módulo: modulos/scraper/mercado_livre.py
Responsabilidade: Scraper de ofertas do Mercado Livre via API oficial.
Requer: credenciais OAuth2 do portal de desenvolvedores do ML
        (https://developers.mercadolivre.com.br)

Fluxo:
  1. Obter access_token via OAuth2 (gerenciado por ml_auth.py)
  2. Buscar itens com desconto por categoria via ML Search API
  3. Enriquecer com detalhes do item (preço original, imagens, avaliações)
  4. Normalizar para o schema da tabela 'ofertas'
  5. Upsert no banco (chave: marketplace + id_produto_externo)
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.scraper.mercado_livre")

# URL base da API do Mercado Livre Brasil
ML_API_BASE = "https://api.mercadolibre.com"

# Categorias ML Brasil com maior volume de ofertas para afiliados
# Fonte: https://api.mercadolibre.com/sites/MLB/categories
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

# Desconto mínimo para considerar uma oferta (em %)
DESCONTO_MINIMO_PCT = 10


class ScraperMercadoLivre:
    """
    Scraper para o Mercado Livre usando a API oficial com OAuth2.
    O access_token é obtido automaticamente via ml_auth.py.
    Se não houver token, tenta sem autenticação (pode falhar com 403).

    Documentação:
      - https://developers.mercadolivre.com.br/pt_br/itens-e-busca
      - https://developers.mercadolivre.com.br/pt_br/ofertas
    """

    def __init__(self, access_token: Optional[str] = None) -> None:
        self.access_token = access_token
        self._cliente: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "ScraperMercadoLivre":
        # Auto-obter token se não fornecido
        if not self.access_token:
            try:
                from app.modulos.scraper.ml_auth import obter_access_token
                self.access_token = await obter_access_token()
                if self.access_token:
                    logger.info("Token OAuth2 ML obtido automaticamente")
                else:
                    logger.warning(
                        "Nenhum token ML disponível. "
                        "Configure ML_CLIENT_ID/ML_CLIENT_SECRET no .env e autorize via /ofertas/ml/auth-url"
                    )
            except Exception as exc:
                logger.warning(f"Falha ao obter token ML: {exc}")

        headers: dict = {"User-Agent": "AfiliadoIA/1.0"}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        self._cliente = httpx.AsyncClient(
            base_url=ML_API_BASE,
            timeout=30.0,
            headers=headers,
        )
        return self

    async def __aexit__(self, *args) -> None:
        if self._cliente:
            await self._cliente.aclose()

    # ── API pública ───────────────────────────────────────────────────────────

    async def _buscar_categoria(self, categoria_id: str, limite: int) -> list[dict]:
        """
        Busca itens com desconto em uma categoria via ML Search API.
        Endpoint: GET /sites/MLB/search?category={id}&sort=price_desc&discount={min}&limit={n}
        """
        assert self._cliente, "Use como context manager: async with ScraperMercadoLivre() as s:"
        try:
            resp = await self._cliente.get(
                "/sites/MLB/search",
                params={
                    "category": categoria_id,
                    "sort": "relevance",
                    "discount": DESCONTO_MINIMO_PCT,
                    "limit": min(limite, 50),  # ML limita a 50 por request
                },
            )
            resp.raise_for_status()
            dados = resp.json()
            return dados.get("results", [])
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Erro HTTP ao buscar categoria ML",
                extra={"categoria": categoria_id, "status": exc.response.status_code},
            )
            return []
        except httpx.RequestError as exc:
            logger.warning(
                "Erro de rede ao buscar categoria ML",
                extra={"categoria": categoria_id, "erro": str(exc)},
            )
            return []

    async def _enriquecer_item(self, item_id: str) -> Optional[dict]:
        """
        Busca detalhes adicionais de um item (imagem, avaliações, preço original).
        Endpoint: GET /items/{id}
        """
        assert self._cliente
        try:
            resp = await self._cliente.get(f"/items/{item_id}")
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPStatusError, httpx.RequestError) as exc:
            logger.debug(
                "Falha ao enriquecer item ML",
                extra={"item_id": item_id, "erro": str(exc)},
            )
            return None

    async def _obter_avaliacoes(self, item_id: str) -> tuple[Optional[float], Optional[int]]:
        """
        Busca nota média e quantidade de avaliações.
        Endpoint: GET /items/{id}/reviews/summary
        Returns: (nota_media, quantidade_avaliacoes) ou (None, None) em caso de erro.
        """
        assert self._cliente
        try:
            resp = await self._cliente.get(f"/items/{item_id}/reviews/summary")
            if resp.status_code == 200:
                dados = resp.json()
                return dados.get("rating_average"), dados.get("total")
        except (httpx.HTTPStatusError, httpx.RequestError):
            pass
        return None, None

    # ── Coleta principal ──────────────────────────────────────────────────────

    async def scraper_ofertas(
        self,
        categorias: Optional[list[str]] = None,
        limite: int = 50,
    ) -> list[dict]:
        """
        Coleta ofertas com desconto por categoria.
        Args:
            categorias: Lista de IDs de categoria do ML. None = usa CATEGORIAS_PADRAO.
            limite: Máximo de ofertas por categoria (máx 50 por request ML)
        Returns:
            Lista de dicts normalizados, prontos para upsert na tabela 'ofertas'.
        """
        assert self._cliente, "Use como context manager: async with ScraperMercadoLivre() as s:"
        cats = categorias or CATEGORIAS_PADRAO
        ofertas: list[dict] = []

        for cat_id in cats:
            itens = await self._buscar_categoria(cat_id, limite)
            logger.info(
                "Itens ML obtidos",
                extra={"categoria": cat_id, "quantidade": len(itens)},
            )

            # Enriquecer em paralelo (lote de 5 por vez para evitar rate-limit)
            for i in range(0, len(itens), 5):
                lote = itens[i : i + 5]
                detalhes_list = await asyncio.gather(
                    *[self._enriquecer_item(item["id"]) for item in lote],
                    return_exceptions=True,
                )
                for item, detalhes in zip(lote, detalhes_list):
                    if isinstance(detalhes, Exception) or detalhes is None:
                        detalhes = item  # fallback para dados básicos da busca
                    normalizado = self.normalizar_oferta(item, detalhes)
                    if normalizado and self._tem_desconto_real(normalizado):
                        ofertas.append(normalizado)

                # Throttle: ML tem rate-limit de ~10 req/s por IP
                await asyncio.sleep(0.1)

        logger.info(
            "Scraping ML concluído",
            extra={"total_ofertas": len(ofertas), "categorias": len(cats)},
        )
        return ofertas

    def _tem_desconto_real(self, oferta: dict) -> bool:
        """Verifica se a oferta tem desconto real mínimo configurado."""
        pct = oferta.get("percentual_desconto")
        if pct and float(pct) >= DESCONTO_MINIMO_PCT:
            return True
        preco_atual = oferta.get("preco_atual", 0)
        preco_original = oferta.get("preco_original")
        if preco_original and float(preco_original) > 0:
            desconto = (float(preco_original) - float(preco_atual)) / float(preco_original) * 100
            return desconto >= DESCONTO_MINIMO_PCT
        return False

    # ── Normalização ──────────────────────────────────────────────────────────

    def normalizar_oferta(
        self,
        item_busca: dict,
        item_detalhe: Optional[dict] = None,
    ) -> Optional[dict]:
        """
        Normaliza resposta da API do ML para o schema da tabela 'ofertas'.

        Args:
            item_busca: Objeto de item retornado pelo endpoint de busca
            item_detalhe: Objeto de detalhes do item (GET /items/{id}), opcional

        Returns:
            Dict compatível com o model Oferta, ou None se dados insuficientes.
        """
        detalhe = item_detalhe or item_busca

        # Dados obrigatórios
        item_id = item_busca.get("id")
        titulo = item_busca.get("title")
        preco_atual = item_busca.get("price") or detalhe.get("price")
        url_produto = item_busca.get("permalink") or detalhe.get("permalink")

        if not all([item_id, titulo, preco_atual, url_produto]):
            logger.debug(
                "Item ML ignorado — dados obrigatórios ausentes",
                extra={"item_id": item_id},
            )
            return None

        # Preço original — ML retorna como 'original_price' em alguns endpoints
        preco_original = (
            item_busca.get("original_price")
            or detalhe.get("original_price")
        )

        # Percentual de desconto
        if preco_original and float(preco_original) > 0:
            percentual = (float(preco_original) - float(preco_atual)) / float(preco_original) * 100
        else:
            percentual = None

        # Categorias — path de categorias como lista de strings
        cat_path = detalhe.get("category_id") or item_busca.get("category_id")
        categorias = [cat_path] if cat_path else []
        # Incluir tags adicionais do domínio
        for atrib in detalhe.get("attributes", []):
            if atrib.get("id") in ("BRAND", "ITEM_CONDITION"):
                val = atrib.get("value_name")
                if val:
                    categorias.append(val.lower())

        # Imagem principal
        url_imagem = None
        thumbnail = item_busca.get("thumbnail") or detalhe.get("thumbnail")
        imgs = detalhe.get("pictures", [])
        if imgs:
            url_imagem = imgs[0].get("secure_url") or imgs[0].get("url")
        elif thumbnail:
            url_imagem = thumbnail.replace("-I.jpg", "-F.jpg")  # pede imagem maior

        # Avaliações (presentes em /items/{id} como sold_quantity e review)
        quantidade_avaliacoes: Optional[int] = None
        nota_media: Optional[float] = None
        reviews = detalhe.get("reviews", {})
        if reviews:
            nota_media = reviews.get("rating_average")
            quantidade_avaliacoes = reviews.get("total")

        return {
            "marketplace": "ml",
            "id_produto_externo": str(item_id),
            "titulo": str(titulo)[:500],
            "descricao": None,  # ML não retorna descrição no search
            "categorias": categorias or ["outros"],
            "preco_atual": round(float(preco_atual), 2),
            "preco_original": round(float(preco_original), 2) if preco_original else None,
            "percentual_desconto": round(percentual, 2) if percentual else None,
            "nota_media": round(float(nota_media), 2) if nota_media else None,
            "quantidade_avaliacoes": int(quantidade_avaliacoes) if quantidade_avaliacoes else None,
            "quantidade_vendas": detalhe.get("sold_quantity"),
            "url_produto": str(url_produto),
            "url_imagem": url_imagem,
            "capturado_em": datetime.now(timezone.utc),
            "valido_ate": datetime.now(timezone.utc) + timedelta(hours=24),
        }
