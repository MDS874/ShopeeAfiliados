"""
Aplicação FastAPI — AfiliadoIA
Ponto de entrada principal do backend.
Configura: CORS, middleware, rotas, eventos de startup/shutdown e documentação.
"""
import asyncio
import sys

# Windows: psycopg requer SelectorEventLoop (não ProactorEventLoop)
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from jose import JWTError

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import configurar_logging

# Configurar logging ANTES de qualquer importação que possa logar
configurar_logging()
logger = logging.getLogger("afiliadoia.main")
_cfg = obter_configuracoes()


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    """Eventos de startup e shutdown da aplicação."""
    # ── Startup ────────────────────────────────────────
    logger.info("Iniciando AfiliadoIA API", extra={"ambiente": _cfg.ambiente})

    # Verificar conexão com o banco
    from app.nucleo.banco import motor_async
    async with motor_async.begin() as conn:
        await conn.run_sync(lambda c: None)  # Ping
    logger.info("Conexão com PostgreSQL estabelecida")

    yield  # Aplicação em execução

    # ── Shutdown ───────────────────────────────────────
    logger.info("Encerrando AfiliadoIA API")
    await motor_async.dispose()


def criar_aplicacao() -> FastAPI:
    """Factory da aplicação FastAPI — facilita testes."""

    app = FastAPI(
        title="AfiliadoIA API",
        description=(
            "API do sistema AfiliadoIA — Plataforma SaaS de Afiliados Automatizados com IA. "
            "Todos os endpoints exigem autenticação JWT exceto /saude, /auth/registrar e /auth/login."
        ),
        version="1.0.0",
        docs_url="/docs" if not _cfg.em_producao else None,
        redoc_url="/redoc" if not _cfg.em_producao else None,
        lifespan=ciclo_de_vida,
    )

    # ── CORS ───────────────────────────────────────────
    origens = _cfg.get_cors_lista()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origens if _cfg.em_producao else ["*"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Total-Count"],
    )

    # ── Headers de segurança ───────────────────────────
    @app.middleware("http")
    async def adicionar_headers_seguranca(request: Request, call_next: Any):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if _cfg.em_producao:
            response.headers["Strict-Transport-Security"] = (
                "max-age=63072000; includeSubDomains; preload"
            )
        return response

    # ── Tratamento global de erros ─────────────────────
    @app.exception_handler(JWTError)
    async def tratar_jwt_invalido(request: Request, exc: JWTError):
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"dados": None, "erro": "Token de autenticação inválido ou expirado"},
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(ValueError)
    async def tratar_valor_invalido(request: Request, exc: ValueError):
        logger.warning("ValueError não tratado: %s", str(exc))
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"dados": None, "erro": str(exc)},
        )

    @app.exception_handler(Exception)
    async def tratar_excecao_generica(request: Request, exc: Exception):
        logger.error(
            "Erro interno não tratado",
            exc_info=True,
            extra={"path": request.url.path},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"dados": None, "erro": "Erro interno do servidor"},
        )

    # ── Rotas ──────────────────────────────────────────
    _registrar_rotas(app)

    return app


def _registrar_rotas(app: FastAPI) -> None:
    """Registra todos os roteadores FastAPI."""
    from app.api.autenticacao import roteador as roteador_auth
    from app.api.usuarios import roteador as roteador_usuarios
    from app.api.personas import roteador as roteador_personas
    from app.api.cobranca import roteador as roteador_cobranca
    from app.api.dashboard import roteador as roteador_dashboard
    from app.api.ofertas import roteador as roteador_ofertas
    from app.api.admin import roteador as roteador_admin
    from app.api.whatsapp import roteador as roteador_whatsapp
    from app.api.shopee import roteador as roteador_shopee
    from app.api.redirect import router as roteador_redirect
    from app.api.webhooks import roteador as roteador_webhooks
    from app.api.categorias_shopee import roteador as roteador_categorias_shopee
    from app.api.categorias import roteador as roteador_categorias
    from app.api.monitoramento import roteador as roteador_monitoramento
    from app.api.publicacoes import roteador as roteador_publicacoes
    from app.api.eventos import roteador as roteador_eventos
    from app.api.afiliados import roteador as roteador_afiliados

    app.include_router(roteador_auth, prefix="/auth", tags=["Autenticação"])
    app.include_router(roteador_usuarios, prefix="/usuarios", tags=["Usuários"])
    app.include_router(roteador_personas, prefix="/personas", tags=["Personas"])
    app.include_router(roteador_ofertas, prefix="/ofertas", tags=["Ofertas"])
    app.include_router(roteador_cobranca, prefix="/cobranca", tags=["Cobrança"])
    app.include_router(roteador_dashboard, prefix="/dashboard", tags=["Dashboard"])
    app.include_router(roteador_admin, prefix="/admin", tags=["Administração"])
    app.include_router(roteador_whatsapp, prefix="/whatsapp", tags=["WhatsApp"])
    app.include_router(roteador_shopee, prefix="/shopee", tags=["Shopee"])
    app.include_router(roteador_redirect)  # Rota pública /r/{slug}
    app.include_router(roteador_webhooks, prefix="/webhooks", tags=["Webhooks"])
    app.include_router(roteador_categorias_shopee, tags=["Categorias Shopee"])
    app.include_router(roteador_categorias, tags=["Categorias"])
    app.include_router(roteador_monitoramento, tags=["Monitoramento"])
    app.include_router(roteador_publicacoes, tags=["Publicações"])
    app.include_router(roteador_eventos, prefix="/eventos", tags=["Eventos"])
    app.include_router(roteador_afiliados, prefix="/afiliados", tags=["Afiliados"])

    # ── Health check ────────────────────────────────────
    @app.get("/saude", tags=["Sistema"], summary="Health check")
    async def verificar_saude() -> dict:
        return {"status": "ok", "versao": "1.0.0"}


# Instância da aplicação
app = criar_aplicacao()

