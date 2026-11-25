# Implementation Plan: Remote access through a relay

**Branch**: `020-remote-relay` (from `console-v2-jetson` at `c8cf6ae`) | **Date**: 25 Nov 2026 |
**Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md) R8–R9

## Summary

The Jetson keeps one outgoing link to zrok.io (free, no card). zrok forwards to a **second,
tiny listener** inside the engine that understands only three things: *who are you*
(`/hello`), *one sealed call* (`/call`) and *one sealed stream* (`/stream`). Inside each
sealed envelope is an ordinary API request, which the listener hands to the existing engine
in-process, marked "remote". So every existing endpoint, sign-in and permission rule works
through the relay unchanged, and nothing reaches the relay unlocked.

The apps are published on vision-guard.org and installed from there. A paired app talks to
the site only through sealed calls; on the LAN, the engine still serves the same build and
nothing changes. Ported from the old 020 branch: lockout, sign-up only on site, remote video
limits, phone notifications, the offline banner, the install files.

## Technical Context

**Language/Version**: Python 3.11+ (engine), TypeScript + React 18 (both apps)
**Primary Dependencies**: FastAPI/uvicorn (have), `cryptography` (have: Ed25519 licences),
`pywebpush` (add, as on the 020 branch), browser WebCrypto (P-256 ECDH, HKDF, AES-GCM)
**Storage**: SQLite (sign-in locks, phone subscriptions — ported tables); the site key and the
24-hour traffic counter as two small files in the engine's data folder
**Testing**: pytest; `npx tsc -b --force`; one shared test vector proves Python and the
browser seal and open the same envelope
**Target Platform**: Jetson (Ubuntu/L4T, systemd) for the site; Android Chrome and PC
Chrome/Edge for the apps; the Windows dev PC for development
**Project Type**: engine + two web apps + Linux service files
**Performance Goals**: live view ≤ 3 Mbit/s, twelve tiles ≤ 2 Mbit/s (SC-106); ≤ 5 relay calls
a second per app (zrok: 6.66 per visitor); live delay ≤ 1.5 s (SC-111)
**Constraints**: zrok free: 5 GB per rolling 24 h, warning page for browsers, TLS ends at
zrok; no card anywhere; nothing in the app comes from the relay
**Scale/Scope**: one site now, a handful of people; a site link per site later

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Real-time camera | LAN untouched. Remote tiles labelled with their pace, never LIVE; live view says "reduced"; pause and used-up budget say so |
| III. Truthful data | System Health shows relay state, checked time and today's traffic; the app shows "Site offline since …" and "site identity could not be confirmed" as different things |
| IV. Security, privacy | Standard primitives only (R9.2); every limit enforced by the engine; dev sign-in never applies through the relay; replay refused; lockout; sign-up refused from outside; media routes keep needing a session |
| Rule 3 (own overlay) | the batched tiles call takes the page's feature and uses `_boxes(camera_id, feature)` per camera |
| Rule 6 (fractions) | boxes stay fractions inside the envelope |
| Rules 7, 8 | health stays 200; a dead relay link is a row on System Health, not a log line |
| Rule 9 | remote access needs no feature on; no feature needs it |

**Gate: pass.** Re-checked after Phase 1: pass, with the two complexity items below justified.

## Requirement → smallest mechanism

| Requirement | Mechanism |
|---|---|
| P10-FR-126, -127 | `zrok-share.service` (systemd) → `127.0.0.1:8002`; engine as a systemd service too (`visionguard.service`); both restart themselves |
| P10-FR-102, -103 | relay listener is extra; port 8000 and everything on site unchanged |
| P10-FR-128 | nothing is pushed by the site; the relay sees traffic only when an app calls |
| P10-FR-129 | owner checklist states what zrok sees (R9.1) |
| P10-FR-130 | UptimeRobot API monitor on `/hello` (R9.6) |
| P10-FR-134 | `vg/remote/channel.py` + `services/relay.ts`: P-256 ECDH → HKDF → AES-256-GCM envelopes, fingerprint check, timestamp + nonce window |
| P10-FR-135 | apps built with base `/app/`, `/console/`, published to vision-guard.org; pairing page reads `#site=…&fp=…`; console admin card shows the site link |
| P10-FR-111, -112, -125 | ported `manifest.webmanifest`, `sw.js`, icons, `useConnection.ts` (last-reached time) |
| P10-FR-113 | the relay listener sets `scope["state"]["vg_remote"] = True` on the inner request; nothing from outside can set it |
| P10-FR-114, -115, -116 | ported `StreamSlots`; tile width and pace, live width and rate from `remote:` config; the batched tiles call applies them |
| P10-FR-117 | clips and event snapshots pass through `/call` unreduced |
| P10-FR-131 | `/stream` ends a live view after `remote.live_view_seconds` (120) with a "paused" marker; app shows "Tap to keep watching" |
| P10-FR-132 | `vg/remote/budget.py`: hourly byte buckets over 24 h, saved to a file; `/stream` refused when over `remote.daily_budget_mb` with the reset time; `/call` still served |
| P10-FR-133 | one batched tiles call per refresh + a 5-calls-a-second gate in `relay.ts` |
| P10-FR-118, -119, -124 | ported lockout (`signin_lock` table), media-session test, sign-up refused when `vg_remote` |
| P10-FR-120 | through the relay the token travels inside the envelope as `Authorization: Bearer`; no cookie crosses; the LAN cookie is unchanged |
| P10-FR-121 | audit says "through the relay" from `vg_remote` |
| P10-FR-122 | `SystemHealth.remote`: state, reason, checked time, bytes today, budget (probe of our own `/hello` through zrok each minute) |
| P9-FR-101 … -109 | ported `alerts/push.py`, push tables and routes, `PhoneNotifications.tsx`, `sw.js` push handler; sent straight from the Jetson to the push services |
| P10-FR-123 | rewrite `owner-checklist.md` for zrok, pairing, install, watcher |

## Project Structure

### Documentation (this feature)

```text
specs/020-private-remote-access/
├── spec.md · plan.md · research.md · data-model.md · quickstart.md · context.md
├── contracts/relay.md        # the three relay routes and the envelope
├── contracts/tiles.md        # the batched tiles call
├── owner-checklist.md        # rewritten during implementation
└── tasks.md                  # /speckit-tasks
```

### Source Code

```text
engine/vg/remote/channel.py      new  site key, fingerprint, seal/open, replay window
engine/vg/remote/gateway.py      new  the relay listener: /hello, /call, /stream; in-process dispatch
engine/vg/remote/budget.py       new  24-hour traffic counter, saved
engine/vg/remote/probe.py        new  once a minute: our own /hello through zrok → health
engine/vg/api/remote.py          port is_remote() from vg_remote, StreamSlots (address logic dropped)
engine/vg/api/app.py             edit middleware, login/register, GET /cameras/tiles, /remote/link, push routes, health
engine/vg/api/schemas.py         edit RemoteHealth, RemoteLink, push wire types
engine/vg/auth/store.py          port lockout
engine/vg/alerts/push.py         port + catalogue/service/store/providers edits from 020
engine/vg/config.py · engine.yaml  edit remote:, auth: lockout, push: blocks
engine/tools/serve.py            edit run the relay listener beside the API when remote.enabled
engine/tools/make_vapid_keys.py · unlock_account.py   port
engine/requirements.txt          edit pywebpush
engine/tests/test_remote_*.py, test_signin_lock.py, test_push.py, test_media_auth.py, test_tiles.py

web/src/services/relay.ts · mobile/src/services/relay.ts   new  pairing, handshake, seal/open, gate
web/src/services/http.ts · mobile/…                        edit send through relay.ts when paired
web/src/components/CameraFrame.tsx · mobile/…              edit relay mode: tiles batch, live stream as bytes
web/src/pages/Pair.tsx · mobile/…                          new  reads the site link
web/src/app/useConnection.ts · mobile/…                    port offline banner
mobile/src/components/PhoneNotifications.tsx               port
web/ & mobile/ public/manifest.webmanifest, sw.js, icons   port
web/ & mobile/ vite.config.ts                              edit base path from env
web/src/pages/Settings (Remote access card, admin)         edit site link

deploy/linux/visionguard.service · zrok-share.env.example  new
tools/install-service.sh                                   new
launch.sh                                                  edit open the window when the service already runs
```

**Structure Decision**: everything remote lives in `engine/vg/remote/` and one `relay.ts` per
app; the rest of the engine learns only `vg_remote`. Both apps get the same edits, as with
every shared front-end change.

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| Sealed channel (our own encryption) | Owner decision 10: the relay ends HTTPS (R9.1), so without it the relay company could read pictures and passwords | Own relay server (≈246 EGP a month) — owner wants free; a password-derived key — the relay could guess passwords offline |
| A second listener on 127.0.0.1:8002 | The relay must reach only the three sealed routes, never an open one | A `/relay` prefix on port 8000 — zrok would then reach every route of port 8000 unsealed |
