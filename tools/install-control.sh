#!/usr/bin/env bash
# Turn the Jetson's VisionGuard desktop icon into the engine control app (spec 034).
#
#   tools/install-control.sh            run ONCE, on the Jetson, as the VisionGuard user
#   tools/install-control.sh --remove   take it back: the Control icon and the sudo rule go; the VisionGuard icon stays
#
# Does two things (asks sudo for the first):
#   1. /etc/sudoers.d/visionguard-control: lets this user run exactly
#        systemctl start|stop|restart visionguard
#      without a password. Checked with `visudo -cf` before it is put in place.
#   2. Adds a SECOND icon, "VisionGuard Control", that opens tools/vg-control.sh.
#      The "VisionGuard" icon keeps opening the console (launch.sh), as before.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
TEMPLATE="$ROOT/deploy/linux/visionguard-control.sudoers"
TARGET=/etc/sudoers.d/visionguard-control
USER_NAME="$(id -un)"

if [[ "$(id -u)" -eq 0 ]]; then
  echo "Run this as the VisionGuard user, not as root (it asks sudo itself)." >&2
  exit 1
fi

chmod +x "$ROOT/tools/vg-control.sh" "$ROOT/tools/install-shortcut.sh" "$ROOT/launch.sh" \
  "$ROOT/tools/install-control.sh"

case "${1:-}" in
  "") ;;
  --remove)
    sudo rm -f "$TARGET"
    "$ROOT/tools/install-shortcut.sh" --control-remove
    echo "Control app removed. The VisionGuard icon (the console) is untouched."
    exit 0 ;;
  *) echo "usage: install-control.sh [--remove]" >&2; exit 2 ;;
esac

command -v zenity >/dev/null 2>&1 || { echo "zenity is not installed (sudo apt install zenity)." >&2; exit 1; }
command -v visudo >/dev/null 2>&1 || { echo "visudo was not found." >&2; exit 1; }
[[ -f "$TEMPLATE" ]] || { echo "Missing $TEMPLATE" >&2; exit 1; }
systemctl cat visionguard.service >/dev/null 2>&1 \
  || { echo "The visionguard service is not installed. Run tools/install-service.sh first." >&2; exit 1; }

SYSTEMCTL="$(readlink -f "$(command -v systemctl)")"
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
sed -e "s|@USER@|$USER_NAME|g" -e "s|@SYSTEMCTL@|$SYSTEMCTL|g" "$TEMPLATE" >"$TMP"

# Never put an unchecked sudoers file in place: a bad one locks sudo for everybody.
sudo visudo -cf "$TMP" >/dev/null || { echo "The sudo rule did not pass visudo; nothing was installed." >&2; exit 1; }
sudo install -m 0440 -o root -g root "$TMP" "$TARGET"
sudo visudo -cf "$TARGET" >/dev/null || { sudo rm -f "$TARGET"; echo "Installed rule failed the check and was removed." >&2; exit 1; }

"$ROOT/tools/install-shortcut.sh" --control
echo "Done. The Desktop now has two icons: VisionGuard (the console) and VisionGuard Control (start, stop, status)."
