#!/usr/bin/env bash
# Runs inside the Debian LXC as root (deploy.sh calls it). Safe to run repeatedly.
set -euo pipefail

APP_DIR=/opt/ranni-pocasi
SERVICE=ranni-pocasi

missing=()
for pkg in python3 python3-venv tzdata; do
  dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
done
if ((${#missing[@]})); then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${missing[@]}"
fi

id -u pocasi >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin pocasi

[ -x "$APP_DIR/.venv/bin/python" ] || python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --quiet --disable-pip-version-check \
  -r "$APP_DIR/requirements.txt" -c "$APP_DIR/constraints.txt"

install -m 644 "$APP_DIR/deploy/$SERVICE.service" "/etc/systemd/system/$SERVICE.service"
systemctl daemon-reload
systemctl enable --quiet "$SERVICE"
systemctl restart "$SERVICE"

sleep 2
if systemctl is-active --quiet "$SERVICE"; then
  echo "Služba $SERVICE běží."
else
  journalctl -u "$SERVICE" -n 30 --no-pager
  exit 1
fi
