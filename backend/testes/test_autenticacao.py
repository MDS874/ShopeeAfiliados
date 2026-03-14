"""
Testes — Endpoints de autenticação: /auth/registrar, /auth/login, /auth/login/form
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import criar_aplicacao
from app.nucleo.banco import obter_sessao


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture()
def plano_free_mock():
    plano = MagicMock()
    plano.id = uuid.uuid4()
    plano.nome = "Free"
    plano.preco_mensal = 0.0
    plano.max_personas = 1
    plano.max_grupos_por_persona = 1
    plano.max_publicacoes_dia = 10
    plano.marketplaces_permitidos = ["ml"]
    plano.duracao_trial_dias = 7
    plano.stripe_price_id = None
    plano.ativo = True
    return plano


@pytest.fixture()
def usuario_mock(plano_free_mock):
    from app.modelos.usuario import StatusUsuario
    usuario = MagicMock()
    usuario.id = uuid.uuid4()
    usuario.nome = "João Teste"
    usuario.email = "joao@teste.com"
    usuario.status = StatusUsuario.ATIVO
    usuario.plano = plano_free_mock
    usuario.plano_id = plano_free_mock.id
    usuario.trial_expira_em = datetime.now(timezone.utc) + timedelta(days=7)
    usuario.criado_em = datetime.now(timezone.utc)
    usuario.perfil_admin = False
    return usuario


@pytest.fixture()
def app_com_sessao_mock(usuario_mock, plano_free_mock):
    """App FastAPI com sessão de banco mocada."""
    from app.nucleo.seguranca import hashear_senha
    usuario_mock.senha_hash = hashear_senha("Senha@Forte123")

    app = criar_aplicacao()

    sessao_mock = AsyncMock()

    # Primeira chamada (verificar email existente) retorna None
    # Segunda chamada (buscar plano Free) retorna o plano mock
    resultado_email = MagicMock()
    resultado_email.scalar_one_or_none.return_value = None

    resultado_plano = MagicMock()
    resultado_plano.scalar_one_or_none.return_value = plano_free_mock

    sessao_mock.execute.side_effect = [resultado_email, resultado_plano]
    sessao_mock.add = MagicMock()
    sessao_mock.commit = AsyncMock()
    sessao_mock.refresh = AsyncMock(side_effect=lambda obj: setattr(obj, "id", usuario_mock.id) or setattr(obj, "criado_em", usuario_mock.criado_em))

    async def _sessao_fake():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao_fake
    yield app, sessao_mock, usuario_mock
    app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────────────────────
# Testes: POST /auth/registrar
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_registrar_sucesso(plano_free_mock):
    """Registro com dados válidos deve retornar HTTP 201 com token JWT."""
    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    # email não existe
    res_email = MagicMock(); res_email.scalar_one_or_none.return_value = None
    # plano Free encontrado
    res_plano = MagicMock(); res_plano.scalar_one_or_none.return_value = plano_free_mock

    sessao_mock.execute.side_effect = [res_email, res_plano]
    sessao_mock.add = MagicMock()
    sessao_mock.commit = AsyncMock()

    novo_id = uuid.uuid4()

    async def mock_refresh(obj):
        obj.id = novo_id
        obj.criado_em = datetime.now(timezone.utc)

    sessao_mock.refresh = mock_refresh

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/auth/registrar", json={
            "nome": "Maria Silva",
            "email": "maria@teste.com",
            "senha": "Senha@Forte123",
        })

    app.dependency_overrides.clear()

    assert resp.status_code == 201
    corpo = resp.json()
    assert corpo["dados"]["access_token"] is not None
    assert corpo["dados"]["tipo_token"] == "bearer"
    assert corpo["erro"] is None


@pytest.mark.asyncio
async def test_registrar_email_duplicado(usuario_mock):
    """Registro com e-mail já cadastrado deve retornar HTTP 409."""
    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    # email JÁ existe
    res_email = MagicMock(); res_email.scalar_one_or_none.return_value = usuario_mock
    sessao_mock.execute.return_value = res_email

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/auth/registrar", json={
            "nome": "Maria Duplicada",
            "email": "joao@teste.com",
            "senha": "Senha@Forte123",
        })

    app.dependency_overrides.clear()
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_registrar_dados_invalidos():
    """Registro com e-mail inválido deve retornar HTTP 422."""
    app = criar_aplicacao()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/auth/registrar", json={
            "nome": "X",  # muito curto
            "email": "nao-e-email",
            "senha": "abc",  # muito curta
        })

    app.dependency_overrides.clear()
    assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Testes: POST /auth/login
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_login_sucesso(usuario_mock):
    """Login com credenciais válidas deve retornar token JWT."""
    from app.nucleo.seguranca import hashear_senha
    usuario_mock.senha_hash = hashear_senha("Senha@Forte123")

    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    res = MagicMock(); res.scalar_one_or_none.return_value = usuario_mock
    sessao_mock.execute.return_value = res

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/auth/login", json={
            "email": "joao@teste.com",
            "senha": "Senha@Forte123",
        })

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert resp.json()["dados"]["access_token"] is not None


@pytest.mark.asyncio
async def test_login_senha_errada(usuario_mock):
    """Login com senha incorreta deve retornar HTTP 401."""
    from app.nucleo.seguranca import hashear_senha
    usuario_mock.senha_hash = hashear_senha("SenhaCorreta@123")

    app = criar_aplicacao()
    sessao_mock = AsyncMock()
    res = MagicMock(); res.scalar_one_or_none.return_value = usuario_mock
    sessao_mock.execute.return_value = res

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/auth/login", json={
            "email": "joao@teste.com",
            "senha": "SenhaErrada@999",
        })

    app.dependency_overrides.clear()
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_usuario_inexistente():
    """Login com e-mail não cadastrado deve retornar HTTP 401."""
    app = criar_aplicacao()
    sessao_mock = AsyncMock()
    res = MagicMock(); res.scalar_one_or_none.return_value = None
    sessao_mock.execute.return_value = res

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/auth/login", json={
            "email": "naoexiste@teste.com",
            "senha": "Qualquer@123",
        })

    app.dependency_overrides.clear()
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_form_compatibilidade_oauth2(usuario_mock):
    """Endpoint /auth/login/form deve funcionar com form-data para Swagger UI."""
    from app.nucleo.seguranca import hashear_senha
    usuario_mock.senha_hash = hashear_senha("Senha@Forte123")

    app = criar_aplicacao()
    sessao_mock = AsyncMock()
    res = MagicMock(); res.scalar_one_or_none.return_value = usuario_mock
    sessao_mock.execute.return_value = res

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/auth/login/form", data={
            "username": "joao@teste.com",
            "password": "Senha@Forte123",
        })

    app.dependency_overrides.clear()
    assert resp.status_code == 200
    assert "access_token" in resp.json()
