"""
Testes — Endpoints de usuários: /usuarios/me, /usuarios/me/limites
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import criar_aplicacao
from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.nucleo.seguranca import criar_token_acesso


def _criar_token(usuario_id: uuid.UUID) -> str:
    """Gera token JWT válido para testes."""
    return criar_token_acesso({"sub": str(usuario_id)})


def _usuario_mock(plano=None):
    from app.modelos.usuario import StatusUsuario
    u = MagicMock()
    u.id = uuid.uuid4()
    u.nome = "Teste da Silva"
    u.email = "teste@afiliadoia.com"
    u.status = StatusUsuario.ATIVO
    u.plano = plano
    u.trial_expira_em = datetime.now(timezone.utc) + timedelta(days=5)
    u.criado_em = datetime.now(timezone.utc)
    u.perfil_admin = False
    return u


def _plano_mock():
    p = MagicMock()
    p.id = uuid.uuid4()
    p.nome = "Free"
    p.preco_mensal = 0.0
    p.max_personas = 1
    p.max_grupos_por_persona = 1
    p.max_publicacoes_dia = 10
    p.marketplaces_permitidos = ["ml"]
    p.duracao_trial_dias = 7
    p.stripe_price_id = None
    p.ativo = True
    return p


# ─────────────────────────────────────────────────────────────────────────────
# Testes: GET /usuarios/me
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_obter_usuario_me_sucesso():
    """GET /usuarios/me com token válido deve retornar dados do usuário."""
    plano = _plano_mock()
    usuario = _usuario_mock(plano)

    app = criar_aplicacao()

    # Sessão mock para obter_usuario_atual (busca o user pelo ID do token)
    sessao_mock = AsyncMock()
    res = MagicMock(); res.scalar_one_or_none.return_value = usuario
    sessao_mock.execute.return_value = res

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao

    token = _criar_token(usuario.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/usuarios/me", headers={"Authorization": f"Bearer {token}"})

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert dados["email"] == usuario.email
    assert dados["nome"] == usuario.nome


@pytest.mark.asyncio
async def test_obter_usuario_me_sem_token():
    """GET /usuarios/me sem token deve retornar HTTP 401."""
    app = criar_aplicacao()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/usuarios/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_obter_usuario_me_token_invalido():
    """GET /usuarios/me com token mal-formado deve retornar HTTP 401."""
    app = criar_aplicacao()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/usuarios/me", headers={"Authorization": "Bearer token_invalido_xpto"})
    assert resp.status_code == 401


# ─────────────────────────────────────────────────────────────────────────────
# Testes: GET /usuarios/me/limites
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_verificar_limites_sucesso():
    """GET /usuarios/me/limites deve retornar contagem vs. máximos do plano."""
    plano = _plano_mock()
    usuario = _usuario_mock(plano)

    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    # Primeira execute: busca user pelo token
    res_user = MagicMock(); res_user.scalar_one_or_none.return_value = usuario
    # scalar() chamadas: personas_count e pubs_hoje
    sessao_mock.execute.return_value = res_user
    sessao_mock.scalar = AsyncMock(side_effect=[0, 0])  # 0 personas, 0 publicações hoje

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao
    token = _criar_token(usuario.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/usuarios/me/limites", headers={"Authorization": f"Bearer {token}"})

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert dados["plano_nome"] == "Free"
    assert dados["personas_usadas"] == 0
    assert dados["personas_max"] == 1
    assert dados["publicacoes_max_dia"] == 10
    assert "ml" in dados["marketplaces_disponiveis"]


@pytest.mark.asyncio
async def test_atualizar_nome():
    """PATCH /usuarios/me deve atualizar o nome."""
    plano = _plano_mock()
    usuario = _usuario_mock(plano)

    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    res_user = MagicMock(); res_user.scalar_one_or_none.return_value = usuario
    sessao_mock.execute.return_value = res_user
    sessao_mock.commit = AsyncMock()
    sessao_mock.refresh = AsyncMock()

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao
    token = _criar_token(usuario.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.patch(
            "/usuarios/me",
            json={"nome": "Novo Nome da Silva"},
            headers={"Authorization": f"Bearer {token}"},
        )

    app.dependency_overrides.clear()
    assert resp.status_code == 200
