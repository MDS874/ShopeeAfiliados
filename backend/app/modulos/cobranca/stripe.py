"""
Módulo: modulos/cobranca/stripe.py
Responsabilidade: Integração com Stripe Billing.
  - Criar customer no Stripe durante cadastro
  - Criar subscription trial de 7 dias vinculada ao plano Starter
  - Gerar sessão de Stripe Checkout para upgrades
  - Gerar link do Customer Portal (troca de plano, cartão, cancelamento)
Implementação completa: Fase 2

Fluxo do trial (regras críticas do documento):
  1. Cadastro → criar stripe.Customer + stripe.Subscription(trial_end=now+7d, price=STARTER_PRICE)
  2. D-3, D-1, D0 → enviar email de aviso (via webhook trial_will_end)
  3. Ao expirar → converter para Starter (se cartão cadastrado) ou cancelar
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import stripe

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.cobranca.stripe")
_cfg = obter_configuracoes()

# Inicializar Stripe SDK
stripe.api_key = _cfg.stripe_secret_key


async def criar_cliente_stripe(email: str, nome: str) -> str:
    """
    Cria customer no Stripe.
    Chamado no momento do cadastro do usuário.
    Returns:
        stripe_cliente_id (cus_...)
    Implementação: Fase 2
    """
    raise NotImplementedError("Implementação prevista na Fase 2")


async def criar_assinatura_trial(
    stripe_cliente_id: str,
    stripe_price_id_starter: str,
    dias_trial: int = 7,
) -> str:
    """
    Cria subscription com trial de 7 dias vinculada ao plano Starter.
    Sem cobrança durante o trial. Converte automaticamente ao fim.

    Args:
        stripe_cliente_id: ID do customer no Stripe
        stripe_price_id_starter: Price ID do plano Starter no Stripe
        dias_trial: Duração do trial (padrão: 7 dias)

    Returns:
        stripe_assinatura_id (sub_...)
    Implementação: Fase 2
    """
    raise NotImplementedError("Implementação prevista na Fase 2")


async def criar_sessao_checkout(
    stripe_cliente_id: str,
    stripe_price_id: str,
    url_sucesso: str,
    url_cancelamento: str,
) -> str:
    """
    Cria sessão de Stripe Checkout para upgrade de plano.
    Returns:
        URL da página de pagamento hospedada pelo Stripe.
    Implementação: Fase 2
    """
    raise NotImplementedError("Implementação prevista na Fase 2")


async def criar_link_portal(
    stripe_cliente_id: str,
    url_retorno: str,
) -> str:
    """
    Gera URL do Customer Portal do Stripe.
    O usuário pode: trocar plano, atualizar cartão, cancelar assinatura.
    Returns:
        URL do portal (expira em ~5 minutos).
    Implementação: Fase 2
    """
    raise NotImplementedError("Implementação prevista na Fase 2")
