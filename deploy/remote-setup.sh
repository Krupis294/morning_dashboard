#!/usr/bin/env bash
# Runs inside the Debian LXC as root (deploy.sh calls it). Safe to run repeatedly.
set -euo pipefail

APP_DIR=/opt/ranni-pocasi
SERVICE=ranni-pocasi
# Name and address the certificate is issued for (DNS record in the router).
DASHBOARD_HOST="${DASHBOARD_HOST:-dashboard.lan}"
DASHBOARD_IP="${DASHBOARD_IP:-192.168.88.171}"
TLS_DIR=/etc/ranni-pocasi/tls

missing=()
for pkg in python3 python3-venv tzdata nginx openssl; do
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

# Self-signed certificate: created once and kept, so a phone that trusts it keeps trusting it.
# Recreated only when it is missing, about to expire, or issued for another name or address.
CRT="$TLS_DIR/dashboard.crt"
KEY="$TLS_DIR/dashboard.key"
need_cert=1
if [ -s "$CRT" ] && [ -s "$KEY" ] && openssl x509 -in "$CRT" -noout -checkend $((30 * 86400)) >/dev/null; then
  san=$(openssl x509 -in "$CRT" -noout -ext subjectAltName)
  if grep -q "DNS:$DASHBOARD_HOST" <<<"$san" && grep -q "IP Address:$DASHBOARD_IP" <<<"$san"; then
    need_cert=0
  fi
fi
if ((need_cert)); then
  install -d -m 755 "$TLS_DIR"
  # 825 days is the longest validity Apple devices accept for a TLS server certificate.
  openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 825 \
    -keyout "$KEY" -out "$CRT" -subj "/CN=$DASHBOARD_HOST" \
    -addext "subjectAltName=DNS:$DASHBOARD_HOST,IP:$DASHBOARD_IP" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,digitalSignature,keyEncipherment,keyCertSign" \
    -addext "extendedKeyUsage=serverAuth" 2>/dev/null
  chmod 600 "$KEY"
  chmod 644 "$CRT"
  echo "Vytvořen nový certifikát pro $DASHBOARD_HOST ($DASHBOARD_IP)."
fi

install -m 644 "$APP_DIR/deploy/nginx-ranni-pocasi.conf" /etc/nginx/sites-available/ranni-pocasi
ln -sf /etc/nginx/sites-available/ranni-pocasi /etc/nginx/sites-enabled/ranni-pocasi
rm -f /etc/nginx/sites-enabled/default  # it also wants port 80
nginx -t -q
systemctl enable --quiet nginx
systemctl reload nginx 2>/dev/null || systemctl restart nginx

sleep 2
if systemctl is-active --quiet "$SERVICE" && systemctl is-active --quiet nginx; then
  echo "Služba $SERVICE běží."
else
  journalctl -u "$SERVICE" -u nginx -n 30 --no-pager
  exit 1
fi
