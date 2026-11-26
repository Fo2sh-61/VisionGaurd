# Implementation context: Remote access through a relay

**Written by `/speckit-plan` on 25 Nov 2026, against commit `c8cf6ae` (branch `020-remote-relay`,
cut from `console-v2-jetson`).**

Read this **before** opening any source file. Then open the named anchors only.

> Verify before trusting. Anchors drift — search for the symbol, not the line number.

---

## 1. Anchors — where each edit lands

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `engine/tools/serve.py` | `def main` → `uvicorn.run(` | one `uvicorn.run("vg.api.app:app", host, port, reload, timeout_graceful_shutdown=5)`; host/port from `cfg.api` (127.0.0.1:8000) | when `cfg.remote.enabled`: run two `uvicorn.Server`s in one asyncio loop (API + `vg.remote.gateway:app` on 127.0.0.1:`remote.port`); refuse `--reload` together with remote |
| `engine/vg/api/app.py` | `async def authenticate` (middleware) | `request.state.user = auth_deps.user_from(request)` then `or dev_signin.user_for(request)  # DEV-SIGNIN`; OPTIONS passes; 401/503 for non-public | skip the dev sign-in line when `getattr(request.state, "vg_remote", False)` |
| `engine/vg/api/app.py` | `async def login` (`/auth/login`) | `store.authenticate(email, password)`; one failure message; `_issue_session(store, user, response)` sets body token + `vg_session` cookie | port 020's lockout calls; audit line says "through the relay" when `vg_remote` |
| `engine/vg/api/app.py` | `async def register` (`/auth/register`) | open sign-up, role fixed `SELF_SIGNUP_ROLE`, `_SignupThrottle` | refuse with "Sign up on the site network" when `vg_remote` |
| `engine/vg/api/app.py` | `def snapshot` (`/cameras/{camera_id}/snapshot`) | plain `def` (thread); `registry.worker(id)`; `worker.source.note_tile(fps)`; `worker.snapshot_jpeg(quality=TILE_QUALITY, max_width=_tile_width(width))`; `X-Frame-Stale` from `worker.status != "ok"` | reuse its body in the new `GET /cameras/tiles` (contracts/tiles.md) |
| `engine/vg/api/app.py` | `async def detections` (`/cameras/{camera_id}/detections`) | `feature` validated by `S.OVERLAY_FEATURE_PATTERN`; `FACE_OVERLAYS = (None, "attendance", "track")` → non-admin gets empty `CameraDetections`; `boost=false` for tiles | the tiles call computes each camera's boxes the same way — factor the body into a helper both call, keep the admin rule |
| `engine/vg/api/app.py` | `async def stream` (`/cameras/{camera_id}/stream`) | MJPEG, boundary `vgframe`, waits on the frame signal in a worker thread | unchanged; the relay `/stream` wraps its body chunks; remote width/fps come from ported pacing |
| `engine/vg/api/app.py` | `get_health` (`/system/health`) | `return store.health()` | `SystemHealth.remote` filled from `vg.remote.probe` + budget |
| `engine/vg/api/schemas.py` | `class SystemHealth(Wire)` | many optional measurement fields, lists `metrics, recorders, pipeline, cameras` | add `remote: RemoteHealth | None = None` |
| `engine/vg/auth/deps.py` | `PUBLIC_PATHS`, `ADMIN_PREFIXES` | path-decided permissions; `COOKIE_NAME = "vg_session"`; bearer or cookie | `/remote/link` under an admin prefix; nothing else |
| `engine/vg/config.py` | `class ApiConfig`, `class EngineConfig`, `def load` | dataclass configs validated in `load` | add `RemoteConfig` (data-model.md), `auth` lockout and `push` as on the 020 branch |
| `engine/vg/alerts/service.py` | `class AlertService`, `providers.for_channel(channel, timeout)` | one courier (Gmail, `providers.py` says "WhatsApp and SMS removed 11 Sep") | port 020's push channel beside email |
| `web/src/services/frame.ts` | `SCREEN_PICTURES_PER_SECOND = 120`, `tileRefreshMs`, `TILE_MAX_FPS = 15` | every tile is its own request | in relay mode tiles do not use these; one batched call per refresh at `remote.tile_interval_s` |
| `web/src/components/CameraFrame.tsx` | `usePolling`, `tileRefreshMs(tilesShowing)`, `<StreamImage src=…>` / `<img src=…>` | snapshot polling through `<img>`; live view `useStream` → MJPEG `<img>`; boxes polled via `api.ts` detections | relay mode: pictures from decrypted bytes → `URL.createObjectURL`, revoke the old one; boxes from the tiles call |
| `web/src/services/http.ts` | request helpers, `postFile` | same-origin fetch; `VITE_API_BASE` unset in dev (proxy) | when paired: hand every call to `relay.ts` |
| `launch.sh` | `if answers "$URL/healthz"; then fail "Something is already answering…"` | refuses when the engine already runs | when the service runs, open the window instead of failing |

## 2. Things to copy, not invent

All from branch `claude/remote-access-020-eb54ac` at `302fd6e` (`git show 302fd6e:<path>`):

- Live-view limits → `engine/vg/api/remote.py::StreamSlots` (`open`, `touch`, 15 s vanish) and
  `SnapshotPacer.wait_turn`. Drop `is_local_address`, `network_label`, `client_address`,
  `lan_networks`: remote is now `request.state.vg_remote`.
- Lockout → `engine/vg/auth/store.py` (`signin_lock` table and its methods), tests
  `test_signin_lock.py`, tool `engine/tools/unlock_account.py`.
- Phone notifications → `engine/vg/alerts/push.py` (`PushSender`, `endpoint_allowed`,
  `make_vapid_keys`), the alerts store/catalogue/service edits, `engine/tools/make_vapid_keys.py`,
  `mobile/src/components/PhoneNotifications.tsx`, tests `test_push.py`, `test_vapid_keys.py`.
- Media need a session → `engine/tests/test_media_auth.py`.
- Install files → `web/public/manifest.webmanifest`, `web/public/sw.js`, `icon-*.png`;
  `tools/make_icon.py` already makes icons.
- Offline banner → `web/src/app/useConnection.ts` ("cannot reach" after 5 s of silence,
  commit `4335279`).
- Remote config defaults → its `engine.yaml` `remote:` (tile 0.5 s / 320 px, live 720 px / 10,
  2 views), `auth:`, `push:` blocks.
- Crypto: `cryptography` is already used for Ed25519 licences (`engine/vg/licence/keys.py`).
- Front-end checks: copy the `check:api` script shape in `web/package.json` for `check:relay`.
- Publishing the website: memory note — `git archive <sha> website`, clone
  `Fo2sh-61/vision-guard-website`, push, wait for the Pages build.

## 3. Traps

- **Do not cherry-pick the 020 branch.** It also carries Falls and spec 016 (Windows installer,
  Caddy) and split from this line on 15 Oct; port by copying the named symbols.
- **`<img src>` and WebSocket cannot carry `skip_zrok_interstitial`.** Anything fetched through
  the relay must be `fetch()` + decrypted bytes.
- **Dev sign-in (`dev_signin.user_for`) must never apply to `vg_remote`.** A test must prove a
  relay call with dev sign-in on is still 401.
- **Two `uvicorn` servers in one process** share the app objects; `--reload` cannot be combined
  with them (serve.py already warns reload orphans on Windows).
- **The tiles call is through `/call`, i.e. one inner request.** If it awaits each camera's
  `snapshot_jpeg` in turn on the event loop it blocks everything; run it in a thread, as
  `snapshot` is a plain `def` for that reason.
- **CRLF**: `api/*.py`, `services/*.ts`, `types.ts`, `STATUS.md` are CRLF. Check
  `b"\r\n" in path.read_bytes()` before scripted writes; `git diff --stat` after.
- **Both apps are separate copies**; `tools/check_parity.py` compares shared services.
- **Another session works on `console-v2-jetson`** (uncommitted `engine/vg/ask/*` at planning
  time). Work in this worktree only.
- `SCREEN_PICTURES_PER_SECOND = 120` would exhaust zrok's 2,000-per-300 s visitor limit in
  under 20 s.

## 4. Baseline

- `python -m pytest engine` → **2911 passed, 14 skipped, 2 failed, 37 errors** at `c8cf6ae`
  (the 37 are `test_stations_endpoints.py` teardown errors; the 2 failures were already
  failing — both known before this feature).
- New tests: `test_remote_channel.py`, `test_remote_gateway.py`, `test_remote_budget.py`,
  `test_tiles.py`, plus the ported `test_signin_lock.py`, `test_push.py`, `test_vapid_keys.py`,
  `test_media_auth.py`.
- Engine worktrees have no `node_modules`: junction the main checkout's before `tsc`
  (memory note), use `npx.cmd` in PowerShell.

## 5. Still unknown

- Whether `zrok-share` has an arm64 package (quickstart Q1).
- Whether UptimeRobot free allows the custom header (Q6); Healthchecks.io is the fallback.
- The exact zrok CLI name on the build used (`zrok` vs `zrok2` in newer docs).
- Baseline failures (recorded 25 Nov, T002): `test_ask_usage.py::test_a_broken_database_counts_in_memory_and_says_so`
  and `test_zones_areas.py::TestStandingDown::test_hours_ending_closes_as_hours`. Both fail
  before any spec 020 change.

## 6. Progress log (resume here if a session is cut off)

**25 Nov 2026, after commit 405160b** — Phases 1–4 done (T001–T026), full suite 3001
passed, 16 skipped, 2 failed + 37 errors = baseline. Reviewed fixes: per-caller relay
sign-in count (`gateway.app_id`, `vg_caller` in scope state), `gateway.build()` reads
`SITE_KEY_PATH` at call time, `/remote` in both vite proxies.

Owner decisions since the plan:
- **Stay signed in** through the relay: keep the session token in `localStorage` (paired
  apps only) and clear it on any 401; the engine already ends a session after
  `SESSION_HOURS = 12` without use, which is the "ask again after a while".
- An app opened from the website before pairing should say "open your site link"
  instead of the sign-in screen (do with US4).

Next: Phase 5 (US3, T027–T034). Engine T027–T033 by the main session; T034
(CameraFrame relay mode) + token persistence by a Sonnet front-end agent in this
worktree. Commit after every task group.

**Later, 25 Nov (usage limit hit)** - T027-T029 done: `GET /cameras/tiles` in app.py (calls `detections(..., boost=False)` directly instead of a factored helper), tests in `engine/tests/test_camera_tiles.py`. Next: T030-T033 (budget.py, gateway /stream) by the main session; T034 + stay-signed-in were given to a Sonnet front-end agent that commits its own work on this branch - check `git log` for its 020 T034 commits before redoing them.

**26 Nov 2026, after fa68093** — Done: T027–T037, T040–T042, T046 (+ stream reduction
test). console-v2-jetson merged in (launch.sh 2802a8f = T042). Running when written:
- Sonnet front-end agent in THIS worktree: T034b (no LIVE on relay tiles), T038 (System
  Health relay row in both apps), T039 (offline banner + "open your site link" screen).
  It commits its own work; check `git log` for "020 T034b/T038/T039" before redoing.
- Sonnet push agent in its own worktree (branch `worktree-agent-af57b94e79f143488` or
  similar): T043–T045 phone notifications. Merge its branch, then review.
Left for the main session: T047 STATUS.md (CRLF), T048 full checks, T049 quickstart on
the dev PC (needs Mohamed's zrok account token — hand over once), T050 publish (his go-ahead).

**26 Nov 2026, after 8566d91** — T001–T048 done (T034b added). All agents' work merged and
reviewed. Full suite 3099 passed, 14 skipped, baseline 2 failed + 37 errors; tsc clean,
check:relay 28/28, parity 80. Review fixes after agents: decimal GB/MB on the health row;
two tests updated for intended changes (paired-only token, relayLive). Left: T049 (real
zrok run on the dev PC — Mohamed installs zrok and runs `zrok enable <his token>` himself;
then the session can `zrok reserve`/`share`), T050 (publish, his go-ahead).
