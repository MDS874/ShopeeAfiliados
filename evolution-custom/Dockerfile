# Dockerfile customizado: Evolution API v2.3.7 rodando com Node.js 20 LTS
# Motivação: v2.3.7 usa Node 24 que quebra o Prisma (ERR_INVALID_PACKAGE_CONFIG)
# Solução: copiar o app do v2.3.7 para base Node 20

FROM node:20-slim AS runtime

# Dependências de sistema que a Evolution API precisa
RUN apt-get update && apt-get install -y --no-install-recommends \
    openssl \
    ca-certificates \
    curl \
    bash \
    && rm -rf /var/lib/apt/lists/*

# Variáveis de ambiente da imagem original
ENV TZ=America/Sao_Paulo
ENV DOCKER_ENV=true

WORKDIR /evolution

# Copiar todo o app do v2.3.7 (sem node_modules — reinstalaremos com Node 20)
COPY --from=evoapicloud/evolution-api:v2.3.7 /evolution /evolution

# Reinstalar dependências compiladas para Node 20
RUN npm install --legacy-peer-deps --ignore-scripts 2>/dev/null || npm install --legacy-peer-deps

EXPOSE 8080

ENTRYPOINT ["/bin/bash", "-c", ". ./Docker/scripts/deploy_database.sh && npm run start:prod"]
