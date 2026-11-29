# Implementation context: Website sign-in and box list

**Written by `/speckit-plan` on 29 Nov 2026, against commit `a0e4526`** (branch `032-developer-access`; spec 032 work is committed in `a0e4526`).

Read this before opening any source file. Then open the named anchors only.

> The code wins over this file. Search for the symbol; line numbers drift. Rows marked **(not opened)** came from the 032 handoff or from a search hit, not from reading the file: check them first.

---

## 1. Anchors — where each edit lands

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `engine/vg/auth/store.py` | `email_key`, `create_user`, `class User` | `email_key(email)` lowercases ASCII and cuts to `MAX_EMAIL_KEY`; this is exactly how sign-in matches; `app_user.email` is unique NOCASE; roles are `("admin","it")` | **No edit.** `/auth/website` finds the account with `email_key`. Do not add columns |
| `engine/vg/licence/state.py` | `class Snapshot`, `Licence.snapshot` | frozen dataclass: `plan, state, serial, valid_until, grace_until, days_left, problem, today, modes, limit`; `snapshot()` already applies the developer-console overrides | Read-only: the report copies `plan, state, valid_until, serial` from it |
| `engine/vg/developer/update.py` | `def version` | `version(root) -> dict`; `vg/__init__.py` has `__version__ = "0.1.0"` | Read its answer for the report's `version` (**not opened**: check the keys it returns) |
| `engine/vg/api/live.py` | `def health` (~l.5199), `class LiveStore` | builds `S.SystemHealth`; cameras and the relay row are already in it | Add a "Website link" row from the reporter's state, same wording style as the relay row. Also expose the whole report body as one method so the reporter has one place to read (**not opened**: find where camera states and counts live) |
| `engine/vg/remote/probe.py` | `RelayState`, the probe class (l.44–90) | holds last result, runs a check in a thread, never raises | **Copy the shape** for the reporter's state (`ok`, `reason`, `since`) |
| `engine/vg/remote/gateway.py` | `PASSED_IN`, `async def call` | only `authorization`, `content-type`, `accept-language` cross the relay; inner call has `vg_remote = True` | **No edit.** `/auth/website` needs no header; the ticket is in the body |
| `engine/vg/auth/deps.py` | `is_public` | public paths: `/healthz`, `/auth/login`, `/auth/register` | Add `/auth/website`. Test that it is refused with no body and never reachable by the dev sign-in |
| `engine/vg/api/app.py` | `@app.post("/auth/login"` | login with lockout; returns token + user | Add `POST /auth/website` beside it, reusing the same lockout counter and the same "make a session" call (**not opened**: find it) |
| `engine/vg/settings_store.py` | `KEYS` | saved rows overlay `engine.yaml`; per-key validation | Add `website_link`. It holds a secret: never return it from `GET /settings` |
| `engine/engine.yaml` + `engine/vg/config.py` | the `remote:` block (l.~649) | `remote: {enabled, port, public_url, app_origin, …}`, validated in `config.py` | Add `website: { report_every_s: 60 }` and validate (1..3600) |
| `engine/vg/developer/signing.py` | the verify function, `public_key_from_hex` | Ed25519 verify with `cryptography`; built for 032 | **Copy** into `remote/ticket.py`; the ticket is JSON, not the 032 command format |
| `web/src/app/routes.tsx`, `web/src/services/relay.ts` | `<Route path="pair"` and the relay client | `/pair` sits outside the shell; `relay.ts` seals calls (identical copy in mobile, kept by `tools/check_parity.py`) | Add `/open` beside `/pair`. Never edit `relay.ts` without the parity copy |
| `web/` Settings → Remote access card, `mobile/` equivalent | **(not opened)** | the admin's card with the site link from spec 020 | Add a "Website link" card: a field for the link code, the state, a remove button |
| `website/index.html`, `website/ar/`, `tools/build_website.mjs` | section 05 "Get the app" (commit 488913d) | Install buttons exist as part of the site design | Add a "Sign in" link; make Install point at the real app builds once published |

## 2. Things to copy, not invent

- Password hashing and lockout → `engine/vg/auth/passwords.py`, the lockout code behind `/auth/login` (config `auth:` block)
- Opaque session tokens, only the hash stored → `engine/vg/auth/store.py` (read the module docstring: it explains why not JWT)
- Ed25519 verify → `engine/vg/developer/signing.py`
- "State of an outside link with a reason" → `engine/vg/remote/probe.py`
- Wire types, `Instant` → `_instant(when, clock)` in `api/live.py`; `Wire` in `api/schemas.py`
- Tests with a real store in a tempdir → `engine/tests/test_groups.py` `store` fixture (close the DB before the tempdir)

## 3. Traps

- **After the directory restarts, wait 5 minutes before judging any box**, or every site is "down" at once and everyone gets a mail.
- **"Since" comes from the directory's clock** (`report.received_at`). A box with a wrong clock must not be able to hide an outage or invent one.
- **`cameras.down` unknown is `null` with a reason, never `0`.** Rule 4 and rule 5.
- **Never put the link code's secret in a log line, in `GET /settings`, or in the System Health row.**
- **Fragment, then clean the address bar.** `#/open?ticket=…` must be removed with `history.replaceState` before anything else runs, so the ticket never reaches history or a screenshot.
- **The reporter must not need the relay or any feature** (rule 9) and must never delay shutdown: a daemon thread with a short timeout (≤10 s per call).
- **Dev sign-in** (`auth/dev_signin.py`) must not reach `/auth/website`.
- **`engine/vg/api/app.py` is 5,000+ lines and CRLF** (`api/*.py`, `services/*.ts`, `types.ts`, `STATUS.md`). Edit with the Edit tool; check `git diff --stat` afterwards.
- **Do not run `setup-plan.ps1` or move `.specify/feature.json`** without asking: `feature.json` points at 032 on purpose until the owner says otherwise.
- **Publishing the website**: only from a commit, with `git archive` (see the owner's memory `publish-site-from-commit`), and only with the owner's go-ahead.
- **Do not connect to DomServ or the Jetson from a task** (AGENTS: the Jetson over SSH is a test bench only).

## 4. Baseline

- `python -m pytest engine` at `ae6913b` (26 Nov 2026): **2 failed, 3,115 passed, 8 skipped, 37 errors** in about 7 minutes. The 2 failures and the 37 `test_stations_endpoints.py` teardown errors were already there. **Re-run once at `a0e4526` before starting** and write the real number here.
- `check:format` fails 7 in web (known).
- New test files: `engine/tests/test_website_report.py`, `test_website_ticket.py`, `test_website_link.py`; `directory/tests/test_store.py`, `test_report_intake.py`, `test_watch.py`, `test_tickets.py`, `test_access.py`.

## 5. Still unknown — check in code, don't assume

- Where the box keeps per-camera "down" state and whether "configured" counts switched-off cameras (the console's "Camera sources" note says switched-off cameras still show "Offline, Retrying": decide what "down" means and say it in the report's words).
- Whether the existing admin Remote access endpoints (`engine/vg/api/remote.py`) can carry the "Website link" card or need their own endpoint.
- The name of the function that makes a session after a successful login, so `/auth/website` uses the same one.
- Whether the relay's own address and fingerprint can be read from the engine without opening the listener (needed for the report's `relay` block).
- How the apps are built and put on the website for Install (spec 020 tasks around T049); this plan assumes it works.
- Where the directory is hosted (research R1): the owner's decision, needed only for the deploy task.
