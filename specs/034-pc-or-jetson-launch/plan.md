# Implementation Plan: Run on this PC, or on the Jetson

**Branch**: `034-pc-or-jetson-launch` (not created) | **Date**: 29 Nov 2026 | **Spec**: [spec.md](spec.md)

**Note**: `setup-plan.ps1` not run (it follows `.specify/feature.json`, which stays on 032 on purpose). Written by hand in this folder.

## Summary

Four small, independent pieces, no new program:

1. **Engine says where it runs**: one new field on System Health, `engineHost` = `"jetson"` | `"pc"` | null, from the machine itself (the Jetson has `/etc/nv_tegra_release`; the engine already checks this in `developer/machine.py`).
2. **Console and phone app show it**: a quiet note beside the engine status: Jetson, This PC, or "Engine: not stated".
3. **PC icons that start nothing**: `launch-jetson.ps1` (+ `-Mobile`) probes the Jetson's address, then the saved relay link, and says plainly when neither works. The installer gets `-Jetson`.
4. **Jetson control icon**: the existing Desktop icon (which today only opens the console) becomes a small zenity window with status, Start, Restart, Stop; Stop and Restart say how long cameras stop and ask first; the action is written to the engine log before it runs. A sudoers rule allows exactly those three `systemctl` commands.

## Technical Context

**Language/Version**: Python 3.11 (engine), TypeScript (web, mobile), PowerShell 5.1 (PC launchers), bash + zenity (Jetson)
**Storage**: PC: `%LOCALAPPDATA%\VisionGuard\jetson.json` (address, port, relay link, phone link). Jetson: none
**Testing**: pytest (`test_engine_host.py`), `tsc -b --force` in web and mobile, `check_parity.py`, `launch-jetson.ps1 -Check`, `bash -n` on scripts
**Target Platform**: Windows 11 PC; Jetson Orin Nano (Ubuntu 22.04, GNOME)
**Constraints**: the two old icons unchanged; nothing installed on the Jetson from a task; the PC icons start no VisionGuard process
**Scale/Scope**: one Jetson, one PC

## Constitution Check

| Principle | Result |
|---|---|
| III Truthful data | The note is read from the engine, never from the icon or the address. "Not stated" instead of a guess. "Running" in the control app counts only when `/healthz` answers. No blank or fake page when the Jetson is unreachable (rules 4, 8). |
| IV Reliability | Engine starts at boot and restarts itself (already so: `deploy/linux/visionguard.service`). Stop and Restart need a confirm that states the cost and are logged first. |
| Rule 9 | PC engine and Jetson icons do not depend on each other. |
| Rule 7 | `engineHost` is payload; detection failure gives null, never a 5xx. |

## Source Code

```text
engine/vg/api/schemas.py            ADD  SystemHealth.engine_host
engine/vg/api/live.py, store.py     SET  it (same detector)
engine/tests/test_engine_host.py    NEW
web/src/..., mobile/src/...         ADD  the note + wire field + mapper (parity files kept identical)
launch-jetson.ps1                   NEW  probes, opens a window, starts nothing
tools/install-shortcut.ps1          ADD  -Jetson [-Mobile]
assets/visionguard-jetson*.ico      NEW  two icons
tools/vg-control.sh                 NEW  the Jetson control window
tools/install-control.sh            NEW  sudoers rule + re-point the Desktop icon (run once, on the Jetson, by the owner)
tools/install-shortcut.sh           ADD  --control
deploy/linux/…                      ADD  the sudoers file
```

## Decisions and honest limits

- **Jetson address**: saved in `jetson.json`, default `192.168.1.10` (checked read-only on 29 Nov: it answered SSH and the service is active). It was `.12` once before; if it changes the icon says it cannot find it. A fixed address in the router is the real fix.
- **Phone app on the Jetson icon**: the engine serves only the console, not the phone app. So `VisionGuard Jetson Mobile` opens the phone app from the website (`www.vision-guard.org/app/`) with the site's relay link, i.e. **through the relay only**, not "network first". Serving the phone app from the Jetson on the LAN is a separate, larger change and is not in this plan.
- **Nothing is deployed to the Jetson** by this work. After review the owner pulls the commit on the Jetson, runs `tools/install-control.sh`, rebuilds the console (`cd web && npm run build`) and restarts the service so the engine reports `engineHost`.
