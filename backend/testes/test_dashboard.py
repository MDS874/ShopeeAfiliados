"""
Testes — Endpoints do dashboard: GET /dashboard/resumo, /grafico, /personas,
/top-ofertas, /status-sistema.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import criar_aplicacao
from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.api.dashboard import _plano_basico, _resolver_periodo, _periodo_anterior


# ─── Fixtures ───────────────────────────────────────────────────────────────

def _plano_mock(nome="Pro", max_pub_dia=100):
    plano = MagicMock()
    plano.nome = nome
    plano.max_publicacoes_dia = max_pub_dia
    return plano


def _usuario_mock(plano_nome="Pro"):
    usuario = MagicMock()
    usuario.id = uuid.uuid4()
    usuario.nome = "Usuário Teste"
    usuario.email = "teste@teste.com"
    usuario.plano = _plano_mock(plano_nome)
    usuario.trial_expira_em = None
    usuario.em_trial = False
    return usuario


def _row_metricas(receita=150.0, cliques=50, conversoes=5):
    """Row-like object for aggregate metrics SELECT."""
    row = MagicMock()
    row.receita = receita
    row.cliques = cliques
    row.conversoes = conversoes
    return row


def _row_grafico(dia="2026-03-10", cliques=20, conversoes=2, receita=60.0):
    row = MagicMock()
    row.dia = dia
    row.cliques = cliques
    row.conversoes = conversoes
    row.receita = receita
    return row


def _row_persona(persona_id=None, nome="Tech Lover", cliques=30, conv=3, receita=90.0, pub=5):
    row = MagicMock()
    row.persona_id = persona_id or uuid.uuid4()
    row.persona_nome = nome
    row.cliques = cliques
    row.conversoes = conv
    row.receita = receita
    row.publicacoes = pub
    return row


def _row_oferta(oferta_id=None, titulo="Fone Sony", marketplace="ml",
                pct_desc=34.0, persona_nome="Tech", cliques=100, conv=10):
    row = MagicMock()
    row.oferta_id = oferta_id or uuid.uuid4()
    row.titulo = titulo
    row.marketplace = marketplace
    row.percentual_desconto = pct_desc
    row.persona_nome = persona_nome
    row.cliques = cliques
    row.conversoes = conv
    return row


async def _app_client(usuario, sessao_mock):
    app = criar_aplicacao()

    async def _sessao():
        yield sessao_mock

    async def _usuario():
        return usuario

    app.dependency_overrides[obter_sessao] = _sessao
    app.dependency_overrides[obter_usuario_atual] = _usuario
    return app


# ─── Testes: funções utilitárias ─────────────────────────────────────────────

def test_plano_basico_true():
    assert _plano_basico("Free") is True
    assert _plano_basico("Starter") is True
    assert _plano_basico("starter") is True


def test_plano_basico_false():
    assert _plano_basico("Pro") is False
    assert _plano_basico("Business") is False
    assert _plano_basico("Enterprise") is False


def test_resolver_periodo_7d():
    inicio, fim = _resolver_periodo("7d", None, None)
    assert fim == date.today()
    assert inicio == date.today() - timedelta(days=6)


def test_resolver_periodo_hoje():
    inicio, fim = _resolver_periodo("hoje", None, None)
    assert inicio == fim == date.today()


def test_resolver_periodo_custom():
    d1 = date(2026, 1, 1)
    d2 = date(2026, 1, 31)
    inicio, fim = _resolver_periodo("custom", d1, d2)
    assert inicio == d1
    assert fim == d2


def test_periodo_anterior():
    inicio = date(2026, 3, 7)
    fim = date(2026, 3, 13)
    i_ant, f_ant = _periodo_anterior(inicio, fim)
    # delta = 7 days
    assert f_ant == date(2026, 3, 6)
    assert i_ant == date(2026, 2, 28)


# ─── Testes: GET /dashboard/resumo ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_resumo_plano_pro():
    """Plano Pro: retorna KPIs com dados do período."""
    usuario = _usuario_mock("Pro")
    sessao_mock = AsyncMock()

    # 4 calls to execute: 2 for current period (metrics + pub count),
    # 2 for previous period (metrics + pub count)
    def _make_metrics_result(receita, cliques, conv):
        row = _row_metricas(receita, cliques, conv)
        res = MagicMock()
        res.one.return_value = row
        return res

    def _make_count_result(n):
        res = MagicMock()
        res.scalar_one.return_value = n
        return res

    sessao_mock.execute = AsyncMock(side_effect=[
        _make_metrics_result(200.0, 80, 8),   # current metrics
        _make_count_result(20),                # current pub count
        _make_metrics_result(100.0, 40, 4),   # previous metrics
        _make_count_result(10),                # previous pub count
    ])

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/resumo")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    corpo = resp.json()
    dados = corpo["dados"]
    assert dados["plano_basico"] is False
    assert dados["kpis"]["cliques"]["valor_atual"] == 80.0
    assert dados["kpis"]["cliques"]["valor_anterior"] == 40.0
    assert dados["kpis"]["cliques"]["variacao_percentual"] == 100.0


@pytest.mark.asyncio
async def test_resumo_plano_free_redireciona_periodo():
    """Plano Free com período 'hoje' deve ser redirecionado para '7d'."""
    usuario = _usuario_mock("Free")
    sessao_mock = AsyncMock()

    def _make_metrics_result():
        row = _row_metricas(0.0, 0, 0)
        res = MagicMock()
        res.one.return_value = row
        return res

    def _make_count_result():
        res = MagicMock()
        res.scalar_one.return_value = 0
        return res

    sessao_mock.execute = AsyncMock(side_effect=[
        _make_metrics_result(), _make_count_result(),
        _make_metrics_result(), _make_count_result(),
    ])

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/resumo?periodo=hoje")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    # Period was redirected to "7d"
    assert resp.json()["dados"]["periodo"] == "7d"


@pytest.mark.asyncio
async def test_resumo_sem_autenticacao():
    """Sem token JWT → 401."""
    app = criar_aplicacao()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/resumo")
    assert resp.status_code == 401


# ─── Testes: GET /dashboard/grafico ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_grafico_retorna_pontos():
    """Retorna série temporal com pontos de dados."""
    usuario = _usuario_mock("Pro")
    sessao_mock = AsyncMock()

    rows = [
        _row_grafico("2026-03-10", 20, 2, 60.0),
        _row_grafico("2026-03-11", 35, 4, 105.0),
    ]
    res = MagicMock()
    res.all.return_value = rows
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/grafico")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    pontos = resp.json()["dados"]["dados"]["pontos"]
    assert len(pontos) == 2
    assert pontos[0]["cliques"] == 20
    assert pontos[1]["cliques"] == 35
    # Pro plan: conversoes and receita are included
    assert pontos[0]["conversoes"] == 2
    assert pontos[0]["receita"] == 60.0


@pytest.mark.asyncio
async def test_grafico_plano_free_mascara_conversoes():
    """Plano Free: conversoes e receita retornam 0."""
    usuario = _usuario_mock("Free")
    sessao_mock = AsyncMock()

    rows = [_row_grafico("2026-03-13", 10, 5, 150.0)]
    res = MagicMock()
    res.all.return_value = rows
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/grafico")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    ponto = resp.json()["dados"]["dados"]["pontos"][0]
    assert ponto["cliques"] == 10
    assert ponto["conversoes"] == 0
    assert ponto["receita"] == 0.0


@pytest.mark.asyncio
async def test_grafico_sem_dados():
    """Sem dados no período → lista vazia de pontos."""
    usuario = _usuario_mock("Pro")
    sessao_mock = AsyncMock()

    res = MagicMock()
    res.all.return_value = []
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/grafico")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert resp.json()["dados"]["dados"]["pontos"] == []


# ─── Testes: GET /dashboard/personas ────────────────────────────────────────

@pytest.mark.asyncio
async def test_personas_retorna_cards():
    """Retorna cards de performance por persona."""
    usuario = _usuario_mock("Pro")
    sessao_mock = AsyncMock()

    pid1 = uuid.uuid4()
    rows = [
        _row_persona(pid1, "Tech Lover", 80, 8, 240.0, 15),
        _row_persona(uuid.uuid4(), "Gamers", 40, 4, 120.0, 8),
    ]
    res = MagicMock()
    res.all.return_value = rows
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/personas")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    personas = resp.json()["dados"]["personas"]
    assert len(personas) == 2
    assert personas[0]["persona_nome"] == "Tech Lover"
    assert personas[0]["cliques"] == 80
    # 240 / (240 + 120) = 66.67%
    assert personas[0]["percentual_receita"] == pytest.approx(66.67, abs=0.01)


@pytest.mark.asyncio
async def test_personas_sem_dados():
    """Sem publicações no período → lista vazia."""
    usuario = _usuario_mock("Free")
    sessao_mock = AsyncMock()

    res = MagicMock()
    res.all.return_value = []
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/personas")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert resp.json()["dados"]["personas"] == []


# ─── Testes: GET /dashboard/top-ofertas ─────────────────────────────────────

@pytest.mark.asyncio
async def test_top_ofertas_plano_pro_limite_10():
    """Plano Pro: limite é 10."""
    usuario = _usuario_mock("Pro")
    sessao_mock = AsyncMock()

    rows = [_row_oferta() for _ in range(5)]
    res = MagicMock()
    res.all.return_value = rows
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/top-ofertas")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert dados["limite"] == 10
    assert len(dados["ofertas"]) == 5


@pytest.mark.asyncio
async def test_top_ofertas_plano_free_limite_3():
    """Plano Free: limite é 3."""
    usuario = _usuario_mock("Free")
    sessao_mock = AsyncMock()

    rows = [_row_oferta() for _ in range(2)]
    res = MagicMock()
    res.all.return_value = rows
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/top-ofertas")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert dados["limite"] == 3


@pytest.mark.asyncio
async def test_top_ofertas_posicao_sequencial():
    """Posições são atribuídas sequencialmente (1, 2, 3...)."""
    usuario = _usuario_mock("Pro")
    sessao_mock = AsyncMock()

    rows = [
        _row_oferta(titulo="Oferta A", cliques=200),
        _row_oferta(titulo="Oferta B", cliques=150),
        _row_oferta(titulo="Oferta C", cliques=100),
    ]
    res = MagicMock()
    res.all.return_value = rows
    sessao_mock.execute = AsyncMock(return_value=res)

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/top-ofertas")
    app.dependency_overrides.clear()

    ofertas = resp.json()["dados"]["ofertas"]
    assert [o["posicao"] for o in ofertas] == [1, 2, 3]


# ─── Testes: GET /dashboard/status-sistema ──────────────────────────────────

@pytest.mark.asyncio
async def test_status_sistema_conectado():
    """Retorna status completo do sistema com instância WhatsApp conectada."""
    usuario = _usuario_mock("Pro")
    sessao_mock = AsyncMock()

    instancia_mock = MagicMock()
    instancia_mock.status = MagicMock()
    instancia_mock.status.value = "conectado"
    instancia_mock.numero_whatsapp = "5511999999999"

    call_count = 0

    async def _execute(stmt):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # InstanciaWhatsapp query
            res = MagicMock()
            res.scalar_one_or_none.return_value = instancia_mock
            return res
        elif call_count == 2:
            # classificacoes_hoje count
            res = MagicMock()
            res.scalar_one.return_value = 35
            return res
        else:
            # publicacoes_hoje count
            res = MagicMock()
            res.scalar_one.return_value = 12
            return res

    sessao_mock.execute = _execute

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/status-sistema")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert dados["whatsapp_status"] == "conectado"
    assert dados["whatsapp_numero"] == "5511999999999"
    assert dados["classificacoes_hoje"] == 35
    assert dados["publicacoes_hoje"] == 12
    assert dados["plano_nome"] == "Pro"
    assert len(dados["scrapers"]) >= 1


@pytest.mark.asyncio
async def test_status_sistema_sem_instancia():
    """Sem instância WhatsApp → status 'pendente'."""
    usuario = _usuario_mock("Free")
    sessao_mock = AsyncMock()

    call_count = 0

    async def _execute(stmt):
        nonlocal call_count
        call_count += 1
        res = MagicMock()
        if call_count == 1:
            res.scalar_one_or_none.return_value = None
        else:
            res.scalar_one.return_value = 0
        return res

    sessao_mock.execute = _execute

    app = await _app_client(usuario, sessao_mock)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/dashboard/status-sistema")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert dados["whatsapp_status"] == "pendente"
    assert dados["whatsapp_numero"] is None
