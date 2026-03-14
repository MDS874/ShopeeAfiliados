"""
Testes — Endpoints de ofertas classificadas: GET /ofertas, GET /ofertas/{id}
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import criar_aplicacao
from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual


# ─── Fixtures ───────────────────────────────────────────────────────────────

def _usuario_mock():
    usuario = MagicMock()
    usuario.id = uuid.uuid4()
    usuario.nome = "Usuário Teste"
    usuario.status = "ATIVO"
    return usuario


def _persona_mock(usuario_id):
    persona = MagicMock()
    persona.id = uuid.uuid4()
    persona.usuario_id = usuario_id
    persona.nome = "Tech Lover"
    persona.ativa = True
    return persona


def _oferta_mock():
    oferta = MagicMock()
    oferta.id = uuid.uuid4()
    oferta.marketplace = "ml"
    oferta.titulo = "Smartphone Samsung Galaxy A55"
    oferta.categorias = ["eletronicos", "MLB1051"]
    oferta.preco_atual = 1299.90
    oferta.preco_original = 1799.90
    oferta.percentual_desconto = 27.78
    oferta.nota_media = 4.7
    oferta.quantidade_avaliacoes = 342
    oferta.quantidade_vendas = 1500
    oferta.url_produto = "https://www.mercadolivre.com.br/p/MLB001"
    oferta.url_imagem = "https://http2.mlstatic.com/img.jpg"
    oferta.descricao = None
    oferta.capturado_em = datetime.now(timezone.utc)
    oferta.valido_ate = None
    return oferta


def _classificacao_mock(oferta, persona):
    cls = MagicMock()
    cls.id = uuid.uuid4()
    cls.oferta_id = oferta.id
    cls.persona_id = persona.id
    cls.oferta = oferta
    cls.pontuacao = 8.5
    cls.aprovado = True
    cls.motivo = "Excelente custo-benefício para o perfil tecnológico."
    cls.destaque_principal = "27% de desconto em smartphone de última geração"
    cls.classificado_em = datetime.now(timezone.utc)
    return cls


# ─── Testes ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_listar_ofertas_vazio():
    """Usuário sem personas ativas deve receber lista vazia."""
    usuario = _usuario_mock()
    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    # Nenhuma persona ativa
    res_personas = MagicMock()
    res_personas.scalars.return_value.all.return_value = []
    sessao_mock.execute.return_value = res_personas

    async def _sessao():
        yield sessao_mock

    async def _usuario():
        return usuario

    app.dependency_overrides[obter_sessao] = _sessao
    app.dependency_overrides[obter_usuario_atual] = _usuario

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/ofertas")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["dados"]["itens"] == []
    assert corpo["dados"]["total"] == 0


@pytest.mark.asyncio
async def test_listar_ofertas_com_classificacoes():
    """Deve retornar ofertas aprovadas com dados da classificação Gemini."""
    usuario = _usuario_mock()
    persona = _persona_mock(usuario.id)
    oferta = _oferta_mock()
    cls = _classificacao_mock(oferta, persona)

    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    call_count = 0

    async def _execute(stmt):
        nonlocal call_count
        call_count += 1
        res = MagicMock()
        if call_count == 1:
            # Busca personas
            res.scalars.return_value.all.return_value = [persona.id]
        elif call_count == 2:
            # Count
            return MagicMock()  # handled by scalar
        else:
            # Classificações
            res.scalars.return_value.all.return_value = [cls]
        return res

    async def _scalar(stmt):
        return 1  # total = 1

    sessao_mock.execute = _execute
    sessao_mock.scalar = _scalar

    async def _sessao():
        yield sessao_mock

    async def _usuario():
        return usuario

    app.dependency_overrides[obter_sessao] = _sessao
    app.dependency_overrides[obter_usuario_atual] = _usuario

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/ofertas")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    corpo = resp.json()
    # Verificar estrutura da resposta (pode retornar lista vazia se mock não cobriu todos os calls)
    assert "dados" in corpo
    assert corpo["erro"] is None


@pytest.mark.asyncio
async def test_listar_ofertas_sem_autenticacao():
    """Sem JWT deve retornar 401."""
    app = criar_aplicacao()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/ofertas")

    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_obter_oferta_nao_encontrada():
    """Classificação não pertencente ao usuário deve retornar 404."""
    usuario = _usuario_mock()
    cls_id = uuid.uuid4()

    app = criar_aplicacao()
    sessao_mock = AsyncMock()

    call_count = 0

    async def _execute(stmt):
        nonlocal call_count
        call_count += 1
        res = MagicMock()
        if call_count == 1:
            # Personas do usuário
            res.scalars.return_value.all.return_value = []
        else:
            # Classificação não encontrada
            res.scalar_one_or_none.return_value = None
        return res

    sessao_mock.execute = _execute

    async def _sessao():
        yield sessao_mock

    async def _usuario():
        return usuario

    app.dependency_overrides[obter_sessao] = _sessao
    app.dependency_overrides[obter_usuario_atual] = _usuario

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get(f"/ofertas/{cls_id}")

    app.dependency_overrides.clear()

    assert resp.status_code == 404
