"""
Testes — Endpoints de cobrança Stripe: /cobranca/checkout, /portal, /webhook.
"""
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import criar_aplicacao
from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _plano_mock(nome="Pro"):
    plano = MagicMock()
    plano.id = uuid.uuid4()
    plano.nome = nome
    plano.stripe_price_id = "price_test_123"
    return plano


def _usuario_mock(stripe_cliente_id=None):
    u = MagicMock()
    u.id = uuid.uuid4()
    u.nome = "Teste User"
    u.email = "teste@teste.com"
    u.stripe_cliente_id = stripe_cliente_id
    u.stripe_assinatura_id = None
    u.plano = _plano_mock()
    return u


async def _build_app(usuario, sessao_mock):
    app = criar_aplicacao()

    async def _sessao():
        yield sessao_mock

    async def _usuario():
        return usuario

    app.dependency_overrides[obter_sessao] = _sessao
    app.dependency_overrides[obter_usuario_atual] = _usuario
    return app


# ─── Tests: POST /cobranca/checkout ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_criar_checkout_sucesso():
    """Checkout cria sessão Stripe e retorna URL."""
    plano_id = str(uuid.uuid4())
    usuario = _usuario_mock(stripe_cliente_id="cus_existing")

    sessao_mock = AsyncMock()
    plano = _plano_mock()
    result_plano = MagicMock()
    result_plano.scalar_one_or_none.return_value = plano
    sessao_mock.execute = AsyncMock(return_value=result_plano)

    fake_session = MagicMock()
    fake_session.url = "https://checkout.stripe.com/pay/cs_test_123"
    fake_session.id = "cs_test_123"

    app = await _build_app(usuario, sessao_mock)

    with patch("stripe.checkout.Session.create", return_value=fake_session):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
            resp = await cli.post("/cobranca/checkout", json={"plano_id": plano_id})

    assert resp.status_code == 200
    dados = resp.json()["dados"]
    assert "https://checkout.stripe.com" in dados["url"]
    assert dados["session_id"] == "cs_test_123"


@pytest.mark.asyncio
async def test_criar_checkout_plano_nao_encontrado():
    """UUID válido mas plano inexistente → 404."""
    plano_id = str(uuid.uuid4())
    usuario = _usuario_mock()

    sessao_mock = AsyncMock()
    result_vazio = MagicMock()
    result_vazio.scalar_one_or_none.return_value = None
    sessao_mock.execute = AsyncMock(return_value=result_vazio)

    app = await _build_app(usuario, sessao_mock)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
        resp = await cli.post("/cobranca/checkout", json={"plano_id": plano_id})

    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_criar_checkout_plano_id_invalido():
    """plano_id que não é UUID → 400."""
    usuario = _usuario_mock()
    app = await _build_app(usuario, AsyncMock())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
        resp = await cli.post("/cobranca/checkout", json={"plano_id": "nao-e-uuid"})

    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_criar_checkout_plano_sem_stripe_price():
    """Plano sem stripe_price_id → 400."""
    plano_id = str(uuid.uuid4())
    usuario = _usuario_mock()

    plano = _plano_mock()
    plano.stripe_price_id = None  # sem price_id

    sessao_mock = AsyncMock()
    result_plano = MagicMock()
    result_plano.scalar_one_or_none.return_value = plano
    sessao_mock.execute = AsyncMock(return_value=result_plano)

    app = await _build_app(usuario, sessao_mock)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
        resp = await cli.post("/cobranca/checkout", json={"plano_id": plano_id})

    assert resp.status_code == 400


# ─── Tests: POST /cobranca/portal ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_acessar_portal_sucesso():
    """Usuário com stripe_cliente_id recebe URL do portal."""
    usuario = _usuario_mock(stripe_cliente_id="cus_abc123")

    fake_portal = MagicMock()
    fake_portal.url = "https://billing.stripe.com/session/test_123"

    app = await _build_app(usuario, AsyncMock())

    with patch("stripe.billing_portal.Session.create", return_value=fake_portal):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
            resp = await cli.post("/cobranca/portal")

    assert resp.status_code == 200
    assert "billing.stripe.com" in resp.json()["dados"]["url"]


@pytest.mark.asyncio
async def test_acessar_portal_sem_stripe_customer():
    """Usuário sem assinatura → 400."""
    usuario = _usuario_mock(stripe_cliente_id=None)
    app = await _build_app(usuario, AsyncMock())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
        resp = await cli.post("/cobranca/portal")

    assert resp.status_code == 400


# ─── Tests: POST /cobranca/webhook ───────────────────────────────────────────

def _evento_fake(tipo: str, dados: dict) -> MagicMock:
    evento = MagicMock()
    evento.__getitem__ = lambda self, key: {
        "type": tipo,
        "data": {"object": dados},
    }[key]
    return evento


def _build_webhook_app():
    """App com sessao mock para testes de webhook (sem auth)."""
    app = criar_aplicacao()

    sessao_mock = AsyncMock()
    app.dependency_overrides[obter_sessao] = lambda: sessao_mock  # type: ignore
    return app, sessao_mock


@pytest.mark.asyncio
async def test_webhook_assinatura_invalida():
    """Signature inválida → 400 sem processar evento."""
    import stripe as _stripe

    app, _ = _build_webhook_app()

    with patch(
        "stripe.Webhook.construct_event",
        side_effect=_stripe.error.SignatureVerificationError("bad sig", sig_header=""),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
            resp = await cli.post(
                "/cobranca/webhook",
                content=b'{"type":"test"}',
                headers={"stripe-signature": "invalid"},
            )

    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_webhook_invoice_paid_ativa_usuario():
    """invoice.paid → usuário recebe status ATIVO."""
    from app.modelos.usuario import StatusUsuario

    app = criar_aplicacao()

    usuario = MagicMock()
    usuario.status = StatusUsuario.SUSPENSO
    usuario.plano_id = uuid.uuid4()

    sessao_mock = AsyncMock()
    res_usuario = MagicMock()
    res_usuario.scalar_one_or_none.return_value = usuario
    sessao_mock.execute = AsyncMock(return_value=res_usuario)
    sessao_mock.commit = AsyncMock()

    app.dependency_overrides[obter_sessao] = lambda: sessao_mock  # type: ignore

    evento_fake = MagicMock()
    evento_fake.__getitem__ = lambda s, k: {
        "type": "invoice.paid",
        "data": {"object": {"customer": "cus_abc"}},
    }[k]

    with patch("stripe.Webhook.construct_event", return_value=evento_fake):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
            resp = await cli.post(
                "/cobranca/webhook",
                content=b"{}",
                headers={"stripe-signature": "valid"},
            )

    assert resp.status_code == 200
    assert usuario.status == StatusUsuario.ATIVO
    sessao_mock.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_webhook_subscription_deleted_cancela_usuario():
    """customer.subscription.deleted → status CANCELADO."""
    from app.modelos.usuario import StatusUsuario

    app = criar_aplicacao()

    usuario = MagicMock()
    usuario.status = StatusUsuario.ATIVO

    sessao_mock = AsyncMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = usuario
    sessao_mock.execute = AsyncMock(return_value=res)
    sessao_mock.commit = AsyncMock()

    app.dependency_overrides[obter_sessao] = lambda: sessao_mock  # type: ignore

    evento_fake = MagicMock()
    evento_fake.__getitem__ = lambda s, k: {
        "type": "customer.subscription.deleted",
        "data": {"object": {"customer": "cus_abc", "items": {"data": []}}},
    }[k]

    with patch("stripe.Webhook.construct_event", return_value=evento_fake):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
            resp = await cli.post(
                "/cobranca/webhook",
                content=b"{}",
                headers={"stripe-signature": "valid"},
            )

    assert resp.status_code == 200
    assert usuario.status == StatusUsuario.CANCELADO


@pytest.mark.asyncio
async def test_webhook_payment_failed_suspende_usuario():
    """invoice.payment_failed → status SUSPENSO."""
    from app.modelos.usuario import StatusUsuario

    app = criar_aplicacao()

    usuario = MagicMock()
    usuario.status = StatusUsuario.ATIVO

    sessao_mock = AsyncMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = usuario
    sessao_mock.execute = AsyncMock(return_value=res)
    sessao_mock.commit = AsyncMock()

    app.dependency_overrides[obter_sessao] = lambda: sessao_mock  # type: ignore

    evento_fake = MagicMock()
    evento_fake.__getitem__ = lambda s, k: {
        "type": "invoice.payment_failed",
        "data": {"object": {"customer": "cus_abc"}},
    }[k]

    with patch("stripe.Webhook.construct_event", return_value=evento_fake):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
            resp = await cli.post(
                "/cobranca/webhook",
                content=b"{}",
                headers={"stripe-signature": "valid"},
            )

    assert resp.status_code == 200
    assert usuario.status == StatusUsuario.SUSPENSO


@pytest.mark.asyncio
async def test_webhook_evento_desconhecido_retorna_ok():
    """Evento desconhecido deve retornar 200 sem crash."""
    app = criar_aplicacao()
    sessao_mock = AsyncMock()
    sessao_mock.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=lambda: None))
    sessao_mock.commit = AsyncMock()
    app.dependency_overrides[obter_sessao] = lambda: sessao_mock  # type: ignore

    evento_fake = MagicMock()
    evento_fake.__getitem__ = lambda s, k: {
        "type": "charge.succeeded",
        "data": {"object": {}},
    }[k]

    with patch("stripe.Webhook.construct_event", return_value=evento_fake):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cli:
            resp = await cli.post(
                "/cobranca/webhook",
                content=b"{}",
                headers={"stripe-signature": "valid"},
            )

    assert resp.status_code == 200
