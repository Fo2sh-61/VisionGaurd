# Quickstart: proving remote access through the relay

Run on the **Windows dev PC** first (zrok has a Windows build). The SSH Jetson is a test bench
and is not used; the Jetson steps (Q1, Q7) wait for the new board.

## Prerequisites

- A free zrok.io account (no card) and its account token.
- The engine on this branch, `remote.enabled: true`, `remote.public_url` set (step 2).
- Both apps built with base `/app/` and `/console/`. Before publishing, serve them from a
  second local origin (e.g. `npx vite preview --port 4173`) to stand in for vision-guard.org,
  with `remote.app_origin` set to that origin.

## Steps and what must happen

1. **Tests**: `python -m pytest engine` — at least the baseline (2911 passed) plus the new
   tests; the same 2 failures and 37 stations errors as before, nothing new.
   `cd web; npx tsc -b --force; npm run check:relay` and the same `tsc` in `mobile/` — clean.
   `python tools/check_parity.py` — `relay.ts` identical in both apps.
2. **Relay up**: `zrok enable <token>`, then `zrok reserve public http://127.0.0.1:8002
   --unique-name <name>` and `zrok share reserved <name>`. Open
   `https://<name>.share.zrok.io/hello` with `curl -H "skip_zrok_interstitial: 1"` → JSON with
   `fp`. Open `https://<name>.share.zrok.io/system/health` → **404** (nothing but the three
   relay routes is reachable).
3. **Pair**: console → Settings → Remote access shows the site link; open it in the stand-in
   origin → the app connects and shows sign-in. Change one character of `fp` → "site identity
   could not be confirmed", 0 connections (SC-117).
4. **Locked traffic (SC-116)**: run a capture on the PC (`zrok share reserved … --headless`
   with its HTTP logging, or a proxy) while signing in, opening a camera and playing a clip →
   no readable password, token, JPEG or JSON in it.
5. **Replay**: resend a captured `/call` body unchanged → plain 400.
6. **Video**: cameras page through the relay → tiles labelled with their pace, one `/call`
   per refresh in the browser's network panel, ≤ 5 calls a second. Live view → reduced,
   pauses at 2 min with "Tap to keep watching" (SC-114). A third live view → refused.
7. **Budget**: set `daily_budget_mb: 1`, open a live view → refused with the reset time;
   alerts and a clip still open. System Health shows today's bytes against the budget.
8. **Offline**: stop the engine → app shows "Site offline since …" within 5 s. Stop
   `zrok share` → System Health "not connected" with the reason within a minute.
9. **Sign-in rules**: 5 wrong passwords through the relay → locked, audited "through the
   relay"; self sign-up through the relay → refused; on the LAN → works. Dev sign-in set →
   ignored through the relay.
10. **Notifications**: install the phone app from the stand-in origin on an Android phone,
    pair, turn on notifications, an admin enables them → trigger a knife alert → a "Possible
    knife" notification within 30 s; tap → opens that entry through the relay (SC-107).
11. **Publish**: publish both apps to vision-guard.org from a commit (the existing method),
    set `remote.app_origin: https://vision-guard.org`, repeat steps 3 and 10 from the real
    site.

## Checks that settle open items

- **Q1 (Jetson)**: `apt install zrok-share` on the new Jetson (arm64). If no arm64 package,
  use zrok's Linux arm64 release binary with `deploy/linux/zrok-share.env.example` and our
  own unit.
- **Q6 (watcher)**: in UptimeRobot free, create an API monitor on `/hello` with header
  `skip_zrok_interstitial: 1`, expecting the fingerprint. If the free plan refuses custom
  headers, use Healthchecks.io (free) with the Jetson pinging it every minute instead.
- **Q7 (power cut)**: on the new Jetson, pull the power, restore it, touch nothing → the app
  connects again within 5 minutes (SC-104).
