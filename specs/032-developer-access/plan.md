# Implementation Plan: Developer access

**Branch**: `032-developer-access` | **Date**: 26 Nov 2026 (revised the same day: PC-only console) | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/032-developer-access/spec.md`

## Summary

Two halves.

**On the owner's PC: the developer console.** A small local program
(`engine/tools/dev_console.py`) listens on `127.0.0.1` only. It serves its own
web page, built separately from the site console and never copied to a box, and
keeps the box list in `~/.visionguard/boxes.json`. When the page asks a box for
something, the program signs that one command with the developer key file
(`~/.visionguard/developer_signing_key.pem`) and sends it to the box. It goes
either straight to the box's local address, or through the relay, sealed the
same way the phone app seals its calls; the Python sealing functions already
exist in `remote/channel.py`. Nothing is typed or pasted.

**On every box: the `/developer/*` commands.** These have no page and need no
account. The box carries out a command only if it is signed by the developer
key, names this box's serial, is under 5 minutes old by the box's clock, has a
nonce never seen before, and its signature covers this exact method, path and
body. Every command is written to the `developer_log` table first. Files bigger
than the relay's 8 MB envelope travel in 4 MB parts. Actions an engine cannot
do to itself (update, rollback, restore, restart, reboot) go to one helper
script that systemd runs outside the engine.

## Technical Context

**Language/Version**: Python 3.10 (Jetson) / 3.14 (owner's PC); TypeScript (console pages)
**Primary Dependencies**: FastAPI/Starlette, `cryptography` (Ed25519 signing, P-256 + AES-GCM relay sealing, both already used), psutil, httpx or urllib for the PC's outgoing calls, React + Vite
**Storage**: box: SQLite tables `developer_setting`, `developer_log`, `developer_nonce`; PC: `~/.visionguard/boxes.json`, `~/.visionguard/developer_signing_key.pem`, `~/.visionguard/dev_app_key.pem` (the console's relay identity)
**Testing**: pytest (`engine/tests/test_developer_*.py`); `npx tsc -b --force`
**Target Platform**: console: the owner's Windows PC; commands: Jetson (Ubuntu, systemd) and, honestly limited, the dev PC's own engine
**Project Type**: local web tool + web service
**Performance Goals**: add a box, open it and download a bundle through the relay in under 3 minutes (SC-001)
**Constraints**: relay envelope 8 MB → 4 MB parts; the relay passes only `authorization`, `content-type`, `accept-language` headers; the console listens on 127.0.0.1 only
**Scale/Scope**: any number of boxes in the list, one open at a time; 8 sections, ~35 commands

## Constitution Check

*Re-checked after the revision: still passes.*

| Principle | How this plan keeps it |
|---|---|
| III. Truthful data | Every tile is a reading or "Not available: <reason>". A box that cannot restart or update says why. An unreachable box says so and since when. |
| III. Traceable decisions | `developer_log` row on the box before every command. A password reset also writes the site audit entry, without naming who. |
| IV. Security server-side | The box checks every command's signature, serial, age, nonce and content hash itself, in middleware, by path. A user token never passes on `/developer/*`; a developer signature never passes anywhere else. The console listens only on the PC itself. |
| IV. Backups and upgrade/rollback tested | Backup→restore and update→failed start→rollback are tests and quickstart steps. |
| IV. Human gate for destructive acts | CLEAR typed for clearing; confirm for restart, reboot, restore and rollback; weapon alerts never cleared. |
| V. No dead controls | Every control is wired or disabled with its reason. |
| Rule 7 (degradation is payload) | A failed reading or action is a plain reason, never a bare 500. |

## Project Structure

### Documentation (this feature)

```text
specs/032-developer-access/
├── plan.md  research.md  data-model.md  quickstart.md  context.md
├── contracts/developer-api.md
└── tasks.md
```

### Source Code

```text
# box side (installed on every box)
engine/vg/developer/__init__.py
engine/vg/developer/signing.py     # developer command signature: make (PC) and check (box); update-manifest signature
engine/vg/developer/store.py       # developer_setting, developer_log, developer_nonce tables
engine/vg/developer/machine.py     # readings, memory breakdown, log tail, support bundle
engine/vg/developer/parts.py       # 4 MB upload/download parts (relay-safe)
engine/vg/developer/ops.py         # restart, reboot, update, rollback, restore → helper; rebuild and measure jobs
engine/vg/developer/data.py        # one-time password, backup, clear test data, storage, .env writer
engine/vg/api/developer.py         # every /developer/* command, mounted by app.py
engine/vg/api/app.py               # mount the router; middleware checks the developer signature on /developer/*
engine/vg/auth/deps.py             # /developer path rule; IT page switches
engine/vg/licence/state.py         # plan/camera-limit/feature overrides
engine/vg/auth/store.py            # one-time password + "must change" flag
engine/vg/settings_store.py        # "language", "history_days" keys
tools/vg-helper.sh                 # box side: restart | reboot | install | rollback | restore, run by systemd-run

# PC side (never installed on a box)
engine/tools/make_developer_key.py # new-signing-key, package-update
engine/tools/dev_console.py        # local server on 127.0.0.1: serves web/dist-dev, box list, signs and forwards commands
engine/vg/developer/client.py      # box list file, reach a box (local or relay), sign, seal, forward
web/dev-console.html               # second Vite entry
web/vite.devconsole.config.ts      # builds web/dist-dev (git-ignored), never part of web/dist
web/src/devconsole/main.tsx        # box list + panel shell
web/src/devconsole/api.ts          # the console's only way out: calls its local server
web/src/devconsole/sections/*.tsx  # Plan, Machine, Version, Models, Data, Setup, Roles, Log
launch-dev-console.ps1             # starts dev_console.py and opens the page (desktop shortcut later)

engine/tests/test_developer_*.py   # signing, middleware, settings, machine, parts, ops, data, client
```

**Structure Decision**: The box side is a `vg/developer/` package plus one
router, so `api/live.py` (7,400 lines) does not grow. The PC side shares the
signing code and the existing relay sealing code, and reuses the console's UI
pieces (`ui.tsx`) through a second Vite entry. Its build output goes to
`web/dist-dev`, which nothing copies to a box. The site console's code holds no
developer page or route at all.

## Build order

1. Signing, middleware, developer log, `whoami`, Roles, Log; PC console with box list and shell, reaching the dev PC's own engine locally, then a box through the relay (P32-FR-001…008, 070, 071)
2. Machine: readings, log, bundle (parts), restart/reboot (020–023)
3. Plan & features + Apply (010–014)
4. Site setup + email sender (060–061)
5. Data & accounts (050–053)
6. Version: package, install, rollback (030–032)
7. Models & speed (040–044)

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| A local console program on the PC | The console must exist only on the owner's PC and sign with a key file a web page cannot hold | A page on the box (first plan) put the panel on every site; Mohamed refused that |
| Per-command signatures with a nonce store | No session, no pasting; a captured command must not work twice or on another box | A long-lived token on the PC would be a password that never expires |
| A helper script run by `systemd-run` | An engine cannot replace or restart itself and check the result | In-process dies with the process it replaces |
| 4 MB parts | The relay seals each call in an 8 MB envelope | A bigger envelope still fails on a big backup |
