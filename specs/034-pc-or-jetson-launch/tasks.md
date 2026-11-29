# Tasks: Run on this PC, or on the Jetson

Four parallel streams. Files do not overlap.

## A. Engine
- [x] T001 Add `engine_host` to `SystemHealth` (`engine/vg/api/schemas.py`), set it in `live.py` and `store.py` from the existing Tegra check; detection failure gives null
- [x] T002 `engine/tests/test_engine_host.py`: jetson, pc, failure → null with 200, camelCase on the wire

## B. Console and phone app
- [x] T003 Wire field + mapper + type in `web/` and `mobile/` (parity kept)
- [x] T004 Note beside the engine status: Jetson / This PC / "Engine: not stated"; wording in `format.ts`
- [x] T005 `tsc -b --force` clean in both; `check_parity.py`; `check:api`

## C. PC icons
- [x] T006 `launch-jetson.ps1`: network address first, relay link second, plain dialog with both reasons; `-Mobile`; `-Check`; starts no engine
- [x] T007 `tools/install-shortcut.ps1 -Jetson [-Mobile]` + two icons; old icons untouched
- [x] T008 Test `-Check` and the installer into a temp folder

## D. Jetson control icon
- [x] T009 `tools/vg-control.sh`: status (running only when `/healthz` answers), Start, Restart, Stop, Open console; confirm text with seconds; log line before action
- [x] T010 `tools/install-control.sh` + sudoers rule limited to `systemctl start|stop|restart visionguard`; `tools/install-shortcut.sh --control`; `--remove`
- [x] T011 `bash -n`, shellcheck if present; LF endings only

## E. Review (me)
- [x] T012 Read every changed file; `git diff --stat` for line-ending damage
- [x] T013 `python -m pytest engine` (full), `pyflakes`, both `tsc`, `check_parity`
- [ ] T014 Hand-over notes: what the owner runs on the Jetson, and what only his eyes can confirm
