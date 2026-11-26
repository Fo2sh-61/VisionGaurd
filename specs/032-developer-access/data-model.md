# Data model: Developer access

On the box, all three tables live in the engine's SQLite file (`engine/data/visionguard.db`).

## developer_nonce

| Column | Type | Notes |
|---|---|---|
| nonce | TEXT PK | hex of the command's 16-byte nonce |
| at | REAL | Unix time the box accepted it |

Rows older than 10 minutes are swept on each insert. A nonce already present → the command is refused as a replay. Kept on disk so a restart does not reopen the replay window.

## On the owner's PC

| File | What |
|---|---|
| `~/.visionguard/developer_signing_key.pem` | Ed25519 private key; signs commands and update packages. Never in the repo |
| `~/.visionguard/dev_app_key.pem` | P-256 key the console uses as its relay identity; made on first use |
| `~/.visionguard/boxes.json` | `[{id, name, serial, local, relay, fingerprint, added_at}]` |

## developer_setting

| Column | Type | Notes |
|---|---|---|
| key | TEXT PK | one of the keys below |
| value | TEXT | JSON |
| updated_at | TEXT | ISO UTC |

| key | value | Effect |
|---|---|---|
| `plan` | `{"plan": "free"\|"pro", "until": "2027-11-30"\|null}` | Replaces the plan from licence keys |
| `camera_limit` | int ≥ 1 | Replaces the Free 10 / Pro unlimited limit |
| `feature_modes` | `{"attendance": "plan"\|"on"\|"off", …}` (7 features) | Overrides `Snapshot.included()` |
| `it_hidden` | `["cameras", "zones", "stations", "plates", "health"]` subset | Pages hidden from IT |
| `tuning` | `{"face": 0.36, "person": 0.45, "plate": 0.50}` | Live thresholds |
| `ask` | `{"device": "gpu"\|"cpu", "daily_tokens": 50000}` | Ask server and Free allowance |
| `camera_limit_measured` | `{"limit": 12, "measured_at": "…", "basis": "…"}` | Written by the measurement job |

A missing key means "as shipped". Writes happen only through Apply (plan
section) or the section's own Save.

## developer_log

| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| at | TEXT | ISO UTC, written before the action |
| via | TEXT | `local <address>` or `relay <app id>` |
| action | TEXT | e.g. `apply`, `restart`, `update.install`, `refused` (a bad signature, with its reason) |
| detail | TEXT | plain words, no secrets |
| outcome | TEXT | null until known; set afterwards (`done`, `failed: …`) |

Never shown to the site. Kept forever (it is small).

## Changes to existing tables

- `app_user`: add `must_change_password INTEGER NOT NULL DEFAULT 0`. Sign-in with it set answers "choose a new password" first.
- `site_setting`: new allowed keys `language`, `history_days`.

## Files

| Path | What |
|---|---|
| `engine/data/developer/parts/<id>` | a file being uploaded or offered for download, with `<id>.json` (size, sha256, kind, made_at); swept after 24 h |
| `engine/data/developer/helper-result.json` | the last helper action: action, started, finished, outcome, version now running |
| `~/visionguard-releases/previous/` | the version before the last update (code only) |
| `~/visionguard-releases/before-restore/` | what a restore replaced |

## State: a helper action

`requested` (log row written) → `running` (helper started) → `done` or `rolled_back` or `failed`. The outcome is read back from `helper-result.json` on the next panel read.
