"""
Módulo: modulos/cobranca/webhooks.py
Responsabilidade: Processamento de webhooks do Stripe.
SEGURANÇA: Valida assinatura ANTES de processar qualquer evento.
IDEMPOTÊNCIA: Registra event_id processado para evitar reprocessamento.
Implementação completa: Fase 2

Eventos processados (obrigatórios conforme documento):
  - invoice.paid                           → Confirmar pagamento, ativar plano
  - customer.subscription.deleted         → Cancelar conta
  - invoice.payment_failed                → Suspender, notificar usuário
  - customer.subscription.updated        → Atualizar plano (upgrade/downgrade)
  - customer.subscription.trial_will_end → Enviar emails de aviso (D-3, D-1, D0)
"""
import logging
from typing import Any

import stripe

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.cobranca.webhooks")
_cfg = obter_configuracoes()


def validar_assinatura_webhook(payload: bytes, stripe_signature: str) -> stripe.Event:
    """
    Valida a assinatura do webhook do Stripe usando STRIPE_WEBHOOK_SECRET.
    DEVE ser chamado ANTES de qualquer processamento do evento.

    Args:
        payload: Corpo raw da request (bytes — não parsear antes de validar)
        stripe_signature: Valor do header 'stripe-signature'

    Returns:
        Evento Stripe validado e decodificado.

    Raises:
        stripe.error.SignatureVerificationError: Se assinatura inválida.
    """
    try:
        return stripe.Webhook.construct_event(
            payload=payload,
            sig_header=stripe_signature,
            secret=_cfg.stripe_webhook_secret,
        )
    except stripe.error.SignatureVerificationError as exc:
        logger.warning("Webhook com assinatura inválida bloqueado")
        raise


async def processar_evento(evento: stripe.Event, sessao: Any) -> None:
    """
    Roteador de eventos Stripe para handlers específicos.
    Verifica idempotência antes de processar.
    Implementação: Fase 2
    """
    raise NotImplementedError("Implementação prevista na Fase 2")


# ── Handlers por tipo de evento ───────────────────────────────────────────────

async def _tratar_invoice_paid(evento_data: dict, sessao: Any) -> None:
    """Confirmar pagamento e ativar plano. Implementação: Fase 2"""
    raise NotImplementedError


async def _tratar_subscription_deleted(evento_data: dict, sessao: Any) -> None:
    """Cancelar conta do usuário. Implementação: Fase 2"""
    raise NotImplementedError


async def _tratar_payment_failed(evento_data: dict, sessao: Any) -> None:
    """Suspender conta, enviar email de aviso. Implementação: Fase 2"""
    raise NotImplementedError


async def _tratar_subscription_updated(evento_data: dict, sessao: Any) -> None:
    """Atualizar plano_id do usuário. Se downgrade: suspender excedentes. Implementação: Fase 2"""
    raise NotImplementedError


async def _tratar_trial_will_end(evento_data: dict, sessao: Any) -> None:
    """Enviar email de aviso D-3/D-1/D0. Implementação: Fase 2"""
    raise NotImplementedError
