#!/usr/bin/env bash
# =============================================================================
# gerar-env.sh — Gera o arquivo .env para o Scraper Service
# Uso: bash gerar-env.sh
# =============================================================================
set -euo pipefail

VERDE='\033[0;32m'
AMARELO='\033[1;33m'
AZUL='\033[0;34m'
VERMELHO='\033[0;31m'
RESET='\033[0m'

ENV_FILE="$(dirname "$0")/.env"

echo ""
echo -e "${AZUL}╔══════════════════════════════════════════════════════════════╗${RESET}"
echo -e "${AZUL}║         AfiliadoIA — Configuração do Scraper Service         ║${RESET}"
echo -e "${AZUL}╚══════════════════════════════════════════════════════════════╝${RESET}"
echo ""

# ── Aviso se .env já existe ──────────────────────────────────────────────────
if [[ -f "$ENV_FILE" ]]; then
    echo -e "${AMARELO}⚠  Arquivo .env já existe em: $ENV_FILE${RESET}"
    read -rp "   Deseja sobrescrever? (s/N): " SOBRESCREVER
    if [[ ! "$SOBRESCREVER" =~ ^[Ss]$ ]]; then
        echo -e "${VERMELHO}Abortado. Arquivo não alterado.${RESET}"
        exit 0
    fi
    echo ""
fi

# ── 1. Subdomínio DuckDNS ────────────────────────────────────────────────────
echo -e "${VERDE}► Subdomínio DuckDNS${RESET}"
echo "  Exemplo: achadinhosia  (resulta em https://achadinhosia.duckdns.org)"
read -rp "  Subdomínio: " SUBDOMAIN
SUBDOMAIN="${SUBDOMAIN%.duckdns.org}"   # remove sufixo se o usuário digitou completo
ML_PUBLIC_URL="https://${SUBDOMAIN}.duckdns.org"
echo -e "  URL pública será: ${AMARELO}${ML_PUBLIC_URL}${RESET}"
echo ""

# ── 2. Mercado Livre OAuth2 ──────────────────────────────────────────────────
echo -e "${VERDE}► Credenciais Mercado Livre (developers.mercadolivre.com.br/pt_br/aplicacoes)${RESET}"
echo "  Acesse o portal ML Developer e abra sua aplicação."
echo ""
read -rp "  ML_CLIENT_ID  (App ID): " ML_CLIENT_ID
read -rp "  ML_CLIENT_SECRET (Secret Key): " ML_CLIENT_SECRET
echo ""

# ── 3. Chave de API (segurança backend ↔ scraper) ────────────────────────────
echo -e "${VERDE}► Chave de API compartilhada (backend → scraper)${RESET}"
echo "  Deixe em branco para GERAR AUTOMATICAMENTE (recomendado)."
read -rp "  SCRAPER_API_KEY [Enter para gerar]: " SCRAPER_API_KEY

if [[ -z "$SCRAPER_API_KEY" ]]; then
    if command -v python3 &>/dev/null; then
        SCRAPER_API_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
    else
        SCRAPER_API_KEY="$(openssl rand -hex 32)"
    fi
    echo -e "  Chave gerada: ${AMARELO}${SCRAPER_API_KEY}${RESET}"
fi
echo ""

# ── 4. Token / Port / Log ────────────────────────────────────────────────────
ML_TOKEN_PATH="/data/ml_token.json"
PORT="9000"
LOG_LEVEL="INFO"

# ── Grava .env ───────────────────────────────────────────────────────────────
cat > "$ENV_FILE" <<EOF
# =============================================================================
# .env — Gerado automaticamente por gerar-env.sh em $(date '+%Y-%m-%d %H:%M:%S')
# NÃO commite este arquivo no git.
# =============================================================================

# ── Segurança ─────────────────────────────────────────────────────────────────
# Esta mesma chave deve estar no .env do backend como SCRAPER_API_KEY
SCRAPER_API_KEY=${SCRAPER_API_KEY}

# ── Mercado Livre OAuth2 ──────────────────────────────────────────────────────
ML_CLIENT_ID=${ML_CLIENT_ID}
ML_CLIENT_SECRET=${ML_CLIENT_SECRET}

# URL pública HTTPS (usada como redirect_uri no portal ML Developer)
# Registre: ${ML_PUBLIC_URL}/auth/ml/callback
ML_PUBLIC_URL=${ML_PUBLIC_URL}

# ── Armazenamento do token ────────────────────────────────────────────────────
ML_TOKEN_PATH=${ML_TOKEN_PATH}

# ── Servidor ──────────────────────────────────────────────────────────────────
PORT=${PORT}
LOG_LEVEL=${LOG_LEVEL}
EOF

echo -e "${VERDE}✔  Arquivo .env criado em: $ENV_FILE${RESET}"
echo ""

# ── Resumo ───────────────────────────────────────────────────────────────────
echo -e "${AZUL}╔══════════════════════════════════════════════════════════════╗${RESET}"
echo -e "${AZUL}║                         RESUMO                              ║${RESET}"
echo -e "${AZUL}╚══════════════════════════════════════════════════════════════╝${RESET}"
echo ""
echo -e "  ML_PUBLIC_URL   : ${AMARELO}${ML_PUBLIC_URL}${RESET}"
echo -e "  ML_CLIENT_ID    : ${ML_CLIENT_ID}"
echo -e "  SCRAPER_API_KEY : ${AMARELO}${SCRAPER_API_KEY}${RESET}"
echo ""
echo -e "${VERDE}Próximos passos:${RESET}"
echo ""
echo -e "  1. Registre o redirect_uri no portal ML Developer:"
echo -e "     ${AMARELO}${ML_PUBLIC_URL}/auth/ml/callback${RESET}"
echo ""
echo -e "  2. Copie a SCRAPER_API_KEY para o .env do backend (máquina local):"
echo -e "     ${AMARELO}SCRAPER_API_KEY=${SCRAPER_API_KEY}${RESET}"
echo -e "     ${AMARELO}SCRAPER_URL=${ML_PUBLIC_URL}${RESET}"
echo ""
echo -e "  3. Suba os containers:"
echo -e "     ${AMARELO}cd /opt/afiliadoia-scraper/deploy && docker compose up -d --build${RESET}"
echo ""
echo -e "  4. Autorize o OAuth2 abrindo no navegador:"
echo -e "     ${AMARELO}${ML_PUBLIC_URL}/auth/ml/iniciar${RESET}"
echo ""
