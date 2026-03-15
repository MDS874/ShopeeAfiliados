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
  auto — API oficial ML via OAuth2 (único modo funcional no servidor)
  api  — igual a auto
  web  — DESATIVADO: IP de data center é bloqueado pelo ML
"""
import logging

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from app.config import obter_configuracoes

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

    # ── API oficial ML (OAuth2) ───────────────────────────────────────────────
    # Web scraping desativado temporariamente: IP de data center é bloqueado pelo ML.
    # Endpoints corretos para afiliados: /highlights/MLB + /sites/MLB/search por categoria.
    # NÃO usar: /seller-promotions (API de vendedor) nem &discount= (causa 403).
    if body.modo in ("auto", "api"):
        from app.auth_ml import obter_access_token
        from app.mercado_livre_api import ScraperMercadoLivreAPI

        token = await obter_access_token()
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token ML não configurado. Acesse /auth/ml/iniciar para autorizar.",
            )
        try:
            async with ScraperMercadoLivreAPI(token) as scraper:
                ofertas = await scraper.scraper_ofertas(
                    categorias=body.categorias,
                    limite=body.limite,
                )
            modo_usado = "api"
            logger.info("API ML retornou %s ofertas", len(ofertas))
        except Exception as exc:
            logger.error("API ML falhou: %s", exc, exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"API ML falhou: {exc}",
            )

    elif body.modo == "web":
        # Web scraping desativado — IP de data center é bloqueado pelo ML
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Modo web desativado: IP de servidor é bloqueado pelo ML. Use modo=api ou modo=auto.",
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
