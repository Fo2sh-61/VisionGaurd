# Implementation Plan: Free and Pro licence (engine)

**Branch**: `console-v2-jetson` | **Date**: 16 Nov 2026 | **Spec**: [spec.md](spec.md)

## Summary

One small licence package in the engine decides, from a signed key and the box's own serial,
which plan the box is on and what runs. Everything else is one extra condition at the places
that already decide what runs: `LiveStore._apply_features` (which workers watch a camera),
`add_camera`/`edit_camera` (what may be saved), `ask_usage`/`ask` (the Ask limit), and the
health stages that already say "not running, because…". Workers stop with the existing
`unwatch()`; nothing is restarted and no history is touched.

## Technical Context

**Language/Version**: Python 3.12+ (engine), TypeScript (wire types only)
**Primary Dependencies**: FastAPI (existing); `cryptography` for Ed25519 verify — already installed
but only transitively, so it gets its own line in `engine/requirements.txt`
**Storage**: the shared SQLite file, one new store with its own `CREATE TABLE IF NOT EXISTS`
**Testing**: pytest, `FixedClock`, an in-test Ed25519 key pair; no real key needed
**Target Platform**: Jetson Orin (Ubuntu, aarch64) and the Windows dev PC
**Project Type**: engine (web service) + a stand-alone owner tool
**Performance Goals**: activation under 5 s (SC-001); one key check is microseconds
**Constraints**: fully offline; licence reads never fail (rule 7); signing secret never on a box
**Scale/Scope**: places are an input (10 on Free, none on Pro); ~40 cameras next site

## Constitution Check

| Gate | How this plan meets it |
|---|---|
| III Truthful data | Plan, dates, serial and places come from the stored key, the hardware and the camera roster. `MockStore.licence()` says "demo mode, no licence" — it never pretends to be Pro. A box that cannot read its serial says so. |
| II Feature isolation / rule 9 | Pausing is `unwatch()` of the paused feature's worker only; the shared person pass and other features on the same camera are untouched. |
| Rules 7, 8 | `GET /licence` and health never raise; a store or serial failure is payload. Paused features and over-limit cameras get health rows. |
| IV Security, server-side | `/licence` in `ADMIN_WRITE_PREFIXES` (reads open, writes admin). Box holds only the public key. Audit written before the change. |
| V Complete UX | Refusals are 422 with a plain sentence carrying the numbers (single add, edit) or per-camera payload (bulk). Screens are spec 029. |

No violations. **Re-check after design: still passes.**

## Project Structure

### Documentation (this feature)

```text
specs/028-licence-free-pro/
├── plan.md  research.md  data-model.md  quickstart.md  context.md
├── contracts/licence-api.md
└── tasks.md   (next: /speckit-tasks)
```

### Source Code

```text
engine/vg/licence/__init__.py   # re-exports
engine/vg/licence/keys.py       # key format: pack, sign (tool only), read+verify; PUBLIC_KEY constant
engine/vg/licence/serial.py     # hardware serial → "VG-XXXX-XXXX", or (None, reason)
engine/vg/licence/state.py      # rules (FREE_FEATURES, FREE_PLACES, 30-day warning, 5-day grace), LicenceStore (SQLite), Licence (view, activate, tick)
engine/tools/make_licence_key.py   # owner tool: new-signing-key | make --serial --kind --until

engine/vg/api/schemas.py   # Licence, LicenceFeature, LicenceActivation, ActivateLicenceRequest; over_limit on CameraView/CameraWallEntry/CameraSource; 3 WallReading reasons
engine/vg/api/store.py     # Protocol + MockStore.licence/activate_licence; NoPlacesLeft, NotInPlan (ValueError); Ask: _feature_included hook, not-in-plan refusal, no charge
engine/vg/api/live.py      # licence attr; _ask_config from licence; gate in _apply_features; reconcile_all; refusals in add/edit; licence branch in _vehicles_base_state/_stations_state; _licence_stage; over_limit in views
engine/vg/api/app.py       # build Licence in lifespan, hourly tick thread, reconcile after set_store; GET /licence, POST /licence/activate
engine/vg/api/notes.py     # ask.notInPlan, ask.notSetUp
engine/vg/ask/menu.py      # AskQuery.feature = "vehicles" on the 4 /vehicles/* rows
engine/vg/auth/deps.py     # "/licence" in ADMIN_WRITE_PREFIXES
engine/requirements.txt    # cryptography
web/src/services/wire.ts   # mirror new wire fields/reasons (types only)
web/src/i18n/en.ts, ar.draft.ts, keys.ts   # wording for the 2 notes + 3 reasons (parity tests demand it)

engine/tests/test_licence_keys.py      # format, tamper, other box, dates
engine/tests/test_licence_state.py     # states by calendar, clock back, store reload, serial missing
engine/tests/test_licence_gating.py    # workers unwatched, places refusal, feature refusal, over-limit first 10, Ask, health, endpoints, permissions
```

**Structure Decision**: one new package of three files under `engine/vg/licence/`; every other
change is an extra condition in a function that already makes that decision.

## Design decisions

1. **What is Pro.** `FREE_FEATURES = {attendance, counting, intrusion}`; every other camera feature
   is Pro (`vehicles`, `stations`, and the deferred `track`, `weapons`, `lostitems`). Alerts and
   Ask are not camera features: alerts always run (they only fire for running features); Ask is
   limited on Free. Face recognition on non-attendance cameras (patrol tier) is part of the
   person pass, so it is Free.
2. **Places** = switched-on cameras (`registry.workers`); a recorder channel is already one camera.
   Switched-off cameras do not use a place.
3. **"First 10"** = switched-on cameras in `merge_cameras` order (engine.yaml in file order, then
   console-added by `created_at`, rowid tie-break). Never `registry.workers` order (edits move a
   camera to the end).
4. **Gate in one place.** A pure function `runs(feature, camera)` = configured ∧ included-now ∧
   not over the limit, used by `_apply_features`, `_wall_readings`, `camera_view`, `_source_view`
   and the health stages so they cannot disagree. Stored camera features are never changed.
5. **Reconcile** = `_apply_features` for every camera. Called once after the store is built, after
   an accepted key, after add/edit/remove, and by the hourly tick when the state changed.
   Workers are still built at boot from the full roster (a worker never built cannot start on a
   later Pro key); a Free box therefore loads the plate and station models but runs nothing.
6. **Refusals**: `NoPlacesLeft` and `NotInPlan` subclass `ValueError`, so existing routes return
   422 and `bulk_add` reports per camera with no route change. The sentence carries the numbers;
   `GET /licence` carries them as fields.
7. **Ask**: refuse after routing (the model must run to know the question is about plates), and
   skip the ledger spend for that refusal only. The menu, grammar and prompt are untouched (the
   measured 95/98% stays valid). Work stations have no Ask query today, so they stay
   "unsupported".
8. **Ask limit**: `LiveStore._ask_config()` returns `replace(config.ask, plan=…)` from the
   licence. `ask.daily_tokens` (50,000) stays the Free allowance; `ask.plan` is no longer read on
   a real box (still accepted in engine.yaml so old files load).
9. **Clock back**: the store keeps the latest site date seen; the effective today is
   `max(clock.today(), mark)`; the mark is written when it advances.
10. **Tests need no key**: `LiveStore(licence=None)` means "no licence subsystem" — nothing is gated
    and `licence()` reports it unavailable. `app.py` always builds a `Licence` (Free if its store
    fails), so a real box is never ungated.

## Risks and notes for the owner

- **Audit is in memory on this branch** (persistent audit, spec 018, lives on `Fo2sh`). The
  activation entry is still written first, and every accepted key is also kept in the licence
  table, so the record of activations survives a restart.
- **Your dev PC and the Jetson bench start on Free** after this lands. Make each a key with the
  tool (`quickstart.md`).
- **Boot window**: workers start a moment before the first reconcile; on a Free box a plate pass
  could in theory be stored in that second. Cameras take longer than that to deliver a frame.
- Existing bug (not this spec): a gate camera added after start-up does not store passes
  (`_start_vehicles` freezes its camera map). Noted, not fixed here.

## Complexity Tracking

None.
