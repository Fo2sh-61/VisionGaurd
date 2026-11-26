#!/usr/bin/env bash
# VisionGuard box helper (spec 032, research R8).
#
# Does what the engine cannot do to itself: restart it, reboot the box,
# install an update and check it starts, roll back, restore a backup. The
# engine starts this through `sudo -n systemd-run --unit=vg-helper-<n>`, so it
# runs outside the engine's process tree and keeps going while the engine is
# stopped. Every action ends by writing engine/data/developer/helper-result.json,
# which the developer console reads.
#
#   vg-helper.sh restart
#   vg-helper.sh reboot
#   vg-helper.sh install  <staged files dir> <sha> <line>
#   vg-helper.sh rollback
#   vg-helper.sh restore  <staged backup dir>
#
# Runs as root (systemd-run); files it writes for the engine are handed back
# to the service user.

set -u

REPO="${VG_REPO:-/home/visionguard/visionguard}"
OWNER="$(stat -c %U "$REPO")"
RELEASES="$(dirname "$REPO")/visionguard-releases"
RESULT="$REPO/engine/data/developer/helper-result.json"
SERVICE="visionguard"
HEALTH="http://127.0.0.1:8000/healthz"
WAIT=120

# Never touched by an install or a rollback: the board's own state.
EXCLUDES=(--exclude=/.venv/ --exclude=/.git/ --exclude=/engine/data/ --exclude=/engine/.env
          --exclude=/engine/engine.yaml --exclude=/engine/engine.yaml.bak-* --exclude=/models/
          --exclude=/runtime/ --exclude=/mobile/dist/
          --exclude=/web/node_modules/ --exclude=/mobile/node_modules/ --exclude=__pycache__/)

action="${1:-}"
started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

result() {   # outcome detail
    mkdir -p "$(dirname "$RESULT")"
    local now; now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    local commit=""; [ -f "$REPO/INSTALLED_COMMIT" ] && commit="$(tr -d '\n' < "$REPO/INSTALLED_COMMIT")"
    printf '{"action":"%s","started":"%s","finished":"%s","outcome":"%s","detail":"%s","running":"%s"}\n' \
        "$action" "$started" "$now" "$1" "${2//\"/\'}" "$commit" > "$RESULT.tmp"
    chown "$OWNER": "$RESULT.tmp" 2>/dev/null
    mv "$RESULT.tmp" "$RESULT"
}

healthy() {
    local i
    for ((i = 0; i < WAIT; i += 3)); do
        sleep 3
        curl -sf -m 3 "$HEALTH" >/dev/null && return 0
    done
    return 1
}

copy_tree() {   # from to
    rsync -a --delete "${EXCLUDES[@]}" "$1/" "$2/"
}

case "$action" in
    restart)
        sleep 2
        if systemctl restart "$SERVICE" && healthy; then
            result done "the engine restarted and answers again"
        else
            result failed "the engine did not answer within $WAIT seconds after the restart"
        fi
        ;;
    reboot)
        result running "the box is rebooting"
        sleep 2
        systemctl reboot
        ;;
    install)
        staged="${2:?staged dir}"; sha="${3:?sha}"; line="${4:-}"
        mkdir -p "$RELEASES"
        systemctl stop "$SERVICE"
        copy_tree "$REPO" "$RELEASES/previous"
        copy_tree "$staged" "$REPO"
        printf '%s\n' "$sha" > "$REPO/INSTALLED_COMMIT"
        printf '%s\n' "$line" > "$REPO/INSTALLED_LINE"
        chown -R "$OWNER": "$REPO" --from=root 2>/dev/null
        systemctl start "$SERVICE"
        if healthy; then
            result done "version $sha installed and answering"
        else
            systemctl stop "$SERVICE"
            copy_tree "$RELEASES/previous" "$REPO"
            chown -R "$OWNER": "$REPO" --from=root 2>/dev/null
            systemctl start "$SERVICE"
            if healthy; then
                result rolled_back "version $sha did not start within $WAIT seconds; the version before is running again"
            else
                result failed "version $sha did not start, and the version before did not either; needs SSH"
            fi
        fi
        rm -rf "$staged"
        ;;
    rollback)
        if [ ! -d "$RELEASES/previous" ]; then
            result failed "there is no version before to roll back to"; exit 1
        fi
        systemctl stop "$SERVICE"
        copy_tree "$REPO" "$RELEASES/swap"
        copy_tree "$RELEASES/previous" "$REPO"
        rm -rf "$RELEASES/previous"; mv "$RELEASES/swap" "$RELEASES/previous"
        chown -R "$OWNER": "$REPO" --from=root 2>/dev/null
        systemctl start "$SERVICE"
        if healthy; then result done "rolled back; the version before is running"
        else result failed "rolled back, but the engine did not answer within $WAIT seconds"; fi
        ;;
    restore)
        staged="${2:?staged dir}"
        keep="$RELEASES/before-restore"
        mkdir -p "$keep"
        systemctl stop "$SERVICE"
        # What the backup replaces is kept, never deleted.
        (cd "$staged" && find . -type f) | while read -r file; do
            target="$REPO/engine/${file#./}"
            if [ -f "$target" ]; then
                mkdir -p "$keep/$(dirname "${file#./}")"
                cp -a "$target" "$keep/${file#./}"
            fi
        done
        rm -f "$REPO/engine/data/visionguard.db-wal" "$REPO/engine/data/visionguard.db-shm"
        cp -a "$staged/." "$REPO/engine/"
        chown -R "$OWNER": "$REPO/engine" --from=root 2>/dev/null
        rm -rf "$staged"
        systemctl start "$SERVICE"
        if healthy; then result done "backup restored; what it replaced is in $keep"
        else result failed "backup restored, but the engine did not answer within $WAIT seconds; the replaced files are in $keep"; fi
        ;;
    *)
        echo "usage: $0 restart|reboot|install|rollback|restore" >&2
        exit 2
        ;;
esac
