"""
Configuração base dos testes automatizados do AfiliadoIA.
Executa testes com banco em memória (SQLite async) ou PostgreSQL via DATABASE_URL_TEST.
Usa fakeredis para simular o Redis sem instância real.
"""
import asyncio
import os
import uuid
from typing import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock, patch

# ─── Variáveis de ambiente para testes (devem ser setadas ANTES de importar a app) ───
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("DATABASE_URL_SYNC", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-tests-only-32chars!!")
os.environ.setdefault("ENCRYPTION_KEY", "dGVzdC1lbmNyeXB0aW9uLWtleS0zMmJ5dGVzISE=")
os.environ.setdefault("STRIPE_SECRET_KEY", "sk_test_fake")
os.environ.setdefault("STRIPE_WEBHOOK_SECRET", "whsec_fake")
os.environ.setdefault("STRIPE_PUBLISHABLE_KEY", "pk_test_fake")
os.environ.setdefault("GEMINI_API_KEY", "fake-gemini-key")

import fakeredis
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.main import criar_aplicacao
from app.modelos.base import Base
from app.nucleo.banco import obter_sessao

# ─────────────────────────────────────────────────────────────────────────────
# Engine de testes (SQLite assíncrono em memória)
# ─────────────────────────────────────────────────────────────────────────────
DATABASE_URL_TESTES = "sqlite+aiosqlite:///:memory:"

motor_testes = create_async_engine(
    DATABASE_URL_TESTES,
    echo=False,
    connect_args={"check_same_thread": False},
)

fabrica_sessao_testes = async_sessionmaker(
    motor_testes,
    expire_on_commit=False,
    class_=AsyncSession,
)


# ─────────────────────────────────────────────────────────────────────────────
# Event loop escopo de sessão (necessário para pytest-asyncio >= 0.21)
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Cria um event loop único para toda a sessão de testes."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ─────────────────────────────────────────────────────────────────────────────
# Banco de dados
# ─────────────────────────────────────────────────────────────────────────────
@pytest_asyncio.fixture(scope="session")
async def criar_tabelas() -> AsyncGenerator[None, None]:
    """
    Cria todas as tabelas antes dos testes e as destrói ao final.
    Disponível apenas para testes de integração que usam banco real.
    Use explicitamente como parâmetro de fixture quando necessário.
    """
    try:
        async with motor_testes.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield
        async with motor_testes.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    except Exception:
        yield


@pytest_asyncio.fixture()
async def sessao_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Fornece uma sessão de banco isolada por teste, com rollback automático.
    Garante completo isolamento entre testes.
    """
    async with motor_testes.connect() as conn:
        await conn.begin_nested()
        async_sessao = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            yield async_sessao
        finally:
            await async_sessao.close()
            await conn.rollback()


# ─────────────────────────────────────────────────────────────────────────────
# Redis (fakeredis, sem instância real necessária)
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def redis_fake() -> fakeredis.FakeRedis:
    """Instância fakeredis sincronizada para uso em testes que precisam de cache."""
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture()
def redis_fake_async() -> fakeredis.aioredis.FakeRedis:
    """Instância fakeredis assíncrona."""
    return fakeredis.aioredis.FakeRedis(decode_responses=True)


# ─────────────────────────────────────────────────────────────────────────────
# App FastAPI + cliente HTTP de teste
# ─────────────────────────────────────────────────────────────────────────────
@pytest_asyncio.fixture()
async def cliente(sessao_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """
    Cliente HTTP assíncrono apontando para a FastAPI com banco de testes.
    Injeta a sessão de teste via override de dependência.
    """
    app = criar_aplicacao()

    async def _sobrepor_sessao() -> AsyncGenerator[AsyncSession, None]:
        yield sessao_db

    app.dependency_overrides[obter_sessao] = _sobrepor_sessao

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────────────────────
# Dados de fábrica — Fixtures reutilizáveis
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def dados_usuario_valido() -> dict:
    """Payload de registro de usuário válido."""
    uid = str(uuid.uuid4())[:8]
    return {
        "nome": f"Usuário Teste {uid}",
        "email": f"teste_{uid}@afiliadoia.com.br",
        "senha": "Senha@Forte123",
    }


@pytest.fixture()
def dados_persona_valida() -> dict:
    """Payload para criar uma persona válida."""
    return {
        "nome": "Persona Tecnologia",
        "descricao_perfil": "Perfil voltado para produtos de tecnologia e eletrônicos",
        "categorias_interesse": ["tecnologia", "informatica", "eletronicos"],
        "tom_de_voz": "Técnico mas acessível, com emojis moderados",
        "pontuacao_minima": 7.0,
    }


@pytest.fixture()
def dados_oferta_valida() -> dict:
    """Payload simulando uma oferta capturada do Mercado Livre."""
    return {
        "marketplace": "ml",
        "id_produto_externo": f"MLB{uuid.uuid4().int % 10**10}",
        "titulo": "Notebook Samsung Galaxy Book2 Pro Intel Core i5",
        "descricao": "Notebook ultrafino com bateria de longa duração",
        "categorias": ["notebook", "tecnologia", "informatica"],
        "preco_atual": "2499.90",
        "preco_original": "3199.00",
        "percentual_desconto": "21.85",
        "nota_media": "4.8",
        "quantidade_avaliacoes": 1247,
        "quantidade_vendas": 3820,
        "url_produto": "https://www.mercadolivre.com.br/p/MLB12345678",
        "url_imagem": "https://http2.mlstatic.com/D_NQ_NP_123456.jpg",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Mocks de serviços externos
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def mock_gemini():
    """Mock do cliente Google Gemini AI — evita chamadas reais à API."""
    with patch("app.modulos.classificador.gemini.genai") as mock:
        modelo_mock = MagicMock()
        modelo_mock.generate_content = AsyncMock(
            return_value=MagicMock(
                text='{"pontuacao": 8.5, "aprovado": true, "motivo": "Alta relevância", "destaque_principal": "Desconto de 21%"}'
            )
        )
        mock.GenerativeModel.return_value = modelo_mock
        yield mock


@pytest.fixture()
def mock_stripe():
    """Mock do Stripe — evita cobranças reais durante testes."""
    with patch("app.modulos.cobranca.stripe.stripe") as mock:
        mock.Customer.create.return_value = MagicMock(id="cus_test_123")
        mock.Subscription.create.return_value = MagicMock(
            id="sub_test_123",
            status="trialing",
            trial_end=9999999999,
        )
        mock.Webhook.construct_event = MagicMock(
            return_value={"type": "checkout.session.completed", "data": {"object": {}}}
        )
        yield mock


@pytest.fixture()
def mock_evolution_api():
    """Mock do Docker SDK e Evolution API — sem containers reais."""
    with (
        patch("app.modulos.publicador.evolution.docker.from_env") as mock_docker,
        patch("app.modulos.publicador.evolution.httpx.AsyncClient") as mock_http,
    ):
        container_mock = MagicMock()
        container_mock.id = "abc123containerid"
        container_mock.status = "running"
        mock_docker.return_value.containers.run.return_value = container_mock
        mock_docker.return_value.containers.get.return_value = container_mock

        resposta_mock = AsyncMock()
        resposta_mock.json.return_value = {"status": "open", "instance": {"state": "open"}}
        resposta_mock.raise_for_status = MagicMock()
        mock_http.return_value.__aenter__.return_value.post.return_value = resposta_mock
        mock_http.return_value.__aenter__.return_value.get.return_value = resposta_mock

        yield {"docker": mock_docker, "http": mock_http}


@pytest.fixture()
def mock_smtp():
    """Mock do SMTP para evitar envio de e-mails reais em testes."""
    with patch("aiosmtplib.send") as mock:
        mock.return_value = AsyncMock()
        yield mock
