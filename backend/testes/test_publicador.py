"""
Testes — ClienteEvolutionAPI (evolution.py) e controle de frequência.
"""
import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch, call

import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.modulos.publicador.evolution import ClienteEvolutionAPI


# ─── Fixtures comuns ─────────────────────────────────────────────────────────

BASE_URL = "http://evolution-api:8080"
TOKEN = "test-token-uuid"
INSTANCIA = "usuario_abc123"
ID_GRUPO = "120363123456789@g.us"
MENSAGEM = f"🎧 Fone Sony 34% OFF!\nR$1.499 (era R$2.299)\n👉 https://www.ml.com.br/p/MLB1"


# ─── ClienteEvolutionAPI.enviar_mensagem ──────────────────────────────────────

@pytest.mark.asyncio
async def test_enviar_mensagem_sucesso():
    """Envia mensagem com sucesso e retorna resposta da API."""
    cliente = ClienteEvolutionAPI(BASE_URL, TOKEN, INSTANCIA)
    resposta_esperada = {"key": {"id": "abc123"}, "status": "PENDING"}

    mock_response = MagicMock()
    mock_response.json.return_value = resposta_esperada
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = mock_ctx
        mock_ctx.__aexit__.return_value = False
        mock_ctx.post = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_ctx

        result = await cliente.enviar_mensagem(ID_GRUPO, MENSAGEM)

    assert result == resposta_esperada
    mock_ctx.post.assert_called_once()
    call_args = mock_ctx.post.call_args
    assert f"/message/sendText/{INSTANCIA}" in call_args[0][0]
    payload = call_args[1]["json"]
    assert payload["number"] == ID_GRUPO
    assert payload["text"] == MENSAGEM


@pytest.mark.asyncio
async def test_enviar_mensagem_erro_http_propaga():
    """Erro HTTP 4xx/5xx é propagado como exceção."""
    cliente = ClienteEvolutionAPI(BASE_URL, TOKEN, INSTANCIA)

    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Forbidden", request=MagicMock(), response=MagicMock()
    )

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = mock_ctx
        mock_ctx.__aexit__.return_value = False
        mock_ctx.post = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_ctx

        with pytest.raises(httpx.HTTPStatusError):
            await cliente.enviar_mensagem(ID_GRUPO, MENSAGEM)


@pytest.mark.asyncio
async def test_enviar_mensagem_inclui_header_apikey():
    """Verifica que o token é enviado no header 'apikey'."""
    cliente = ClienteEvolutionAPI(BASE_URL, TOKEN, INSTANCIA)

    mock_response = MagicMock()
    mock_response.json.return_value = {}
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = mock_ctx
        mock_ctx.__aexit__.return_value = False
        mock_ctx.post = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_ctx

        await cliente.enviar_mensagem(ID_GRUPO, MENSAGEM)

    headers = mock_ctx.post.call_args[1]["headers"]
    assert headers["apikey"] == TOKEN


# ─── ClienteEvolutionAPI.obter_status_conexao ────────────────────────────────

@pytest.mark.asyncio
async def test_obter_status_conexao_conectado():
    """Retorna 'open' quando a API confirma conexão."""
    cliente = ClienteEvolutionAPI(BASE_URL, TOKEN, INSTANCIA)
    api_response = {"instance": {"instanceName": INSTANCIA, "state": "open"}}

    mock_response = MagicMock()
    mock_response.json.return_value = api_response
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = mock_ctx
        mock_ctx.__aexit__.return_value = False
        mock_ctx.get = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_ctx

        status = await cliente.obter_status_conexao()

    assert status == "open"


@pytest.mark.asyncio
async def test_obter_status_conexao_desconectado():
    """Retorna 'close' quando a API não reporta estado."""
    cliente = ClienteEvolutionAPI(BASE_URL, TOKEN, INSTANCIA)
    api_response = {"instance": {"state": "close"}}

    mock_response = MagicMock()
    mock_response.json.return_value = api_response
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = mock_ctx
        mock_ctx.__aexit__.return_value = False
        mock_ctx.get = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_ctx

        status = await cliente.obter_status_conexao()

    assert status == "close"


# ─── ClienteEvolutionAPI.listar_grupos ──────────────────────────────────────

@pytest.mark.asyncio
async def test_listar_grupos_retorna_lista():
    """Lista grupos quando API retorna array."""
    cliente = ClienteEvolutionAPI(BASE_URL, TOKEN, INSTANCIA)
    grupos_esperados = [
        {"id": "120363AAA@g.us", "subject": "Grupo Tech"},
        {"id": "120363BBB@g.us", "subject": "Grupo Promos"},
    ]

    mock_response = MagicMock()
    mock_response.json.return_value = grupos_esperados
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = mock_ctx
        mock_ctx.__aexit__.return_value = False
        mock_ctx.get = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_ctx

        grupos = await cliente.listar_grupos()

    assert grupos == grupos_esperados
    assert len(grupos) == 2


@pytest.mark.asyncio
async def test_listar_grupos_formato_objeto_com_groups():
    """Lista grupos quando API retorna dict com chave 'groups'."""
    cliente = ClienteEvolutionAPI(BASE_URL, TOKEN, INSTANCIA)
    grupos_lista = [{"id": "120363AAA@g.us", "subject": "Grupo Tech"}]
    api_response = {"groups": grupos_lista}

    mock_response = MagicMock()
    mock_response.json.return_value = api_response
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = mock_ctx
        mock_ctx.__aexit__.return_value = False
        mock_ctx.get = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_ctx

        grupos = await cliente.listar_grupos()

    assert grupos == grupos_lista


# ─── Controle de Frequência ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_verificar_limite_diario_ilimitado():
    """Plano com max_publicacoes_dia=-1 sempre permite publicar."""
    from app.modulos.publicador.controle_frequencia import verificar_limite_diario

    sessao = AsyncMock(spec=AsyncSession)
    resultado_mock = MagicMock()
    resultado_mock.scalar_one.return_value = 500
    sessao.execute = AsyncMock(return_value=resultado_mock)

    plano = MagicMock()
    plano.max_publicacoes_dia = -1

    usuario_id = uuid.uuid4()
    pode, total = await verificar_limite_diario(sessao, usuario_id, plano)

    assert pode is True
    assert total == 500


@pytest.mark.asyncio
async def test_verificar_limite_diario_abaixo_do_limite():
    """Publicações abaixo do limite → pode publicar."""
    from app.modulos.publicador.controle_frequencia import verificar_limite_diario

    sessao = AsyncMock(spec=AsyncSession)
    resultado_mock = MagicMock()
    resultado_mock.scalar_one.return_value = 8
    sessao.execute = AsyncMock(return_value=resultado_mock)

    plano = MagicMock()
    plano.max_publicacoes_dia = 10

    usuario_id = uuid.uuid4()
    pode, total = await verificar_limite_diario(sessao, usuario_id, plano)

    assert pode is True
    assert total == 8


@pytest.mark.asyncio
async def test_verificar_limite_diario_atingido():
    """Publicações igual ao limite → não pode publicar."""
    from app.modulos.publicador.controle_frequencia import verificar_limite_diario

    sessao = AsyncMock(spec=AsyncSession)
    resultado_mock = MagicMock()
    resultado_mock.scalar_one.return_value = 10
    sessao.execute = AsyncMock(return_value=resultado_mock)

    plano = MagicMock()
    plano.max_publicacoes_dia = 10

    usuario_id = uuid.uuid4()
    pode, total = await verificar_limite_diario(sessao, usuario_id, plano)

    assert pode is False
    assert total == 10


@pytest.mark.asyncio
async def test_verificar_duplicata_encontrada():
    """Retorna True quando o par (oferta_id, grupo_id) já existe."""
    from app.modulos.publicador.controle_frequencia import verificar_duplicata

    sessao = AsyncMock(spec=AsyncSession)
    resultado_mock = MagicMock()
    resultado_mock.scalar_one_or_none.return_value = uuid.uuid4()  # encontrou
    sessao.execute = AsyncMock(return_value=resultado_mock)

    eh_duplicata = await verificar_duplicata(sessao, uuid.uuid4(), uuid.uuid4())
    assert eh_duplicata is True


@pytest.mark.asyncio
async def test_verificar_duplicata_nao_encontrada():
    """Retorna False quando o par (oferta_id, grupo_id) é novo."""
    from app.modulos.publicador.controle_frequencia import verificar_duplicata

    sessao = AsyncMock(spec=AsyncSession)
    resultado_mock = MagicMock()
    resultado_mock.scalar_one_or_none.return_value = None  # não encontrou
    sessao.execute = AsyncMock(return_value=resultado_mock)

    eh_duplicata = await verificar_duplicata(sessao, uuid.uuid4(), uuid.uuid4())
    assert eh_duplicata is False
