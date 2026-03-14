"""
Módulo: nucleo/banco.py
Responsabilidade: Configuração do banco de dados PostgreSQL.
Fornece engine assíncrona (FastAPI), engine síncrona (Alembic) e
gerenciador de sessão para injeção de dependência.
"""
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.nucleo.config import obter_configuracoes

_cfg = obter_configuracoes()

# ── Engine Assíncrona (FastAPI / aplicação) ───────────────────────────────────
_eh_sqlite = _cfg.database_url.startswith("sqlite")
_engine_kwargs: dict = {"echo": not _cfg.em_producao, "pool_pre_ping": not _eh_sqlite}
if not _eh_sqlite:
    _engine_kwargs.update({"pool_size": 10, "max_overflow": 20, "pool_recycle": 3600})

motor_async = create_async_engine(_cfg.database_url, **_engine_kwargs)

FabricaSessaoAsync = async_sessionmaker(
    bind=motor_async,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

# ── Engine Síncrona (Alembic migrations) ─────────────────────────────────────
motor_sync = create_engine(
    _cfg.database_url_sync,
    echo=False,
    pool_pre_ping=not _cfg.database_url_sync.startswith("sqlite"),
)

FabricaSessaoSync = sessionmaker(bind=motor_sync, autoflush=False, autocommit=False)


# ── Dependência FastAPI ────────────────────────────────────────────────────────
async def obter_sessao() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependência injetada nos endpoints FastAPI.
    Garante que a sessão é fechada ao fim de cada request.
    """
    async with FabricaSessaoAsync() as sessao:
        try:
            yield sessao
            await sessao.commit()
        except Exception:
            await sessao.rollback()
            raise
        finally:
            await sessao.close()


# ── Dependência síncrona (uso interno / scripts) ──────────────────────────────
def obter_sessao_sync() -> Session:
    """Sessão síncrona — usar apenas em scripts e migration callbacks."""
    sessao = FabricaSessaoSync()
    try:
        yield sessao
        sessao.commit()
    except Exception:
        sessao.rollback()
        raise
    finally:
        sessao.close()
