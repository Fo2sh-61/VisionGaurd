# Slice 3 (People and Pickup): console code map

Read-only survey of `E:\VG-nursery` at 685a449 (slice 2). Paths are under `web/src/` unless they start with `mobile/`, `engine/` or `tools/`. Line numbers are a snapshot: grep the symbol. "Parity" = file is in `tools/check_parity.py` `PARITY_FILES`, so `mobile/src/<same path>` must stay byte-identical. Line endings were counted with python on bytes (`\r\n` count equals `\n` count in every CRLF file below; none is mixed).

## 0. Line endings (one table)

| CRLF | LF |
|---|---|
| `pages/Home.tsx`, `app/routes.tsx`, `app/navigation.ts`, `app/useAttention.ts`, `components/CameraSources.tsx`, `services/api.ts`, `services/wire.ts`, `services/format.ts`, `types.ts`, `i18n/en.ts`, `i18n/ar.draft.ts`, `i18n/keys.ts` | everything else touched in this slice: `pages/People.tsx`, `pages/Enrol.tsx`, `pages/Settings.tsx`, `pages/Rooms.tsx`, `pages/Cameras.tsx`, `app/peopleView.ts`, `app/enrolGuide.ts`, `app/roomsView.ts`, `app/useNavBadges.ts`, `components/NotRunning.tsx`, `components/AlertSettings.tsx`, `components/cameras/board.ts`, `components/cameras/CameraView.tsx`, `components/rooms/*`, `services/homeSummary.ts`, `services/navBadges.ts`, `i18n/ar.ts`, every `i18n/v2/*.ts` (incl. `index.ts`), every `styles/v2/*.css`, `main.tsx`, `tools/check_parity.py` |

Rule: CRLF files are edited with the Edit tool (it kept endings in slices 1 and 2) or with bytes; run `git diff --stat` after each file. A new file takes the ending of its neighbours: new `pages/Pickup.tsx`, `app/pickupView.ts`, `i18n/v2/pickup.ts`, `styles/v2/pickup.css`, `components/pickup/*` are all LF.

## 1. What is in the console today for People and Pickup

### 1a. People page (`pages/People.tsx`, 324 lines, LF)

- `export function People()`. Data: `useAsync(() => getPeople(language), [language], NO_PEOPLE)` and `getGroups`. Route `app/routes.tsx` l.155 `people` and l.156 `people/enrol`, both `<RequireRole role="admin">` (Manager only; Teacher has no People page, as in the design).
- **Staff-only filter from slice 1** (l.58-59):
  ```ts
  // Slice 1 is staff only: children and adults arrive with the Pickup log.
  const people = useMemo(() => allPeople.filter((p) => p.type !== 'Visitor'), [allPeople]);
  ```
  and the type state `useState<TypeFilter>('Staff')` (l.35) with one chip only (l.101-103: `chips = [{ value: 'Staff', label: t('v2.people.typeStaff'), count: counts.Staff }]`). Both go.
- Not-running banner (l.130-133): `<div className="v2p-lead" role="note"><b>{t('v2.people.notRunningTitle')}.</b> {t('v2.people.notRunning')}</div>`. Delete it.
- Header: `PageHead` with `v2.people.lead` and the sub-line `v2.people.sub` (design wording, keep) and the `+ Add a person` button (`navigate('/people/enrol')`).
- Table: `v2p-cols` / `v2p-row`, 6 columns (name, type, group, face photos, today, actions). Design has 7 (Name, Type, Role or relation, Team or family, Face photos, Today, actions Profile/Edit/Remove). Remove is a two-step inline confirm (`confirming` state, `v2p-confirm`, sentence `people.removeSentence`, en.ts l.839).
- Counts and filtering live in `app/peopleView.ts` (parity, 71 lines): `TypeFilter = 'All' | 'Staff' | 'Visitor'`, `typeLabel`, `countByType`, `filterPeople`, `photosText`, `groupAttendance`, `groupOnSite`. **Mobile `pages/People.tsx` uses all of these** (it has an `All` default and a Visitor chip, l.37 and l.104-105, and hides something for `p.type !== 'Visitor'` at l.172), so any change to `peopleView.ts` must compile in mobile too.
- Wire row: `types.ts` `DirectoryPerson` l.752 (`id, name, type: PersonType, sub, photoOnFile, recognition, enrolled, lastSeen, today, todayTone, group, photos`). `PersonType = 'Student' | 'Staff' | 'Visitor'` (`types.ts` l.750 and `services/wire.ts` l.17). Wire `DirectoryPerson` (`services/wire.ts` l.744) already carries `group`, `detail`, `guardianName`, `guardianRelation`, `guardianPhone`, `photos`, `enrolledAt`, `lastSeen`, `lastCamera`. It has **no** adult-to-child link, no permission end date, no room, no family.
- Engine: `api/schemas.py` `PersonType` enum has the same three values (`STUDENT`, `STAFF`, `VISITOR`, l.84-87). The gallery column default is `'Student'` (`identity/gallery.py` l.54).
- API: `getPeople` (`services/api.ts` l.1159), `removePerson` l.1170 (`DELETE /people/{id}`, Manager only, audit first), `getGroups` l.1385.

### 1b. Enrolment studio (`pages/Enrol.tsx`, 615 lines, LF; route `/people/enrol`)

- 3 steps: details card (`!saved && !session`, l.382-445), capture (`session`, l.447+), saved card (l.365-380). State: `name`, `type` (`useState<PersonType>('Staff')` l.63), `group`, `detail`, `groupNames` (from `getGroups`), `session` (`W.EnrolmentSession`), `thumbs`, camera preview poll (`PREVIEW_REFRESH_MS`).
- How adding a person works today:
  1. `begin()` l.197: `startEnrolment({ name: name.trim(), type, group, detail })` -> `POST /enrolment/sessions` (`api.ts` l.1291; body `{name, type, group|null, detail|null, personId|null}`).
  2. Photos: `captureFromCamera()` (engine reads its own frame) or `onFiles()` upload; each goes to `addEnrolmentPhoto(sessionId, blob)` -> `POST /enrolment/sessions/{id}/photos`; the engine returns the whole session with `photos[]`, `usableCount`, `requiredCount` (5), `ready`, `advice`. Thumbnails stay in the browser (`thumbs`), pixels are never stored.
  3. `save()` l.283: `commitEnrolment(session.id, language)` -> `POST /enrolment/sessions/{id}/commit` returns a `DirectoryPerson`. Failure keeps the photos (`saveFailedText`).
  4. Abandon: `cancelEnrolment` (`DELETE /enrolment/sessions/{id}`); `useBlocker` warns on leave (`v2.people.leaveWarn*`).
- Type picker (l.399-413): `ENROL_TYPES.map(...)` from `app/enrolGuide.ts` l.15 `export const ENROL_TYPES: PersonType[] = ['Staff', 'Visitor'];` and a two-way ternary `o === 'Visitor' ? personVisitor : personStaff`. `enrolMeta()` (enrolGuide l.60-70) has the same two-way ternary. **Mobile `pages/Enrol.tsx` l.285 and l.347 use the same list and ternary** (its own `typeLabel`).
- PROBLEM (live today): Enrol still offers `Visitor`, but People hides every `Visitor`. A manager who enrols a Visitor sees "enrolled" and then cannot find the person. Slice 3 replaces the picker, so fix it there; do not ship in between.
- No "consent" field exists, and there must not be one (owner decision 1, 15 Dec: children are enrolled like adults; N3-FR-002 consent rule and acceptance scenario 4 are replaced). Removing a child still erases the face data and the links (keep `people.removeSentence`, add the "and links to adults" wording for a child).

### 1c. Pickup log placeholder

- Route `app/routes.tsx` l.147: `<Route path="pickup" element={<NotRunning page="pickup" />} />`. Open to **both** roles (no `RequireRole`), nav row `app/navigation.ts` l.71 `{ id: 'pickup', path: '/pickup', section: 'main', icon: ICON.pickup }` (no `role`). The comment above it, l.143-144, still says "Incidents, Pickup log and Insights are not built yet (spec 038 slices 3-4)": reword to "Incidents and Insights".
- `components/NotRunning.tsx` (48 lines): `export type NotRunningPage = 'incidents' | 'pickup' | 'insights';`, three lookup tables (`title`, `lead`, `message`) and `const reason = page === 'pickup' ? t('v2.nursery.pickup.reason') : null;` (l.30). Remove `'pickup'` from the type, the three tables and the `reason` line (then `reason` is always null for the others: delete the `reason` variable and its `<div>` too, or tsc/lint may flag the dead branch). Slice 2 did the same for `'rooms'`.
- Strings in `i18n/v2/nursery.ts`: `nav.pickup.label` "Pickup log" and `nav.pickup.blurb` "Which child left with which adult" (keep); `v2.nursery.pickup.title`, `.lead` (keep, design wording); `.notRunning` "Pickup log isn’t running yet." and `.reason` "Children are recognised at doors in a later step." (delete, EN l.35-36 and AR l.90-91; slice 2 left `v2.nursery.rooms.title/lead` and dropped `.notRunning`).
- The page itself is new: `pages/Pickup.tsx`. Design (placeholders.md l.34-38, design file D 1205-1410, strings D 4948-4960 and 5340-5365): see section 5.

### 1d. Home

`pages/Home.tsx` (CRLF). Use grep, not these numbers, if the file moved.

| Where | Today | Slice 3 action |
|---|---|---|
| l.85 `<NoticeCard name={t('v2.home.pickupCard')} />` | grey static card "Not running yet." | Replace with `<PickupCard pickups={pickupView} />`, a `<button className="hm__card">` + `CardHead` like `RoomsCard` (l.343) and `StaffCard`, `onClick={() => navigate(pathFor('pickup'))}` |
| l.219 tile `pick` "Pickups today", l.220 tile `unk` "Unknown adults" | `number: '—', sub: t('v2.home.qosNeedsPickup')` | Fill from a pickups summary; add `open: () => navigate(pathFor('pickup'))` like `sup` and `alone` get `open: openRooms` (the tile becomes `hm__kpi--link` automatically) |
| l.383-392 `function NoticeCard` | only used for pickup | Delete it. If left unused, `noUnusedLocals` fails `tsc -b` |
| `styles/v2/home.css` l.422-423 `.hm__card--static` | only NoticeCard uses it | delete both rules |
| `i18n/v2/home.ts` `v2.home.qosNeedsPickup` (EN l.184, AR l.386), `v2.home.notRunning` (EN l.203, AR l.405) | wording for the stubs | delete both (nothing else reads them; checked with grep). Keep `v2.home.pickupCard` ("Pickup today") and `qosPickups`, `qosUnknown` |
| l.67-70 | slice 2 reads rooms once for tiles, strips and card with `useAsync(...)` | copy: one read of the pickup summary, passed to both the tile strip and the card (`const pickup = useAsync(() => getPickupSummary(), [], null, 15_000)`), so the two cannot disagree |

Honest states to copy from `RoomsCard`: `summary === null` -> `failed ? t('home.card.unavailable') : t('v2.home.loading')`; subsystem off -> its own line; never a 0 on failure (rule 4). Card content proposal: big number = pickups today, facts line = "{n} need a check" (amber) and "{n} not authorised" (red), grey "{n} unknown adults".

### 1e. AlertSettings: rows "Arrives with the pickup door. Not running yet."

`components/AlertSettings.tsx` (LF) `ROW_PLAN` l.140-143 (comment l.124-127 explains `arrives`):

```ts
{ id: 'unknown',  name: 'v2.settings.ruleUnknown',  sub: 'v2.settings.ruleUnknownSub',  arrives: 'v2.settings.arrivesPickup' },
{ id: 'notauth',  name: 'v2.settings.ruleNotauth',  sub: 'v2.settings.ruleNotauthSub',  arrives: 'v2.settings.arrivesPickup' },
{ id: 'pkunsure', name: 'v2.settings.rulePkunsure', sub: 'v2.settings.rulePkunsureSub', arrives: 'v2.settings.arrivesPickup' },
```

Slice 2 turned `alone/unconf/ratio` into real rows with a `kind`; copy that: give each a `kind` and drop `arrives`:

```ts
{ id: 'unknown',  kind: 'pickupUnknown',       name: ..., sub: ... },
{ id: 'notauth',  kind: 'pickupNotAuthorised', name: ..., sub: ... },
{ id: 'pkunsure', kind: 'pickupNotSure',       name: ..., sub: ... },
```

- `AlertKind` is in `services/wire.ts` l.939-941: `... | 'station' | 'roomAlone' | 'roomUnconfirmed' | 'roomRatio';` (CRLF). Add the three. The engine's rule list must contain them: **the row is hidden when the rule is missing** (`if (plan.kind && !rule) return null;`, ~l.277), so an engine that forgets the rule makes the row silently vanish. Wire probe (`notes/wire_probe.py`) must cover it.
- `arrives` plumbing (the `arrives?: MessageKey` type field, `opacity: plan.arrives ? 0.7 : 1` l.289, `<Badge tone="neutral">` l.296) is then used by nobody: delete it (and key `v2.settings.arrivesPickup`, EN l.25 AR l.83; `arrivesRooms` is already gone).
- The delivery log names a kind with `t(\`settings.alerts.kind.${row.kind}\`)` (`components/DeliveryRowView.tsx` l.80). Each new kind needs `settings.alerts.kind.pickupUnknown`, `.pickupNotAuthorised`, `.pickupNotSure` (+ `.sub`) in `i18n/keys.ts` (UiKey list near l.1189-1195), `i18n/en.ts` (near l.1222-1227), `i18n/ar.draft.ts`. Same three as slice 2's `roomAlone/roomUnconfirmed/roomRatio`.
- Wording rows (already in `i18n/v2/settings.ts` l.34-39 and AR l.92-97) are design text; keep. `rulePkunsureSub` says "Quiet note to the room teacher only ... The parent message waits for her check." That promises a parent message: still true only once WhatsApp is connected. Reword to avoid implying one is sent (see 1f).
- Owner decision to flag: design says not-authorised goes to "the manager and the room teacher", `unknown` to staff. The contract must say which roles' in-app items and which email recipients get each.

### 1f. Settings: retention and parent-message rows

`pages/Settings.tsx` (LF, 580 lines).

- Only one retention row exists: "Keep event clips for" (l.527-541, `profile.clipRetentionDays`, `<select className="st-select">` over `profile.clipRetentionChoices`, `save({ clipRetentionDays })`; wording `v2.health.recTitle/clipL/clipS/daysN` in `i18n/v2/health.ts` l.171-174). Wire: `SchoolProfile` (`wire.ts` l.888-916: `clipRetentionDays`, `clipRetentionChoices`), `SiteSettingsUpdate` l.917+ (`clipRetentionDays?`), read `getSchoolProfile` (`api.ts` l.1664), write `updateSiteSettings` l.1668 (`PATCH /settings/site`).
- For the unknown-adult picture (N3-FR-007, owner: 30 days default) copy this row exactly: new fields `unknownAdultPictureDays` and `unknownAdultPictureChoices` on the profile and on `SiteSettingsUpdate`, a second `<div className="st-row">` right after the clip row, wording keys `v2.settings.unknownPicL` ("Keep pictures of unknown adults for"), `...S` (one sentence: shown to staff only, deleted after this many days, default 30), reuse `v2.health.daysN`. Teacher does not see the Settings profile card (it loads only `if (admin)`).
- The clip row's text `v2.health.clipS` says "Clips of alerts and gate pictures". Unknown-adult pictures are a different thing: do not add them to that sentence.
- "Parent messages (WhatsApp)" card (l.345-362; keys `v2.settings.waTitle/waLead/waStatus/waWhy/waNote`): says "Not connected — messages are not sent". This is **correct and must stay** (acceptance scenario 5). Pickup rows must say it too (section 5, `parentMsg` line). No Settings change except wording check.
- Settings still has two "Not running yet" notices unrelated to slice 3 (Reports l.497-501, Privacy log l.503-507): leave.

### 1g. Cameras: the `pickup` feature

- Feature list (the switches on a camera): `components/CameraSources.tsx` l.152 `{ key: 'pickup', label: 'v2.cameras.swPickup', short: 'v2.cameras.fPickup', cost: 'v2.cameras.swFacesCost' }` (CRLF file). Nothing to change: the switch already saves. The identity-tier checkbox shows for `has('attendance') || has('pickup')` (l.1348).
- Chips and kinds: `components/cameras/board.ts` (parity; LF) `FILTERS`/`CHIP_FEATURE` (`pickup: 'pickup'`), `kindOf` (a camera with `pickup` is kind `pickup` before anything else, l.60), `FEATURE_WORD`. Nothing to change. The wall opens with `?filter=pickup` (`parseFilter`).
- The "not running" text is here, l.217-219:
  ```ts
  if (name === 'pickup' && (!r || (r.kind === 'unavailable' && r.reason === 'subsystem_off'))) {
    return { text: t('v2.cameras.notRunningYet'), tone: 'dim', detail: r?.detail ?? undefined };
  }
  ```
  Once a worker exists the engine sends a reading for `pickup`. Change: drop the `!r` half (a missing reading is "no reading", the code below already returns `null`), keep `subsystem_off` going through the generic `unavailable` branch (`v2.cameras.notRunning`, not "yet"), and add a `kind === 'pickup'` reading branch (e.g. watching / "Child + adult matched" per design D). `WallReading.kind` (`wire.ts` l.1911) is `'count' | 'plate' | 'zone' | 'station' | 'room' | 'unavailable'`: add `'pickup'` and a small payload (e.g. `pickupState?: 'watching' | 'matched'`). `mobile/src/components/cameras/board.ts` has the same line (parity).
- Engine says it too: `engine/vg/api/live.py` l.1192-1195 (`FeatureNote` "Pickup door recognition is not running yet.") and l.1690-1692 (wall reading `subsystem_off` same text), l.5881-5885 `_pickup_stage` (health row "Not running yet. Pickup door recognition is not built yet."). Console only shows what the engine says (rules 7 and 8), so these three engine strings must change in the engine task or the console keeps saying "not running".
- Overlay: `components/cameras/CameraView.tsx` l.159-190 picks the note per feature (`rooms` -> `v2.cameras.roomsNote`; `attendance` -> `entranceNote` / `itNoNames`). For `pickup` add a note: Manager "Children and adults are recognised here, by face. Names show only to a manager." and for a Teacher (role `it`) a note without names, copying the `itNoNames` branch. `overlayFor(feature, admin)` is in `board.ts`: check it does not draw name cards for a Teacher (rule 3: pickup draws its own overlay, `_boxes(camera_id, feature)` in the engine).
- `v2.cameras.roomsNote` ("Children are counted in rooms and never named. Only staff are recognised, by face.") stays true for rooms. Do not edit.

### 1h. Attention kinds (copy how `room` was added in slice 2)

`app/useAttention.ts` (CRLF, parity). The three tables are `Record<WireAttentionItem['kind'], ...>`, so adding `'pickup'` to the wire union makes tsc force all three:

```ts
// services/wire.ts l.857 (CRLF)
kind: 'weapon' | 'intrusion' | 'vehicles' | 'camera' | 'attendance' | 'station' | 'room' | 'pickup' | 'system';

// TARGET (l.22)    pickup: 'pickup',
// ACTION (l.34)    pickup: 'attention.action.pickup',
// LINK_PARAM (l.56) pickup: 'pickup',          // opens /pickup?pickup=<id>
```

- `ToolId` already has `'pickup'` (`types.ts` l.709), `pathFor('pickup')` = `/pickup`. The engine item's `targetId` must be the id the page lists the row under (id shape proposal `pickup:<eventId>`; the Pickup page reads `useLinkedItem('pickup')`, see section 4).
- Strings, all three in `en.ts` (CRLF) / `ar.draft.ts` (CRLF) / `keys.ts` (CRLF): `attention.action.pickup` next to `attention.action.room` (en.ts l.1229, ar.draft l.1237, keys.ts l.1201), e.g. "See the pickup".
- Notes (the sentence under the alert): slice 2 added `note.attention.room.alone/unconfirmed/ratio` as **UiKey** entries (`keys.ts` l.1197-1199, `en.ts` l.1379-1384, `ar.draft.ts` l.1387-1392) and the engine codes in `engine/vg/api/notes.py` l.124-126 (`attention.room.*`). Do the same: `note.attention.pickup.unknownAdult`, `.notAuthorised` (args `{reason}`: the reason text must be built in the console from a code and a date, never typed by the engine), `.notSure`. `noteSentence` (`services/notes.ts`) looks up `note.${code}` and shows the raw code if the key is unknown, so a missing wording is visible but ugly.
- `bellOnly` (useAttention l.95) is for an item only the bell shows; pickup items are not bell-only.
- Severity and who sees them: `severityToTone`; not authorised and unknown adult are `critical` (red, "Needs review"), not sure is information/amber. Both roles get the feed (`/attention` open to Teacher); the alert text for a Teacher must contain the child's name only if the Pickup log shows it to a Teacher (it does: N3-FR-006 only limits dates).
- Mobile: `mobile/src/app/useAttention.ts` is the same file; `attentionLink` resolves `pickup` through `pathFor`, and mobile `navigation.ts` has no pickup entry, so it answers `/` (Home), as it does for `room` today. Fine; mention in the phone slice.
- Engine side to keep in step: the attention-kind literal in `engine/vg/api/schemas.py` (the one slice 2 widened with `"room"`) and `engine/tests/test_alerts_feed.py` ("held by test_alerts_feed.py": `targetId` equals the page's id).
- Sidebar badge: `app/useNavBadges.ts` header comment (l.17-18) says "Incidents and Pickup log have no number until their slices exist". Optional: a badge on Pickup = rows waiting for a check (not sure) or red rows not acknowledged; absent on failure, never 0 on failure. Edit that comment either way.

## 2. i18n pattern (v2 files, PARITY_FILES)

- One module per area under `i18n/v2/`, spread into `en.ts` and `ar.draft.ts` by `i18n/v2/index.ts` (LF): add `import * as pickup from './pickup';`, `| pickup.Key` in `V2Key`, `...pickup.en` in `v2En`, `...pickup.ar` in `v2Ar` (each in 3 places; copy the `rooms` lines). Add `"i18n/v2/pickup.ts"` to `PARITY_FILES` in `tools/check_parity.py` right after `"i18n/v2/rooms.ts"` (l.106), plus every new parity file: `app/pickupView.ts` (put it beside `app/roomsView.ts`, l.168), and copy to `mobile/src/` byte for byte. `python tools/check_parity.py` must say all files identical.
- Module shape (copy `i18n/v2/rooms.ts` header): doc comment, `export const en = { ... } as const satisfies Record<string, string>;`, `export type Key = keyof typeof en;`, `export const ar: Partial<Record<Key, string>> = { ... };`. Arabic is draft; a missing Arabic string falls back to English. Keys are `v2.pickup.*` (page) and extend `v2.people.*` (People/Enrol) in the existing `i18n/v2/people.ts` (LF, 192 lines, parity).
- Alert-kind and attention strings are **not** v2: they live in `keys.ts` (union), `en.ts` (record, typed `Record<MessageKey,string>` so a missing English string is a build error) and `ar.draft.ts`, all CRLF. `i18n/ar.ts` (17 lines) is the approved-Arabic file and stays empty.
- Wording rules: plain words, units next to numbers (`formatCount`, `formatPercent`), sentences are built in the console from codes (`reason: 'permissionEnded'` + date -> "not authorised · permission ended 30 Jun 2026", acceptance scenario 1). Dates: `formatDayMonthYear` (`services/format.ts`, CRLF; already used by AlertSettings).
- New keys this slice needs (non-exhaustive): People: chips `typeChild`, `typeAdult`, `typeTeam` etc, columns `colRole`, `colFamily`, "Permissions ending in 30 days" tile, adult fields (relation, phone, children they may collect, valid until), child fields (room, family), remove sentences for child/adult; Pickup: every string in section 5; Settings: `unknownPicL/S`; Alert rows' `settings.alerts.kind.*`; `attention.action.pickup`; `note.attention.pickup.*`.

## 3. services (api / wire / types, all CRLF, parity)

Pattern to copy is the end of `services/api.ts` (slice 2, l.1886-1952):

```ts
/* ---------- rooms (spec 038 slice 2) ---------- */
const roomPath = (id: string) => `/rooms/${encodeURIComponent(id)}`;
export async function getRooms(): Promise<W.Room[]> {
  return (await get<W.Room[]>('/rooms')).map(W.parseRoom);
}
export const getRoomsSummary = () => get<W.RoomsSummary>('/rooms/summary');
export const getRoomHistory = (id: string, days = 7) => get<W.RoomDay[]>(`${roomPath(id)}/history`, { days });
```

So for slice 3, append after `markRoomRuler`:

```ts
/* ---------- pickup (spec 038 slice 3) ---------- */
const pickupPath = (id: string) => `/pickups/${encodeURIComponent(id)}`;
export async function getPickups(q: { date: string; kind: W.PickupKind; family?: string }): Promise<W.PickupRow[]> {
  return (await get<W.PickupRow[]>('/pickups', q)).map(W.parsePickup);
}
export const getPickupSummary = () => get<W.PickupSummary>('/pickups/summary');
export const checkPickup = (id: string, decision: W.PickupDecision, who?: string) =>
  post<W.PickupRow>(`${pickupPath(id)}/check`, { decision, childId: who ?? null });   // N3-FR-005: the check is recorded
export const pickupPicture = (id: string) => `${pickupPath(id)}/picture`;            // unknown adult, staff only
```

- Wire types go in `wire.ts` at the end (after `RulerMark`/`Room*`; the rooms block starts near l.2000, `parseRoom` l.2108 is the "fill what a partial answer leaves out with 'nobody said', never a made-up number" parser: copy it as `parsePickup`). Proposed shapes:
  ```ts
  export type PickupKind = 'pickup' | 'arrival';
  export type PickupResult = 'authorised' | 'notAuthorised' | 'unknownAdult' | 'notSure';
  export type PickupWhy = 'permissionEnded' | 'notOnList' | 'noAdultSeen' | 'twoAdults' | 'lowScore' | null;
  export interface PickupRow {
    id: string; kind: PickupKind; at: Instant; cameraId: string;
    child: { id: string; name: string; room?: string | null } | null;     // null = no child recognised
    adult: { id: string; name: string; relation?: string | null } | null; // null = unknown or none
    family?: string | null;
    result: PickupResult; why?: PickupWhy; endedOn?: string | null;       // 'YYYY-MM-DD' for permissionEnded
    checkedBy?: string | null; checkedAt?: Instant | null; checkedAs?: PickupResult | null;
    hasPicture: boolean;       // unknown adult, kept for N days
    hasClip: boolean;          // never claim a clip that is not there
    parentMessage: 'notConnected' | 'sent' | 'waitingForCheck';
  }
  export interface PickupSummary { pickups: number; needCheck: number; notAuthorised: number; unknownAdults: number; /* all today, null-able when not watched */ }
  ```
  Geometry is not on this API (the picture is a separate fetch), so rule 6 is not in play. Enum values are the wire; the console words them.
- `AlertKind` (l.939-941) and attention `kind` (l.857): see 1e, 1h. `WallReading.kind` (l.1911): see 1g.
- `DirectoryPerson` (wire l.744, types l.752): add what adults and children need. Minimum: `room?: string | null` (child), `family?: string | null` (child and adult), `relation?: string | null` (adult), `phone?: string | null` (adult), `validUntil?: string | null` (adult, `YYYY-MM-DD`), `childIds?: string[]` (adult: children they may collect), `adultIds?: string[]` (child). The old `guardianName/Relation/Phone` fields (wire l.749-751) are the office model (one guardian, one phone): leave unused; do not map them onto adults.
- `PersonType` (wire l.17, types l.750): decide how an authorised adult is stored. Today there are three values: `Student`, `Staff`, `Visitor`. Cheapest: reuse `Student` = child and `Visitor` = authorised adult on the wire (no engine enum change, no migration, gallery `type` column keeps working) and word them Child / Authorised adult in the console. Cost: the word "Visitor" in `people.ts`, `peopleView.ts` and mobile then means something else. Alternative: add `'Adult'` to engine `PersonType` (`api/schemas.py` l.84-87), `PersonType` in wire.ts and types.ts, `person.type.Adult` (keys/en/ar.draft), and the attendance code that tests `type == 'Staff'`. **Owner/engine decision, see section 6.**
- Enrolment body (`startEnrolment`, api l.1291): add `room?`, `family?`, `relation?`, `phone?`, `validUntil?`, `childIds?` to the argument and to the posted JSON (`group || null` style), and `EnrolmentSession` (wire l.1394) so the capture step can show them in `enrolMeta`. A permission end date / children links also need an edit path after enrolment (`PATCH /people/{id}`): none exists today (`api.ts` has only `getPeople`, `removePerson`). Design shows "Edit" in the row.
- Parity: `types.ts`, `services/api.ts`, `services/wire.ts` are all in `PARITY_FILES` (mobile copies must be updated byte for byte; mobile has no pickup screen, but its typecheck must pass).
- `services/format.ts` (CRLF, parity, with real assertions in `web/scripts/check-format.ts`): any new shared formatter (e.g. permission-ended sentence) belongs in `app/pickupView.ts`, not here, to avoid touching the checked file.

## 4. Pattern to copy: how the slice 2 Rooms page was structured

| Part | File | What it holds |
|---|---|---|
| Page | `pages/Rooms.tsx` (405 lines, LF) | `export function Rooms()`: `useCapability`, `useLinkedItem('room')`, `useAsync(() => getRooms(), [], NO_ROOMS, ROOM_REFRESH_MS)`, `useCameraBoard()` for "is any camera running the feature" (not-running test), role hint `isAdmin`, `selectedId` state, `run(action, done, failure)` write helper (`setBusy`, `toast`, `reload`, error line), early `return <RoomEditor ... />` when editing, `PageHead` + `StatTiles` + chips + grid, then `<RoomPanel>` (right panel) |
| Pure rules | `app/roomsView.ts` (256 lines, LF, parity) | No markup. Tones, text builders, `matchesFilter`, `roomTotals`, day strips. Takes `t` (Translate) and `language` as arguments so mobile can use it |
| Components | `components/rooms/` `RoomPanel.tsx` (540), `RoomEditor.tsx` (101), `RoomScene.tsx` (89), `DayStrip.tsx` (89), `RoomRuler.tsx` (130), `rulerRows.ts` | One panel, one editor, small drawing pieces. Not in parity (mobile has no `components/rooms/`) |
| Words | `i18n/v2/rooms.ts` (469 lines, LF, parity) | `v2.rooms.*` |
| Style | `styles/v2/rooms.css` (623 lines), imported in `main.tsx` l.21 after `zones.css` | Reuses `zn__ zcard zdet zev zsw` classes, adds `rm__ rcard rdet`. Chip colours from `CHIP` in `app/zonesView.ts` |
| API | end of `services/api.ts` and `services/wire.ts` | `get/post/patch/del` helpers, `W.parseRoom` |
| Link-in | `app/useLinkedItem.ts` (parity) | `?room=<id>` -> `linked.id` and `linked.ref` (put `ref` on the row, `aria-current`), `linkedGone` line when the id is not in the list ("v2.rooms.linkedGone") |

Pickup page plan from that pattern:

- `pages/Pickup.tsx` (LF) replaces the route: `<Route path="pickup" element={<Pickup />} />` + `import { Pickup } from '@/pages/Pickup'` (routes.tsx is CRLF, edit with the Edit tool). Open to both roles, as now.
- `app/pickupView.ts` (parity, LF): `resultTone(result)`, `resultText(row, t, language)` (builds "not authorised · permission ended 30 Jun 2026"), `matchesFilter`, `summaryTotals`, `dayRange(role, date)`. All sentences built here from codes.
- `components/pickup/PickupPanel.tsx` (the detail: both faces' names, result, why, unknown-adult picture with "kept until {date}", the check buttons for a teacher: "That is {adult}" / "Not who it was", who checked and when) via `DetailPanel` (`components/v2/DetailPanel.tsx`, portals into the shell slot).
- Table, not cards: copy the People table classes (`v2p-cols`, `v2p-row`, `v2p-head`) or the zones `zlog` classes; columns per design: Time, Child, Adult, Relation, Family, match, Clip. Each row is a `<button>` (so the bell link can scroll to it and open it), `ref={row.id === linked.id ? linked.ref : undefined}`.
- Controls (design): Manager: segmented Pickups / Morning arrivals (`Segmented` from `components/v2/Segmented.tsx`), a date input, primary "Export CSV"; Teacher: chip "Teachers see today only." (`zn__readonly` look; copy `v2.rooms.readOnly` use at Rooms l.113) and **no date control, and the request itself carries no other date** (N3-FR-006: the server must refuse another date for a Teacher; the console only hides the control). Family filter and search "Find an adult or family".
- Six tiles (`StatTiles` + `StatTile`): pickups, arrivals?, authorised, not authorised (red), unknown adults (red), need a check (amber). Pass `—` when the engine cannot say. Exact six are in design D 1205-1410, which is **not in this worktree** (section 7).
- States to copy from Rooms: down (`roomsError !== null` -> dashes, "VisionGuard isn’t answering"), loading skeleton, `notRunning` (no camera with feature `pickup`: `board.entries.some((e) => (e.features as string[]).includes('pickup'))`) with Manager button to System health (`pathFor('system')`), empty ("No pickups recorded on this day."), `linkedGone`.
- Early banner (design): "Pickup window starts at 13:30. Earlier arrivals are still listed." and the door-hours line "matched at the pickup door 13:30–16:30 and at the main entrance 07:30–09:00": **these hours are invented by the design**. Do not hard-code them. Either the engine sends the real window (a setting) or the lines are left out (rule 4, rule 5).
- Live strip "Pickup door · live" with camera tiles: reuse `LiveStrip` (`components/v2/LiveStrip.tsx`, used by Home) or `components/cameras/BoardTile`; only for cameras with feature `pickup`, `detections` as the pickup overlay allows (rule 3).
- Parent-message line on each row and in the panel (acceptance 5): read `parentMessage` from the row; `notConnected` renders "Parent messages are not connected yet" (copy `v2.settings.waStatus` tone). Nothing may say a message was sent unless the engine says `sent`.

## 5. Pickup log design facts (from `notes/placeholders.md`, EN | AR kept there)

- Header: down banner first (amber strip `v2.nursery.downBanner*`, copy Rooms), title `v2.nursery.pickup.title`, lead `v2.nursery.pickup.lead` (exist).
- Manager actions: segmented Pickups | Morning arrivals, primary "Export CSV". Teacher: chip "Teachers see today only."
- Table columns: Time, Child, Adult, Relation, Family, match (result), Clip. Footer "Showing {n} of {m} pickups today · each row is one child leaving with one adult".
- Result values and colours: authorised (green), not authorised with reason (red; acceptance 1 wording "not authorised · permission ended 30 Jun 2026"), unknown adult (red, "with the time"), not sure (amber, "waits for a teacher's check instead of claiming who it was"). Owner decision 2: a child with no adult, or with two possible adults, is `notSure`.
- Pair rule (owner decision 2): child and adult recognised at the same door camera within 10 s are a pair. The console never computes it (N3-FR-004: decided by the engine from what the door camera sees); the row only displays `why`.
- Off card: "Pickup log isn't switched on for any camera. A manager can turn it on in System health." Empty: "No pickups recorded on this day." Loading: 7 skeleton rows.
- No design wording exists for: the teacher's check dialog, the unknown-adult picture ("kept until"), the retention row, an adult's "permission ended" text outside the one sample, the not-sure explanation, "export" failure. Mark each "new" in `v2/pickup.ts` and flag to the owner (same practice as `rooms.ts`).

## 6. People page plan (smallest change)

1. `peopleView.ts` (parity): `TypeFilter = 'All' | 'Staff' | 'Adult' | 'Child'`; fix `typeLabel`, `countByType`, `filterPeople` (type match through a small `kindOf(p)` that maps wire `PersonType` to these, so only one place knows the mapping). Mobile People/Enrol use these: update mobile `pages/People.tsx` chips l.104-105 and the `p.type !== 'Visitor'` l.172, `pages/Enrol.tsx` l.285/347 in the same change, or make the phone read through the new `kindOf`.
2. `pages/People.tsx`: delete the slice-1 `filter` (l.58-59) and the not-running banner (l.130-133); default chip `'All'`; four chips each with a real count (`known ? counts : undefined`); extra columns "Role or relation" and "Team or family" (use `p.group`/`relation`/`family`); an "ending permissions" tile: adults with `validUntil` within 30 days (count computed from rows, "—" when the directory did not load); Team/Family selects can reuse `getGroups` for teams and a `family` list from the rows. The groups tab ("Teams" in the design) keeps working for staff teams only.
3. Remove sentence: `people.removeSentence` (en.ts l.839, ar.draft l.816) is correct for staff and adults. For a child add `v2.people.removeChild`: "Remove {name}? Their face data and their links to adults are deleted. This cannot be undone." Pick by type in `People.tsx` l.~233. N3-FR-002 second half (removal erases face data and links) is an engine duty: the console only words it.
4. `pages/Enrol.tsx` details card (l.382-445): replace the two-option `<select>` with Staff / Authorised adult / Child (`ENROL_TYPES` in enrolGuide: change both the list and `enrolMeta`'s ternary to one `typeWord(t, type)`); show the extra fields by type, plain `<input className="v2p-input">` like `detail`:
   - Child: family name, room (select from `getRooms()`; if none, a text field is wrong: say "No rooms yet", do not invent), no consent step.
   - Adult: relation, phone (one number; WhatsApp numbers are out until WhatsApp is connected, see placeholders.md l.78), children they may collect (multi-select over children from `getPeople`), "Valid until (optional)" (`<input type="date">`).
   - Staff: group/team as today.
   The design text "Parents' WhatsApp numbers" and "Send pickup messages for this adult" must **not** be built (WhatsApp not connected, rule 4).
5. Saved card: `v2.people.savedLead` ("{name} is enrolled and can now be recognised.") is untrue for a child until a pickup/arrival camera exists. Word it: recognised "at the pickup door and the entrance" (same sentence in `people.sub`, kept).
6. Enrol is the shared studio: the five-photo rule and `Save` gating stay unchanged. Test faces of children come from an approved public source, tests only, not shipped (owner decision 4): nothing in the console; do not add sample children to `NO_PEOPLE` or any fixture.
7. `v2.people.sub` ("Children are recognised at the entrance and the pickup door only.") is the design line and stays; it becomes true only when N3-FR-003 is enforced by the engine (children matched only on cameras marked pickup/arrival). Console cannot show that claim as fact before then.
8. Test hook: `engine/tests/test_ask.py` l.238 `"/people": ("pages/People.tsx",)`: `test_every_deep_link_is_read_by_the_page_it_points_at` reads People.tsx for the query parameters Ask links to (`query`, `group`). Keep both parameters working; a new `family`/`type` param is optional.

## 7. List: every slice-1/2 string that says pickup (or children and adults) is not running, and what to do

| # | Where | Text | Action |
|---|---|---|---|
| 1 | `i18n/v2/nursery.ts` EN `v2.nursery.pickup.notRunning` | "Pickup log isn’t running yet." | delete key (AR l.90 too) |
| 2 | `i18n/v2/nursery.ts` EN `v2.nursery.pickup.reason` | "Children are recognised at doors in a later step." | delete key (AR l.91) |
| 3 | `components/NotRunning.tsx` | `'pickup'` in type, 3 tables, `reason` line | remove (section 1c) |
| 4 | `app/routes.tsx` l.147 and comment l.143-144 | `<NotRunning page="pickup" />`, "not built yet (spec 038 slices 3-4)" | `<Pickup />`; reword comment |
| 5 | `i18n/v2/people.ts` `v2.people.notRunningTitle` and `v2.people.notRunning` (EN l.11-12, AR l.99-100 area) | "Children and authorised adults are not running yet" / "They come with the Pickup log. The staff list works now." | delete both, and the `<div className="v2p-lead" role="note">` in `People.tsx` l.130-133 |
| 6 | `pages/People.tsx` l.58 comment and filter, l.35 default, l.101-103 chips | "Slice 1 is staff only" | section 6 |
| 7 | `i18n/v2/home.ts` `v2.home.qosNeedsPickup` (EN l.184, AR l.386) | "Not running yet: needs Pickup." | delete; tiles use real numbers |
| 8 | `i18n/v2/home.ts` `v2.home.notRunning` (EN l.203, AR l.405) | "Not running yet." | delete with `NoticeCard` |
| 9 | `pages/Home.tsx` l.85, l.219-220, l.383-392 | `NoticeCard`, two `'—'` tiles | section 1d |
| 10 | `i18n/v2/settings.ts` `v2.settings.arrivesPickup` (EN l.25, AR l.83) | "Arrives with the pickup door. Not running yet." | delete; rows get `kind` |
| 11 | `components/AlertSettings.tsx` l.140-143 and `arrives` plumbing | three rows with no switch | section 1e |
| 12 | `i18n/v2/cameras.ts` `v2.cameras.notRunningYet` (EN l.81, AR l.201) | "Not running yet" | keep the key only if another caller needs it (grep says only the pickup branch in `board.ts` l.218 uses it): delete with that branch; `v2.cameras.notRunning` ("Not running") stays for a stopped subsystem |
| 13 | `components/cameras/board.ts` l.217-219 (and mobile copy) | pickup-specific "Not running yet" | section 1g |
| 14 | `engine/vg/api/live.py` l.1192-1195, l.1690-1692, l.5881-5885 | "Pickup door recognition is not running yet." and the Health row "Not running yet. Pickup door recognition is not built yet." | engine task: say the truth for each state (starting, running, stopped, no gallery, no pickup camera). `engine/tests/test_nursery_slice1.py` and `test_developer_settings.py` hold the old strings |
| 15 | `i18n/v2/health.ts` `v2.health.nCap3` "Pickup log" (EN l.84) | capability list, not a notice | keep |
| 16 | `app/useNavBadges.ts` header comment l.17-18 | "Incidents and Pickup log have no number until their slices exist" | reword (Incidents only, or add a pickup badge) |
| 17 | `specs/038-nursery-console/quickstart.md` l.29, l.32, l.33, l.37 and `data-model.md` l.44-68 | "Rooms and Pickup cards show notices", "A pickup camera reads 'Not running yet'", "Pickup log: always Not running yet (slice 3)" | doc fix when slice 3 is done |

Strings that stay and are still true after slice 3 (do not touch): `v2.settings.waStatus/waWhy/waNote` (WhatsApp not connected), `v2.cameras.roomsNote`, `v2.people.sub`, `nav.pickup.*`.

## 8. Mobile parity checklist for this slice

- Parity files to touch (and copy byte for byte): `types.ts`, `services/api.ts`, `services/wire.ts`, `app/useAttention.ts`, `app/peopleView.ts`, `app/enrolGuide.ts`, `app/pickupView.ts` (new, add to `PARITY_FILES`), `components/cameras/board.ts`, `i18n/en.ts`, `i18n/keys.ts`, `i18n/ar.draft.ts`, `i18n/v2/index.ts`, `i18n/v2/people.ts`, `i18n/v2/pickup.ts` (new, add to `PARITY_FILES`), `i18n/v2/nursery.ts`, `i18n/v2/home.ts`, `i18n/v2/settings.ts`, `i18n/v2/cameras.ts`. Not parity (web only): `pages/*`, `components/AlertSettings.tsx` is a "byte copy" per its own header but is **not** in `PARITY_FILES`; check whether `mobile/src/components/AlertSettings.tsx` exists before assuming.
- Mobile code that reads changed shapes must still compile: `mobile/src/pages/People.tsx` (TypeFilter, Visitor chip), `mobile/src/pages/Enrol.tsx` (`ENROL_TYPES`, `typeLabel`), `mobile/src/app/navigation.ts` (CRLF; no pickup entry, nothing to add).
- Gates for the console part: `cd web; npx tsc -b --force`, `cd mobile; npx tsc -b --force`, `python tools/check_parity.py`, `npm run check:format`, `npm run check:api`, then `git diff --stat` for line endings.

## 9. Problems found

1. The design file D that the notes cite (lines 1205-1410, 1556-1792) is not in the repo: `design/VisionGuard-design/.../VisionGuard-Console.dc.html` (4520 lines) and `design/Review board.../VisionGuard-Console.dc.html` (4309 lines) have no "Pickup log" at all. All design facts for Pickup and People come second-hand from `notes/placeholders.md`; the six tile names, the exact "match" cell wording and the Export CSV columns are unknown. Ask the owner for the file or accept "new" wording.
2. Enrol offers `Visitor` while People hides every `Visitor` (slice-1 gap, section 1b).
3. How an authorised adult is stored is undecided (reuse `Visitor` or add `Adult`), and adult-to-child links and a permission end date have no place in the wire, the gallery or an edit endpoint. Needs a contract (`contracts/pickup-api.md`) like `rooms-api.md` before console work.
4. The design's pickup hours (13:30-16:30, 07:30-09:00) and the "early banner" are sample values; hard-coding them breaks rule 4.
5. `useCapability('rooms')` in `Rooms.tsx` finds no engine entry (`engine/vg/api/live.py` capabilities list has `people`, `groups`, `attendance`... no `rooms`, no `pickup`), so `DataNotice` renders nothing (it returns null for a missing capability). For Pickup either add a `pickup` capability to the engine or do not call `useCapability`; the not-running state should come from the camera board as Rooms already does.
6. `AlertSettings` hides a row whose rule the engine does not list (`if (plan.kind && !rule) return null`). A forgotten engine rule removes the row silently instead of showing "not running".
7. Shared files (`peopleView.ts`, `enrolGuide.ts`, `board.ts`, `useAttention.ts`, `types.ts`, `api.ts`, `wire.ts`) are in mobile parity and mobile People/Enrol read them: one console edit that skips the mobile copy fails `check_parity.py`, one that changes a union breaks the mobile typecheck.
8. `NotRunning.tsx`: after removing `'pickup'` the `reason` variable is dead; `Home.tsx` `NoticeCard` becomes unused. Both fail `tsc -b` (noUnusedLocals) if left.
9. The "teachers see today only" rule (N3-FR-006) must be enforced by the engine on the date parameter; a console that hides the date control is not enough (rule 4 spirit, and Teachers may call the API directly). Contract line needed. Same for unknown-adult pictures: who may fetch them (Manager and Teacher, not a public URL) and deletion after the retention setting.
10. Rows 14 and 17 of section 7: engine strings and slice-1 tests (`test_nursery_slice1.py`, `test_developer_settings.py`) assert the old "not running yet" text and must change with the engine task, or the console keeps showing it.
