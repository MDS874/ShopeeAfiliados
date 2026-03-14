FROM python:3.12-slim

# Metadados
LABEL maintainer="AfiliadoIA"
LABEL description="Backend FastAPI — AfiliadoIA"

# Evitar buffering de output Python
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Diretório de trabalho
WORKDIR /app

# Dependências do sistema (necessário para psycopg2-binary e Playwright)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copiar e instalar dependências Python primeiro (aproveita cache do Docker)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Instalar browsers do Playwright (necessário para scraper Shopee)
RUN playwright install chromium --with-deps

# Copiar código-fonte
COPY . .

# Usuário não-root por segurança
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser
# Nota: mantemos root para acesso ao Docker socket (provisionamento Evolution API)
# Em produção, considere usar rootless Docker

# Porta do FastAPI
EXPOSE 8000

# Comando padrão — uvicorn com reload em dev, sem reload em prod
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
