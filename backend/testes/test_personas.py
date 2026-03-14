"""
Testes — Endpoints de personas e grupos WhatsApp.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import criar_aplicacao
from app.nucleo.banco import obter_sessao
from app.nucleo.seguranca import criar_token_acesso


def _token(uid: uuid.UUID) -> str:
    return criar_token_acesso({"sub": str(uid)})


def _plano_mock(max_personas=3, max_grupos=5):
    p = MagicMock()
    p.id = uuid.uuid4()
    p.nome = "Starter"
    p.max_personas = max_personas
    p.max_grupos_por_persona = max_grupos
    p.max_publicacoes_dia = 50
    p.marketplaces_permitidos = ["ml", "amazon"]
    p.duracao_trial_dias = 7
    return p


def _usuario_mock(plano=None):
    from app.modelos.usuario import StatusUsuario
    u = MagicMock()
    u.id = uuid.uuid4()
    u.nome = "Usuário Teste"
    u.email = "teste@personas.com"
    u.status = StatusUsuario.ATIVO
    u.plano = plano or _plano_mock()
    u.trial_expira_em = None
    u.criado_em = datetime.now(timezone.utc)
    return u


def _persona_mock(usuario_id: uuid.UUID):
    p = MagicMock()
    p.id = uuid.uuid4()
    p.usuario_id = usuario_id
    p.nome = "Gamer Tech"
    p.descricao_perfil = "Público jovem interessado em tecnologia e jogos"
    p.categorias_interesse = ["tecnologia", "games", "eletrônicos"]
    p.tom_de_voz = "Informal, animado, use emojis"
    p.pontuacao_minima = 7.0
    p.ativa = True
    p.criado_em = datetime.now(timezone.utc)
    return p


def _grupo_mock(persona_id: uuid.UUID):
    g = MagicMock()
    g.id = uuid.uuid4()
    g.persona_id = persona_id
    g.id_grupo_whatsapp = "120363XXXXXXXXXXX@g.us"
    g.nome = "Grupo Gamer Brasil"
    g.membros_estimados = 150
    g.ativo = True
    g.criado_em = datetime.now(timezone.utc)
    return g


def _app_com_usuario(usuario):
    """Cria app com usuário já autenticado (sessao mockada para auth)."""
    app = criar_aplicacao()
    sessao_mock = AsyncMock()
    res_user = MagicMock(); res_user.scalar_one_or_none.return_value = usuario
    sessao_mock.execute.return_value = res_user
    sessao_mock.scalar = AsyncMock(return_value=0)
    sessao_mock.add = MagicMock()
    sessao_mock.commit = AsyncMock()
    sessao_mock.refresh = AsyncMock()

    async def _sessao():
        yield sessao_mock

    app.dependency_overrides[obter_sessao] = _sessao
    return app, sessao_mock


# ─────────────────────────────────────────────────────────────────────────────
# Testes: GET /personas
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_listar_personas_vazio():
    """Listar personas sem nenhuma criada deve retornar total=0."""
    usuario = _usuario_mock()
    app, sessao_mock = _app_com_usuario(usuario)

    # execute retorna lista vazia; scalar retorna 0 para count
    res_list = MagicMock()
    res_list.scalars.return_value.all.return_value = []
    sessao_mock.execute.side_effect = [
        MagicMock(scalar_one_or_none=MagicMock(return_value=usuario)),  # auth
        MagicMock(scalar=MagicMock(return_value=0)),                    # count total
        res_list,                                                        # lista
    ]
    sessao_mock.scalar = AsyncMock(side_effect=[0, 0])

    token = _token(usuario.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/personas", headers={"Authorization": f"Bearer {token}"})

    app.dependency_overrides.clear()
    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert dados["total"] == 0
    assert dados["itens"] == []


# ─────────────────────────────────────────────────────────────────────────────
# Testes: POST /personas
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_criar_persona_sucesso():
    """Criação de persona dentro do limite do plano deve retornar 201."""
    usuario = _usuario_mock(_plano_mock(max_personas=3))
    nova_persona = _persona_mock(usuario.id)

    app, sessao_mock = _app_com_usuario(usuario)

    # scalar: 0 personas existentes (dentro do limite)
    sessao_mock.scalar = AsyncMock(return_value=0)

    async def mock_refresh(obj):
        obj.id = nova_persona.id
        obj.criado_em = nova_persona.criado_em
        obj.ativa = True

    sessao_mock.refresh = mock_refresh

    token = _token(usuario.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/personas",
            json={
                "nome": "Gamer Tech",
                "descricao_perfil": "Público jovem interessado em tecnologia e jogos online",
                "categorias_interesse": ["tecnologia", "games"],
                "tom_de_voz": "Informal, animado, use emojis nas mensagens",
                "pontuacao_minima": 7.0,
            },
            headers={"Authorization": f"Bearer {token}"},
        )

    app.dependency_overrides.clear()
    assert resp.status_code == 201
    assert resp.json()["dados"]["nome"] == "Gamer Tech"


@pytest.mark.asyncio
async def test_criar_persona_limite_atingido():
    """Criação de persona acima do limite deve retornar HTTP 402."""
    plano = _plano_mock(max_personas=1)
    usuario = _usuario_mock(plano)

    app, sessao_mock = _app_com_usuario(usuario)
    # 1 persona existente == limite máximo
    sessao_mock.scalar = AsyncMock(return_value=1)

    token = _token(usuario.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/personas",
            json={
                "nome": "Segunda Persona",
                "descricao_perfil": "Outra persona que ultrapassa o limite do plano",
                "categorias_interesse": ["moda"],
                "tom_de_voz": "Elegante e sofisticado",
                "pontuacao_minima": 6.0,
            },
            headers={"Authorization": f"Bearer {token}"},
        )

    app.dependency_overrides.clear()
    assert resp.status_code == 402


@pytest.mark.asyncio
async def test_criar_persona_sem_autenticacao():
    """Criação de persona sem token deve retornar HTTP 401."""
    app = criar_aplicacao()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/personas", json={
            "nome": "Qualquer",
            "descricao_perfil": "x" * 20,
            "categorias_interesse": ["tech"],
            "tom_de_voz": "qualquer tom de voz",
        })
    assert resp.status_code == 401


# ─────────────────────────────────────────────────────────────────────────────
# Testes: GET /personas/{id}
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_obter_persona_nao_encontrada():
    """GET /personas/{id} com ID de outro usuário deve retornar HTTP 404."""
    usuario = _usuario_mock()
    app, sessao_mock = _app_com_usuario(usuario)

    # persona não pertence ao usuário (retorna None)
    res_persona = MagicMock(); res_persona.scalar_one_or_none.return_value = None
    sessao_mock.execute.side_effect = [
        MagicMock(scalar_one_or_none=MagicMock(return_value=usuario)),  # auth
        res_persona,                                                      # busca persona
    ]

    token = _token(usuario.id)
    pid = uuid.uuid4()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get(f"/personas/{pid}", headers={"Authorization": f"Bearer {token}"})

    app.dependency_overrides.clear()
    assert resp.status_code == 404


# ─────────────────────────────────────────────────────────────────────────────
# Testes: DELETE /personas/{id} (soft delete)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_desativar_persona():
    """DELETE /personas/{id} deve setar ativa=False e retornar 204."""
    usuario = _usuario_mock()
    persona = _persona_mock(usuario.id)

    app, sessao_mock = _app_com_usuario(usuario)
    res_persona = MagicMock(); res_persona.scalar_one_or_none.return_value = persona
    sessao_mock.execute.side_effect = [
        MagicMock(scalar_one_or_none=MagicMock(return_value=usuario)),
        res_persona,
    ]

    token = _token(usuario.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.delete(
            f"/personas/{persona.id}",
            headers={"Authorization": f"Bearer {token}"},
        )

    app.dependency_overrides.clear()
    assert resp.status_code == 204
    # Verifica que ativa foi setado para False
    assert persona.ativa == False


# ─────────────────────────────────────────────────────────────────────────────
# Testes: POST /personas/{id}/grupos
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_vincular_grupo_limite_atingido():
    """Vincular grupo acima do limite do plano deve retornar HTTP 402."""
    plano = _plano_mock(max_grupos=1)
    usuario = _usuario_mock(plano)
    persona = _persona_mock(usuario.id)

    app, sessao_mock = _app_com_usuario(usuario)

    res_persona = MagicMock(); res_persona.scalar_one_or_none.return_value = persona
    sessao_mock.execute.side_effect = [
        MagicMock(scalar_one_or_none=MagicMock(return_value=usuario)),
        res_persona,
    ]
    sessao_mock.scalar = AsyncMock(return_value=1)  # 1 grupo = limite atingido

    token = _token(usuario.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            f"/personas/{persona.id}/grupos",
            json={
                "persona_id": str(persona.id),
                "id_grupo_whatsapp": "999999@g.us",
                "nome": "Segundo Grupo",
                "membros_estimados": 50,
            },
            headers={"Authorization": f"Bearer {token}"},
        )

    app.dependency_overrides.clear()
    assert resp.status_code == 402
