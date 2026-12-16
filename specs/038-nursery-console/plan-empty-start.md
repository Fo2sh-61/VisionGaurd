# Plan: Empty start (no test data, no clip, no -Mock) — 16 Dec 2026

Owner decisions: `empty-start.md` (1–4) plus, 16 Dec: (5) a **first-start setup screen** creates the
first administrator when no account exists; (6) this PC's yaml-seeded webcam and test areas simply
disappear once this reaches main — he re-adds the webcam from Settings.
Anchors: `notes/empty-store.md`, `notes/empty-seeds.md`, `notes/empty-start-paths.md`.

## Decisions

| # | Decision |
|---|---|
| E-D1 | `engine/engine.yaml` ships with `cameras: []`, `zones: []`, empty `areas`/`stations`, no `site_name`, no `VG_RTSP_1`; every other section (models, alerts, hours…) stays. Comments that show an example camera stay as comments. |
| E-D2 | Store split: `vg/api/store.py` keeps the `Store` protocol and a small `StoreBase` (the shared non-fixture code: ask*, `_log`/audit, `log_access`, `note_enrolment`, `CAPABILITIES`, constants). `LiveStore(InsightsMixin, IncidentsMixin, StoreBase)`. `MockStore` and every fixture move to `engine/tests/fixture_store.py` (test-only; tests import it from there). Nothing under `engine/vg` or `engine/tools` imports fixtures. |
| E-D3 | The module default store and the start path serve a bare `LiveStore` (the `bare_live_store` state), never fixtures. A config that fails to load stops the engine with the reason printed (the launchers already show start errors); `serve.py` no longer swallows it. |
| E-D4 | `VG_MOCK`, `dev.ps1 -Mock`/`-Clip`, `launch.ps1 -Mock`/`-Clip`, `launch.sh --mock`/`--clip`, the `DataState.DEMO` state, the "DEMO FIXTURES" log and their strings/branches (web + mobile parity) are removed. `-DevSignIn` stays (owner removes it before deployment). |
| E-D5 | New `VG_CONFIG` (path to the yaml) and `VG_DATA_DIR` (every data path: db, clips, footage, logs…, no hard-wired `ENGINE_DIR/data` left) so smoke, CI and a by-eye check run on a throwaway empty box. `tools/smoke.py` + CI use them instead of `VG_MOCK`; a missing face model on an empty box is a stated unavailable subsystem, not a refusal, unless `VG_STRICT`. |
| E-D6 | Tests: `engine/tests/data/engine.test.yaml` holds the old test cameras/zones as **test data**; conftest points `VG_CONFIG` at it for the session, so `vgconfig.load()` in tests keeps working. Tests that assert the removed flags are rewritten; footage stays pytest data only. |
| E-D7 | Bugs an empty start exposes, fixed here with regression tests: (P1) a camera added on a box that started with none gets its analysis workers without a restart (shared workers built even with zero cameras); (P2) the enrolment gallery reaches `LiveStore` with zero cameras; product paths that look a camera up in the yaml only (Record, Track, sweeps, Ask-by-place, `_cameras_at`, `next_to_warm`) use the roster. |
| E-D8 | First-start setup: when no account exists, `GET /setup` says so and the console (and phone) shows a one-time "Create the administrator" page (name, email, password, same password rules as accounts); `POST /setup/first-admin` works only while zero accounts exist (atomic check-and-create, 409 after), audited first, then signs in. Gone once an account exists. |
| E-D9 | Empty states point to where things are added: with no cameras, Home, Rooms, Incidents, Insights and the camera wall say "No cameras yet" with a link to Settings → Cameras & recorders (Manager) or "ask a manager" (Teacher). The add-camera form offers "Camera plugged into this box (USB)" besides RTSP/NVR. |
| E-D10 | Docs follow code: AGENTS.md "How to work"/"Verify" (no -Mock/-Clip; check on a real connected camera; by-eye on a throwaway box with `VG_CONFIG`/`VG_DATA_DIR`), STATUS.md, READMEs, docs/MANUAL-TEST.md, 038 quickstart. |

## Order (keeps the suite green at each step)

1. `VG_CONFIG` / `VG_DATA_DIR` + test config + conftest. 2. Store split, fixtures to tests. 3. Remove
VG_MOCK/DEMO/flags; smoke + CI. 4. Roster lookups + P1/P2. 5. Empty yaml. 6. First-start setup
(engine + console + phone). 7. Empty-state pointers + USB option. 8. Docs. 9. Review, gates, a by-eye
look at a throwaway empty box (sign-up screen → add the webcam → Rooms/Home).

## Setup API

Both paths are public (no session), listed in `PUBLIC_PATHS` in `auth/deps.py`. Wire types are in
`schemas.py`; camelCase on the wire.

**`GET /setup`** -> `200 {"needsAdmin": boolean, "reason": string | null}`
- `needsAdmin: true` only while there is not a single account. Show the "Create the administrator" page then, instead of sign-in.
- Always 200. If accounts are not running, `needsAdmin` is false and `reason` says why (show it plainly; sign-in is also unavailable then).

**`POST /setup/first-admin`**, body `{"name": string, "email": string, "password": string, "remember": boolean (optional, default false)}`
- `200`: exactly the answer of `POST /auth/login` (`LoginResult`: `token`, `expiresAt`, `user`), and the same `vg_session` HttpOnly cookie. The user is an administrator and is already signed in: go straight into the console.
- `422 {"detail": sentence}`: empty or over-80-character name, not an email, or a password that is too short (the same sentences as `POST /users`). Show `detail` next to the form.
- `409 {"detail": "Setup is already done."}`: an account exists (also the answer to a second or simultaneous call). Reload `/setup` and show sign-in.
- `429`: too many refused attempts from this device (shared counter with sign-in). Show `detail`.
- `403`: called through the remote relay. Setup is done on the box itself.
- `503`: accounts are not running. Show `detail`.
- The check "zero accounts" and the create are one atomic step; the audit entry `account.created.first` is written before the account; a second administrator can never be made through this path.
- Flow for the console and phone: on load, call `GET /setup` first (before `/auth/me`); if `needsAdmin`, show the page; after 200 treat it as a normal sign-in result.

## Build notes (16 Dec 2026)

- Built by one workflow (28 agents, 3 audit rounds, one review). Every E-D1..E-D10 item is in.
- Added beyond the plan: the audit trail is kept in the database (`audit_entry`); `POST /setup/first-admin` is refused through the relay; the knife, plate and bag workers start idle; a "Webcam" source kind; `/attendance` and `/count` no longer invent a group, place or date; a file that is not YAML stops the engine with a plain message.
- Found by eye on the throwaway box and fixed: a red "isn't answering" banner right after the first account (Site, Camera and Capability contexts now ask again on sign-in); "All is calm" in the side card and the Ask brief with no camera; the "Open Cameras & recorders" link landed at the top of Settings.
- Not looked at: Arabic, the phone app by eye, the email setup.
