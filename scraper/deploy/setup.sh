#!/bin/bash
# =============================================================================
# setup.sh — Configuração da VM Oracle Cloud (Ubuntu 22.04 / Oracle Linux 8)
# Execute como root ou com sudo na VM Oracle.
#
# O que este script faz:
#   1. Instala Docker + Docker Compose
#   2. Abre as portas necessárias no firewall (80, 443, 9000)
#   3. Cria o diretório de dados do scraper
#   4. Clona ou copia os arquivos do microserviço
#   5. Orienta os próximos passos
# =============================================================================
set -e

echo ""
echo "======================================"
echo "  AfiliadoIA — Setup Oracle VM Scraper"
echo "======================================"
echo ""

# ── 1. Atualizar pacotes ──────────────────────────────────────────────────────
echo "[1/6] Atualizando pacotes..."
apt-get update -qq && apt-get upgrade -y -qq 2>/dev/null || \
  yum update -y -q 2>/dev/null || true

# ── 2. Instalar Docker ────────────────────────────────────────────────────────
echo "[2/6] Instalando Docker..."
if ! command -v docker &>/dev/null; then
  curl -fsSL https://get.docker.com | sh
  systemctl enable docker
  systemctl start docker
  echo "  Docker instalado."
else
  echo "  Docker já instalado: $(docker --version)"
fi

# Docker Compose plugin (v2)
if ! docker compose version &>/dev/null; then
  apt-get install -y -qq docker-compose-plugin 2>/dev/null || \
    curl -SL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
      -o /usr/local/bin/docker-compose && chmod +x /usr/local/bin/docker-compose
fi
echo "  Docker Compose: $(docker compose version 2>/dev/null || docker-compose --version)"

# ── 3. Firewall ───────────────────────────────────────────────────────────────
echo "[3/6] Configurando firewall..."
# Ubuntu / Debian (ufw)
if command -v ufw &>/dev/null; then
  ufw allow 22/tcp   comment "SSH"
  ufw allow 80/tcp   comment "HTTP (redirect para HTTPS)"
  ufw allow 443/tcp  comment "HTTPS"
  # Porta 9000 apenas para comunicação interna — NÃO expor publicamente
  # O Caddy já faz o reverse proxy HTTPS → scraper:9000
  ufw --force enable
  echo "  ufw configurado."
fi
# Oracle Linux / CentOS (firewalld)
if command -v firewall-cmd &>/dev/null; then
  firewall-cmd --permanent --add-service=http
  firewall-cmd --permanent --add-service=https
  firewall-cmd --permanent --add-service=ssh
  firewall-cmd --reload
  echo "  firewalld configurado."
fi

# ── 4. Criar diretórios ───────────────────────────────────────────────────────
echo "[4/6] Criando diretórios..."
mkdir -p /opt/afiliadoia-scraper
mkdir -p /data                    # onde o token ML fica salvo
chmod 700 /data
echo "  /opt/afiliadoia-scraper e /data criados."

# ── 5. Clonar / copiar arquivos ───────────────────────────────────────────────
echo "[5/6] Copie os arquivos do scraper para /opt/afiliadoia-scraper/"
echo "      Use no seu computador local:"
echo ""
echo "      scp -r ./scraper ubuntu@<IP-ORACLE>:/opt/afiliadoia-scraper/service"
echo "      scp    ./scraper/deploy/.env.example ubuntu@<IP-ORACLE>:/opt/afiliadoia-scraper/.env"
echo ""
echo "      Depois edite o .env com suas credenciais."

# ── 6. Instruções finais ──────────────────────────────────────────────────────
echo ""
echo "[6/6] PRÓXIMOS PASSOS:"
echo ""
echo "  1. Copie os arquivos (ver passo 5 acima)"
echo "  2. Edite /opt/afiliadoia-scraper/.env"
echo "  3. cd /opt/afiliadoia-scraper && docker compose up -d"
echo "  4. Abra https://<SEU-DOMINIO>/auth/ml/iniciar no browser para autorizar o OAuth2"
echo "  5. Atualize SCRAPER_URL e SCRAPER_API_KEY no .env do backend LOCAL"
echo ""
echo "======================================"
echo "  Setup concluído!"
echo "======================================"
