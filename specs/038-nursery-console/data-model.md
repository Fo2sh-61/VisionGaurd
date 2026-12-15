# Data model: Slice 1

No new table and no migration. Every change below either sits in a table that already exists or only shows existing data a different way.

## Role (stored as it is now)

| Stored value | Shown EN / AR | What it may do (enforced in `auth/deps.py`) |
|---|---|---|
| `admin` | Manager / مديرة | everything |
| `it` | Teacher / معلمة | Home, Danger areas (read and acknowledge), Cameras (no stream address), Settings → Appearance and language. Refused: `/attendance /people /groups /enrolment /users /sources /track /tracking /remote /system/health /audit /settings/alerts /path /count`, and every write under `/cameras /zones /stations /vehicles /settings /licence` |

The last enabled Manager cannot be demoted or disabled. That is the existing `LastAdmin` guard.

## Account creation

- `POST /users {email, name, role, password}`, Manager only.
- Steps: write the audit entry `users.create` first, then call `create_user`.
- Errors: password shorter than 12 characters → 422, email already used → 409.
- `/auth/register` no longer exists.

## Ask on/off (owner only)

- Stored where it already is: the developer store's `feature_modes["ask"]` (`plan` / `on` / `off`), written only by the developer app's `POST /developer/apply`.
- New wire field: `askOn: boolean` on `Licence` (`GET /licence`). It is false only when the mode is `off`.
- When it is off:
  - the console draws no Ask panel, no Ask link and no Ask starters, for every role;
  - the engine's `ask()` already answers "unavailable: Ask is switched off on this box".
- No VisionGuard account can change it.

## Attendance (staff view)

- `GET /attendance?...&type=Staff` keeps only records whose person type is `Staff`. The counts `expected / onTime / late / absent / excused` are worked out again from those records. Without `type`, nothing changes.
- `ExcuseRequest`: `{personId, date, reason?: str ≤ 200}`. The reason is appended to the audit detail; no column is added.
- **Timesheet** (new, read-only, built from `_register(d)` for each working day):

```
Timesheet      { from: date, to: date, workingDays: date[], people: TimesheetPerson[] }
TimesheetPerson{ personId, name, group, days: TimesheetDay[], seenHours: number, late: int, absent: int, excused: int }
TimesheetDay   { date, status: onTime|late|absent|excused|notRecorded, firstSeen: Instant|null, lastSeen: Instant|null }
```

- `seenHours` = the sum of (lastSeen − firstSeen) per day, rounded to 0.1. It is always labelled "first to last seen". A day with no first and last sighting adds 0, and its status is shown.

## Camera feature `pickup`

- Added to `config.FEATURES`, `WallFeature` and the licence feature list.
- Slice 1 added the name only. Slice 3 runs it: a `PickupWorker` serves every camera with `pickup` and a door kind, inside its window. Without a door kind the camera's feature note says so and it does no pickup work.

## Camera kind (console only, worked out from features)

`kindOf(features)` picks the first match, in this order:

1. `pickup` → Pickup door
2. `attendance`, and neither `counting` nor `intrusion` → Staff entrance
3. `intrusion` → Danger area
4. `counting` → Room
5. none of these → no kind (the camera is listed under All only)

A camera with several features is still listed under every chip it matches.

## Health pipeline rows (added to `LiveStore.health()`)

| Row | State |
|---|---|
| Danger areas | from the zones worker: running, stopped with its reason, or off |
| Staff attendance | from the recognition and attendance stage |
| Rooms | always "Not running yet" (slice 2) |
| Pickup | real since slice 3: cameras watching, windows |
| Pickup: adult or child engine | always "Off · no model supplied" until the owner's model exists |

Plate reading and Work stations are no longer listed.

# Data model: Slice 3 (People and Pickup)

Full shapes are in `contracts/pickup-api.md`. All of it lives in the gallery and pickup databases.

| Entity | What it holds |
|---|---|
| Person type | `Child` and `Adult` (authorised adult) join `Staff`. Old `Student` and `Visitor` rows stay readable. |
| `person_extra` | family, room, relation, phones for one person. Removed with the person. |
| `person_link` | adult to child, with an optional last valid day (inclusive, the site's local date). Removed with either person. |
| `pickup_door` | camera to door kind, `arrival` or `pickup`. Shown as `doorKind` on the camera. |
| `pickup_event` | one row per child: kind, time, camera, child and adult (name snapshot kept), result, reason, `sure`, picture flag, who checked and when. |
| Unknown face picture | one face crop (never the frame) per unknown-face row, deleted after the retention; the row stays. |
| Settings | `arrivalWindow`, `pickupWindow` (`{from, to}`) and `unknownPictureDays` (default 30). |

Children and adults are never counted in staff attendance, Teams or the staff "last seen". Children
are recognised only on door cameras.
