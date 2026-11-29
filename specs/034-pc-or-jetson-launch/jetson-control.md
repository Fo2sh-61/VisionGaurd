# Jetson control app (spec 034, scenarios 7-10)

The Jetson Desktop gets a SECOND icon, "VisionGuard Control" (engine status, Start, Restart, Stop). The existing "VisionGuard" icon keeps opening the console, unchanged. Nothing was run on the real Jetson when this was written.

## Files

- `tools/vg-control.sh` - the window "VisionGuard engine" (zenity). `--status` prints the status line, no window.
- `tools/install-control.sh` - run once on the Jetson as user `visionguard`. `--remove` undoes it (the Control icon and the sudo rule go; the VisionGuard icon is untouched).
- `deploy/linux/visionguard-control.sudoers` - template for `/etc/sudoers.d/visionguard-control` (mode 0440, checked with `visudo -cf` first). Allows only `systemctl start|stop|restart visionguard`.
- `tools/install-shortcut.sh --control` - adds the second Desktop and menu icon "VisionGuard Control" pointing at `vg-control.sh`; `--control-remove` takes only that one away.

## Install (on the Jetson, once, after `git pull`)

    chmod +x tools/*.sh launch.sh
    tools/install-control.sh

## What it says

- Status: `Running since HH:MM` (with the date if not today) only when the service is active AND `/healthz` answers; `Starting…` when the service is active but `/healthz` does not answer; `Stopped`; `Stopped (it stopped with a failure; see <log>)`; `Running, but not started by the service, so this app cannot control it`.
- Stop: `Cameras stop for about 20 seconds. Continue?` (Stop the engine / Cancel).
- Restart: `Cameras stop for about 60 seconds. Continue?` (Restart the engine / Cancel).
- Start: no question.
- After Confirm: one line `<ISO time> control-app: <action> by <user>` is appended to `~/.local/state/visionguard/control.log` (the engine.log belongs to root, found 29 Nov 2026 when the app refused to act) and to the system journal (tag `vg-control`), then `sudo -n systemctl <action> visionguard` runs. If the log cannot be written, nothing is done.
- Result: waits up to 90 s for the real state. Start/Restart: shows the running status only once `/healthz` answers, else says it did not answer within 90 s. Stop: "The engine is stopped." only once the service is inactive.
- No permission: `This icon is not allowed to control the engine yet. Run tools/install-control.sh once on the Jetson.`
- There is no "Open console" button: P0-FR-009 says the app must not open the console on the Jetson's screen.

## Manual check list (on the Jetson)

1. Reboot with nobody signed in; from the PC `curl http://<jetson>:8000/healthz` answers (scenario 7).
2. Double-click the icon: the window shows `Running since HH:MM` matching `systemctl show visionguard -p ActiveEnterTimestamp` (8).
3. Choose Stop: the 20 s question appears; Cancel changes nothing and writes no log line. Confirm: log line appears, then "The engine is stopped."; `/healthz` no longer answers (9).
4. Choose Start: shows `Running since ...` only after `/healthz` answers (10).
5. Choose Restart: the 60 s question; after confirm the engine returns and the window reports it.
6. Before `install-control.sh` (or after `--remove`): Stop/Restart/Start show the "not allowed" message; nothing stops.
7. `sudo -l -U visionguard` lists exactly three commands for the control rule.
8. After `install-control.sh --remove` the VisionGuard icon still opens the console and the Control icon is gone.

## Checked only off the Jetson

`bash -n` on all scripts; the status logic with fake `systemctl` and `curl` (five cases). The zenity dialogs, sudo rule, `visudo` check and trusted icon were not run.
