#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${INSTALL_DIR:-/opt/yt-pi-receiver}"
CONFIG_DIR="${CONFIG_DIR:-/etc/yt-pi-receiver}"
SERVICE_USER="${SERVICE_USER:-${SUDO_USER:-pi}}"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root: sudo ./install.sh"
  exit 1
fi

echo "==> Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends \
  python3 python3-venv python3-pip python3-dev \
  libopus0 libopus-dev \
  libasound2-dev portaudio19-dev \
  libsdl2-dev libsdl2-image-dev \
  fonts-dejavu-core

echo "==> Installing to $INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete \
    --exclude '.venv' \
    --exclude '__pycache__' \
    --exclude '.git' \
    "$ROOT/" "$INSTALL_DIR/"
else
  find "$INSTALL_DIR" -mindepth 1 -maxdepth 1 ! -name '.venv' -exec rm -rf {} +
  cp -a "$ROOT"/. "$INSTALL_DIR/"
  rm -rf "$INSTALL_DIR/.venv" "$INSTALL_DIR/__pycache__" "$INSTALL_DIR/.git"
fi

python3 -m venv "$INSTALL_DIR/.venv"
# shellcheck disable=SC1091
source "$INSTALL_DIR/.venv/bin/activate"
pip install --upgrade pip wheel
pip install -r "$INSTALL_DIR/requirements.txt"
pip install -e "$INSTALL_DIR"

mkdir -p "$CONFIG_DIR"
if [[ ! -f "$CONFIG_DIR/config.toml" ]]; then
  TOKEN="$("$INSTALL_DIR/.venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(24))')"
  sed "s/CHANGE_ME/$TOKEN/" "$INSTALL_DIR/config.example.toml" > "$CONFIG_DIR/config.toml"
  echo "==> Wrote $CONFIG_DIR/config.toml"
  echo "==> Auth token: $TOKEN"
  echo "    Copy this token into YTMDesktop → Integrations → Raspberry Pi bridge"
else
  echo "==> Keeping existing $CONFIG_DIR/config.toml"
fi

chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
chown -R "$SERVICE_USER:$SERVICE_USER" "$CONFIG_DIR"

sed "s/^User=.*/User=$SERVICE_USER/; s/^Group=.*/Group=$SERVICE_USER/" \
  "$INSTALL_DIR/systemd/yt-pi-receiver.service" > /etc/systemd/system/yt-pi-receiver.service

systemctl daemon-reload
systemctl enable yt-pi-receiver.service
systemctl restart yt-pi-receiver.service

echo "==> Done. Status:"
systemctl --no-pager status yt-pi-receiver.service || true
echo
echo "Token (from config):"
grep -E '^token' "$CONFIG_DIR/config.toml" || true
echo
echo "Health check: curl http://127.0.0.1:9870/health"
