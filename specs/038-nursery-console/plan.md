# Implementation Plan: Nursery console — Slice 1 (the frame)

**Branch**: `038-nursery-console` (worktree `E:\VG-nursery`) | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Scope**: N1-FR-001..010 and N0-FR-001..003 only. Slices 2–5 get their own plan.

## Summary

The console becomes nursery-only. The office pages are taken out of the console, Teacher replaces IT, and open sign-up closes. Home, Danger areas, Staff attendance, Cameras, System health and Settings are reworded and restyled to the design. Rooms, Incidents, Pickup log and Insights open with a plain "not running yet" page.

Approach: **reuse what exists and change the words**. Most of it already works:
- Danger areas is `Intrusion.tsx`.
- Staff attendance is `Attendance.tsx`.
- Accounts is `Users.tsx`.

The engine gets five small changes:
- tighter Teacher paths;
- sign-up closed, plus `POST /users`;
- a staff-only filter, a timesheet and an excuse reason on `/attendance`;
- Ask on/off read from the developer app's existing switch and sent to the console;
- a `pickup` camera feature that honestly says it isn't running yet.

No engine endpoint is deleted. The phone app still uses them.

## Technical Context

- **Language/Version**: Python 3.11 (engine, FastAPI) · TypeScript/React 18 + Vite (console).
- **Primary Dependencies**: no new dependencies.
- **Storage**: the existing SQLite. Ask on/off is the developer store's existing `feature_modes["ask"]`, so nothing new is stored. Roles keep their stored values `admin` / `it`.
- **Testing**:
  - `python -m pytest engine`. The count may drop only by `test_registration.py`, which is deleted on purpose, and that drop must be stated.
  - `npx tsc -b --force` in `web` and in `mobile`.
  - `python -m pyflakes engine/vg engine/tools engine/tests`.
  - `python tools/check_parity.py`.
- **Target Platform**: Windows PC first (Mohamed's by-eye check). Then the Jetson (Ubuntu), over SSH with a backup.
- **Project Type**: web service + web console. The phone app (`mobile/`) is NOT redesigned in this slice; it must keep building.
- **Performance Goals**: no new polling. The timesheet is fetched once per open and never polled.
- **Constraints**:
  - AGENTS rules 1–11.
  - No sample data.
  - EN + AR, light and dark.
  - Mixed line endings: edit CRLF files by bytes.
- **Scale/Scope**: about 12 console pages touched, about 8 engine files, about 15 test files adjusted.

## Decisions (smallest mechanism per requirement)

| # | Decision | Why |
|---|---|---|
| D1 | Roles stay `admin` / `it` in storage and on the wire. Only the words shown change, to Manager / Teacher. | The value is in the cloud check constraint, issued tokens, the developer console, the phone app and the box's database. Renaming it locks people out and nobody gains anything. |
| D2 | Teacher limits are set **by path** in `auth/deps.py`. Add `/system/health`, `/audit`, `/settings/alerts`, `/path` and `/count` to `ADMIN_PREFIXES`. `/attention` (acknowledge), reads of `/zones` and `/breaches`, `/cameras`, `/site`, `/settings/school` and `/system/capabilities` stay open to a Teacher. | This is the project's one enforcement point. The Ask refusals follow automatically. |
| D3 | Remove `/auth/register` from `PUBLIC_PATHS` and delete the handler. Add `POST /users` for Managers only, writing the audit entry before the account. The first Manager still comes from `engine/tools/create_user.py` or the website. | N1-FR-003. One endpoint and one small form on Accounts. |
| D4 | Ask on/off is the developer app's existing switch (`feature_modes["ask"]`, set by `POST /developer/apply`, signed, owner's PC only). The engine already refuses `/ask` when it is off. New: `Licence.askOn: bool` on `GET /licence`, so the console hides every Ask entry point. There is no site setting and no Manager switch. | Owner decision, 14 Dec: "Ask is controlled by me only from the developer app, not from VG." Reuses the switch and the refusal that already exist. |
| D5 | `GET /attendance` and `/attendance/export` take `type=Staff`. `GET /attendance/timesheet` is new. `ExcuseRequest.reason` is optional and goes into the audit detail. | N1-FR-006. The counts are worked out again from staff only (rule 5). Hours are labelled "first to last seen", never "worked". |
| D6 | `pickup` joins the engine `FEATURES`, `WallFeature` and the licence feature list, but has **no worker**. The camera tile reads "Not running yet". | N1-FR-007. The fourth camera switch can be saved, and nothing pretends to run. |
| D7 | A camera's "kind" is worked out from its features in one pure function (`kindOf`). There is no new field. | The camera chips and pills. |
| D8 | **Parity**: shared files change **only by adding** and are copied byte-for-byte to `mobile/src`. That covers i18n, `types.ts`, `api.ts`, `wire.ts`, `homeSummary.ts`, `useAttention.ts` and `useAlertFeed.ts`. `app/navigation.ts` and `app/useNavBadges.ts` leave `PARITY_FILES`, with the comment "console is nursery-only; phone nursery spec pending". | The phone keeps building and keeps its office pages until its own spec. Changed wording such as "Restricted zones" → "Danger areas" reaches the phone too, which fits the nursery product. |
| D9 | Delete the console's office pages and their components: Counting, VehicleGate, Stations, the Vehicle*/plates components, `populationView`, `stationsView`, and the redirects. `Attendance.tsx` and `People.tsx` are kept and reworded. Weapons, Lost items and Track stay as they are (parked, not listed). | N1-FR-001 and the owner's "delete them". |
| D10 | Search box, evacuation button, bell footer and "Today's report" are **absent**, not drawn dead. | Rule 4. They arrive in slices 4–5. |
| D11 | One shared `NotRunning` page serves Rooms, Incidents, Pickup log and Insights, with wording in the new `i18n/v2/nursery.ts`. | N1-FR-010. |
| D12 | The licence chip and the "Pro features" / "Paused" sidebar groups are removed from the sidebar. The licence stays reachable from the user menu → Plan. | The design has no chip. The licence (spec 028) still works. |

### Defaults taken: owner may overturn after the by-eye check

1. **Teacher nav has no Incidents.** The design shows it, the spec does not. It is "not running yet" in this slice either way.
2. **A Teacher cannot pause a danger area.** Manager only, as the design's "Only a manager can edit danger areas" says.
3. **On a Teacher's Home, "Staff on time" shows "—" and "Manager only".** It never calls `/attendance`.
4. **Two shared files leave the phone parity check** (D8).

## Constitution Check

| Rule | How slice 1 keeps it |
|---|---|
| 1 Face names, clothing only "same body" | No new identity logic. A Teacher keeps getting no names (`overlayFor(.., admin)`), and Danger areas pictures stay `ZoneScene` (no names). |
| 2 Tracking never carries a name | Not touched. |
| 3 Each feature draws its own overlay | The camera kinds map to their own feature overlays, and the `pickup` overlay is empty. |
| 4 Never show anything untrue | All design samples are dropped. Unbuilt parts say "not running yet". There are no dead buttons (D10), and the WhatsApp card is "not connected yet". |
| 5 No false precision | Staff counts are staff-only. Hours are "first to last seen". Unreadable values show "—", never 0. |
| 6 Fractions, not pixels | No geometry change. |
| 7 Degradation is payload | Health stays 200. An Ask that is turned off returns 503 with a reason, as a store refusal. |
| 8 Subsystem failure shown | The new Health rows for Danger areas and Staff attendance are real. Rooms and Pickup log show "Not running yet". |
| 9 No feature needs another | The staff card needs only attendance. `pickup` has no dependency. |
| 10 Weapons wait for a human | Not touched. |
| 11 Audit before result | `POST /users` and the excuse reason write the audit entry first, through the existing `_log`. The Ask switch is logged in the developer log by `/developer/apply`. |

**Gate: PASS.** There are no violations to justify.

## Project Structure

### Documentation

```text
specs/038-nursery-console/
├── spec.md · research.md · plan.md (this) · data-model.md · quickstart.md · context.md
├── contracts/engine-api.md
├── notes/*.md            # slice-1 design facts with line numbers (read with context.md)
└── tasks.md              # next: /speckit-tasks
```

### Source code touched

```text
engine/vg/
├── auth/deps.py            # D2, D3 (LF)
├── auth/store.py           # SELF_SIGNUP_ROLE removed if unused (LF)
├── config.py               # D6 pickup in FEATURES (CRLF)
├── licence/state.py        # D6 pickup in the feature list
├── api/app.py              # D3 register out + POST /users; D5 params + timesheet (CRLF)
├── api/live.py             # D5 attendance(type), timesheet, excuse reason; D6 wall + feature note; health rows (CRLF)
├── api/store.py            # MockStore parity for every new method (CRLF)
├── api/schemas.py          # UserCreate, Timesheet*, ExcuseRequest.reason, Licence.ask_on, WallFeature (CRLF)
└── api/developer.py        # ROLES table rows follow D2
engine/tests/               # test_authorisation, test_registration (deleted), test_developer_access,
                            # test_ask (page names), test_attendance, test_camera_wall, + new test_nursery_slice1.py
web/src/
├── app/navigation.ts · routes.tsx · useNavBadges.ts · useAttention.ts · devicePrefs.ts
├── components/Sidebar.tsx · TopBar.tsx · AlertBell.tsx · CameraSources.tsx · AlertSettings.tsx
├── components/cameras/board.ts · BoardTile.tsx · CameraView.tsx · v2/LiveStrip.tsx · v2/AskPanel.tsx
├── components/NotRunning.tsx (new) · Timesheet.tsx (new)
├── pages/Home.tsx · Intrusion.tsx · Attendance.tsx · People.tsx · Cameras.tsx · SystemHealth.tsx
│   Settings.tsx · Users.tsx · Login.tsx   (+ deletions per D9)
├── services/api.ts · wire.ts · homeSummary.ts · types.ts      (add-only, mirrored to mobile)
└── i18n/en.ts · ar.draft.ts · keys.ts · v2/*.ts · v2/nursery.ts (new)   (mirrored to mobile)
mobile/src/                 # byte copies of the shared files above + Login.tsx sign-up tab removed
tools/check_parity.py       # D8
```

**Structure decision**: the existing engine plus web console layout. No new project or folder.

## Build order (slices inside the slice)

1. **Engine**: D2, D3, D4, D5 and D6, with tests. The engine is green on its own.
2. **Shared console files** (add-only), mirrored to mobile, and the parity list.
3. **Shell**: nav, sidebar, top bar, user menu, sign-in, routes, NotRunning, and the deletions.
4. **Pages**: Home → Danger areas → Staff attendance → Cameras → Health and Accounts → Settings.
5. **Checks**: pytest, tsc (web and mobile), pyflakes, parity. Then a by-eye run with `-DevSignIn admin` on a real camera and `-DevSignIn it`.
6. **Jetson**: after Mohamed's OK. Back up `web/dist` and `engine/`, deliver, restart the service, run `/healthz`.

## Complexity Tracking

There are no constitution violations.
