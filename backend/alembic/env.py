"""
Alembic env.py — Configuração do ambiente de migração.
Usa engine síncrona para compatibilidade com Alembic.
Importa todos os models SQLAlchemy para que o autogenerate funcione corretamente.
"""
import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# Carregar variáveis do .env (busca em . e ..)
try:
    from dotenv import load_dotenv
    for p in (Path(".env"), Path("../.env")):
        if p.exists():
            load_dotenv(p, override=False)
            break
except ImportError:
    pass

# Importar Base e todos os models para autogenerate
from app.modelos import Base  # noqa: F401 — garante que todos os models são registrados
from app.modelos.plano import Plano  # noqa: F401
from app.modelos.usuario import Usuario  # noqa: F401
from app.modelos.instancia_whatsapp import InstanciaWhatsapp  # noqa: F401
from app.modelos.conta_afiliado import ContaAfiliado  # noqa: F401
from app.modelos.persona import Persona  # noqa: F401
from app.modelos.grupo_whatsapp import GrupoWhatsapp  # noqa: F401
from app.modelos.oferta import Oferta  # noqa: F401
from app.modelos.classificacao_ia import ClassificacaoIA  # noqa: F401
from app.modelos.publicacao import Publicacao  # noqa: F401
from app.modelos.metrica import Metrica  # noqa: F401

# Configurar alembic.ini
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# URL do banco vem da variável de ambiente (nunca hardcode)
DATABASE_URL_SYNC = os.getenv(
    "DATABASE_URL_SYNC",
    "postgresql+psycopg://afiliadoia:afiliadoia_senha@banco:5432/afiliadoia",
)
config.set_main_option("sqlalchemy.url", DATABASE_URL_SYNC)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Modo offline — gera SQL sem conectar ao banco."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        # Nomenclatura de constraints para PostgreSQL
        render_as_batch=False,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Modo online — conecta ao banco e aplica migrações."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,  # Detecta mudanças de tipo de coluna
            compare_server_default=True,  # Detecta mudanças de default
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
