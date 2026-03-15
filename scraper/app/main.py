"""
Scraper Service — AfiliadoIA
Roda no Oracle Cloud Free Tier, acessível via HTTPS público.

Endpoints públicos (sem autenticação):
  GET  /saude                  — healthcheck
  GET  /auth/ml/iniciar        — inicia fluxo OAuth2 ML no browser
  GET  /auth/ml/callback       — callback OAuth2 ML (troca code → token)
  GET  /auth/ml/status         — status do token ML

Endpoints protegidos por API Key (header X-API-Key):
  POST /executar               — coleta ofertas e retorna lista bruta

Modos de coleta (/executar):
  auto — tenta API oficial ML (OAuth2); fallback para web scraping
  api  — somente API oficial (erro se sem token)
  web  — somente web scraping (sem OAuth2)
"""
import logging

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from app.config import obter_configuracoes
from app.mercado_livre_web import ScraperMercadoLivreWeb

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger("scraper")

# ── FastAPI ──────────────────────────────────────────────────────────────────
app = FastAPI(
    title="AfiliadoIA — Scraper Service",
    version="2.0.0",
    description=(
        "Microserviço de scraping rodando no Oracle Cloud. "
        "API oficial ML (OAuth2) com fallback para web scraping."
    ),
    docs_url="/docs",
    redoc_url=None,
)


# ── Autenticação por API Key ──────────────────────────────────────────────────

def verificar_api_key(x_api_key: str = "") -> None:
    """Valida X-API-Key. Se SCRAPER_API_KEY vazio → modo dev, sem autenticação."""
    cfg = obter_configuracoes()
    if not cfg.scraper_api_key:
        return
    if x_api_key != cfg.scraper_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Key inválida ou ausente. Use o header X-API-Key.",
        )


# ── Modelos ──────────────────────────────────────────────────────────────────

class ExecutarRequest(BaseModel):
    marketplace: str = Field("ml", description="Marketplace: ml")
    queries: list[str] | None = Field(None, description="Termos de busca (None = padrão)")
    categorias: list[str] | None = Field(None, description="IDs de categoria ML (None = padrão)")
    limite: int = Field(20, ge=1, le=100, description="Máx ofertas por query/categoria")
    modo: str = Field("auto", description="auto | api | web")
    incluir_ofertas_dia: bool = Field(True, description="Incluir página de ofertas do dia (modo web)")


class ExecutarResponse(BaseModel):
    status: str
    marketplace: str
    modo_usado: str
    total_coletado: int
    ofertas: list[dict]


# ── Healthcheck ───────────────────────────────────────────────────────────────

@app.get("/saude", tags=["infra"])
async def saude():
    return {"status": "ok", "servico": "scraper", "versao": "2.0.0"}


# ── OAuth2 Mercado Livre ──────────────────────────────────────────────────────

@app.get("/auth/ml/iniciar", tags=["oauth"], include_in_schema=False)
async def ml_oauth_iniciar():
    """
    Abre esta URL no browser para autorizar o app no ML.
    Após autorizar, o ML redireciona para /auth/ml/callback automaticamente.
    """
    from app.auth_ml import gerar_url_autorizacao
    try:
        url = gerar_url_autorizacao()
        return RedirectResponse(url=url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@app.get("/auth/ml/callback", tags=["oauth"], include_in_schema=False)
async def ml_oauth_callback(code: str):
    """
    Callback OAuth2 — recebe o code do ML, troca por token e salva no disco.
    Registre no portal do desenvolvedor ML:
      https://[seu-dominio-oracle]/auth/ml/callback
    """
    from app.auth_ml import trocar_code_por_token
    try:
        resultado = await trocar_code_por_token(code)
        return JSONResponse(content={
            "status": "ok",
            "mensagem": "Token ML salvo! O scraper já pode usar a API oficial.",
            "expira_em_horas": resultado.get("expires_in", 21600) // 3600,
        })
    except Exception as exc:
        logger.error("Falha no callback OAuth ML: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Erro ao trocar code por token: {exc}",
        )


@app.get("/auth/ml/status", tags=["oauth"])
async def ml_token_status():
    """Retorna se o token ML está configurado, válido e quanto tempo falta para expirar."""
    from app.auth_ml import status_token
    return status_token()


# ── Endpoint principal ────────────────────────────────────────────────────────

@app.post(
    "/executar",
    response_model=ExecutarResponse,
    summary="Coletar ofertas do Mercado Livre",
    tags=["scraping"],
)
async def executar(body: ExecutarRequest, x_api_key: str = Header(default="")):
    verificar_api_key(x_api_key)

    if body.marketplace != "ml":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Marketplace '{body.marketplace}' não suportado. Use: ml",
        )

    logger.info("Coleta iniciada modo=%s limite=%s", body.modo, body.limite)

    ofertas: list[dict] = []
    modo_usado = body.modo

    # ── Tentativa via API oficial ─────────────────────────────────────────────
    if body.modo in ("auto", "api"):
        from app.auth_ml import obter_access_token
        from app.mercado_livre_api import ScraperMercadoLivreAPI

        token = await obter_access_token()
        if token:
            try:
                async with ScraperMercadoLivreAPI(token) as scraper:
                    ofertas = await scraper.scraper_ofertas(
                        categorias=body.categorias,
                        limite=body.limite,
                    )
                modo_usado = "api"
                logger.info("API ML retornou %s ofertas", len(ofertas))
            except Exception as exc:
                logger.warning("API ML falhou: %s — usando fallback web", exc)
                if body.modo == "api":
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"API ML falhou: {exc}",
                    )
                ofertas = []
        else:
            if body.modo == "api":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token ML não configurado. Acesse /auth/ml/iniciar para autorizar.",
                )
            logger.info("Sem token ML — usando web scraping")

    # ── Fallback / modo web ────────────────────────────────────────────────────
    if not ofertas and body.modo in ("auto", "web"):
        try:
            async with ScraperMercadoLivreWeb() as scraper:
                ofertas = await scraper.scraper_ofertas(
                    queries=body.queries,
                    limite=body.limite,
                    incluir_ofertas_dia=body.incluir_ofertas_dia,
                )
            modo_usado = "web"
            logger.info("Web scraping retornou %s ofertas", len(ofertas))
        except Exception as exc:
            logger.error("Web scraping falhou: %s", exc, exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha no web scraping: {exc}",
            )

    logger.info("Coleta concluída modo=%s total=%s", modo_usado, len(ofertas))

    return ExecutarResponse(
        status="ok",
        marketplace=body.marketplace,
        modo_usado=modo_usado,
        total_coletado=len(ofertas),
        ofertas=ofertas,
    )


# ── Entrypoint ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cfg = obter_configuracoes()
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=cfg.port,
        reload=False,
        log_level=cfg.log_level.lower(),
    )


# ── Modelos de entrada/saída ─────────────────────────────────────────────────

class ExecutarRequest(BaseModel):
    """Parâmetros para disparar a coleta de ofertas."""

    marketplace: str = Field("ml", description="Marketplace: ml (único suportado por ora)")
    queries: list[str] | None = Field(
        None,
        description="Termos de busca. None = usa lista padrão de categorias populares.",
    )
    limite: int = Field(20, ge=1, le=100, description="Máximo de ofertas por query")
    modo: str = Field(
        "web",
        description="Modo de coleta: web (scraping HTML). Futuro: api (ML OAuth2).",
    )
    incluir_ofertas_dia: bool = Field(
        True,
        description="Se True, inclui ofertas da página principal de ofertas do ML.",
    )


class ExecutarResponse(BaseModel):
    """Resultado da coleta."""

    status: str
    marketplace: str
    modo: str
    total_coletado: int
    ofertas: list[dict]


# ── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/saude", tags=["infra"])
async def saude():
    """Healthcheck — retorna ok se o serviço está de pé."""
    return {"status": "ok", "servico": "scraper"}


@app.post(
    "/executar",
    response_model=ExecutarResponse,
    summary="Coletar ofertas do marketplace",
    tags=["scraping"],
)
async def executar(body: ExecutarRequest):
    """
    Dispara a coleta de ofertas e retorna a lista bruta.
    Não persiste nada — persistência é responsabilidade do backend.
    """
    if body.marketplace != "ml":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Marketplace '{body.marketplace}' não suportado. Use: ml",
        )

    logger.info(
        "Scraping iniciado marketplace=%s modo=%s queries=%s limite=%s",
        body.marketplace,
        body.modo,
        body.queries,
        body.limite,
    )

    ofertas: list[dict] = []
    modo_usado = body.modo

    try:
        async with ScraperMercadoLivreWeb() as scraper:
            ofertas = await scraper.scraper_ofertas(
                queries=body.queries,
                limite=body.limite,
                incluir_ofertas_dia=body.incluir_ofertas_dia,
            )
        modo_usado = "web"
    except Exception as exc:
        logger.error("Falha no scraping: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Erro ao coletar ofertas: {exc}",
        )

    logger.info("Scraping concluído total=%s", len(ofertas))

    return ExecutarResponse(
        status="ok",
        marketplace=body.marketplace,
        modo=modo_usado,
        total_coletado=len(ofertas),
        ofertas=ofertas,
    )


# ── Entrypoint ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", "9000"))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=False, log_level="info")
