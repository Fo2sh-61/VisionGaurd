# Implementation context: Developer access

**Written by `/speckit-plan` on 26 Nov 2026, against commit `ae6913b`** (branch `032-developer-access`, cut from `console-v2-jetson`).

Read this before opening any source file. Then open the named anchors only.

> The code wins over this file. Search for the symbol; line numbers drift.

---

## 1. Anchors — where each edit lands

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `engine/vg/licence/keys.py` | `serial_bytes`, `public_key_from_hex` | `serial_bytes("VG-XXXX-XXXX")` → 4 bytes; `public_key_from_hex(hex)` → `Ed25519PublicKey`; the licence uses `PUBLIC_KEY_HEX` | **Reuse** `serial_bytes`/`public_key_from_hex` from `developer/signing.py`; never reuse the licence key pair |
| `engine/tools/make_licence_key.py` | `def main`, `_inside_repo`, `new_signing_key` | argparse subcommands `new-signing-key`, `make`; `_inside_repo(path)` refuses a key file inside the repo | Copy into `make_developer_key.py`: `new-signing-key` (default `~/.visionguard/developer_signing_key.pem`), `package-update <sha>` |
| `engine/vg/remote/channel.py` | `seal_request`, `open_response`, `SiteKey.hello` | `seal_request(app_private, site_point, head, body, nonce) -> bytes`; `open_response(app_private, site_point, sealed) -> (head, body)`; head is `{"m": method, "p": path, "h": headers}` (see `gateway.call`); answer head `{"s": status, "h": headers}`. `channel.py:13` says requests carry a timestamp: check what `_join`/`open_request` expect in the head before sealing | The PC client (`developer/client.py`) seals with these; `/hello` gives the site point and fingerprint |
| `engine/vg/licence/state.py` | `class Snapshot`, `Licence.snapshot` | `FREE_FEATURES = {"attendance","counting","intrusion"}`, `FREE_PLACES = 10`; `Snapshot(plan, state, serial, valid_until, grace_until, days_left, problem, today)` frozen; `included()`, `places_allowed`, `ask_unlimited` properties; `snapshot()` builds Free when `_until is None` | Give `Licence` an optional `overrides: Callable[[], dict]`. In `snapshot()`, a `plan` override replaces `until`/plan. Add `modes`/`limit` fields to `Snapshot` (defaults keep old behaviour) so `included()` and `places_allowed` honour them |
| `engine/vg/auth/deps.py` | `is_public`, `requires_admin`, `token_from` | Public: `/healthz`, `/auth/login`, `/auth/register`. `requires_admin` is pure path logic with `ADMIN_PREFIXES` / `ADMIN_WRITE_PREFIXES` / operator exceptions. Token from `Authorization: Bearer` or `vg_session` cookie | Add `is_developer_path()`; `/developer/whoami` needs nothing; other `/developer/*` need a valid `vgd_` signed command; a user token there → 401; a `vgd_` token elsewhere → 401. IT hidden pages → 403 on their data reads |
| `engine/vg/api/app.py` (5,052 lines) | the auth middleware (search `request.state.user`), `@app.get("/licence"`, `@app.post("/auth/login"` | Middleware resolves `user_from(request)` for every non-public path. Endpoints are closures inside one `create_app` | Mount `api/developer.py`'s router; in the middleware, check the developer signature for `/developer/*` (needs the request body for the content hash: read it once and hand it on) instead of a user |
| `engine/vg/remote/gateway.py` | `PASSED_IN`, `MAX_ENVELOPE`, `async def call` | `PASSED_IN = ("authorization", "content-type", "accept-language")`; `MAX_ENVELOPE = 8 * 1024 * 1024`; inner request carries `scope["state"]["vg_remote"] = True` and `vg_caller` (app id) | No edit. The signature rides `authorization`; files go in 4 MB parts; the log's `via` uses `vg_caller` |
| `engine/vg/api/store.py` | `def _log` | `S.AuditEntry(id, at, actor, action, subject, detail)` appended to `self._audit` (RAM only) | Password reset calls it with actor `"—"`; nothing else from developer access goes there |
| `engine/vg/settings_store.py` | `KEYS`, `TIMEZONES`, `CLIP_DAYS` | Saved rows overlay `engine.yaml`; `KEYS` includes `name, hours_from, hours_to, timezone, clip_retention_days`; `CLIP_DAYS = (7,14,30,60,90,180,365)` | Add `language`, `history_days` to `KEYS` |
| `engine/vg/alerts/providers.py` | `os.environ.get("GMAIL_USER"` | Email provider reads `GMAIL_USER` / `GMAIL_APP_PASSWORD` from the environment on each send | Site setup writes both to `engine/.env` (line replace, byte-safe) and `os.environ` |
| `engine/vg/api/live.py` (7,413 lines) | `_machine_cpu`, `psutil.virtual_memory`, `import pynvml` (~l.130–220) | psutil process held once and primed; NVML read for GPU on PCs | Reuse for Machine tiles; add Jetson sysfs GPU load + thermal in `developer/machine.py` |
| `deploy/linux/visionguard.service` | `ExecStart` | User `@USER@`, `WorkingDirectory=@HOME@/visionguard`, log appended to `@HOME@/.local/state/visionguard/engine.log`, `Restart=always`, `KillSignal=SIGINT` | No edit. The helper uses `systemctl restart visionguard`; the log path is the bundle's source |
| `web/src/app/routes.tsx` | `<Route path="system"` | Shell routes nested; `/pair` outside the shell | **No developer route.** Only the IT hidden-pages change touches this file |
| `web/src/app/navigation.ts` | the `NAV` list | Items carry `role: 'admin'` / `feature:` | No developer item, ever. Read `hiddenPages` from the account to drop IT pages |
| `web/vite.config.ts` | `build` | builds `web/dist` from `index.html` | Leave it. Add `web/vite.devconsole.config.ts` with `root` entry `dev-console.html` and `outDir: 'dist-dev'`; add `dist-dev` to `web/.gitignore`; `npm run build:dev-console` |

## 2. Things to copy, not invent

- Key format, forgiving reader, owner tool → `licence/keys.py::read`, `engine/tools/make_licence_key.py`
- A small SQLite store with one lock → `settings_store.py::SiteSettingsStore`
- Wire types → subclass `Wire` in `api/schemas.py`; `Instant` via `_instant(when, clock)` in `api/live.py`
- Test with a real store in a tempdir → `engine/tests/test_groups.py` `store` fixture (close the DB before the tempdir)
- Signed-in test client → `conftest.py::authed(app, role)`; developer tests need their own `dev_session(app)` helper that makes a key with a throwaway signing key and unlocks
- Console bits → `ui.tsx` (`Card`, `PageHeader`, `Toggle`, `Field`, `Select`, `LoadError`, `DataNotice`), `useAsync`

## 3. Traps

- **The relay passes only three headers.** A developer signature in any other header (or a cookie) disappears through the relay. It must be `Authorization`.
- **The signature covers the body.** The middleware must read the body to hash it. In Starlette, reading it in middleware consumes it; cache it on `request.state` (or re-inject `receive`) so the endpoint still gets it.
- **Clock skew.** Commands are judged by the box's clock (±300 s). The Jetson syncs its clock; the dev PC too. A refusal for age must print both times.
- **The site console must stay clean.** No file under `web/src/devconsole/` may be imported by `web/src/main.tsx`'s tree; a test greps `web/dist` after a build for `devconsole`/`/local/boxes`.
- **8 MB envelope.** Any file over ~6 MB must use parts, or it works on the site network and fails from outside, which is exactly the case that matters.
- **Restarting the engine from inside the engine.** `systemctl restart` kills the process that sent it. Send the answer first, and start the command through `systemd-run` so it is not in the engine's cgroup.
- **CRLF files**: `api/*.py`, `services/*.ts`, `types.ts`, `STATUS.md` are CRLF. Edit with the Edit tool; check `git diff --stat`.
- **`engine/.env` blank keys**: a line like `VG_RTSP_1=` overrides the yaml default (seen on the Jetson). When rewriting `.env` for the Gmail lines, replace only those two lines and keep every other byte.
- **Feature names differ** between the design and the engine: plates = `vehicles`, zones = `intrusion`, counting = `counting` (the design's id `population` is not an engine name).
- **IT already sees** Cameras, Zones, Stations, Plates and System Health. The design's "Pages IT can see" switches therefore hide pages; they do not grant them.
- **Dev sign-in** (`auth/dev_signin.py`) must not reach `/developer/*`. It makes a user, never a developer signature.
- **Licence clock mark**: `Licence.today()` never goes backwards. A plan override's `until` must be judged with the same `today()`.

## 4. Baseline

- `python -m pytest engine` at `ae6913b` (26 Nov 2026, dev PC): **2 failed, 3,115 passed, 8 skipped, 37 errors** in 7 min. The 37 errors are all `test_stations_endpoints.py` (teardown); the 2 failures and the errors were already known before this work.
- `check:format` fails 7 in web (known).
- New test files: `engine/tests/test_developer_signing.py`, `test_developer_access.py`, `test_developer_settings.py`, `test_developer_machine.py`, `test_developer_parts.py`, `test_developer_ops.py`, `test_developer_data.py`, `test_developer_client.py`.

## 5. Still unknown — check in code, don't assume

- How a feature worker picks up a new model file after a rebuild: whether it can reload alone, or needs an engine restart. If only a restart works, Rebuild must say "restarts the engine when done (cameras stop about 20 s)", not "pauses that feature".
- Where the face gallery keeps its files (backup needs them), and whether the person/plate/face thresholds can be changed on running workers or only at construction.
- Whether the camera update path refuses a feature the plan does not include (per-camera "any feature" must get past that only when the box mode is on).
- Whether a history (sightings/events) retention sweep exists; if not, `history_days` needs a nightly sweep.
- The exact event, clip and attendance tables to clear, and the weapon tables to keep.
- Whether `ask/local.py` can restart its llama-server and switch GPU layers without an engine restart.
