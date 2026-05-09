# Integração HostCollectShopee → AchadinhosIA

## ✅ Alterações Implementadas

### 1. Correção da Autenticação (CRÍTICO)

**ANTES (INCORRETO)**:
```python
# Usava HMAC-SHA256
mensagem = f"{app_id}{timestamp}{payload}"
assinatura = hmac.new(secret_key.encode(), mensagem.encode(), hashlib.sha256).hexdigest()
```

**DEPOIS (CORRETO)**:
```python
# Usa SHA256 simples conforme spec da API Shopee
fator = f"{app_id}{timestamp}{payload_str}{secret_key}"
assinatura = hashlib.sha256(fator.encode("utf-8")).hexdigest()
```

### 2. Formato do Payload GraphQL

**ANTES**: Enviava a query diretamente como string
```python
payload = query.strip()
resposta = await cliente.post(_GRAPHQL_ENDPOINT, content=payload, ...)
```

**DEPOIS**: Envia como JSON conforme esperado pela API
```python
payload = {"query": query}
payload_str = json.dumps(payload, separators=(",", ":"))
resposta = await cliente.post(_GRAPHQL_ENDPOINT, content=payload_str, ...)
```

### 3. Separação de Queries (Primeira Página vs Scroll)

**ANTES**: Uma única query com placeholderDEPOIS**: Duas queries distintas
- `_QUERY_PRODUCT_OFFER_FIRST`: Para primeira página (sem scrollId)
- `_QUERY_PRODUCT_OFFER_SCROLL`: Para páginas seguintes (com scrollId)

### 4. Retry Logic com Tenacity

Adicionado retry automático para requisições com falha:
```python
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def buscar_ofertas_pagina(scroll_id: str = "") -> dict[str, Any]:
    ...
```

Retenta em casos de:
- HTTP 429, 500, 502, 503, 504
- Erros de conexão (ConnectError, TimeoutException)

### 5. Filtro de Comissão Mínima

Agora `buscar_todas_ofertas()` aceita `min_comissao` (em %) e filtra produtos:
```python
async def buscar_todas_ofertas(
    max_produtos: int = 100, 
    min_comissao: float = 0.0  # Novo parâmetro
) -> list[dict[str, Any]]:
    ...
    for item in nodes:
        commission_rate = float(item.get("commissionRate", 0))
        commission_percent = commission_rate * 100 if commission_rate <= 1 else commission_rate
        if commission_percent >= min_comissao:
            produtos_filtrados.append(item)
```

### 6. Logging Aprimorado

Adicionado logs detalhados em cada etapa:
```python
logger.info("Buscando ofertas Shopee - Página %d (scroll_id=%s)", pagina, scroll_id or "inicial")
logger.info("Página %d: %d produtos retornados, %d passaram pelo filtro de comissão >= %.1f%%", ...)
```

### 7. Tratamento de Erros GraphQL

Detecta e reporta erros da API:
```python
if "errors" in dados:
    raise RuntimeError(f"Shopee GraphQL error: {dados['errors']}")
```

### 8. Worker Atualizado

Worker agora usa comissão mínima padrão de 5%:
```python
produtos_raw = await buscar_todas_ofertas(
    max_produtos=cfg.shopee_max_produtos_por_busca,
    min_comissao=5.0  # Filtro de comissão
)
```

## 📦 Dependência Adicionada

Adicionado ao `requirements.txt`:
```
tenacity==8.2.3  # Retry logic para requisições
```

## 🧪 Como Testar

### Modo Mock (sem credenciais)
```bash
# No .env
SHOPEE_MOCK=true

# Teste rápido
docker compose exec api python -c "
import asyncio
from app.modulos.scraper.shopee import buscar_todas_ofertas
produtos = asyncio.run(buscar_todas_ofertas(max_produtos=5, min_comissao=5.0))
print(f'Total: {len(produtos)}')
for p in produtos:
    print(f'  - {p.get(\"productName\")} (Comissão: {float(p.get(\"commissionRate\", 0))*100:.1f}%)')
"
```

### Modo Produção (com credenciais reais)
```bash
# No .env
SHOPEE_APP_ID=seu_app_id
SHOPEE_SECRET_KEY=sua_secret_key
SHOPEE_MOCK=false

# Executar task Celery manualmente
docker compose exec worker celery -A app.worker call app.worker.tarefa_buscar_ofertas_shopee
```

## 🔄 Fluxo Completo Integrado

1. **Busca Automática** (via Celery)
   - Worker executa `tarefa_buscar_ofertas_shopee`
   - Busca até 100 produtos (configurável)
   - Filtra comissão >= 5%

2. **Normalização e Persistência**
   - Produtos normalizados via `normalizar_produto()`
   - Salvos em `produtos_shopee` (upsert por `shopee_product_id`)
   - Tags classificadas via `classificar_produto_db()`

3. **Análise de IA**
   - Produtos novos enfileirados para `tarefa_analisar_produto_shopee`
   - Passa pelo pré-filtro (comissão, categorias, keywords)
   - Aprovados vão para Gemini IA
   - Resultados salvos em `classificacoes_ia`

4. **Publicação**
   - Produtos aprovados (score >= pontuacao_minima) publicados nos grupos WhatsApp

## 📁 Arquivos Modificados

- ✅ `backend/app/modulos/scraper/shopee.py` - Lógica de busca corrigida
- ✅ `backend/app/worker.py` - Chamada atualizada com min_comissao
- ✅ `backend/requirements.txt` - Adicionado tenacity

## 🎯 Próximos Passos

1. **Configurar credenciais reais**: Adicionar `SHOPEE_APP_ID` e `SHOPEE_SECRET_KEY` ao `.env`
2. **Testar busca real**: Executar com `SHOPEE_MOCK=false`
3. **Monitorar logs**: Acompanhar `docker compose logs -f api worker` durante busca
4. **Ajustar min_comissao**: Modificar valor padrão de 5% se necessário
5. **Configurar agendamento**: Definir intervalo de busca no APScheduler

## ⚠️ Observações

- **Diferença HMAC vs SHA256**: Este foi o erro crítico. A API Shopee usa SHA256 simples, não HMAC
- **Payload JSON**: API espera `{"query": "..."}`, não a query direta
- **Scroll ID**: Primeira página não usa scrollId, páginas seguintes sim
- **Commission Rate**: Vem como decimal (ex: 0.08 = 8%), código sempre converte para %
