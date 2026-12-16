# Empty start (queued right after slice 5) — owner decisions, 16 Dec 2026

Owner: "VG should be empty with no fake data, ready to be used."

## Decisions

1. **Every new install starts empty**: no cameras, danger areas, rooms, people, stations or events.
   The owner adds everything from the console. Today `engine/engine.yaml` seeds "Laptop webcam",
   "Walk-through clip", "Test camera 1", "Test restricted area" and "Chemistry lab" — all go.
   This PC's dev database and the Jetson are not wiped by this task.
2. **No clip camera anymore**: VG only shows cameras that are really connected (any type: webcam,
   RTSP, NVR). `dev.ps1 -Clip` / `launch.ps1 -Clip` / `launch.sh --clip` and the clip camera go.
   (The recorded footage may stay as pytest test data; it is never a camera in VG.)
3. **`-Mock` mode is removed**: no fixture data anywhere in VG (`VG_MOCK`, `dev.ps1 -Mock`, and the
   MockStore fixtures in any running path). Pages are checked on real data only.
4. **Order**: right after slice 5 is committed, before teacher in class.

## To check when building

- Everything that reads the seeded ids (`cam-laptop`, `cam-clip`, `zone-desk`, …): tests, docs,
  AGENTS.md "How to work", STATUS.md, launchers, shortcuts.
- A fresh database + empty `engine.yaml` must start clean, show honest "no cameras yet" states on
  every page, and pass the full test suite.
