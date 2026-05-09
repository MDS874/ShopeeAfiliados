"""
Módulo de Workers Especializados
Contém a configuração base do Celery e importa todas as tasks.
"""
from app.workers.celery_config import celery_app

# Importar tasks para registro automático
from app.workers.shopee import tasks as shopee_tasks  # noqa: F401
from app.workers.ai import tasks as ai_tasks  # noqa: F401
from app.workers.whatsapp import tasks as whatsapp_tasks  # noqa: F401
from app.workers.geral import tasks as geral_tasks  # noqa: F401

__all__ = ["celery_app"]
