# 🏗️ Arquitetura de Workers Especializados

## 📋 Visão Geral

Sistema refatorado com **4 workers Celery especializados por domínio** para escalabilidade, isolamento de falhas e extensibilidade multi-marketplace.

### Antes (Monolítico)
```
[api] → [worker único] → [Redis]
          ↓ (sobrecarga)
    todas as tarefas misturadas
```

### Depois (Especializado)
```
[api] → [4 workers independentes] → [Redis queues]
         ├─ WorkerShopee      (queue_shopee, priority:5)
         ├─ WorkerIAGemini    (queue_ai, priority:7)
         ├─ WorkerWhatsapp    (queue_whatsapp, priority:8)
         └─ WorkerGeral       (default, priority:3)
```

---

## 🎯 Workers e Responsabilidades

### 1️⃣ WorkerShopee (`queue_shopee`, priority 5)
**Domínio:** Scraping de marketplaces e integração com APIs externas

#### Tarefas:
- `tarefa_buscar_ofertas_shopee` — Scraping GraphQL API Shopee
- `tarefa_scraping_marketplace(marketplace)` — Router genérico (ML, Amazon, Shopee)

#### Configuração:
```python
# docker-compose-workers.yml
worker_shopee:
  command: celery -A app.workers worker -Q queue_shopee -n worker_shopee@%h --concurrency=2
```

#### Escala Recomendada:
- **Dev:** 1 instância, 2 workers
- **Prod:** 2-4 instâncias, 4 workers (scraping intensivo)

---

### 2️⃣ WorkerIAGemini (`queue_ai`, priority 7)
**Domínio:** Classificação de produtos com Gemini 2.5-flash + análise de compatibilidade

#### Tarefas:
- `tarefa_analisar_produto_shopee` — Classifica produto × todas personas ativas
- `tarefa_analise_compatibilidade` — Processa até 50 produtos PENDENTE por execução

#### Configuração:
```python
worker_ai:
  command: celery -A app.workers worker -Q queue_ai -n worker_ai@%h --concurrency=4
  deploy:
    resources:
      limits:
        cpus: '2'
        memory: 2G
```

#### Escala Recomendada:
- **Dev:** 1 instância, 4 workers
- **Prod:** 3-6 instâncias, 8-16 workers (IA é gargalo)

#### Retry Strategy:
- `max_retries=3`
- `retry_backoff=True` (exponencial: 10s → 20s → 40s)
- `autoretry_for=(GeminiRateLimitError, TimeoutError)`

---

### 3️⃣ WorkerWhatsapp (`queue_whatsapp`, priority 8 ⚡)
**Domínio:** Envio de mensagens via Evolution API + gestão de grupos

#### Tarefas:
- `tarefa_processar_fila_envio` — Processa SendQueue com cadenciamento anti-spam (60s)
- `tarefa_monitorar_grupos` — Verifica membros, auto-cria grupos a 90% (5min)
- `tarefa_enviar_oferta_shopee_grupos` — **DEPRECATED** (use SendQueue)

#### Configuração:
```python
worker_whatsapp:
  command: celery -A app.workers worker -Q queue_whatsapp -n worker_whatsapp@%h --concurrency=3 --max-tasks-per-child=50
```

#### Escala Recomendada:
- **Dev:** 1 instância, 3 workers
- **Prod:** 2-3 instâncias, 6 workers (WhatsApp rate limits)

#### Limites:
- `max_retries=1` (evitar flood)
- `soft_time_limit=180s` (Evolution API timeout)
- `max-tasks-per-child=50` (prevenir memory leaks em conexões)

---

### 4️⃣ WorkerGeral (`default`, priority 3)
**Domínio:** Tarefas administrativas e manutenção

#### Tarefas:
- `tarefa_enviar_email_trial` — Notificação de expiração (SMTP)
- `tarefa_atualizar_metricas(usuario_id)` — Sync com ML API (6h)
- `tarefa_verificar_trials` — Suspenso usuários expirados (diário 8h)

#### Configuração:
```python
worker_geral:
  command: celery -A app.workers worker -Q default -n worker_geral@%h --concurrency=2
```

#### Escala Recomendada:
- **Dev/Prod:** 1 instância, 2 workers

---

## ⚙️ Celery Config Centralizada

**Arquivo:** `app/workers/celery_config.py`

### Queues (Kombu)
```python
task_queues = [
    Queue("queue_shopee", Exchange("afiliadoia", "direct"), routing_key="shopee", priority=5),
    Queue("queue_ai", Exchange("afiliadoia", "direct"), routing_key="ai", priority=7),
    Queue("queue_whatsapp", Exchange("afiliadoia", "direct"), routing_key="whatsapp", priority=8),
    Queue("default", Exchange("afiliadoia", "direct"), routing_key="default", priority=3),
]
```

### Task Routing
```python
task_routes = {
    "app.workers.shopee.tasks.*": {"queue": "queue_shopee"},
    "app.workers.ai.tasks.*": {"queue": "queue_ai"},
    "app.workers.whatsapp.tasks.*": {"queue": "queue_whatsapp"},
    "app.workers.geral.tasks.*": {"queue": "default"},
}
```

### Global Config
```python
task_acks_late = True                # ACK após conclusão (não na recepção)
worker_prefetch_multiplier = 1       # 1 tarefa por worker (evita acúmulo)
task_soft_time_limit = 300           # Soft timeout: 5min
task_time_limit = 600                # Hard timeout: 10min
result_expires = 86400               # Resultados expiram em 1 dia
```

---

## 🔄 APScheduler (Agendador)

**Arquivo:** `app/agendador_refatorado.py`

### Jobs Configurados

| Job | Worker | Intervalo | Descrição |
|-----|--------|-----------|-----------|
| `scraping_shopee` | Shopee | **30s** | Shopee GraphQL API (alta frequência) |
| `persona_matcher` | AI | 5min | Análise compatibilidade produto×persona |
| `send_worker` | WhatsApp | **60s** | Processamento de fila de envio |
| `group_monitor` | WhatsApp | 5min | Monitoramento de grupos (auto-criação) |
| `metricas` | Geral | 6h | Sync métricas ML API |
| `verificar_trials` | Geral | Diário 8h | Suspensão de trials expirados |

> **Nota:** Jobs de Mercado Livre e Amazon serão implementados em workers separados no futuro.

### Exemplo de Job:
```python
def disparar_scraping_shopee() -> None:
    from app.workers.shopee.tasks import tarefa_buscar_ofertas_shopee
    tarefa_buscar_ofertas_shopee.delay()
    logger.info("Job: scraping Shopee enfileirado (WorkerShopee)")

scheduler.add_job(
    disparar_scraping_shopee,
    trigger=IntervalTrigger(hours=4),
    id="scraping_shopee",
    name="[Shopee Worker] Scraping Shopee",
    misfire_grace_time=300,
)
```

---

## 🚀 Deploy

### 1. Build Containers
```bash
docker-compose -f docker-compose-workers.yml build
```

### 2. Iniciar Sistema
```bash
docker-compose -f docker-compose-workers.yml up -d
```

### 3. Verificar Workers
```bash
# Logs de todos workers
docker-compose -f docker-compose-workers.yml logs -f worker_shopee worker_ai worker_whatsapp worker_geral

# Inspecionar tarefas registradas
docker exec afiliadoia_worker_shopee celery -A app.workers inspect registered
```

### 4. Monitorar Filas (Redis)
```bash
docker exec afiliadoia_cache redis-cli LLEN queue_shopee
docker exec afiliadoia_cache redis-cli LLEN queue_ai
docker exec afiliadoia_cache redis-cli LLEN queue_whatsapp
docker exec afiliadoia_cache redis-cli LLEN default
```

---

## 📊 Observabilidade

### Flower (Web UI para Celery) — **TODO: Implementar**
```yaml
# docker-compose-workers.yml
flower:
  image: mher/flower:2.0
  container_name: afiliadoia_flower
  command: celery --broker=redis://cache:6379/1 flower --port=5555
  ports:
    - "5555:5555"
  depends_on:
    - cache
```

### Métricas Importantes:
- **Queue Depth:** `redis-cli LLEN queue_*`
- **Worker Availability:** `celery -A app.workers inspect active`
- **Task Success Rate:** `celery -A app.workers inspect stats`

---

## 🔧 Troubleshooting

### Problema: Tarefas não executam
**Causa:** Worker não está ouvindo a queue correta

**Solução:**
```bash
# Verificar routing
docker exec afiliadoia_worker_ai celery -A app.workers inspect registered

# Verificar se queue existe no Redis
docker exec afiliadoia_cache redis-cli KEYS "queue_*"
```

---

### Problema: Worker crashando (OOM)
**Causa:** Gemini API responses muito grandes

**Solução:**
```yaml
# docker-compose-workers.yml
worker_ai:
  deploy:
    resources:
      limits:
        memory: 4G  # ←  aumentar
```

---

### Problema: Evolution API timeout
**Causa:** WhatsApp instância desconectada

**Solução:**
```python
# Verificar status no banco
SELECT id, status, porta_host FROM instancias_whatsapp WHERE usuario_id = '<uuid>';

# Reconectar via API
curl -X POST http://localhost:8000/api/v1/whatsapp/instancias/{id}/conectar
```

---

## 🏁 Migração do Worker Antigo

### Backward Compatibility
```python
#OLD: from app.worker import tarefa_processar_fila_envio
#NEW:
from app.workers.whatsapp.tasks import tarefa_processar_fila_envio

# A assinatura não muda ✅
tarefa_processar_fila_envio.delay()
```

### Remover Worker Monolítico
```bash
# 1. Parar container antigo
docker stop afiliadoia_worker

# 2. Remover do docker-compose.yml
# (manter apenas docker-compose-workers.yml)

# 3. Validar que todos jobs funcionam
docker logs afiliadoia_agendador --tail 50
```

---

## 📈 Plano de Escalabilidade

### Fase 1 (Atual): 4 Workers Especializados
- ✅ Separação por domínio
- ✅ Queues com prioridade
- ✅ Retry strategy por tipo

### Fase 2 (Futuro): Multi-Marketplace
```python
# app/workers/amazon/tasks.py
@celery_app.task(queue="queue_amazon")
def tarefa_buscar_ofertas_amazon(...):
    ...

# app/workers/mercadolivre/tasks.py
@celery_app.task(queue="queue_ml")
def tarefa_buscar_ofertas_ml(...):
    ...
```

### Fase 3 (Futuro): Observabilidade Completa
- Prometheus metrics (celery-exporter)
- Grafana dashboards
- AlertManager (PagerDuty)
- Distributed tracing (OpenTelemetry)

---

## 📝 Changelog

### v2.0.0 (Atual) — Worker Refactoring
- ✅ Separação em 4 workers especializados
- ✅ Celery config centralizada
- ✅ Task routing por queue
- ✅ Agendador refatorado com imports novos
- ✅ Docker Compose atualizado
- ✅ Implementações completas migradas

### v1.0.0 (Anterior) — Worker Monolítico
- ❌ Um único worker para todas tarefas
- ❌ Sem isolamento de falhas
- ❌ Difícil de escalar por domínio

---

## 🤝 Contribuindo

### Adicionar Nova Tarefa

1. **Escolher Worker Apropriado:**
   - Marketplace scraping? → `worker_shopee`
   - IA Classification? → `worker_ai`
   - WhatsApp messaging? → `worker_whatsapp`
   - Admin/cron? → `worker_geral`

2. **Criar Task:**
```python
# app/workers/shopee/tasks.py
@celery_app.task(
    bind=True,
    name="app.workers.shopee.tasks.nova_tarefa",
    max_retries=3,
)
def nova_tarefa(self, parametro: str) -> dict:
    async def _run():
        # implementação assíncrona
        ...
    
    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Erro: {exc}")
        raise self.retry(exc=exc)
```

3. **Adicionar Job (se periódico):**
```python
# app/agendador_refatorado.py
def disparar_nova_tarefa():
    from app.workers.shopee.tasks import nova_tarefa
    nova_tarefa.delay("parametro")

scheduler.add_job(
    disparar_nova_tarefa,
    trigger=IntervalTrigger(hours=1),
    id="nova_tarefa",
    name="[Shopee Worker] Nova Tarefa",
)
```

---

**Documentação atualizada:** 2025-04-15  
**Equipe:** Backend AfiliadoIA  
**Contato:** dev@afiliadoia.com
