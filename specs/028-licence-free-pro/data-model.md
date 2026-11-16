# Data model: Free and Pro licence

## Table `licence_key` (append-only record of accepted keys)

| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | rowid order = acceptance order |
| key_text | TEXT | the whole key, as accepted (normalised) |
| kind | TEXT | `pro` \| `renew` |
| serial | TEXT | `VG-XXXX-XXXX` the key was made for |
| valid_until | TEXT | ISO date the key carries |
| accepted_at | TEXT | ISO UTC |
| accepted_by | TEXT | account name |

The current licence = the latest row whose serial is this box's serial **and** whose signature
still verifies on load. A row for another serial (restored database) is ignored and reported.

## Table `licence_mark`

| Column | Type | Notes |
|---|---|---|
| name | TEXT PK | `latest_day` |
| value | TEXT | ISO site date; only ever moves forward |

## Rules (constants in `licence/state.py`)

- `FREE_FEATURES = {"attendance", "counting", "intrusion"}`; `FREE_PLACES = 10`
- `EXPIRING_DAYS = 30`, `GRACE_DAYS = 5`

## State (effective today `d = max(site today, latest_day)`, end date `u`)

| Condition | plan | state | Pro features | places | Ask |
|---|---|---|---|---|---|
| no valid key | free | — | not in plan | 10 | daily allowance |
| `d <= u - 30` | pro | active | run | none | unlimited |
| `u - 30 < d <= u` | pro | expiring | run | none | unlimited |
| `u < d < u + 5` | pro | grace | run | none | unlimited |
| `d >= u + 5` | pro | expired | **paused** | 10 | daily allowance |

## Activation outcomes

`activated` · `unchanged` (same or earlier-ending key already in force) · `damaged` ·
`other_box` (+ that serial) · `past_date` (+ date) · `does_not_fit` (renew on a box with no Pro
key) · `no_serial` (+ reason).

A `pro` key is accepted when it ends later than the current licence (or there is none). A
`renew` key needs an earlier accepted key for this serial; it sets the date it carries.

## Camera rank (over the limit)

Switched-on cameras in `merge_cameras(config.cameras, cameras.all())` order. When places are
limited, rank > `FREE_PLACES` → over the limit: every feature on it stops (including the person
pass and face patrol); capture continues.
