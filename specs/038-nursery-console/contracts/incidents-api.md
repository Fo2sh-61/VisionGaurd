# Contract: Incidents and the emergency roll call (slice 4)

Wire rules as always: camelCase out, `extra="forbid"`, times are `Instant` built with `_instant`,
dates are site dates `YYYY-MM-DD`. Every write: audit entry first (`self._log`), then the store.
Never a 5xx for a missing subsystem: list endpoints return empty items with `unavailable` kinds;
503 (`SubsystemUnavailable`) only when the alert store itself is absent.

## Incidents

```python
IncidentKind   = Literal["alone", "unconfirmed", "ratio", "danger", "camera",
                         "notAuthorised", "notSure", "unknownAdult", "rollCall"]
IncidentStatus = Literal["open", "acknowledged", "resolved"]

class IncidentAck(Wire):  by: str; at: Instant; seconds: int        # raised -> ack, clamped >= 0
class IncidentNote(Wire): text: str; by: str; at: Instant
class Incident(Wire):
    id: str                          # same id as Home's attention item
    kind: IncidentKind
    status: IncidentStatus
    raised_at: Instant
    ended_at: Instant | None = None  # None while the moment is still going
    place_kind: Literal["room", "area", "camera", "door", "site"]
    place_id: str | None = None
    place_name: str                  # never a person's name
    acknowledged: IncidentAck | None = None
    note: IncidentNote | None = None
    clip: Clip | None = None         # danger areas only, and only when saved and on disk
    clip_reason: str | None = None   # why there is no clip, when the kind could have one
    pickup_id: str | None = None     # link to the Pickup log row
    rollcall_id: str | None = None
class IncidentTiles(Wire):
    open: int
    by_kind: dict[IncidentKind, int]
    average_response_seconds: int | None   # None = nothing acknowledged in the period
    answered: int                          # how many the average is over
    unavailable: list[IncidentKind]        # kinds whose source is not running (e.g. unknownAdult)
class IncidentList(Wire): items: list[Incident]; tiles: IncidentTiles; from_date: str; to_date: str
class NoteSet(Wire): text: str             # <= 1000 chars, plain text; "" clears
```

Status: `open` = no acknowledgement. `acknowledged` = acknowledged, moment not ended.
`resolved` = acknowledged and ended (pickup rows end when raised; a roll call is resolved when it
ends, `acknowledged` = who ended it). A pickup row's teacher check counts as its acknowledgement.

| Method path | Who | What |
|---|---|---|
| `GET /incidents?from=&to=&kind=&place=&status=&q=` | both | list + tiles, newest first. Missing dates = site today. Teacher: 403 "Teachers see today only." unless both are today. 422 bad date, `to < from`, range > 366 days. |
| `GET /incidents/{id}` | both (Teacher: today's only) | one incident; 404 unknown id |
| `POST /incidents/{id}/ack` | both | 409 if already acknowledged; reply = the Incident |
| `PUT /incidents/{id}/note` | Manager | `NoteSet`; any status; reply = the Incident |
| `GET /incidents/export?from=&to=` | Manager | CSV `incidents-{from}_{to}.csv`: id, kind, place, raised, ended, status, acknowledged by, acknowledged at, seconds, note. No child's name. Audited. |

Auth (`auth/deps.py`): `/incidents/export` in `ADMIN_PREFIXES`; `/incidents` in
`ADMIN_WRITE_PREFIXES`; `^/incidents/[^/]+/ack/?$` in `OPERATOR_WRITE_PATTERNS`. Declare
`/incidents/export` before `/incidents/{id}`.

Sources: room alerts (`alone`, `unconfirmed`, `ratio`), danger scenes (`danger`, `alerted_at`
new), pickup rows with result `notAuthorised` / `notSure` (checked rows stay), `camera_outage`
(new), roll calls. `unknownAdult` has no source: always in `unavailable`.

## Doors

`DoorKind = Literal["arrival", "pickup", "exit"]` for `PUT /cameras/{id}/door` and `doorKind` on
`/sources` and `/cameras/wall`. `PickupKind` (a Pickup row) stays `arrival | pickup`.

## Roll call

```python
class RollMember(Wire):
    person_id: str
    kind: Literal["child", "staff"]
    name: str                         # snapshot; console only, never in audit lines
    room_id: str | None = None; room_name: str | None = None   # children: room from People
    team: str | None = None           # staff
    seen_today: bool                  # child read at an arrival door / staff seen today
    last_seen_at: Instant | None = None
    out: bool
    out_how: Literal["face", "hand", "pickedUp"] | None = None
    out_at: Instant | None = None
    out_by: str | None = None         # who marked by hand
    out_camera: str | None = None     # camera name for a face mark
class RollDoor(Wire): camera_id: str; name: str; kind: DoorKind; online: bool
class RollCall(Wire):
    id: str
    started_at: Instant; started_by: str
    ended_at: Instant | None = None; ended_by: str | None = None
    members: list[RollMember]
    doors: list[RollDoor]             # empty = say plainly that only hand marks work
    reading: bool                     # False = face reading at doors is not running (reason below)
    reading_reason: str | None = None
    staff_note: str | None = None     # set when staff seen today could not be read: staff are not on the list, add by hand (console shows its own EN/AR sentence)
    unknown_seen: int                 # unknown faces at doors during the call, count only
    elapsed_seconds: int              # by the box's clock (to the end once ended); the timer never uses the viewer's clock
class RollMark(Wire): person_id: str; out: bool
class RollAdd(Wire):  person_id: str
class RollCandidate(Wire):          # the "Add someone" picker: enrolled, not on the list
    person_id: str; kind: Literal["child", "staff"]; name: str   # name: screen only, never audited
    room_name: str | None = None      # children
    team: str | None = None           # staff
```

| Method path | Who | What |
|---|---|---|
| `GET /rollcalls/current` | both | the running call or `null` (polled by every console) |
| `POST /rollcalls` | both | start; 409 with the running id if one runs |
| `POST /rollcalls/{id}/mark` | both | hand mark (`out: true`) or undo (`out: false`); 409 if ended |
| `POST /rollcalls/{id}/add` | both | add an enrolled person not on the list |
| `POST /rollcalls/{id}/end` | both | end once; returns the final call |
| `GET /rollcalls/{id}/candidates` | both | who "Add someone" offers: enrolled children (with room) and staff not already on the list; read-only, no audit; 404 unknown, 409 ended |
| `GET /rollcalls/{id}` | Manager | a past call (final list) |

Store `events/rollcalls.py`: `rollcall` (one running at a time), `rollcall_member` (fixed at start,
plus hand-added), `rollcall_event` (append only: out/undo, face/hand, camera, by, score). State =
latest event per person. Ending is the only update.
