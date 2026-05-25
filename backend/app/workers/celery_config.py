"""
Configuração Central do Celery
Define filas, roteamento e configurações globais.
"""
from celery import Celery
from celery.signals import worker_ready, worker_shutdown
from kombu import Exchange, Queue

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger

_cfg = obter_configuracoes()
logger = obter_logger("afiliadoia.workers")

# ── Instância Celery ──────────────────────────────────────────────────────────
celery_app = Celery(
    "afiliadoia",
    broker=_cfg.celery_broker_url,
    backend=_cfg.celery_result_backend,
)

# ── Definição de Exchanges e Filas ───────────────────────────────────────────
default_exchange = Exchange("afiliadoia", type="direct", durable=True)

# Definir filas explicitamente
celery_app.conf.task_queues = (
    # Fila para tasks relacionadas à Shopee
    Queue(
        "queue_shopee",
        exchange=default_exchange,
        routing_key="shopee",
        queue_arguments={"x-max-priority": 5},
    ),
    # Fila para tasks de IA (Gemini)
    Queue(
        "queue_ai",
        exchange=default_exchange,
        routing_key="ai",
        queue_arguments={"x-max-priority": 7},  # Maior prioridade
    ),
    # Fila para tasks de WhatsApp
    Queue(
        "queue_whatsapp",
        exchange=default_exchange,
        routing_key="whatsapp",
        queue_arguments={"x-max-priority": 8},  # Alta prioridade (envio)
    ),
    # Fila padrão para tasks gerais
    Queue(
        "default",
        exchange=default_exchange,
        routing_key="default",
        queue_arguments={"x-max-priority": 3},
    ),
)

# ── Roteamento de Tasks ──────────────────────────────────────────────────────
celery_app.conf.task_routes = {
    # Shopee
    "app.workers.shopee.tasks.tarefa_buscar_ofertas_shopee": {"queue": "queue_shopee"},
    "app.workers.shopee.tasks.tarefa_scraping_marketplace": {"queue": "queue_shopee"},
    "app.workers.shopee.tasks.tarefa_processar_capturas_shopee": {"queue": "queue_shopee"},
    "app.workers.shopee.tasks.tarefa_expirar_ofertas": {"queue": "queue_shopee"},
    
    # IA (Gemini)
    "app.workers.ai.tasks.tarefa_analisar_produto_shopee": {"queue": "queue_ai"},
    "app.workers.ai.tasks.tarefa_analise_compatibilidade": {"queue": "queue_ai"},
    
    # WhatsApp
    "app.workers.whatsapp.tasks.tarefa_processar_fila_envio": {"queue": "queue_whatsapp"},
    "app.workers.whatsapp.tasks.tarefa_monitorar_grupos": {"queue": "queue_whatsapp"},
    "app.workers.whatsapp.tasks.tarefa_enviar_oferta_shopee_grupos": {"queue": "queue_whatsapp"},
    
    # Geral
    "app.workers.geral.tasks.tarefa_atualizar_metricas": {"queue": "default"},
    "app.workers.geral.tasks.tarefa_enviar_email_trial": {"queue": "default"},
}

# ── Configurações Globais ─────────────────────────────────────────────────────
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="America/Sao_Paulo",
    enable_utc=True,
    
    # Configurações de confiabilidade
    task_acks_late=True,  # Confirma task só após conclusão
    task_reject_on_worker_lost=True,  # Rejeita se worker cair
    worker_prefetch_multiplier=1,  # Pega 1 task por vez
    
    # Retry e timeout
    task_default_retry_delay=60,
    task_max_retries=3,
    task_soft_time_limit=300,  # 5 min soft limit
    task_time_limit=600,  # 10 min hard limit
    
    # Resultados
    result_expires=86400,  # 24h
    result_extended=True,
    
    # Priority
    task_acks_on_failure_or_timeout=True,
    task_default_priority=5,
    
    # Observabilidade
    worker_send_task_events=True,
    task_send_sent_event=True,
)

# ── Configuração de Dead Letter Queue (opcional) ─────────────────────────────
# Para implementar DLQ, adicionar em task_routes:
# "app.workers.*.tasks.*": {
#     "queue": "main",
#     "routing_key": "main",
#     "options": {
#         "x-dead-letter-exchange": "dlx",
#         "x-dead-letter-routing-key": "dlq",
#     },
# }


# ── Signals ───────────────────────────────────────────────────────────────────
@worker_ready.connect
def ao_iniciar_worker(sender=None, **kwargs):
    """Executado quando worker está pronto."""
    logger.info(
        f"Worker Celery iniciado — aguardando tasks",
        extra={"hostname": sender.hostname if sender else "unknown"}
    )


@worker_shutdown.connect
def ao_encerrar_worker(sender=None, **kwargs):
    """Executado ao encerrar worker."""
    logger.info(
        f"Worker Celery encerrado",
        extra={"hostname": sender.hostname if sender else "unknown"}
    )
