"""
Módulo: agendador_refatorado.py
Responsabilidade: APScheduler — dispara jobs periódicos usando workers especializados.
Executa como processo separado (container 'agendador' no docker-compose).

Arquitetura Refatorada (4 workers):
  - WorkerShopee (queue_shopee): Scraping de marketplaces
  - WorkerIAGemini (queue_ai): Classificação com Gemini
  - WorkerWhatsapp (queue_whatsapp): Envio via Evolution API
  - WorkerGeral (default): Tarefas administrativas

Jobs configurados:
  - Scraping Shopee: a cada 30s → WorkerShopee
  - Análise compatibilidade: a cada 5 min → WorkerIAGemini
  - Fila de envio: a cada 60s → WorkerWhatsapp
  - Monitoramento grupos: a cada 5 min → WorkerWhatsapp
  - Métricas: a cada 6 horas → WorkerGeral
  - Verificação trials: diariamente 8h → WorkerGeral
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
    """Listener de eventos APScheduler — loga execução e erros."""
    if evento.exception:
        logger.error(
            "Job falhou",
            extra={"job_id": evento.job_id, "erro": str(evento.exception)},
        )
    else:
        logger.info("Job executado", extra={"job_id": evento.job_id})


# ────────────────────────────────────────────────────────────────────────────────
# WORKERS SHOPEE — Scraping de Marketplaces
# ────────────────────────────────────────────────────────────────────────────────

def disparar_scraping_shopee() -> None:
    """Dispara task Celery de scraping da Shopee → queue_shopee."""
    from app.nucleo.flags import get_flag
    if not get_flag("scraping_shopee_auto"):
        logger.info("Job: scraping Shopee PAUSADO (feature flag desativada)")
        return
    from app.workers.shopee.tasks import tarefa_buscar_ofertas_shopee
    tarefa_buscar_ofertas_shopee.delay()
    logger.info("Job: scraping Shopee enfileirado (WorkerShopee)")


def disparar_processar_capturas_shopee() -> None:
    """Processa capturas Shopee dos grupos monitorados → queue_shopee."""
    from app.workers.shopee.tasks import tarefa_processar_capturas_shopee
    tarefa_processar_capturas_shopee.delay()
    logger.info("Job: processamento de capturas Shopee enfileirado (WorkerShopee)")


def disparar_expirar_ofertas() -> None:
    """Expira produtos Shopee com coleta > 48h → queue_shopee."""
    from app.workers.shopee.tasks import tarefa_expirar_ofertas
    tarefa_expirar_ofertas.delay()
    logger.info("Job: expiração de ofertas enfileirada (WorkerShopee)")


# ────────────────────────────────────────────────────────────────────────────────
# WORKERS IA — Análise com Gemini
# ────────────────────────────────────────────────────────────────────────────────

def disparar_analise_compatibilidade() -> None:
    """Dispara análise automática de compatibilidade produto × persona → queue_ai."""
    from app.workers.ai.tasks import tarefa_analise_compatibilidade
    tarefa_analise_compatibilidade.delay()
    logger.info("Job: análise de compatibilidade enfileirada (WorkerIAGemini)")


# ────────────────────────────────────────────────────────────────────────────────
# WORKERS WHATSAPP — Envio e Monitoramento Evolution API
# ────────────────────────────────────────────────────────────────────────────────

def disparar_processamento_fila_envio() -> None:
    """Dispara worker de processamento da fila de envio com cadenciamento anti-spam → queue_whatsapp."""
    from app.workers.whatsapp.tasks import tarefa_processar_fila_envio
    tarefa_processar_fila_envio.delay()
    logger.info("Job: processamento de fila de envio enfileirado (WorkerWhatsapp)")


def disparar_monitoramento_grupos() -> None:
    """Dispara monitoramento de membros dos grupos WhatsApp → queue_whatsapp."""
    from app.workers.whatsapp.tasks import tarefa_monitorar_grupos
    tarefa_monitorar_grupos.delay()
    logger.info("Job: monitoramento de grupos enfileirado (WorkerWhatsapp)")


def disparar_captura_mensagens_grupos() -> None:
    """Dispara captura automática de mensagens dos grupos monitorados → queue_whatsapp."""
    from app.workers.whatsapp.tasks import tarefa_capturar_mensagens_grupos
    tarefa_capturar_mensagens_grupos.delay()
    logger.info("Job: captura de mensagens (monitoramento automático) enfileirado")


# ────────────────────────────────────────────────────────────────────────────────
# WORKERS GERAL — Tarefas Administrativas
# ────────────────────────────────────────────────────────────────────────────────

def disparar_atualizacao_metricas() -> None:
    """Dispara tasks de atualização de métricas para todos os usuários ativos → default queue."""
    from app.workers.geral.tasks import tarefa_atualizar_metricas
    tarefa_atualizar_metricas.delay()
    logger.info("Job: atualização de métricas enfileirada (WorkerGeral)")


def verificar_trials_expirados() -> None:
    """Verifica trials expirados e processa conversão/cancelamento → default queue."""
    from app.workers.geral.tasks import tarefa_verificar_trials
    tarefa_verificar_trials.delay()
    logger.info("Job: verificação de trials enfileirada (WorkerGeral)")


def disparar_calcular_persona_health() -> None:
    """Calcula e persiste PersonaHealth para todas as personas ativas → default queue."""
    from app.workers.geral.tasks import tarefa_calcular_persona_health
    tarefa_calcular_persona_health.delay()
    logger.info("Job: cálculo de persona health enfileirado (WorkerGeral)")


def disparar_analise_produtos_manuais() -> None:
    """Análise diária retroativa de produtos enviados manualmente → queue_ai."""
    from app.workers.ai.tasks import tarefa_analisar_produtos_manuais
    tarefa_analisar_produtos_manuais.delay()
    logger.info("Job: análise diária de produtos manuais enfileirada (WorkerIA)")


# ────────────────────────────────────────────────────────────────────────────────
# SCHEDULER PRINCIPAL
# ────────────────────────────────────────────────────────────────────────────────

def iniciar_agendador() -> None:
    """Inicializa e executa o APScheduler em modo blocking."""
    scheduler = BlockingScheduler(timezone="America/Sao_Paulo")
    scheduler.add_listener(ao_executar_job, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)

    # ═══════════════════════════════════════════════════════════════════════
    # WORKER SHOPEE — Scraping da Shopee
    # ═══════════════════════════════════════════════════════════════════════

    scheduler.add_job(
        disparar_scraping_shopee,
        trigger=IntervalTrigger(minutes=5),
        id="scraping_shopee",
        name="[Shopee Worker] Scraping Shopee",
        replace_existing=True,
        misfire_grace_time=60,
    )

    scheduler.add_job(
        disparar_processar_capturas_shopee,
        trigger=IntervalTrigger(minutes=5),
        id="capturas_shopee",
        name="[Shopee Worker] Processar Capturas Shopee",
        replace_existing=True,
        misfire_grace_time=120,
        max_instances=1,
    )

    scheduler.add_job(
        disparar_expirar_ofertas,
        trigger=IntervalTrigger(minutes=30),
        id="expirar_ofertas",
        name="[Shopee Worker] Expirar Ofertas > 48h",
        replace_existing=True,
        misfire_grace_time=300,
        max_instances=1,
    )

    # ═══════════════════════════════════════════════════════════════════════
    # WORKER IA — Análise com Gemini
    # ═══════════════════════════════════════════════════════════════════════

    scheduler.add_job(
        disparar_analise_compatibilidade,
        trigger=IntervalTrigger(minutes=5),
        id="persona_matcher",
        name="[AI Worker] Análise Produto × Persona",
        replace_existing=True,
        misfire_grace_time=120,
    )

    # ═══════════════════════════════════════════════════════════════════════
    # WORKER WHATSAPP — Envio e Monitoramento Evolution API
    # ═══════════════════════════════════════════════════════════════════════

    scheduler.add_job(
        disparar_processamento_fila_envio,
        trigger=IntervalTrigger(seconds=60),
        id="send_worker",
        name="[WhatsApp Worker] Processamento Fila de Envio",
        replace_existing=True,
        misfire_grace_time=30,
    )

    scheduler.add_job(
        disparar_monitoramento_grupos,
        trigger=IntervalTrigger(minutes=5),
        id="group_monitor",
        name="[WhatsApp Worker] Monitoramento de Grupos",
        replace_existing=True,
        misfire_grace_time=120,
    )

    scheduler.add_job(
        disparar_captura_mensagens_grupos,
        trigger=IntervalTrigger(minutes=2),
        id="captura_mensagens",
        name="[WhatsApp Worker] Captura Mensagens Grupos Monitorados",
        replace_existing=True,
        misfire_grace_time=60,
    )

    # ═══════════════════════════════════════════════════════════════════════
    # WORKER GERAL — Tarefas Administrativas
    # ═══════════════════════════════════════════════════════════════════════

    scheduler.add_job(
        disparar_atualizacao_metricas,
        trigger=IntervalTrigger(hours=6),
        id="metricas",
        name="[Geral Worker] Atualização de Métricas",
        replace_existing=True,
        misfire_grace_time=300,
    )

    scheduler.add_job(
        verificar_trials_expirados,
        trigger=CronTrigger(hour=8, minute=0, timezone="America/Sao_Paulo"),
        id="verificar_trials",
        name="[Geral Worker] Verificação de Trials",
        replace_existing=True,
        misfire_grace_time=300,
    )

    scheduler.add_job(
        disparar_calcular_persona_health,
        trigger=CronTrigger(hour=3, minute=0, timezone="America/Sao_Paulo"),
        id="persona_health",
        name="[Geral Worker] Cálculo Persona Health Score",
        replace_existing=True,
        misfire_grace_time=600,
    )

    scheduler.add_job(
        disparar_analise_produtos_manuais,
        trigger=CronTrigger(hour=4, minute=0, timezone="America/Sao_Paulo"),
        id="analise_produtos_manuais",
        name="[AI Worker] Análise diária produtos enviados manualmente",
        replace_existing=True,
        misfire_grace_time=1800,
    )

    # ═══════════════════════════════════════════════════════════════════════
    # STARTUP
    # ═══════════════════════════════════════════════════════════════════════

    try:
        logger.info(
            "Agendador APScheduler REFATORADO iniciado",
            extra={
                "total_jobs": len(scheduler.get_jobs()),
                "workers": [
                    "WorkerShopee (queue_shopee)",
                    "WorkerIAGemini (queue_ai)",
                    "WorkerWhatsapp (queue_whatsapp)",
                    "WorkerGeral (default)",
                ],
            },
        )

        # Exibe jobs configurados
        for job in scheduler.get_jobs():
            logger.info(
                f"Job registrado: {job.name}",
                extra={"job_id": job.id, "trigger": str(job.trigger)},
            )

        scheduler.start()

    except (KeyboardInterrupt, SystemExit):
        logger.info("Agendador encerrado pelo usuário")
        scheduler.shutdown()
    except Exception as e:
        logger.critical(f"Erro crítico no agendador: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    iniciar_agendador()
