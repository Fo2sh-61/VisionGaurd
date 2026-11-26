---
description: "Tasks for spec 020 — remote access through a relay"
---

# Tasks: Remote access through a relay

**Input**: `specs/020-private-remote-access/` — plan.md, spec.md, research.md (R8–R9),
data-model.md, contracts/relay.md, contracts/tiles.md, quickstart.md, context.md

**Tests**: included. AGENTS.md requires a regression test with every fix, the contract pins
a shared test vector, and the security requirements (P10-FR-119, -134) must be proven.

**Before starting**: read [context.md](context.md) — anchors, things to copy (branch
`claude/remote-access-020-eb54ac` at `302fd6e`, port by copying symbols, never cherry-pick),
traps, baseline (2911 passed, 14 skipped, 2 failed, 37 errors at `c8cf6ae`).
`api/*.py`, `services/*.ts`, `types.ts` are CRLF — keep them CRLF.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1–US6 below

## User stories (from spec.md scenarios)

| Story | Priority | What it delivers | Spec |
|---|---|---|---|
| US1 | P1 🎯 | A paired app from our website reaches the site through the relay, everything sealed | scenarios 1–3, P10-FR-126, -134, -135, -102, -103, -113, -128, -129 |
| US2 | P1 | Security through the relay: lockout, sign-up only on site, audit origin, media need a session | 2, 13–15, P10-FR-118–121, -124 |
| US3 | P2 | Video from outside within the relay's limits: batched tiles, sealed live view, pause, slots, budget | 8–12, P10-FR-114–117, -131–133 |
| US4 | P2 | Truthful status: System Health relay row, "Site offline since …", outside watcher | 6, 7, 18, P10-FR-112, -122, -125, -130 |
| US5 | P2 | Always on: VisionGuard and the relay start at boot and come back by themselves | 4, 5, P10-FR-127 |
| US6 | P3 | Alerts on the phone (Web Push) | 16, 17, P9-FR-101–109 |

---

## Phase 1: Setup

- [X] T001 In the worktree `.claude/worktrees/020-remote-relay`, junction the main checkout's `web/node_modules` and `mobile/node_modules` (memory note "worktrees lack node_modules"); confirm `npx.cmd tsc -b --force` runs clean in `web/` and `mobile/` before any change
- [X] T002 Run `python -m pytest engine` and record the names of the 2 failing tests in `specs/020-private-remote-access/context.md` §4 (baseline)
- [X] T003 [P] Add `pywebpush` (version pinned as on the 020 branch, `git show 302fd6e:engine/requirements.txt`) to `engine/requirements.txt`

---

## Phase 2: Foundational (blocks every story)

- [X] T004 Add `RemoteConfig` (fields and defaults per data-model.md: `enabled, port, public_url, app_origin, tile_interval_s, tile_width, live_width, live_fps, live_views, live_view_seconds, daily_budget_mb`) to `engine/vg/config.py`, validated in `load()`, exposed as `EngineConfig.remote`; add the commented `remote:` block (enabled: false) to `engine/engine.yaml`
- [X] T005 [P] Test `RemoteConfig` defaults, bad values (port 0, `app_origin` without https, budget ≤ 0) and the absent block in `engine/tests/test_config.py`
- [X] T006 Create `engine/tests/data/relay_vector.json`: a fixed site key pair, app key pair, nonce, plaintext head+body, and the expected envelope bytes and fingerprint, per contracts/relay.md (generate once with `cryptography`, then freeze)
- [X] T007 Create `engine/vg/remote/__init__.py` and `engine/vg/remote/channel.py`: load-or-create the P-256 site key at `<data>/remote/site_key.pem` (owner-only permissions), `fingerprint()`, `open_request(body) -> (app_pub, head, body)`, `seal_response(app_pub, head, body)`, `seal_chunk(app_pub, kind, payload)`, HKDF/AES-GCM exactly as contracts/relay.md, and the replay window (60 s clock skew, 120 s nonce memory)
- [X] T008 [P] Test `channel.py` in `engine/tests/test_remote_channel.py`: matches `relay_vector.json`; tampered byte, wrong key, stale timestamp and replayed nonce are refused; key file created once and reused; fingerprint format (32 base32 characters)
- [X] T009 Create `engine/vg/remote/gateway.py`: a Starlette app with `GET /hello`, `POST /call`, `POST /stream`, CORS only for `remote.app_origin` (headers `content-type`, `skip_zrok_interstitial`); `/call` opens the envelope, builds an ASGI scope for the inner request with only `authorization`, `content-type`, `accept-language` headers and `scope["state"] = {"vg_remote": True}`, runs it against `vg.api.app:app` in-process, seals the response; anything else → 404; an envelope that cannot be opened → plain 400 with no detail
- [X] T010 [P] Test the gateway in `engine/tests/test_remote_gateway.py` with a `TestClient` on the gateway app and a fake app key: `/hello` shape; a sealed `GET /auth/me` returns the sealed inner 401/200; `/system/health` on the gateway → 404; wrong origin gets no CORS headers; a header other than the three is not passed on; the inner request sees `vg_remote`
- [X] T011 Port `is_remote(request)` (now `getattr(request.state, "vg_remote", False)`) and `StreamSlots`, `SnapshotPacer` into `engine/vg/api/remote.py` from `302fd6e:engine/vg/api/remote.py`, dropping `is_local_address`, `network_label`, `client_address` and `lan_networks`
- [X] T012 In `engine/vg/api/app.py` middleware `authenticate`: do not call `dev_signin.user_for` when `is_remote(request)`; test in `engine/tests/test_remote_gateway.py` that a relay call with dev sign-in switched on is still 401
- [X] T013 Edit `engine/tools/serve.py`: when `cfg.remote.enabled`, run the API and `vg.remote.gateway:app` (host 127.0.0.1, `remote.port`) as two `uvicorn.Server`s in one asyncio loop, both with `timeout_graceful_shutdown=5`; refuse `--reload` together with remote, with a plain message; print the relay line in the start-up banner
- [X] T014 Create `web/src/services/relay.ts`: read/save the pairing (`vg.site`), `hello()` with fingerprint check, one app key pair per app start (WebCrypto P-256), `call(method, path, headers, body) -> {status, headers, body}`, `stream(path, onChunk, onEnd)` parsing length-prefixed sealed frames, header `skip_zrok_interstitial: 1` on every request, and a gate of at most 5 relay requests a second (queue, never drop); copy it unchanged to `mobile/src/services/relay.ts`
- [X] T015 [P] Add `web/scripts/check-relay.ts` and the `check:relay` script in `web/package.json` (same esbuild + node shape as `check:api`) checking `relay.ts` against `engine/tests/data/relay_vector.json`; add `services/relay.ts` to the files `tools/check_parity.py` compares

**Checkpoint**: sealed calls work end to end in tests; nothing user-visible yet.

---

## Phase 3: US1 — Reach the site through the relay, sealed (P1) 🎯 MVP

**Goal**: an app served from another origin (stand-in for vision-guard.org), paired by the
site link, signs in and uses every page through the relay; the relay sees only sealed bytes.

**Independent test**: quickstart steps 2–5 on the dev PC.

- [X] T016 [US1] Add `GET /remote/link` to `engine/vg/api/app.py` (admin, under an admin prefix in `engine/vg/auth/deps.py`): returns `{phone, console, fingerprint, configured}` built from `remote.public_url` and `channel.fingerprint()`; `configured: false` with a reason when remote is off or `public_url` is unset; wire type `RemoteLink` in `engine/vg/api/schemas.py`
- [X] T017 [US1] Route every API call through `relay.ts` when the app is paired, in `web/src/services/http.ts` and `mobile/src/services/http.ts` (keep same-origin behaviour when not paired; the session token goes as `Authorization: Bearer` inside the envelope, never a cookie)
- [X] T018 [P] [US1] Add `web/src/pages/Pair.tsx` and `mobile/src/pages/Pair.tsx`: read `#site=…&fp=…`, call `hello()`, save the pairing on a match, show "This site's identity could not be confirmed" on a mismatch (never "offline"), and "Forget this site"; register the route in both apps' routes
- [X] T019 [US1] Add a Remote access card to the console's Settings page in `web/src/pages/Settings.tsx` (admin only): the phone and console links with copy buttons, the fingerprint, and the plain reason when not configured; strings in `web/src/i18n/en.ts`, `keys.ts`, `ar.draft.ts`
- [X] T020 [US1] Make the Vite base path come from an env value (`/app/`, `/console/`, default `/`) in `web/vite.config.ts` and `mobile/vite.config.ts`, so the same build runs from the website and from the engine on the LAN
- [X] T021 [P] [US1] Port the install files: `web/public/manifest.webmanifest`, `web/public/sw.js` (app shell only, never caching API data — P10-FR-112), `icon-192.png`, `icon-512.png`, `icon-maskable-512.png` from `302fd6e`, and the same for `mobile/public/`; register the service worker in both `src/main.tsx`
- [X] T022 [US1] Test in `engine/tests/test_remote_gateway.py` that a full sign-in through the relay (`/auth/login` sealed) returns a token only inside the sealed response, and that the gateway's own logs never contain the plaintext body

**Checkpoint**: MVP — a paired app works through the relay with every page; LAN unchanged.

---

## Phase 4: US2 — Security through the relay (P1)

**Goal**: the sign-in page is reachable from the internet, so protection is passwords plus the
ported rules, all decided by the engine.

**Independent test**: quickstart step 9.

- [X] T023 [P] [US2] Port the `signin_lock` table and lockout methods into `engine/vg/auth/store.py`, the `auth:` lockout block into `engine/vg/config.py` and `engine/engine.yaml`, and `engine/tools/unlock_account.py`, from `302fd6e`
- [X] T024 [US2] Apply the lockout in `login` in `engine/vg/api/app.py` (5 tries in 15 min → 15 min, "locked until …", audited with the origin "through the relay" when `is_remote`, else the address); refuse `register` with "Sign up on the site network" when `is_remote`
- [X] T025 [P] [US2] Port `engine/tests/test_signin_lock.py` from `302fd6e`, adjusted so "outside" means a relay call, plus a test that sign-up through the relay is refused and on the LAN still works
- [X] T026 [P] [US2] Port `engine/tests/test_media_auth.py` from `302fd6e` and extend it to `GET /cameras/tiles`: every picture, stream, snapshot, clip and tiles route refuses a request without a session, LAN and relay

**Checkpoint**: US1 + US2 = safe to expose.

---

## Phase 5: US3 — Video from outside (P2)

**Goal**: camera pages work through the relay within zrok's limits.

**Independent test**: quickstart steps 6–7.

- [X] T027 [US3] Factor the body of `detections` in `engine/vg/api/app.py` into a helper used by both `detections` and the new tiles route (same `OVERLAY_FEATURE_PATTERN`, same admin-only face overlays, `boost=false` for tiles)
- [X] T028 [US3] Add `GET /cameras/tiles` (plain `def`, contracts/tiles.md) to `engine/vg/api/app.py`: up to 24 ids, `snapshot_jpeg(quality=TILE_QUALITY, max_width=…)` per camera, width capped at `remote.tile_width` and one answer per `remote.tile_interval_s` per account when `is_remote` (`SnapshotPacer`), `bytes: 0` + `error` for a camera without a picture
- [X] T029 [P] [US3] Test the tiles route in `engine/tests/test_tiles.py`: format, order, missing camera, 25 ids → 422, face overlay empty for a non-admin, remote width cap, remote pacing waits instead of failing
- [X] T030 [US3] Create `engine/vg/remote/budget.py`: hourly byte buckets over 24 h at `<data>/remote/traffic.json`, `add(bytes)`, `today()`, `over()`, `resets_at()`, saved on the hour and on shutdown; count every byte the gateway sends
- [X] T031 [P] [US3] Test `budget.py` in `engine/tests/test_remote_budget.py`: rolling window, file survives a restart, a corrupt file starts empty and says so in the log
- [X] T032 [US3] Implement `/stream` in `engine/vg/remote/gateway.py`: only `/cameras/{id}/stream`, with remote `live_width`/`live_fps`; sealed frames kind 1/2/3; end `paused` after `remote.live_view_seconds`; refuse with `budget` + reset time when over budget; refuse with `slots` beyond `remote.live_views` per account (`StreamSlots`, 15 s vanish)
- [X] T033 [P] [US3] Test `/stream` in `engine/tests/test_remote_gateway.py`: frames open with the vector key, pause after a short configured time, budget refusal with the time, third stream refused
- [X] T034 [US3] Relay mode in `web/src/components/CameraFrame.tsx` and `mobile/src/components/CameraFrame.tsx`: tiles get their picture and boxes from one shared `GET /cameras/tiles` call per refresh (page-level, `remote.tile_interval_s`), drawn from decrypted bytes via `URL.createObjectURL` (revoke the previous one); the label shows the real pace, never LIVE; the live view uses `relay.stream`, shows "Live, reduced", "Tap to keep watching" on `paused`, the reset time on `budget`, the plain reason on `slots`; strings in both apps' i18n

- [ ] T034b [US3] Pages that draw their own LIVE wording (`v2/CameraTile`, `CameraModal`, `cameras/CameraView`, `ZoneScene`, the Stations pages, mobile `cameras/PictureStage`) must show the relay pace instead when paired, never LIVE (rule 4; found by the T034 agent)

**Checkpoint**: camera pages usable from outside; ≤ 5 relay calls a second.

---

## Phase 6: US4 — Truthful status (P2)

**Goal**: System Health and the apps say what is real about remote access.

**Independent test**: quickstart step 8 and Q6.

- [X] T035 [US4] Create `engine/vg/remote/probe.py`: once a minute fetch `remote.public_url + "/hello"` with `skip_zrok_interstitial: 1` and compare the fingerprint; state `not_set_up` / `connected` / `not_connected` + reason + checked time; never raises
- [X] T036 [US4] Add `RemoteHealth` to `engine/vg/api/schemas.py` and `SystemHealth.remote`, filled in the store's `health()` (`engine/vg/api/live.py`) from the probe and the budget; health stays 200 with the probe broken
- [X] T037 [P] [US4] Test the probe and the health row in `engine/tests/test_remote_status.py` (fake fetch: up, wrong fingerprint, timeout, remote off → `not_set_up`)
- [ ] T038 [US4] Show the relay row (state, reason, checked time, traffic today / budget with units) on System Health in `web/src/pages/SystemHealth.tsx` and the phone's System Health page; strings in both apps' i18n
- [ ] T039 [P] [US4] Port `useConnection.ts` (5 s of silence → "Site offline since HH:MM", never stale pages as current; mismatch keeps its own message) into `web/src/app/` and `mobile/src/app/`, wired in both `AppShell.tsx`

**Checkpoint**: status is honest everywhere.

---

## Phase 7: US5 — Always on (P2)

**Goal**: after a power cut or internet loss, remote access returns by itself.

**Independent test**: quickstart Q7 on the new Jetson (not the SSH test bench).

- [ ] T040 [P] [US5] Create `deploy/linux/visionguard.service` (runs `engine/tools/serve.py` as the install user, `VG_CONSOLE_DIR` set, `Restart=always`, after network-online) and `tools/install-service.sh` (install, enable, start; `--remove` undoes it)
- [ ] T041 [P] [US5] Create `deploy/linux/zrok-share.env.example` (`ZROK_ENABLE_TOKEN`, `ZROK_TARGET=http://127.0.0.1:8002`, `ZROK_UNIQUE_NAME`, `ZROK_BACKEND_MODE=proxy`) with a comment on the arm64 fallback (quickstart Q1)
- [ ] T042 [US5] Edit `launch.sh`: when `/healthz` already answers (the service is running), open the console window instead of failing; keep the old behaviour when it does not

---

## Phase 8: US6 — Alerts on the phone (P3)

**Goal**: knife and other alerts reach a locked Android phone within 30 s.

**Independent test**: quickstart step 10.

- [ ] T043 [P] [US6] Port `engine/vg/alerts/push.py`, the push channel edits in `catalogue.py`, `service.py`, `store.py`, `providers.py`, the `push:` config block, `engine/tools/make_vapid_keys.py` and the push routes in `engine/vg/api/app.py` from `302fd6e`; the notification's click URL is the website app with the site's pairing, never the relay
- [ ] T044 [P] [US6] Port `engine/tests/test_push.py` and `engine/tests/test_vapid_keys.py` from `302fd6e`, adjusted to the current alerts code
- [ ] T045 [US6] Port `mobile/src/components/PhoneNotifications.tsx`, the push handler in `mobile/public/sw.js`, and the Phone switch in both apps' `AlertSettings.tsx`; subscription calls go through `relay.ts` when paired

---

## Phase 9: Polish & cross-cutting

- [ ] T046 Rewrite `specs/020-private-remote-access/owner-checklist.md` (P10-FR-123, P10-FR-129): join the Jetson to zrok, reserve the name, set up the watcher, publish the apps, send a site link, install on Android and PC, switch on notifications, and what the relay, the push services and our website can see — numbered, plain, with times
- [ ] T047 Update `STATUS.md` (CRLF) with what remote access is today and what is still owed (Q1, Q6, Q7)
- [ ] T048 Run the checks: `python -m pytest engine` (baseline + new, no new failures), `npx.cmd tsc -b --force` in `web/` and `mobile/`, `npm run check:relay`, `python tools/check_parity.py`, `python -m pyflakes engine/vg engine/tools engine/tests`; `git diff --stat` for CRLF churn
- [ ] T049 Run quickstart steps 1–10 on the dev PC with a stand-in origin; record results in `specs/020-private-remote-access/quickstart.md`
- [ ] T050 Publish both apps to vision-guard.org from a commit (memory "publish-site-from-commit"; tell other website sessions first), set `remote.app_origin: https://vision-guard.org` in `engine/engine.yaml`, repeat quickstart steps 3 and 10 from the real site (step 11) — only on Mohamed's go-ahead

---

## Dependencies & execution order

- Setup (T001–T003) → Foundational (T004–T015) → stories.
- **US1** needs the foundation only. **US2, US3, US4, US6** need US1's paired transport
  (T017) to be tested end to end, but their engine tasks can start right after Phase 2.
- **US5** depends on nothing but Phase 2 (T013) and can run any time.
- Polish last; T050 needs Mohamed's go-ahead (publishing is outward-facing).

### Within stories

Engine before app; tests beside each engine task (they are small and fail first);
both apps get the same edit in the same task.

## Parallel examples

```text
Phase 2:  T005 (config tests) ‖ T008 (channel tests) ‖ T010 (gateway tests) ‖ T015 (check:relay)
US3:      T029 (tiles tests) ‖ T031 (budget tests) ‖ T033 (stream tests)
Any time: T040 ‖ T041 (Linux service files)
US6:      T043 ‖ T044
```

## Implementation strategy

1. **MVP = Phases 1–3 (US1)**, then **US2 immediately** — nothing goes on a real relay
   address before lockout and sign-up refusal are in.
2. US3 (video) and US4 (status) next — they make it usable and honest.
3. US5 when the new Jetson arrives; US6 last.
4. Each phase ends with its checkpoint and `pytest` green against the baseline.
