#!/usr/bin/env bash
# Deploy or update Ranní počasí in a Proxmox LXC. Run from your own computer:
#   ./deploy/deploy.sh root@192.168.1.50
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Použití: $0 root@<adresa-kontejneru>" >&2
  exit 1
fi

HOST=$1
APP_DIR=/opt/ranni-pocasi
cd "$(dirname "$0")/.."

ssh "$HOST" "command -v rsync >/dev/null || (apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq rsync); mkdir -p $APP_DIR"

rsync -az --delete --chown=root:root \
  --exclude .git --exclude .venv --exclude data --exclude .superpowers --exclude .claude \
  --exclude ES-D-P-O- --exclude docs --exclude tests --exclude __pycache__ --exclude .pytest_cache \
  ./ "$HOST:$APP_DIR/"

ssh "$HOST" "bash $APP_DIR/deploy/remote-setup.sh"

echo "Hotovo: https://dashboard.lan/ (certifikát pro telefon: http://dashboard.lan/dashboard.crt)"
