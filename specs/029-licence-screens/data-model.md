# Data model: spec 029

## Engine — `alert_delivery` (existing table)

| Change | Notes |
|---|---|
| `deleted_at TEXT NULL` | added by ALTER on open (copy `_drop_removed_channels`). Set by delete/clear, cleared by restore. |

- Log reads, totals and counts: `WHERE deleted_at IS NULL`.
- Ledger reads (`has_rows`, `last_camera_events`, `recipients_of`): unchanged — they still see hidden rows.
- `delete_older_than`: also deletes hidden rows (any age) for good, once a day.
- Clear never hides `queued` rows.

## Console — licence state (`LicenceContext`)

| Field | From | Meaning |
|---|---|---|
| `licence` | `GET /licence` | `null` = not known (loading or unreachable): draw nothing licence-related |
| `status(feature)` | `licence.features` | `included` \| `paused` \| `not_in_plan` \| `unknown` (unknown acts as included) |
| `justActivated` | activation answer | drives the one-time success banner |

## Banner levels (one slot, most severe shown)

| Engine state | Level | Admin buttons |
|---|---|---|
| activation success (once) | info | Dismiss |
| `expiring` | warning | Renew → Plan, Plan details |
| `grace` | warning | same |
| `expired` / `placesOver > 0` | critical | same |
| `problem` set | warning | Plan details |

IT: same text + "Ask your administrator to renew it.", no buttons.
