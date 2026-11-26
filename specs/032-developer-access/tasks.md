# Tasks: Developer access

**Input**: `specs/032-developer-access/` — plan.md, spec.md, research.md, data-model.md, contracts/developer-api.md, context.md (read context.md first)

**Tests**: included. This project ships every behaviour with its test (AGENTS.md "Verify your own work").

Stories follow the design's sections, one shippable slice each:

| Story | Section | Spec |
|---|---|---|
| US1 (MVP) | Signed commands, PC console with box list, shell, Roles, Developer log | P32-FR-001…008, 070, 071 |
| US2 | Machine | 020–023 |
| US3 | Plan & features | 010–014 |
| US4 | Site setup | 060–061 |
| US5 | Data & accounts | 050–053 |
| US6 | Version | 030–032 |
| US7 | Models & speed | 040–044 |

## Phase 1: Setup

- [x] T001 Create the package `engine/vg/developer/__init__.py` (docstring: what developer access is, pointer to spec 032) and the folder `engine/data/developer/` creation on first use (no file committed)
- [x] T002 [P] Write `engine/vg/developer/signing.py` (research R2): `DEV_PUBLIC_KEY_HEX`; `sign_command(private_key, serial, method, path, body, now, nonce) -> "vgd_…"` (PC side); `check_command(token, serial, method, path, body, now, public_key) -> (nonce, None) | (None, reason)` (box side; reasons: not ours, other box, too old/new with both times, changed); `sign_bytes`/`verify_bytes` for update manifests. Reuse `licence/keys.py::serial_bytes` and `public_key_from_hex`
- [x] T003 [P] Write `engine/tools/make_developer_key.py` copied from `engine/tools/make_licence_key.py`: `new-signing-key` (default `~/.visionguard/developer_signing_key.pem`, refuse inside the repo, print the public hex)
- [x] T004 Run `make_developer_key.py new-signing-key` on this PC, put the printed public half into `DEV_PUBLIC_KEY_HEX` in `engine/vg/developer/signing.py`

## Phase 2: Foundational

- [x] T005 Write `engine/vg/developer/store.py`: `DeveloperStore(database)` with the tables of data-model.md (`developer_setting`, `developer_log`, `developer_nonce`), one connection and one `RLock` like `settings_store.py::SiteSettingsStore`; methods `log(via, action, detail) -> id`, `finish(id, outcome)`, `recent(limit)`, `get(key)`, `put(key, value)`, `all_settings()`, `use_nonce(nonce, now) -> bool` (False when seen; sweeps rows older than 10 min)
- [x] T006 Add the developer rule to `engine/vg/auth/deps.py`: `DEVELOPER_PREFIX = "/developer"`, `DEVELOPER_OPEN = {"/developer/whoami"}`, `is_developer_path(path)`, `developer_token_from(request)` (`Authorization: Bearer vgd_…` only); a `vgd_` token on a non-developer path is never a user
- [x] T007 In `engine/vg/api/app.py`'s auth middleware: for `/developer/*` (except `DEVELOPER_OPEN`), read the body once (keep it for the endpoint), `check_command` against the licence's serial and the box clock, `use_nonce`; on failure write a `refused` log row and answer 401 with the reason; on success set `request.state.developer = {"via": …}`; never resolve a user there. Build `DeveloperStore` at start-up; mount the router from `engine/vg/api/developer.py`
- [x] T008 Create `engine/vg/api/developer.py` with an `APIRouter(prefix="/developer")`, a `Dev` dependency giving `(via, store)`, and a `logged(action, detail)` helper that writes the log row before the body runs and sets its outcome after
- [x] T009 [P] Add the wire types for every box contract in `contracts/developer-api.md` to `engine/vg/api/schemas.py` (subclass `Wire`) and their TypeScript twins to `web/src/devconsole/types.ts`
- [x] T010 [P] Add a `dev_client(app)` helper to `engine/tests/conftest.py`: a throwaway Ed25519 key monkeypatched in as `DEV_PUBLIC_KEY_HEX`, returning a client whose requests are signed per call for the test box's serial
- [x] T011 Write `engine/vg/developer/client.py` (research R3a): `Boxes(path)` for `~/.visionguard/boxes.json` (add by address reading `whoami` and `/hello`, edit with serial/fingerprint check, remove); `Reach.call(box, method, path, body) -> (status, headers, body)`: local first (2 s), else relay sealed with `remote/channel.py::seal_request` and the console's app key `~/.visionguard/dev_app_key.pem` (made on first use), signing each call with `sign_command`

## Phase 3: US1 — Signed commands, PC console, Roles, Developer log (MVP)

**Goal**: the console on the PC lists boxes, opens one with nothing to paste, and the box obeys only signed commands; everything is logged; the site sees nothing.
**Independent test**: quickstart steps 2, 3, 5.

- [x] T012 [P] [US1] `engine/tests/test_developer_signing.py`: round trip; refused when signed by another key, for another serial, older than 300 s, from the future past 300 s, body or path changed, a licence key's signature; a replayed nonce refused by `use_nonce` even after a new `DeveloperStore` on the same file (restart)
- [x] T013 [P] [US1] `engine/tests/test_developer_access.py`: signed `GET /developer/log` → 200; unsigned → 401; user token on `/developer/log` → 401; `vgd_` token on `/cameras` → 401; dev sign-in does not reach `/developer/*`; `whoami` answers unsigned with serial and box time; every refusal and every command has a log row written before the answer
- [x] T014 [US1] Box commands in `engine/vg/api/developer.py`: `GET /whoami`, `GET /log`, `GET /roles` (15 rows of the design)
- [x] T015 [P] [US1] Roles test in `engine/tests/test_developer_access.py`: each row's Admin/IT values match `requires_admin()` for one representative path
- [x] T016 [P] [US1] `engine/tests/test_developer_client.py`: add a box against a `TestClient`-backed fake (local); a relay round trip through `remote/gateway.create_app` in-process (seal → gateway → API → open); address that answers with another serial → refused; missing key file → plain reason
- [x] T017 [US1] `engine/tools/dev_console.py`: Starlette app on `127.0.0.1` (port 8765, refuses any other bind address) serving `web/dist-dev` and `/local/*` (contract); `ANY /local/boxes/{id}/developer/{path}` forwards through `client.Reach`; streams part bodies through unchanged
- [x] T018 [US1] Second Vite entry: `web/dev-console.html`, `web/vite.devconsole.config.ts` (`outDir: 'dist-dev'`), `"build:dev-console"` script in `web/package.json`, `dist-dev` in `web/.gitignore`; `web/src/devconsole/main.tsx` + `web/src/devconsole/api.ts` (the console's only way out: `/local/*`)
- [x] T019 [US1] `web/src/devconsole/Boxes.tsx` (list with reachable state, Add box: name + local and/or relay address, edit, remove) and `web/src/devconsole/Shell.tsx` to the design: side menu of 8 sections, "SIGNED" chip, box name, serial and how it is reached, title/lead, toast, confirm dialog; `sections/Roles.tsx` and `sections/DevLog.tsx`
- [x] T020 [US1] `launch-dev-console.ps1`: starts `engine/tools/dev_console.py`, opens the page once it answers, stops it when the window closes (copy `launch.ps1`'s job-object pattern)
- [x] T020a [US1] Test that `/audit`, `/auth/me` and the site console's `web/dist` never contain developer access (`devconsole`, `/local/boxes`), in `engine/tests/test_developer_access.py`

## Phase 4: US2 — Machine

**Goal**: readings, log, support bundle, restart and reboot.
**Independent test**: quickstart steps 6 and 9.

- [x] T021 [P] [US2] `engine/vg/developer/machine.py`: `readings()` (memory, graphics chip via NVML or Jetson sysfs `**/gpu*/load`, highest thermal zone, disk, uptime; each `{value, unit, note}` or `{value: None, reason}`), `breakdown()` (Ask server RSS by port, engine RSS with children, system, free), `log_tail(lines, errors_only)` (`VG_LOG_FILE`, else `~/.local/state/visionguard/engine.log`, else reason)
- [x] T022 [P] [US2] `engine/vg/developer/parts.py`: file register under `engine/data/developer/parts/` with `<id>.json`; `offer(path, kind)`, `part(id, n)` 4 MB, `begin_upload(kind, size, sha256)`, `put_part`, `finish` (whole hash), sweep after 24 h
- [x] T023 [US2] Support bundle in `engine/vg/developer/machine.py`: zip of the last 5,000 log lines, versions (`INSTALLED_COMMIT`, `/etc/nv_tegra_release`, TensorRT, Python, pip freeze), `engine.yaml` with secrets and `user:pass@` stripped, health snapshot, developer settings; never `.env`, the database, faces or pictures
- [x] T024 [US2] `engine/vg/developer/ops.py` + `tools/vg-helper.sh`: `can_run()` (Linux, `systemctl` present, `sudo -n true` works, else the reason); `restart(target)` starts `sudo -n systemd-run --unit=vg-helper-<n> --collect tools/vg-helper.sh restart|reboot` after the answer is sent; the helper waits 2 s then `systemctl restart visionguard` or `systemctl reboot` and writes `engine/data/developer/helper-result.json`
- [x] T025 [US2] Endpoints: `GET /machine`, `GET /log/engine`, `POST /bundle`, `GET /files/{id}`, `GET /files/{id}/parts/{n}`, `POST /restart` in `engine/vg/api/developer.py`
- [x] T026 [P] [US2] Tests in `engine/tests/test_developer_machine.py` and `engine/tests/test_developer_parts.py`: unreadable sensors give a reason; the bundle holds no `.env`, `.db`, `GMAIL`, `password` or RTSP credentials; parts reassemble to the same SHA-256 and a bad part is refused; restart on Windows answers 409 with the reason
- [x] T027 [US2] `web/src/devconsole/sections/Machine.tsx`: four tiles, memory bar and legend, log with "Errors only", "Download support bundle" (fetch parts, join, save), Restart/Reboot with confirm, disabled with the reason when `canRestart.ok` is false

## Phase 5: US3 — Plan & features

**Goal**: plan, camera limit, features per box and camera, IT pages; nothing changes until Apply.
**Independent test**: quickstart step 4.

- [x] T028 [US3] `engine/vg/licence/state.py`: `Licence(..., overrides=None)`; `snapshot()` applies `plan` override (plan + until, judged with `today()`); `Snapshot` gains `modes` and `limit` with defaults; `included()` honours `on`/`off`; `places_allowed` honours `limit`; existing licence tests stay green
- [x] T029 [US3] Apply in `engine/vg/developer/__init__.py` or `engine/vg/api/developer.py`: `GET /plan` (licence plan, override, features with inPlan/on, cameras with features, IT pages) and `POST /apply` writing `plan`, `camera_limit`, `feature_modes`, `it_hidden` and every camera's features in one step through the existing camera update path, then `licence.tick()`; a camera feature whose box mode is off is not run by the worker
- [x] T030 [US3] IT hidden pages: `/auth/me` gains `hiddenPages` (IT only); `engine/vg/auth/deps.py` refuses IT reads of `/stations`, `/vehicles`, `/zones`, `/system/health` when hidden (403 "This page is turned off for IT on this site"); `web/src/app/navigation.ts` and `web/src/app/routes.tsx` drop hidden pages for IT
- [x] T031 [P] [US3] `engine/tests/test_developer_settings.py`: no change before apply; Pro override makes `vehicles` included while `/licence` reports Pro with the override date; camera limit 3 caps places; feature off stops it on a camera that has it ("box off"); IT hidden station page → 403 for IT, 200 for Admin
- [x] T032 [US3] `web/src/devconsole/sections/PlanFeatures.tsx`: plan segment, Pro until, camera limit, features rows with As plan/On/Off and state chip, camera × feature grid with "box off", IT page switches, "Apply to this box"

## Phase 6: US4 — Site setup

**Goal**: site basics and the email sender.

- [x] T033 [US4] Add `language` and `history_days` to `KEYS` in `engine/vg/settings_store.py`; `.env` line writer in `engine/vg/developer/data.py` (`set_env(path, {"GMAIL_USER": …, "GMAIL_APP_PASSWORD": …})`, byte-safe, other lines untouched) that also sets `os.environ`
- [x] T034 [US4] Endpoints `GET/POST /site`, `POST /site/test-email` (through the existing email provider; no sender → `{sent: false, reason: "Not set: email alerts are skipped"}`) in `engine/vg/api/developer.py`
- [x] T035 [P] [US4] Tests in `engine/tests/test_developer_data.py`: `.env` keeps every other byte and line ending; password never returned by GET; site name/timezone/hours saved through the same store Settings reads
- [x] T036 [US4] `web/src/devconsole/sections/SiteSetup.tsx` to the design (site name, time zone, working hours, default language, Gmail address, app password, status chip, test email, Save)

## Phase 7: US5 — Data & accounts

**Goal**: one-time password, backup/restore, storage, clear test data.
**Independent test**: quickstart step 8.

- [ ] T037 [US5] `engine/vg/auth/store.py`: `must_change_password` column (migration for existing databases), `set_one_time_password(user_id) -> str`; `/auth/login` answers "choose a new password" first when set, and the change clears it; site audit entry `account.password_reset` with actor `"—"` — PARTLY: one-time password works and ends sessions; the forced change at sign-in needs a change-password screen in both site apps (none exists yet)
- [x] T038 [US5] Backup in `engine/vg/developer/data.py`: zip of a SQLite backup-API copy of the database, the face gallery files, `engine/.env` and `manifest.json` (serial, version, made_at); offered through parts
- [x] T039 [US5] Restore: upload kind `backup` → check zip, manifest serial = this box → `tools/vg-helper.sh restore <file>` (stop, keep replaced files in `~/visionguard-releases/before-restore/`, swap, start, result file)
- [ ] T040 [US5] Storage: `GET/POST /storage` (disk via `shutil.disk_usage`, `clip_retention_days`, `history_days`); add the nightly history sweep if none exists (see context.md §5) — PARTLY: clip retention done; no history clean-up by age exists, and the panel says so
- [x] T041 [US5] Clear test data: `POST /clear {confirm: "CLEAR"}` removes event, clip and attendance rows and clip files; keeps accounts, cameras, settings and every weapon alert with its clip; returns counts
- [x] T042 [P] [US5] Tests in `engine/tests/test_developer_data.py`: one-time password works once and forces a change; backup zip contents; restore refuses another box's backup and a damaged zip; clear without CLEAR refused; weapon alerts survive clear
- [x] T043 [US5] `web/src/devconsole/sections/DataAccounts.tsx`: account select, one-time password shown once, Download backup, Restore from a backup (upload in parts, confirm), Storage fields, Clear test data with the CLEAR word

## Phase 8: US6 — Version

**Goal**: install a signed update, roll back by itself or by hand.
**Independent test**: quickstart step 7.

- [x] T044 [US6] `make_developer_key.py package-update <sha>`: `git archive <sha>` + built `web/dist` + `manifest.json` (sha, line, made_at, requirements hash, every file's SHA-256) signed with the developer key → `visionguard-update-<sha>.vgu`
- [x] T045 [US6] `engine/vg/developer/ops.py`: `version()` (INSTALLED_COMMIT and its date, line, `~/visionguard-releases/previous/INSTALLED_COMMIT`, system, last helper result); `check_update(upload)` (signature, every hash, requirements hash equal to installed else "needs new packages: install over SSH")
- [x] T046 [US6] `tools/vg-helper.sh install|rollback`: stop service; save tracked files of the running version to `~/visionguard-releases/previous/`; lay new files over `~/visionguard` leaving `.venv`, `engine/data/`, `engine/.env`, `engine/engine.yaml`, `models/*.engine`; start; wait 120 s for `/healthz`; on failure put previous back and start it; write `helper-result.json` (`done`/`rolled_back`/`failed`)
- [x] T047 [US6] Endpoints `GET /version`, `POST /uploads`, `PUT /uploads/{id}/parts/{n}`, `POST /uploads/{id}/finish`, `POST /update`, `POST /rollback`
- [x] T048 [P] [US6] Tests in `engine/tests/test_developer_ops.py`: unsigned, re-signed-by-another-key and one-byte-changed packages refused before any helper start; requirements change refused; helper command line built correctly (mocked `subprocess`); Windows → 409 with reason
- [x] T049 [US6] `web/src/devconsole/sections/Version.tsx`: version rows, last action outcome, "Choose update file" (upload in parts with progress), "Roll back to the version before" with confirm

## Phase 9: US7 — Models & speed

**Goal**: models, rebuild, tuning, load per camera, camera-limit measurement, Ask.

- [x] T050 [US7] `GET /models`: each `models:` entry with form/precision/size; Face and Ask without rebuild and why; tuning with shipped values; cameras' fps; measured limit or "not measured yet"; Ask device and allowance (≈ tokens ÷ 3,960 questions)
- [x] T051 [US7] Rebuild job in `engine/vg/developer/ops.py`: one at a time, `engine/tools/build_engines.py --only <name>` in the background; then reload that feature, or restart the engine if a worker cannot reload (see context.md §5; label the button with what really happens) — DONE as: rebuild runs in the background; the engine uses it after its next restart (said in the panel)
- [x] T052 [US7] `POST /tuning` stores and pushes face/person/plate thresholds to running workers; `POST /cameras/{id}/fps` through the existing camera update path
- [x] T053 [US7] `POST /measure`: 10-minute job sampling the workers' busy time per analysed picture; stores `camera_limit_measured {limit, measured_at, basis}`; refuses with no running camera
- [x] T054 [US7] `POST /ask` (device → GPU layers all/0, daily tokens) and `POST /ask/restart` via `engine/vg/ask/local.py`
- [x] T055 [P] [US7] Tests in `engine/tests/test_developer_ops.py`: second rebuild refused while one runs; tuning reaches a worker; measurement maths on fixed numbers; Ask allowance overrides `daily_tokens`
- [x] T056 [US7] `web/src/devconsole/sections/ModelsSpeed.tsx`: models table with Rebuild, tuning sliders with shipped values, load per camera sliders, "Measure this box's camera limit (10 minutes)" with progress, Ask segment, allowance, Restart Ask

## Phase 10: Polish

- [x] T057 Run `python -m pytest engine` (count must not drop vs baseline), `cd web; npx tsc -b --force`, `python -m pyflakes engine/vg engine/tools engine/tests`
- [ ] T058 Run quickstart steps 2–5 on the dev PC with `.\dev.ps1 up -Clip -AllowSystemPython`; screenshot the panel against the design — slice 1 checked by eye; sections 2-7 not yet
- [x] T059 Update `STATUS.md` (new section: developer access, what was checked on the dev PC, what waits for the Jetson) and `AGENTS.md`'s "Where things live" (one row for `engine/vg/developer/`) — STATUS.md and AGENTS.md updated
- [ ] T060 On the Jetson (Mohamed's go-ahead): deploy, then quickstart steps 6–9 through the relay

## Dependencies

- Phase 1 → Phase 2 → US1. US1 is the MVP and blocks the others (they all need signed commands, the console and its shell).
- US2 brings `parts.py` and the helper; US5 (backup/restore) and US6 (update) need both.
- US3, US4 and US7 need only US1.
- Order to build: US1 → US2 → US3 → US4 → US5 → US6 → US7 → Polish.

## Parallel

- T002 and T003; T010 and T011; T012, T013 and T015; T021 and T022; each story's test file beside its implementation.
- After US1 and US2: US3, US4 and US7 touch different files and could go side by side; US5 and US6 share `tools/vg-helper.sh`, so one after the other.

## Implementation strategy

MVP = Phases 1–3: the key opens a working shell with Roles and the log, on the
dev PC and through the relay. Each later story adds one section and is checked
before the next. The Jetson checks (T060) need Mohamed's go-ahead, because the
board is the customer's.
