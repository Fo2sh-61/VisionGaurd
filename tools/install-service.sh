#!/usr/bin/env bash
# Install VisionGuard as a system service on the Jetson (spec 020, P10-FR-127).
#
#   tools/install-service.sh            install, enable and start it
#   tools/install-service.sh --remove   stop, disable and remove it
#
# Run as the user VisionGuard runs as (it asks sudo for the system parts).
# Afterwards the engine starts at boot with nobody signed in, and launch.sh
# (the desktop icon) only opens the console window.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT=/etc/systemd/system/visionguard.service
USER_NAME="$(id -un)"
HOME_DIR="$HOME"

if [[ "${1:-}" == "--remove" ]]; then
  sudo systemctl disable --now visionguard.service 2>/dev/null || true
  sudo rm -f "$UNIT"
  sudo systemctl daemon-reload
  echo "VisionGuard service removed."
  exit 0
fi

if [[ "$ROOT" != "$HOME_DIR/visionguard" ]]; then
  echo "This checkout is at $ROOT; the service expects $HOME_DIR/visionguard." >&2
  exit 1
fi
if [[ ! -x "$HOME_DIR/visionguard/.venv/bin/python" ]]; then
  echo "No venv at $HOME_DIR/visionguard/.venv - set up the engine first." >&2
  exit 1
fi

mkdir -p "$HOME_DIR/.local/state/visionguard"
sed -e "s|@USER@|$USER_NAME|g" -e "s|@HOME@|$HOME_DIR|g" \
  "$ROOT/deploy/linux/visionguard.service" | sudo tee "$UNIT" >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now visionguard.service
echo "VisionGuard service installed and started:"
systemctl --no-pager --lines=0 status visionguard.service || true
