FROM python:3.12-slim

LABEL maintainer="AfiliadoIA"
LABEL description="Scraper Service — AfiliadoIA (web scraping do Mercado Livre)"

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=9000

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser
USER appuser

EXPOSE 9000

CMD ["python", "-m", "app.main"]
