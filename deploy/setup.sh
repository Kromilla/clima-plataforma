#!/usr/bin/env bash
# ── setup.sh — Instalación de ClimaBot en una VM Ubuntu (Oracle Cloud Free) ──
#
# Uso (desde la raíz del repo, como usuario 'ubuntu'):
#   bash deploy/setup.sh
#
# Requisitos previos:
#   - Ubuntu 24.04 (trae Python 3.12; el proyecto necesita 3.11+).
#   - El repo clonado en /home/ubuntu/clima-plataforma
#   - Un archivo .env creado (ver DEPLOY.md). El bot lo necesita para arrancar.
set -euo pipefail

APP_DIR="/home/ubuntu/clima-plataforma"
cd "$APP_DIR"

echo "▶ 1/8  Swap de respaldo (para VMs de 1 GB durante npm build)…"
RAM_KB=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
if [ "$RAM_KB" -lt 1800000 ] && [ ! -f /swapfile ] && ! swapon --show | grep -q .; then
  sudo fallocate -l 2G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=2048
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "▶ 2/8  Paquetes del sistema…"
sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip nginx git curl

echo "▶ 3/8  Node.js 20…"
if ! command -v node >/dev/null 2>&1; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

echo "▶ 4/8  Entorno de Python…"
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt

echo "▶ 5/8  Compilando el dashboard…"
npm ci --prefix dashboard-ui
npm run build --prefix dashboard-ui

echo "▶ 6/8  Servicios systemd…"
sudo cp deploy/systemd/climabot-*.service /etc/systemd/system/
sudo systemctl daemon-reload
if [ -f "$APP_DIR/.env" ]; then
  sudo systemctl enable --now climabot-api climabot-collector climabot-bot
else
  sudo systemctl enable climabot-api climabot-collector climabot-bot
  echo "✋ Falta $APP_DIR/.env — créalo y luego ejecuta:"
  echo "   sudo systemctl start climabot-api climabot-collector climabot-bot"
fi

echo "▶ 7/8  nginx…"
sudo cp deploy/nginx-climabot.conf /etc/nginx/sites-available/climabot
sudo ln -sf /etc/nginx/sites-available/climabot /etc/nginx/sites-enabled/climabot
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx

echo "▶ 8/8  Firewall del sistema (puerto 80)…"
# Las imágenes de Oracle traen iptables restrictivo. Esto NO reemplaza abrir el
# puerto 80 en la Security List de la consola de Oracle (ver DEPLOY.md).
if ! sudo iptables -C INPUT -p tcp --dport 80 -j ACCEPT 2>/dev/null; then
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT || true
  sudo netfilter-persistent save 2>/dev/null || sudo bash -c 'iptables-save > /etc/iptables/rules.v4' 2>/dev/null || true
fi

echo
echo "✅ Listo. Estado de los servicios:"
sudo systemctl --no-pager --lines=0 status climabot-api climabot-collector climabot-bot | grep -E "climabot|Active" || true
echo
echo "→ Abre  http://$(curl -s ifconfig.me 2>/dev/null || echo TU_IP_PUBLICA)"
echo "→ Si no carga, revisa que el puerto 80 esté abierto en la Security List de Oracle."
