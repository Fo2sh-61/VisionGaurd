# Contract: `/developer/*`

The box's commands. Only the PC console calls them. Wire types subclass `Wire`
(camelCase out, `extra="forbid"`). Times are wire `Instant`s. Every command
except `whoami` needs `Authorization: Bearer vgd_<signed command>` (research R2);
a missing or bad one → **401** `{detail: "<one-line reason>"}` and nothing runs.
A command the machine cannot honour answers **409** `{detail: "<plain reason>"}`;
a running job blocks a second one with **409** naming it. Every mutating command
writes `developer_log` first.

## Access

| Method | Path | Body → Answer |
|---|---|---|
| GET | `/developer/whoami` | → `{serial: str\|null, serialProblem: str\|null, boxTime: Instant, developerKey: bool}` (no signature needed) |
| GET | `/developer/log?limit=` | → `[{at, via, action, detail, outcome}]` newest first |
| GET | `/developer/roles` | → `[{label, admin: bool, it: bool, developer: true}]` |

## The PC console's own local server (`127.0.0.1`, never on a box)

| Method | Path | Body → Answer |
|---|---|---|
| GET | `/local/boxes` | → `[{id, name, serial, local, relay, reachable: {ok, via, reason, checkedAt}}]` |
| POST | `/local/boxes` | `{name, local?, relay?}` → the box (serial and fingerprint read from it) · 400 when nothing answers |
| PATCH | `/local/boxes/{id}` | `{name?, local?, relay?}` → the box · 409 when the address answers with another serial or fingerprint |
| DELETE | `/local/boxes/{id}` | → 204 (removes it from the list only) |
| ANY | `/local/boxes/{id}/developer/{path}` | forwarded to the box, signed (and sealed when via the relay); the box's answer passed back unchanged |
| GET | `/local/key` | → `{present: bool, path, publicHex}`: whether the developer key file exists |

## Plan & features

| GET | `/developer/plan` | → `{plan, until, cameraLimit, licencePlan, features: [{id, label, mode, inPlan, on}], cameras: [{id, name, features: [str]}], itPages: [{id, label, note, visible}]}` |
| POST | `/developer/apply` | the same shape (editable fields) → the GET answer after applying |

## Machine

| GET | `/developer/machine` | → `{tiles: {memory, gpu, temperature, disk, uptime}, breakdown: {ask, engine, system, free}, canRestart: {ok, reason}}` — each reading `{value, unit, note}` or `{value: null, reason}` |
| GET | `/developer/log/engine?errors=&lines=` | → `{lines: [str], file: str\|null, reason: str\|null}` |
| POST | `/developer/bundle` | → `{fileId, size, parts}` |
| POST | `/developer/restart` | `{target: "engine"\|"box"}` → 202 `{message}` |

## Files (relay-safe parts, 4 MB)

| GET | `/developer/files/{id}` | → `{size, sha256, parts, kind}` |
| GET | `/developer/files/{id}/parts/{n}` | → bytes (`application/octet-stream`) |
| POST | `/developer/uploads` | `{kind: "update"\|"backup", size, sha256}` → `{uploadId, partSize}` |
| PUT | `/developer/uploads/{id}/parts/{n}` | bytes → 204 |
| POST | `/developer/uploads/{id}/finish` | → `{ok, problem}` (whole-file hash and, for kind, its signature/manifest) |

## Version

| GET | `/developer/version` | → `{installed: {sha, date, line}, previous: {sha}\|null, system, lastAction: {action, outcome, at}\|null, canInstall: {ok, reason}}` |
| POST | `/developer/update` | `{uploadId}` → 202 |
| POST | `/developer/rollback` | → 202 |

## Models & speed

| GET | `/developer/models` | → `{models: [{id, name, form, sizeMb, canRebuild, why, job}], tuning: [{id, label, value, shipped}], cameras: [{id, name, fps}], cameraLimit: {limit\|null, measuredAt, basis}, measuring: {startedAt, endsAt}\|null, ask: {device, dailyTokens, questionsApprox}}` |
| POST | `/developer/models/{id}/rebuild` | → 202 |
| POST | `/developer/tuning` | `{face, person, plate}` → GET answer |
| POST | `/developer/cameras/{id}/fps` | `{fps: 1..15}` → 204 |
| POST | `/developer/measure` | → 202 |
| POST | `/developer/ask` | `{device, dailyTokens}` → GET answer |
| POST | `/developer/ask/restart` | → 202 |

## Data & accounts

| GET | `/developer/accounts` | → `[{id, name, role}]` |
| POST | `/developer/accounts/{id}/one-time-password` | → `{password}` (shown once) |
| POST | `/developer/backup` | → `{fileId, size, parts}` |
| POST | `/developer/restore` | `{uploadId}` → 202 |
| GET | `/developer/storage` | → `{diskUsedGb, diskTotalGb, clipDays, historyDays}` |
| POST | `/developer/storage` | `{clipDays, historyDays}` → GET answer |
| POST | `/developer/clear` | `{confirm: "CLEAR"}` → `{removed: {events, clips, attendance}, keptWeaponAlerts}` |

## Site setup

| GET | `/developer/site` | → `{name, timezone, timezones, hoursFrom, hoursTo, language, email: {address\|null, set: bool}}` |
| POST | `/developer/site` | `{name, timezone, hoursFrom, hoursTo, language, emailAddress?, emailPassword?}` → GET answer (password never returned) |
| POST | `/developer/site/test-email` | → `{sent: bool, reason\|null}` |
