# Implementation Plan: Website sign-in and box list

**Branch**: `033-site-accounts-box-list` (not created; planned from `032-developer-access` at `a0e4526`) | **Date**: 29 Nov 2026 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/033-site-accounts-box-list/spec.md`

**Note**: `.specify/scripts/powershell/setup-plan.ps1` was **not** run: it reads `.specify/feature.json`, which points at spec 032 on purpose, so it would have written into 032's folder. This plan was created in the 033 folder by hand. Set `feature.json` to `specs/033-site-accounts-box-list` before `/speckit-tasks`.

## Summary

Add one small program, the **directory**, that lives on the public internet and does only four jobs: keep website accounts, keep the list of sites, receive a one-minute status report from each box, and message people when a box goes quiet. A box gets a new, small **reporter** that sends only the whitelisted status fields. Opening a site from the website works with a **short-lived signed ticket**: the directory signs "this email may open this site for 60 seconds", the app carries it through the existing sealed relay (spec 020), and the box checks the signature itself and signs the person in as its own account with the same email. Nothing about the box's accounts, roles, video or recognition changes. The install page is the website publishing the app builds that spec 020 already produces.

## Technical Context

**Language/Version**: Python 3.11 (same as the engine); TypeScript for the console and phone app; plain HTML + a little JavaScript for the three directory pages

**Primary Dependencies**: FastAPI, `cryptography` (Ed25519, already used for licence and developer commands), `pywebpush` (already in the engine; used only in the last slice). Copies, not new libraries: `vg/auth/passwords.py`, `vg/developer/signing.py`

**Storage**: directory: one SQLite file. Box: one row in the existing settings store (`settings_store.py`) for the link to the directory

**Testing**: pytest. Engine tests in `engine/tests/test_website_*.py`; directory tests in `directory/tests/` (`python -m pytest directory`)

**Target Platform**: box: Jetson (Ubuntu) and the dev PC. Directory: a Linux Docker package that can run on any server (see research R1)

**Project Type**: engine change + two front-end changes (console, phone app) + a new small web service + website pages

**Performance Goals**: one report a minute per box; a directory on a 1-core server handles 200 boxes with room to spare (200 requests a minute). Open a site from the website in under 30 seconds (SC-001)

**Constraints**: box sends status only (SC-005); boxes keep working with no internet and no directory (SC-006); no card for any service we choose; the relay still carries data only and nothing in the 020 encryption changes

**Scale/Scope**: tens of boxes now, hundreds later; one owner, a handful of customer accounts per site

## Constitution Check

*GATE: passed before research; re-checked after design (below).*

| Principle | How this plan meets it |
|---|---|
| I. Real-time | Nothing here touches camera paths. The reporter is a once-a-minute thread, never in a frame loop. |
| II. Feature isolation | The reporter does not need the relay, a feature, or the licence to be on: it sends what it has and says "not set" for the rest (AGENTS rule 9). |
| III. Truthful data | Offline rows are "last known as of HH:MM"; "Never reported" and "Unknown" are separate states. System Health on the box shows the website link honestly, including the failure reason (rules 4, 7, 8). |
| IV. Reliability, security, privacy | Only the whitelisted fields leave the box (test compares keys). Roles are decided on the server by path. Access changes are audited **before** they take effect. Tickets are single-use, 60 s, signed; the box verifies them offline. |
| V. Complete UX | Every state has words: offline, never reported, refused (no account on this site, account disabled), directory unreachable. No dead buttons: "Open" is absent while a site is offline. |
| Scale | No per-camera cost; reports carry counts, not camera lists. |

Post-design re-check: no violation. One thing to watch: `engine/vg/api/app.py` is 5,052 lines; the plan adds one public endpoint and one health row there and puts everything else in new files.

## Project Structure

### Documentation (this feature)

```text
specs/033-site-accounts-box-list/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── context.md
├── contracts/
│   ├── report.md        # box → directory, once a minute
│   ├── ticket.md        # directory → app → box, to open a site
│   └── directory-api.md # what the three pages call
└── tasks.md             # /speckit-tasks, not this command
```

### Source Code (repository root)

```text
directory/                         NEW — the one new program
├── vgdir/
│   ├── app.py                     endpoints (sign-in, sites, report, ticket, box list)
│   ├── store.py                   SQLite: accounts, sites, access, reports, outages
│   ├── watch.py                   every 30 s: open/close outages, send messages
│   ├── mail.py                    send email (SMTP)
│   └── push.py                    Web Push (last slice only)
├── static/                        sign-in.html, sites.html, boxes.html (owner)
├── tests/
├── Dockerfile
└── README.md                      how to run it anywhere

engine/vg/remote/
├── report.py                      NEW — builds the whitelisted report, sends it each minute
└── ticket.py                      NEW — checks a directory ticket (copy of developer/signing.py)

engine/vg/api/app.py               ADD  POST /auth/website (public path), System Health row
engine/vg/api/live.py              ADD  the status the report reads; the health row's state
engine/vg/auth/deps.py             ADD  /auth/website to the public paths
engine/vg/settings_store.py        ADD  one key: the website link (url, site id, secret, ticket key)
engine/vg/config.py + engine.yaml  ADD  `website:` block (report_every_s)

web/ and mobile/                   ADD  an "open" route that trades the ticket for a session;
                                        a "Website link" card in Settings → Remote access
website/                           ADD  "Sign in" button; Install page points at the app builds
```

**Structure Decision**: the directory is a **new top-level program**, not part of the engine, because the engine runs on customer boxes and the directory runs on one public server. They share only two small copied files. The box side is two new files plus tiny edits to files that already own the same kind of thing.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| A new program (the directory) | Accounts, the offline timer and the box list need something that is always on and public; a static website cannot do any of the three | A free uptime watcher cannot show version, licence or cameras down, and cannot open a site. A hosted account service needs a paid plan for the offline timer (research R1) |
| Signed ticket instead of "log in again" | Spec says no second password | Sharing a password between website and box would copy secrets into the cloud |

## Slices (each can be shown to the owner alone)

1. **Reports in, list out**: the reporter, the directory's report intake, the owner's box list. First thing the owner can see, and it needs no customer accounts.
2. **Offline alerts by email**: the watcher and the mail. Includes the 5-minute grace after the directory itself restarts.
3. **Customer sign-in and Open**: accounts, tickets, the box-side check, the console and phone "open" route.
4. **Install and Sign in on the website**: publishing needs the owner's go-ahead.
5. **Phone push for alerts**: last; email already satisfies the spec's alert requirement.
