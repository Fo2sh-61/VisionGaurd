---
description: "Tasks for spec 028 — Free and Pro licence (engine)"
---

# Tasks: Free and Pro licence (engine)

**Input**: `specs/028-licence-free-pro/` — plan.md, spec.md, research.md, data-model.md, contracts/licence-api.md, context.md
**Tests**: required (constitution: test-first for business rules). Write each story's tests first and see them fail.
**Read `context.md` before any source file.** `api/*.py` and `services/*.ts` are CRLF.

Stories (from the spec's primary story):

- **US1** — The box knows its plan: serial, signed key, activation, `GET /licence`, state by calendar (P14-FR-701…706, 720…731, 742)
- **US2** — Features follow the plan: Pro features run only when included, Ask follows the plan, health says why (P14-FR-740, 741, 743…745)
- **US3** — Camera places: refuse beyond the places, over-limit cameras record but run no detection (P14-FR-710…714)

## Phase 1: Setup

- [x] T001 Record the baseline: `python -m pytest engine` count at `073a81e`, write it into `specs/028-licence-free-pro/context.md` §4
- [x] T002 [P] Add `cryptography>=42` with a one-line why under a `# --- licence ---` heading in `engine/requirements.txt`

## Phase 2: Foundational (blocks every story)

- [x] T003 [P] Key format in `engine/vg/licence/keys.py`: `Key` dataclass (kind, serial, until), `pack(key) -> bytes`, `sign(key, private_key) -> str` (`VGK1-` + base32, groups of 4), `read(text, public_key) -> Key` raising `KeyDamaged`; normalise case/spaces/dashes/newlines; `PUBLIC_KEY` constant (placeholder until T011)
- [x] T004 [P] Serial reader in `engine/vg/licence/serial.py`: `read_serial(sources=None) -> tuple[str | None, str | None]` — Jetson device-tree paths (strip NUL), Windows `MachineGuid` via `winreg` (`KEY_WOW64_64KEY`), else `(None, reason)`; `short(raw) -> "VG-XXXX-XXXX"` from SHA-256
- [x] T005 Rules + store + service in `engine/vg/licence/state.py`: constants `FREE_FEATURES`, `FREE_PLACES=10`, `EXPIRING_DAYS=30`, `GRACE_DAYS=30`; pure `state_on(today, until)`; `LicenceStore` (tables `licence_key`, `licence_mark`; copy `ask/usage.py::AskUsageLedger` incl. in-memory fallback and `close_db`); `Licence(store, serial_reader, clock, public_key)` with `view(places_in_use, places_over) -> dict`, `included(feature) -> bool`, `paused(feature) -> bool`, `places_allowed() -> int | None`, `ask_unlimited() -> bool`, `activate(text, actor) -> outcome`, `tick() -> bool` (state changed); effective today = max(site today, mark), mark written when it advances; stored key re-verified on load, other-serial rows ignored with a `problem`
- [x] T006 `engine/vg/licence/__init__.py` re-exports; wire types in `engine/vg/api/schemas.py`: `LicenceFeature`, `Licence`, `ActivateLicenceRequest` (key 1..1000), `LicenceActivation`; `over_limit: bool = False` on `CameraView`, `CameraWallEntry`, `CameraSource`; `WallReading.reason` adds `over_limit`, `not_in_plan`, `paused` (contracts/licence-api.md)
- [x] T007 `engine/vg/api/store.py`: `NoPlacesLeft(ValueError)`, `NotInPlan(ValueError)`; Protocol + `MockStore.licence()` (honest: free, problem "demo mode — no licence on this console") and `MockStore.activate_licence()` (raise `SubsystemUnavailable`); `MockStore._feature_included(feature) -> True`

## Phase 3: US1 — the box knows its plan

**Independent test**: with a test key pair and a fake serial, `GET /licence` says Free; a Pro key → `activated` and Pro; damaged / other box / past date / renew-on-Free → refused with no change; the calendar walks active → expiring → grace → expired; the clock set back changes nothing.

- [x] T008 [P] [US1] Tests `engine/tests/test_licence_keys.py`: round trip; every single-character change refused; wrong public key refused; length ~120; case/space/dash tolerant
- [x] T009 [P] [US1] Tests `engine/tests/test_licence_state.py`: no key → free; each state boundary (u-30, u, u+4, u+5) with `FixedClock`-style today; clock back keeps the mark; renew on free → does_not_fit; same key → unchanged; earlier-ending pro key → unchanged; other serial → other_box with serial; past date → past_date; no serial → no_serial and Free with problem; reload from disk re-verifies; a stored row for another serial is ignored with a problem; close stores before tempdir
- [x] T010 [US1] Implement T003–T005 until T008–T009 pass
- [x] T011 [US1] Owner tool `engine/tools/make_licence_key.py` (copy `create_user.py` preamble): `new-signing-key [--out]` writes the private key outside the repo (default `~/.visionguard/licence-signing.key`, refuses to overwrite, refuses a path inside the repo) and prints the public key line; `make --serial --kind --until [--key-file]`; generate the real key pair once on the owner PC and put the public key into `keys.PUBLIC_KEY`
- [x] T012 [US1] LiveStore: `licence=None` kwarg on `LiveStore.__init__`; `licence()` (never raises; `licence=None` → unavailable problem) and `activate_licence(actor, body)` (`self._log(actor, "licence.activate", serial, "<kind> until <date>: <outcome>")` **before** applying; log refused attempts too; never log the key) in `engine/vg/api/live.py`
- [x] T013 [US1] `engine/vg/api/app.py`: build `Licence` in `lifespan` after CameraStore (pre-set `app.state.licence = None`), pass to `LiveStore`, close at shutdown; routes `GET /licence`, `POST /licence/activate` (503 only on `SubsystemUnavailable`)
- [x] T014 [US1] `engine/vg/auth/deps.py`: add `/licence` to `ADMIN_WRITE_PREFIXES`; test in `engine/tests/test_licence_gating.py`: pinned prefix, IT reads 200, IT activate 403, admin activate 200 with outcome

## Phase 4: US2 — features follow the plan

**Independent test**: on Free (or expired) the vehicles and stations workers do not serve any camera, a camera save that newly switches on `vehicles` is refused, Ask about plates says not-in-plan at zero tokens, health shows the right rows; activating Pro starts them with no restart.

- [x] T015 [US2] Tests in `engine/tests/test_licence_gating.py`: `_apply_features` with a fake licence → vehicles/stations unwatched, attendance/counting/intrusion watched; activation → `reconcile_all` → watched again; expired → paused, stores untouched; edit adding `vehicles` on Free → 422 `NotInPlan`, edit keeping an already-set `vehicles` → saved; Ask (admin) plates question → `ask.notInPlan`, IT → `ask.notSetUp`, `usage.used` unchanged; other refusals still charged; `ask_usage` limited on Free/expired, unlimited on Pro/grace; health stage `licence` present, vehicles stage healthy+info on Free and warn when paused; `LiveStore(licence=None)` → nothing gated
- [x] T016 [US2] `engine/vg/api/live.py`: `_runs(feature, config)` single rule; gate in `_apply_features` (FeatureNote reason "not in the Free plan" / "paused: the Pro licence ended on D"); `reconcile_all()` modelled on `_seed_rates`; `NotInPlan` check in `add_camera` and `edit_camera` (new features only)
- [x] T017 [US2] `engine/vg/api/app.py`: `store.reconcile_all()` after `set_store`; hourly tick thread copying `_start_counts` (`while not stop.wait(3600)`, try/except), `licence.tick()` → `reconcile_all()` when changed; stop it at shutdown; also reconcile after `activate_licence`
- [x] T018 [P] [US2] Ask: `AskQuery.feature` in `engine/vg/ask/menu.py` ("vehicles" on vehicle_passes, vehicles_inside, gate_totals, vehicle_registered); refusal after `find()` in `MockStore.ask` (`engine/vg/api/store.py`) with the spend moved so only this refusal is free; `ask.notInPlan`, `ask.notSetUp` in `engine/vg/api/notes.py`; `LiveStore._ask_config` and `_feature_included` from the licence
- [x] T019 [US2] Health in `engine/vg/api/live.py`: licence branch first in `_vehicles_base_state` and `_stations_state`; `_vehicles_stage`/`_stations_stage` healthy+INFO for not-in-plan, WARN for paused; `_licence_stage()` in `health()` (plan, end date, serial problem, over-limit count); `_wall_readings` reasons `not_in_plan` / `paused`

## Phase 5: US3 — camera places

**Independent test**: on Free with 10 switched-on cameras, an 11th add or switch-on is refused with the numbers; bulk add of 16 channels with 3 places left adds 3 and refuses 13; on an expired box with 12 cameras the first 10 (merge order) run detection and 2 are `overLimit`, still capturing; removing one promotes the next.

- [x] T020 [US3] Tests in `engine/tests/test_licence_gating.py` for the above, plus: re-adding an already-switched-on id needs 0 places; Pro has no limit; `GET /licence` `placesInUse`/`placesOver`; over-limit camera's people/recogniser/patrol unwatched; `camera_view`, `camera_wall`, `_source_view` carry `over_limit`; wall reading `over_limit`
- [x] T021 [US3] `engine/vg/ingest/store.py`: rowid tie-break in `CameraStore.all()`; `engine/vg/api/live.py`: `_ranked_on()` from `merge_cameras(config.cameras, cameras.all())` filtered to switched-on; `_over_limit_ids()`; `NoPlacesLeft` in `add_camera` (not-yet-on ids) and `edit_camera` (enabled False→True) with the sentence from contracts; `reconcile_all()` after add/edit/remove
- [x] T022 [US3] `over_limit` in `camera_view`, `camera_wall`, `_source_view`; `_wall_readings` `over_limit` reason right after the `down` check; over-limit count in `_licence_stage`

## Phase 6: Polish

- [x] T023 [P] `web/src/services/wire.ts`: mirror `Licence`, `LicenceFeature`, `LicenceActivation`, `overLimit`, three wall reasons; wording in `web/src/i18n/en.ts`, `ar.draft.ts`, `keys.ts` for `note.ask.notInPlan`, `note.ask.notSetUp` and the three wall reasons (grep `format.ts` for an exhaustive reason switch first)
- [x] T024 [P] `engine/engine.yaml` `ask:` comment: the plan follows the licence; `daily_tokens` is the Free allowance
- [x] T025 Full checks: `python -m pytest engine` (count ≥ baseline + new), `python -m pyflakes engine/vg engine/tools engine/tests`, `cd web; npx tsc -b --force`, `git diff --stat` for CRLF churn
- [x] T026 `STATUS.md` (CRLF): one entry for the licence; quickstart step 2 on the clip (`.\dev.ps1 up -Clip -AllowSystemPython -DevSignIn admin`, `GET /licence`)

## Dependencies

- Phase 1 → Phase 2 → US1 → US2 and US3 (both need the `Licence` on LiveStore) → Polish.
- US2 and US3 both edit `live.py` (`_apply_features`, add/edit); do them one after the other, not in parallel.
- [P] inside a phase = different files with no open dependency.

## Implementation strategy

MVP = US1 (the box can be activated and says its plan truthfully). Then US2, which makes the plan
real, then US3. Each phase ends with the full suite green.
