# Contract: People and Pickup (slice 3)

Same rules as `rooms-api.md`: `Wire` types (snake_case in Python, camelCase on the wire,
`extra="forbid"`), times through `_instant`, every write `store.check` → `self._log(...)` → write,
degradation is payload (503 `SubsystemUnavailable` when a store is missing, never an empty 200 that
reads as "nothing happened"), permissions by path in `auth/deps.py`.

Owner decisions (spec, 15 Dec): no consent step; pair = child + adult recognised at the same door
camera within 10 s; one row per child; adults linked by picking children, each link with an optional
end date; unknown-adult alarm is a switched-off slot until the owner's adult-or-child model exists;
an unknown face's picture is kept 30 days (Settings).

Status: built. Where this file differs from the first draft, it now shows the shapes as built
(`engine/vg/api/schemas.py`, `web/src/services/wire.ts`).

## People

- `PersonType` gains `"Child"` and `"Adult"` (authorised adult). `Staff` stays. Old `Student` and
  `Visitor` rows stay readable; enrolment no longer offers them.
- Sidecar tables in the gallery database (removal cascades):
  - `person_extra(person_id PK → person ON DELETE CASCADE, room_id, family, relation, phones JSON)`
  - `person_link(adult_id → person CASCADE, child_id → person CASCADE, valid_until DATE NULL,
    PRIMARY KEY(adult_id, child_id))`. `valid_until` is the last valid day, inclusive, in the site's
    local date.
- Wire:
  ```python
  Relation = Literal["mother", "father", "grandparent", "aunt", "uncle", "sibling", "nanny", "driver", "other"]
  class ChildLink(Wire): child_id: str; child_name: str; valid_until: str | None   # YYYY-MM-DD
  class AdultLink(Wire): adult_id: str; adult_name: str; relation: Relation | None; valid_until: str | None
  class PersonProfile(Wire):
      id: str; name: str; type: PersonType
      family: str | None; room_id: str | None; relation: Relation | None
      phones: list[str]                     # saved only; nothing is sent in slice 3
      may_collect: list[ChildLink]          # adults
      collected_by: list[AdultLink]         # children
      photos: int; enrolled_at: Instant | None
  class PersonProfilePatch(Wire): family/room_id/relation/phones: optional   # null clears
  class LinkSet(Wire): valid_until: str | None = None
  class EndingSoon(Wire): adult_id: str; adult_name: str; child_id: str; child_name: str; valid_until: str
  class EnrolChild(Wire): child_id: str; valid_until: str | None = None
  class EnrolProfile(PersonProfilePatch): children: list[EnrolChild] | None = None   # adults only
  ```
- Endpoints (all Manager only — `/people` and `/enrolment` are already admin prefixes):
  `GET /people/{id}/profile`, `PATCH /people/{id}/profile`, `PUT /people/{adult}/children/{child}`
  (`LinkSet`; 422 unless adult is `Adult` and child is `Child`), `DELETE /people/{adult}/children/{child}`
  (204; 404 when not linked), `GET /people/ending?days=30` (0..365) → `list[EndingSoon]`. Errors: a
  refusal is 422 (bad value), 409 (conflict), 403, 404 or 503 with the reason as the text.
  `StartEnrolmentRequest.profile` is an optional `EnrolProfile` (the profile fields plus `children`,
  each `{childId, validUntil}`), saved with the person when the enrolment is committed.
- Removing a person erases face data, profile and links (cascade). Pickup rows keep their name
  snapshot and say "removed" when the person no longer exists.
- Children and adults are never counted in staff attendance, Teams, or the staff "last seen".

## Door cameras

- A camera does pickup work only with the `pickup` feature and a door kind:
  `pickup_door(camera_id PK, kind 'arrival'|'pickup')`. `PUT /cameras/{id}/door` body
  `DoorSet {kind}` → `DoorSetResult {cameraId, kind}` (Manager, by the `/cameras` write prefix; 404
  for an unknown camera). The kind is read back as `doorKind` (`"arrival" | "pickup" | null`) on
  `CameraSource`; null means the camera does no pickup work.
- Windows: on the Settings object (`GET /settings/school`, `PATCH /settings/site`) they are nested:
  `arrivalWindow` and `pickupWindow`, each `{from, to}` ("HH:MM"), plus `unknownPictureDays` (one
  of `unknownPictureChoices`: 7, 14, 30, 60, 90) and `unknownPictureChoices`. Defaults from the
  nursery hours: arrival = opening → opening + 90 min; pickup = closing − 180 min → closing. A
  window that ends before it starts runs through midnight. The pickup worker analyses a door camera
  only inside its window (outside: "not watched", no cost).
- Door cameras are checked about 5 times a second when idle (the slowest door camera's frame rate,
  5 if unknown) and up to 12 when a face is being held, so they need a stream that can deliver that.
- Children are recognised **only** on door cameras (N3-FR-003). The existing recogniser on every
  other camera matches `Staff` only.

## Pickup rows

```python
PickupResult = Literal["authorised", "notAuthorised", "notSure"]
PickupReason = Literal["permissionEnded", "notLinked", "noAdult", "twoAdults", "unknownFace", "lowScore"]
class PickupRow(Wire):
    id: str; kind: Literal["arrival", "pickup"]; at: Instant; camera_id: str
    child_id: str | None; child_name: str; child_removed: bool
    adult_id: str | None; adult_name: str | None; adult_removed: bool
    relation: Relation | None; family: str | None
    result: PickupResult; reason: PickupReason | None; reason_date: str | None   # permission end date
    sure: bool                       # both faces cleared the sure line
    has_picture: bool                # an unknown face's crop is kept and not yet expired
    checked_by: str | None; checked_at: Instant | None
class PickupSummary(Wire):           # Home and the page tiles, for one site date
    date: str; pickups: int; arrivals: int; authorised: int; not_authorised: int
    not_sure: int; waiting_check: int; children_enrolled: int; children_collected: int
```

- `GET /pickups?date=YYYY-MM-DD&kind=pickup|arrival&q=` → `list[PickupRow]`, newest first.
  A Teacher gets today only: any other date → 403 "Teachers see today only." (enforced in the handler).
- `GET /pickups/summary?date=` → `PickupSummary` (same Teacher rule).
- `POST /pickups/{id}/check` → `PickupRow`. Both roles (`OPERATOR_WRITE_PATTERNS ^/pickups/[^/]+/check/?$`).
  Only `notSure` and `notAuthorised` rows; 409 otherwise or when already checked; 404 for an unknown
  id. Audit first. A bad `date` is 422 ("date must be written YYYY-MM-DD").
- `GET /pickups/{id}/picture` → JPEG (`Cache-Control: no-store`), both roles, Teacher today only,
  every view audited; 404 with "The picture has passed its retention and been deleted. The row is
  kept." after the purge.
- `GET /pickups/export?date=` → CSV, Manager only (`ADMIN_PREFIXES`).

## Rules (one small pure function each, each with a test)

- **Looks**: a face counts once it is ≥ 80 px and held for 3 looks over 1.5 s (`AnchorAccumulator`
  idea, no tracker id). "Sure" = clears the sure line (0.60 score, 0.10 margin) for its kind.
- **Pair**: per door camera, every sure child is paired with the adults (`Adult` kind, or an
  unknown face) seen within 10 s of it. Exactly one → pair; none → `notSure/noAdult`; two or more →
  `notSure/twoAdults`. Staff at the door are ignored. Decided when the 10 s after the child's first
  look has passed. Two siblings with one adult → two rows.
- **Result** (`decide_pickup`, in this order): no adult → `notSure/noAdult`; two or more →
  `notSure/twoAdults`; unknown face → `notSure/unknownFace` (its face crop kept, `has_picture`);
  either face below the sure line → `notSure/lowScore`, **whatever the links say, so a weak face
  never gives `notAuthorised` or a claimed name**; then, with both faces sure: enrolled adult not
  linked → `notAuthorised/notLinked`; linked but `valid_until` < today →
  `notAuthorised/permissionEnded` + `reason_date` (the last day itself still works); otherwise
  `authorised` with `sure` true. `sure` is true only on `authorised` and `notAuthorised` rows.
- **Unknown adult alarm**: not raised in slice 3 (owner's model slot). An unknown face with a child
  is an ordinary `notSure/unknownFace` row (in-app `pickupNotSure`, picture kept). The health row
  `pickupAgeEngine` says "Off · no model supplied".
- **Picture purge**: older than `unknown_picture_days` (Settings, 7/14/30/60/90, default 30): file
  deleted, row kept, `has_picture` false. At start, hourly, and on a list read.

## Alerts and attention

- Kinds `pickupNotAllowed` (urgent: never held for quiet hours) and `pickupNotSure` (in-app).
  `DEFAULT_RULES` in-app on, email off, push off. No child or adult name in any message: only the
  door camera and the time.
- Attention items: `kind: "pickup"`, `id: "pickup:{rowId}"`, `title` = the door camera's name,
  `target: "pickup"`, `target_id` = row id, notes `attention.pickup.notAllowed` (CRITICAL),
  `attention.pickup.notSure` (WARN). An item leaves when the row is checked or acknowledged.
- Parent messages: not connected. Settings and the row say so; nothing claims a message was sent.

## Health

- Row `pickup`: real worker status (cameras watching, windows).
- Row `pickupAgeEngine`: INFO "Off · no model supplied".
