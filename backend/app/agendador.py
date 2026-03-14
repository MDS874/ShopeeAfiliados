"""
Módulo: agendador.py
Responsabilidade: APScheduler — dispara jobs periódicos de scraping e processamento.
Executa como processo separado (container 'agendador' no docker-compose).

Jobs configurados:
  - Scraping Mercado Livre: a cada 2 horas
  - Scraping Amazon: a cada 3 horas (Fase 6)
  - Scraping Shopee: a cada 4 horas (Fase 6)
  - Atualização de métricas: a cada 6 horas
  - Verificação de trial expirado: diariamente às 8h

Implementação completa dos handlers: Fase 4
"""
import logging
import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED

from app.nucleo.registrador import configurar_logging, obter_logger

configurar_logging()
logger = obter_logger("afiliadoia.agendador")


def ao_executar_job(evento):
    if evento.exception:
        logger.error(
            "Job falhou",
            extra={"job_id": evento.job_id, "erro": str(evento.exception)},
        )
    else:
        logger.info("Job executado", extra={"job_id": evento.job_id})


def disparar_scraping_mercado_livre() -> None:
    """Dispara task Celery de scraping do Mercado Livre."""
    from app.worker import tarefa_scraping_marketplace
    tarefa_scraping_marketplace.delay("ml")
    logger.info("Job: scraping Mercado Livre enfileirado")


def disparar_scraping_amazon() -> None:
    """Dispara task Celery de scraping da Amazon (Fase 6)."""
    from app.worker import tarefa_scraping_marketplace
    tarefa_scraping_marketplace.delay("amazon")
    logger.info("Job: scraping Amazon enfileirado")


def disparar_scraping_shopee() -> None:
    """Dispara task Celery de scraping da Shopee (Fase 6)."""
    from app.worker import tarefa_scraping_marketplace
    tarefa_scraping_marketplace.delay("shopee")
    logger.info("Job: scraping Shopee enfileirado")


def disparar_atualizacao_metricas() -> None:
    """Dispara tasks de atualização de métricas para todos os usuários ativos."""
    logger.info("Job: atualização de métricas enfileirada — Implementação: Fase 4")


def verificar_trials_expirados() -> None:
    """Verifica trials expirados e processa conversão/cancelamento."""
    logger.info("Job: verificação de trials — Implementação: Fase 2")


def iniciar_agendador() -> None:
    """Inicializa e executa o APScheduler em modo blocking."""
    scheduler = BlockingScheduler(timezone="America/Sao_Paulo")
    scheduler.add_listener(ao_executar_job, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)

    # ── Jobs de scraping ──────────────────────────────────
    scheduler.add_job(
        disparar_scraping_mercado_livre,
        trigger=IntervalTrigger(hours=2),
        id="scraping_ml",
        name="Scraping Mercado Livre",
        replace_existing=True,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        disparar_scraping_amazon,
        trigger=IntervalTrigger(hours=3),
        id="scraping_amazon",
        name="Scraping Amazon",
        replace_existing=True,
    )
    scheduler.add_job(
        disparar_scraping_shopee,
        trigger=IntervalTrigger(hours=4),
        id="scraping_shopee",
        name="Scraping Shopee",
        replace_existing=True,
    )

    # ── Atualização de métricas ────────────────────────────
    scheduler.add_job(
        disparar_atualizacao_metricas,
        trigger=IntervalTrigger(hours=6),
        id="metricas",
        name="Atualização de Métricas",
        replace_existing=True,
    )

    # ── Verificação de trials diária (08h BRT) ────────────
    scheduler.add_job(
        verificar_trials_expirados,
        trigger=CronTrigger(hour=8, minute=0),
        id="verificar_trials",
        name="Verificação de Trials",
        replace_existing=True,
    )

    try:
        logger.info(
            "Agendador APScheduler iniciado",
            extra={"total_jobs": len(scheduler.get_jobs())},
        )
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Agendador encerrado")
        scheduler.shutdown()


if __name__ == "__main__":
    iniciar_agendador()
