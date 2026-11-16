# Contract: licence API

Wire rules as everywhere: camelCase out, `extra="forbid"`, dates as ISO `YYYY-MM-DD` strings.

## `GET /licence` — any signed-in account, always 200

```json
{
  "plan": "pro",                       // "free" | "pro"
  "state": "expiring",                 // null on free | "active" | "expiring" | "grace" | "expired"
  "serial": "VG-3F7A-91C2",            // null when it could not be read
  "validUntil": "2027-12-31",          // null on free
  "graceUntil": "2028-01-05",          // null on free
  "daysLeft": 23,                      // to validUntil (expiring) or graceUntil (grace); else null
  "placesAllowed": null,               // 10 on free/expired, null on pro
  "placesInUse": 38,
  "placesOver": 0,                     // switched-on cameras beyond placesAllowed
  "askDailyTokens": null,              // the allowance when Ask is limited, else null
  "features": [ { "feature": "vehicles", "status": "included" } ],   // included | paused | not_in_plan
  "problem": null                      // plain reason when something is wrong (no serial, store down, key for another box)
}
```

## `POST /licence/activate` — administrators only (path), 200 for every outcome

Request `{ "key": "VGK1-…" }` (1–1000 characters).

```json
{
  "outcome": "activated",              // activated | unchanged | damaged | other_box | past_date | does_not_fit | no_serial
  "kind": "pro",                       // from the key, when it could be read
  "validUntil": "2027-12-31",          // from the key, when it could be read
  "otherSerial": null,                 // for other_box
  "licence": { /* GET /licence after the attempt */ }
}
```

503 only when the licence store is not running. An IT account gets the usual 403.

## Changes to existing shapes (all optional, default keeps old meaning)

- `CameraView.overLimit`, `CameraWallEntry.overLimit`, `CameraSource.overLimit`: boolean, default false.
- `WallReading.reason` adds `over_limit`, `not_in_plan`, `paused`.
- `POST /sources`, `PATCH /sources/{id}`: 422 with `detail` "Not enough camera places: this needs N, L left (U of M in use)." or "Car plates is not in the Free plan." `POST /sources/bulk`: the same sentence in that camera's `error`.
- Ask: outcome `unsupported` with note `ask.notInPlan {feature}` (admin) or `ask.notSetUp {feature}` (IT); `usage.used` unchanged.
- System Health: stage `licence` (always present), and stages `vehicles` / `stations` say "not in the Free plan" (healthy, info) or "paused: the Pro licence ended on D" (warn).
