#!/usr/bin/env bash
# VisionGuard engine - the small control app on the Jetson's desktop (spec 034).
#
# One window titled "VisionGuard engine": whether the engine is running and
# since when, with Start, Restart and Stop. It does NOT open the console on
# this screen (P0-FR-009); the console is reached from the PC.
#
#   tools/vg-control.sh            the window
#   tools/vg-control.sh --status   print the status line and exit (no window)
#
# "Running" is only ever said when http://127.0.0.1:8000/healthz answers.
# Stop and Restart ask first, then write one line to its own control log, then run
# `sudo -n systemctl <action> visionguard`. The sudo rule is installed once by
# tools/install-control.sh. Nothing here claims success it has not seen.
#
# Test hooks (the defaults are the real ones): VG_CONTROL_URL, VG_CONTROL_LOG,
# VG_CONTROL_UNIT, VG_CONTROL_WAIT (seconds to wait for a change, default 90).

set -uo pipefail

UNIT="${VG_CONTROL_UNIT:-visionguard}"
URL="${VG_CONTROL_URL:-http://127.0.0.1:8000/healthz}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/visionguard"
# The engine log is written by systemd and belongs to root, so this app cannot append
# to it. What the app does is written to its own file (and to the system journal).
LOG="$STATE/engine.log"                        # read only: shown in messages
AUDIT="${VG_CONTROL_LOG:-$STATE/control.log}"  # written by this app, before each action
WAIT="${VG_CONTROL_WAIT:-90}"
TITLE="VisionGuard engine"
SYSTEMCTL="$(command -v systemctl || echo systemctl)"
SYSTEMCTL="$(readlink -f "$SYSTEMCTL" 2>/dev/null || echo "$SYSTEMCTL")"

HAVE_GUI=0
if command -v zenity >/dev/null 2>&1 && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
  HAVE_GUI=1
fi

say_error() {  # a double-click has no terminal: zenity, else notify-send, else stderr
  echo "VisionGuard: $1" >&2
  if [[ $HAVE_GUI -eq 1 ]]; then
    zenity --error --title "$TITLE" --no-markup --text "$1" 2>/dev/null
  elif command -v notify-send >/dev/null 2>&1; then
    notify-send --urgency=critical "$TITLE" "$1"
  fi
}

say_info() {
  echo "VisionGuard: $1"
  [[ $HAVE_GUI -eq 1 ]] && zenity --info --title "$TITLE" --no-markup --text "$1" 2>/dev/null
  return 0
}

answers() {  # 0 only when /healthz really replies
  if command -v curl >/dev/null 2>&1; then
    curl -fsS -m 2 -o /dev/null "$URL" >/dev/null 2>&1
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c 'import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=2)' "$URL" >/dev/null 2>&1
  else
    return 1
  fi
}

unit_prop() {  # unit_prop ActiveState -> value
  "$SYSTEMCTL" show "$UNIT" -p "$1" 2>/dev/null | sed -n "s/^$1=//p" | head -n1
}

since_text() {  # "Sat 2026-11-29 10:12:03 EET" -> "10:12" (with the date when not today)
  local ts="$1" day clock
  day="$(awk '{print $2}' <<<"$ts")"
  clock="$(awk '{print $3}' <<<"$ts")"
  [[ "$day" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && "$clock" =~ ^[0-9]{2}:[0-9]{2} ]] || return 1
  if [[ "$day" == "$(date +%F)" ]]; then
    echo "${clock:0:5}"
  else
    echo "${clock:0:5} on $day"
  fi
}

# Sets STATE_KIND (running|starting|stopped|failed|outside) and STATE_TEXT.
read_state() {
  local active ts since
  active="$(unit_prop ActiveState)"
  if answers; then
    if [[ "$active" == "active" ]]; then
      STATE_KIND=running
      ts="$(unit_prop ActiveEnterTimestamp)"
      if since="$(since_text "$ts")"; then
        STATE_TEXT="Running since $since"
      else
        STATE_TEXT="Running (the start time is not known)"
      fi
    else
      STATE_KIND=outside
      STATE_TEXT="Running, but not started by the service, so this app cannot control it"
    fi
    return
  fi
  case "$active" in
    active|activating|reloading) STATE_KIND=starting; STATE_TEXT="Starting…" ;;
    failed)  STATE_KIND=failed;  STATE_TEXT="Stopped (it stopped with a failure; see $LOG)" ;;
    inactive|deactivating) STATE_KIND=stopped; STATE_TEXT="Stopped" ;;
    "") STATE_KIND=stopped; STATE_TEXT="Stopped (the service could not be read)" ;;
    *)  STATE_KIND=stopped; STATE_TEXT="Stopped ($active)" ;;
  esac
}

if [[ "${1:-}" == "--status" ]]; then
  read_state
  echo "$STATE_TEXT"
  exit 0
fi
case "${1:-}" in
  "") ;;
  -h|--help) sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "vg-control.sh: unknown option $1 (try --help)" >&2; exit 2 ;;
esac

[[ $HAVE_GUI -eq 1 ]] || { say_error "This needs a desktop session (zenity and a screen were not found)."; exit 1; }

NOT_ALLOWED="This icon is not allowed to control the engine yet. Run tools/install-control.sh once on the Jetson."

write_log() {  # write_log action -> 0 only when the line is really in the control log
  mkdir -p "$(dirname "$AUDIT")" 2>/dev/null
  printf '%s control-app: %s by %s\n' "$(date -Iseconds)" "$1" "$(id -un)" >>"$AUDIT" 2>/dev/null || return 1
  command -v logger >/dev/null 2>&1 && logger -t vg-control "$1 by $(id -un)" 2>/dev/null
  return 0
}

wait_until() {  # wait_until KIND... -> 0 when state becomes one of them within $WAIT s
  local i
  for ((i = 0; i < WAIT; i++)); do
    read_state
    for kind in "$@"; do [[ "$STATE_KIND" == "$kind" ]] && return 0; done
    sleep 1
  done
  read_state
  for kind in "$@"; do [[ "$STATE_KIND" == "$kind" ]] && return 0; done
  return 1
}

run_action() {  # run_action start|restart|stop
  local action="$1" secs err rc busy_pid
  case "$action" in
    stop)
      secs=20
      zenity --question --title "$TITLE" --no-markup --ok-label "Stop the engine" --cancel-label "Cancel" \
        --text "Cameras stop for about $secs seconds. Continue?" 2>/dev/null || return 0 ;;
    restart)
      secs=60
      zenity --question --title "$TITLE" --no-markup --ok-label "Restart the engine" --cancel-label "Cancel" \
        --text "Cameras stop for about $secs seconds. Continue?" 2>/dev/null || return 0 ;;
    start) ;;
  esac

  if ! write_log "$action"; then
    say_error "Could not write to the control log ($AUDIT), so nothing was done."
    return 0
  fi

  # A moving bar while the command runs; killed as soon as it returns.
  zenity --progress --pulsate --no-cancel --auto-close --title "$TITLE" --no-markup \
    --text "Working: $action …" < <(while :; do sleep 1; echo; done) >/dev/null 2>&1 &
  busy_pid=$!
  err="$(sudo -n "$SYSTEMCTL" "$action" "$UNIT" 2>&1 >/dev/null)"
  rc=$?
  kill "$busy_pid" 2>/dev/null; wait "$busy_pid" 2>/dev/null

  if [[ $rc -ne 0 ]]; then
    if grep -qiE 'password is required|not allowed|may not run sudo|sudo: a terminal' <<<"$err"; then
      say_error "$NOT_ALLOWED"
    else
      say_error "The $action did not work: ${err:-no reason given}"
    fi
    return 0
  fi

  case "$action" in
    stop)
      if wait_until stopped failed; then
        say_info "The engine is stopped."
      else
        say_error "The engine was asked to stop but still reports: $STATE_TEXT"
      fi ;;
    *)
      if wait_until running; then
        say_info "$STATE_TEXT"
      else
        say_error "The engine did not answer within $WAIT seconds. State: $STATE_TEXT. Its log: $LOG"
      fi ;;
  esac
}

while true; do
  read_state
  choice="$(zenity --list --title "$TITLE" --no-markup --width 380 --height 330 \
    --text "$STATE_TEXT" --column "Action" Start Restart Stop Refresh \
    --ok-label "Choose" --cancel-label "Close" 2>/dev/null)" || exit 0
  case "$choice" in
    Start)   run_action start ;;
    Restart) run_action restart ;;
    Stop)    run_action stop ;;
    *) ;;  # Refresh, or Choose with nothing selected: just show the state again
  esac
done
