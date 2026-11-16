# Implementation context: Free and Pro licence (engine)

**Written by `/speckit-plan` on 16 Nov 2026, against commit `073a81e`.**

Read this before any source file. Open the anchors only. Anchors drift — search the symbol.

## 1. Anchors — where each edit lands

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `engine/vg/config.py` | `FEATURES` | closed frozenset: attendance, counting, intrusion, track, vehicles, weapons, lostitems, stations. Car plates = `vehicles`, work stations = `stations`, zones = `intrusion`. `PERSON_FEATURES={counting,intrusion,track}`. `CameraConfig` frozen, `features: tuple`, `is_gate` = gate ∧ direction ∧ 'vehicles' | none; licence keys on these names |
| `engine/vg/config.py` | `AskConfig` | frozen; `plan='unlimited'` (parse accepts unlimited\|limited, raises on unknown keys), `daily_tokens=20_000` | none (keep `plan` accepted) |
| `engine/vg/api/live.py` | `LiveStore._apply_features(config, previous=None)` | returns `list[S.FeatureNote]`; `wanted = set(config.features) if config.enabled else set()`; `_set_watch(worker, cid, bool)` staticmethod skips None workers; people_worker ← PERSON_FEATURES∩wanted; recogniser ← identity (enabled ∧ (faces ∨ 'attendance')); patrol ← enabled ∧ not identity; tuple table (feature, worker, want, reason); vehicles want = enabled ∧ is_gate | subtract not-included features and, for over-limit cameras, everything (incl. people, recogniser, patrol); FeatureNote(running=False, reason=…) |
| `engine/vg/api/live.py` | `add_camera` / `bulk_add` / `edit_camera` / `remove_camera` | add: `_log` first, `cameras.add` (upsert), `registry.add`, `_apply_features`, `_source_view`; no `enabled` on AddCameraRequest. bulk: loops add_camera, any Exception → `AddCameraOutcome(ok=False, error=str(exc))`. edit: `_log`, merge, `CameraConfig.parse` before write, `cameras.add`, `registry.add` if source/fps/rotate/enabled changed, `_apply_features(config, previous)`. Edit is the only on/off path | checks before the write: places (add of a not-yet-enabled id; edit enabled False→True), features newly switched on ∉ plan. Then `reconcile_all()` after add/edit/remove |
| `engine/vg/api/live.py` | `LiveStore.__init__` / `_seed_rates` | keyword subsystems, `site_settings=None` style; `_seed_rates` loops `registry.configs()` | add `licence=None` kwarg; `reconcile_all()` modelled on `_seed_rates` |
| `engine/vg/api/live.py` | `_vehicles_base_state` / `_stations_state` | return `(S.DataState, reason)`; vehicles' first check is "no gate camera" | licence branch FIRST |
| `engine/vg/api/live.py` | `_vehicles_stage` / `_stations_stage` / `health()` | non-LIVE → `PipelineStage(healthy=False, severity=WARN)`; `health()` builds pipeline list literally; any unhealthy stage → summary WARN | not-in-plan → healthy=True, INFO; paused → WARN; add `_licence_stage()` (copy `_clock_stage`) |
| `engine/vg/api/live.py` | `camera_view` / `camera_wall` / `_wall_readings` / `_source_view` | `CameraView.offline_reason` = stream state only (down/auth/disabled) — do not reuse; wall builds its own entries; `_wall_readings` has local `unavailable(feature, reason, detail)`, `down` short-circuits first; `_source_view` hard-codes channels=1 | set `over_limit`; in `_wall_readings` after the `down` check: over_limit / not_in_plan / paused |
| `engine/vg/api/live.py` | `_ask_config` (~4138) | returns `self.config.ask` | `replace(self.config.ask, plan=…)` from licence when `self.licence` |
| `engine/vg/api/store.py` | `MockStore.ask` (~1607) | one implementation for mock+live (`LiveStore.ask is MockStore.ask` asserted). Order: mask → `ask_usage()` spent check → `_log` (audit before parse) → parse in try/**finally that spends `parser.last_tokens`** → `find()` → `role != 'admin' and requires_admin(...)` → `ask.adminsOnly` via `answer(UNSUPPORTED, note=…)` mutating `entry.detail` | after `find()`: `if query.feature and not self._feature_included(query.feature)` → refuse with `ask.notInPlan`/`ask.notSetUp`; move the spend so this refusal is not charged (all others still are) |
| `engine/vg/api/store.py` | `MockStore.ask_usage` | `if cfg.plan == "limited"` → allowance | none (follows `_ask_config`) |
| `engine/vg/api/store.py` | `SubsystemUnavailable` / `NotAffordable` (78-107) | str-only exceptions; NotAffordable subclasses ValueError → 422 | add `NoPlacesLeft(ValueError)`, `NotInPlan(ValueError)`; Protocol + MockStore `licence()`, `activate_licence()`, `_feature_included()` (True) |
| `engine/vg/api/schemas.py` | `CameraView` (256) / `WallReading` (327) / `CameraWallEntry` (357) / `CameraSource` (1197) / `PipelineStage` (1000) | `WallReading.reason` Literal of 5 codes; Wire extra=forbid | add `over_limit: bool = False`; 3 reason codes; new `Licence`, `LicenceFeature`, `LicenceActivation`, `ActivateLicenceRequest` |
| `engine/vg/api/app.py` | `lifespan` (255) | app.state.* pre-set to None (~319-340); CameraStore + `merge_cameras` ~356; `LiveStore(...)` ~545; errors copied ~574-591; ask_ledger ~575-584; shutdown ~640-710 | build `Licence` after CameraStore; pass to LiveStore; `store.reconcile_all()` after `set_store`; tick thread (copy `_start_counts` ~946); close store at shutdown |
| `engine/vg/api/app.py` | `get_school` (4357) / `patch_site` (4361) | read: `async def f(store: StoreDep) -> S.X`; write maps SubsystemUnavailable→503 | `GET /licence`, `POST /licence/activate` |
| `engine/vg/api/notes.py` | `CODES` (Ask block 49-87) | `note(code, **args)` KeyError on unknown | add `ask.notInPlan`, `ask.notSetUp` |
| `engine/vg/ask/menu.py` | `AskQuery` (68-83), `QUERIES` | frozen dataclass id, describe, params, reads, run, route, stores_nothing | add `feature: str \| None = None`; set "vehicles" on vehicle_passes, vehicles_inside, gate_totals, vehicle_registered |
| `engine/vg/auth/deps.py` | `ADMIN_WRITE_PREFIXES` (108) | `/cameras /zones /stations /vehicles /settings`; prefix match `p` or `p + '/'` | add `/licence` |
| `engine/vg/ingest/store.py` | `merge_cameras` (298) / `CameraStore.all` (263) | yaml first, then stored ORDER BY created_at; YAML cameras have no created_at | add rowid tie-break to `all()`; reuse merge order for rank |
| `engine/requirements.txt` | `# --- auth ---` | flat, commented | add `cryptography>=42` |
| `web/src/services/wire.ts` | `WallReading` (1631), `CameraWallEntry` (1651), `CameraView` (110) | hand-written mirrors | add fields/reasons; `Licence` types |

## 2. Things to copy, not invent

- Small SQLite store with in-memory fallback → `engine/vg/ask/usage.py::AskUsageLedger`
- Periodic daemon thread → `engine/vg/api/app.py::_start_counts`
- Audit-first small admin write → `live.py::save_site_settings`; log-before-check → `live.py::set_user_role`
- Health row with a reason → `live.py::_clock_stage`, `_vehicles_stage`
- Owner CLI → `engine/tools/create_user.py` (ENGINE_DIR sys.path preamble, argparse)
- Ask refusal → `store.py::MockStore.ask` step 3b (adminsOnly) ; zero-token assertions → `tests/test_ask_usage.py::_store`, `CountingParser`
- Prefix pin test → `tests/test_vehicles_api.py` (~150); store fixture → `tests/test_groups.py::store`; add/edit setup → `tests/test_feature_assignment.py` (~359-480)

## 3. Traps

- Files `api/*.py`, `services/*.ts`, `types.ts` are **CRLF**. Use Edit; check `git diff --stat`.
- `vehicles` is gated by `is_gate`, not by the wanted set: test the feature name explicitly.
- `unwatch()` is asynchronous (≤0.5 s); tests check `worker.serves(cid)` or the watched list, never thread liveness.
- Don't filter the roster at boot in app.py — a worker with no cameras is never built.
- `registry.add()` moves a camera to the end of the dict; rank from merge order instead.
- `CameraStore.add` is an upsert: re-adding an existing switched-on id needs 0 places.
- A refusal must be a `ValueError` (routes only catch that) or it becomes a 500.
- Ask tokens are spent in a `finally` right after parse — before routing. Only the not-in-plan refusal may skip it; `test_a_failed_parse_still_counts_its_tokens` must stay green.
- Don't filter the Ask menu by plan (grammar, prompt cache, measured accuracy).
- `MockStore` must never answer Pro (rule 4); it is still used by most Ask tests with `_ask_config` monkeypatched.
- `health()` has no outer guard: every licence read inside must not raise.
- A not-in-plan stage must be healthy, or every Free box reads "needs attention" forever.
- Audit (`_log`) is in-memory on this branch (spec 018 is on Fo2sh).
- Notes and wall reasons need wording in `web/src/i18n/en.ts`, `ar.draft.ts`, `keys.ts` (parity tests).
- `Clock.today()` returns an ISO **string** in site time; compare with `date.fromisoformat`.
- Close every store before a test's TemporaryDirectory (Windows).

## 4. Baseline

- `python -m pytest engine` → **2620 passed, 6 skipped, 2 failed, 37 errors** at `073a81e` (16 Nov, 6 min).
  Already failing before this feature, not caused by it:
  - `test_stations_endpoints.py`: 37 teardown errors — `PermissionError [WinError 32]` on the
    temp `alerts.db` (a store left open before the TemporaryDirectory is removed, Windows only).
  - `test_ask_usage.py::test_a_broken_database_counts_in_memory_and_says_so` — `used` 80 ≠ 200.
  - `test_zones_areas.py::TestStandingDown::test_hours_ending_closes_as_hours` — IndexError.
- New tests: `test_licence_keys.py`, `test_licence_state.py`, `test_licence_gating.py`.
- Known flaky: test_recording forgotten-recording, test_lost_bag interest-lapse (rerun alone).

## 5. Still unknown

- Exact token-spend code in `MockStore.ask` (read the try/finally before moving it).
- Whether a parity test lists `WallReading` reasons in `format.ts` (grep before adding wording).
- `/proc/device-tree/serial-number` on the new board (check when it arrives).
