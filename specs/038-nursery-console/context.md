# Implementation context: Nursery console, Slice 1

> **Superseded 14 Dec (plan.md D4, tasks.md T031):** every `ask_shown` / `askShown` mention below is out. Ask is switched only from the developer app; the console reads `Licence.askOn`.

**Written by `/speckit-plan` on 2026-12-14, against commit `38e3f73` (branch `038-nursery-console`, worktree `E:\VG-nursery`).**

Read this first. Then read the matching file in `notes/`: shell, home, danger, staffatt, cameras, health, settings, engine, placeholders. Each holds the design's exact EN/AR strings with design line numbers. Open source files at the anchors only.

> This is a snapshot. Where the code disagrees, the code wins. Search for the symbol; don't trust line numbers.

## 1. Anchors

### Engine (`engine/vg/`)

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `auth/deps.py` (LF) | `PUBLIC_PATHS`, `ADMIN_PREFIXES`, `requires_admin` | `PUBLIC_PATHS = {/healthz, /auth/login, /auth/register, /auth/website}`. `ADMIN_PREFIXES = /enrolment /sources /users /attendance /groups /people /track /tracking /remote`. `ADMIN_WRITE_PREFIXES = /cameras /zones /stations /vehicles /settings /licence`. Role compared only as literal `"admin"` | Drop `/auth/register`. Add `/system/health`, `/audit`, `/settings/alerts`, `/path`, `/count` to `ADMIN_PREFIXES`. Not `/system/capabilities`, not `/settings/school` |
| `auth/store.py` (LF) | `SELF_SIGNUP_ROLE`, `create_user(email,name,role,password)` | `ROLES=("admin","it")`. No CHECK constraint on `app_user.role` | Remove `SELF_SIGNUP_ROLE` once unused. `create_user` reused by `POST /users` |
| `api/app.py` (CRLF) | `def register(`, `_SignupThrottle`, `_signups` | ~l.2833. Public. Refuses relay requests. Creates role `"it"` | Delete handler and throttle. Add `POST /users` next to `GET /users` / `PATCH /users/{id}` (path `/users` is already admin-only) |
| `api/app.py` | `/attendance` routes (~3747) | `GET /attendance(mode, subject, date)`, `POST /attendance/excused` (`AdminUser`, `ExcuseRequest`), `GET /attendance/week`, `GET /attendance/export` | Add optional `type` to GET and export. Add `GET /attendance/timesheet`. Excuse passes `reason` |
| `api/app.py` | `/ask` endpoints | `POST /ask`, `/ask/chats*`, `/ask/refresh`, `/ask/usage`, `/ask/clips*` | One check at the top of each: `askShown` false → `SubsystemUnavailable("Ask is switched off by a manager.")` |
| `api/live.py` (CRLF) | `def attendance(` (~5903), `_register`, `_everyone_register`, `_attendance_record`, `excuse()` (~6020), `week()` (~6061) | Records carry `person.type`, `seen_at`, `last_seen_at`, `status`, `minutes_late`. Past days cached in `_past_registers`, cleared by `_forget_day`. `excuse` calls `_log(actor,"attendance.excuse",name,on)` BEFORE `ledger.excuse` | Filter by type and recount. Timesheet loops working days (`hours_on(d)`) through `_register`, never raw SQL. Reason goes into the audit detail |
| `api/live.py` | `school_profile()`, `save_site_settings()`, `_site_name()` | Save audits first, then `site_store.save` | Carry `ask_shown` |
| `api/live.py` | `WALL_FEATURES`, `_wall_features`, `_wall_readings`, `_apply_features` (~1109) | counting → people worker, intrusion → zones worker, attendance → recogniser. Names without a worker are ignored | Add `pickup` with `FeatureNote(running=False, reason=…)` and an `unavailable` reading |
| `api/live.py` | `def health(` / pipeline rows | Rows: ingest, face, person, clock, licence, knife?, plates, stations, bag, alert sending, workers | Add Danger areas, Staff attendance, Rooms and Pickup log ("Not running yet"). Drop plates and stations |
| `api/live.py` | `def attention(` (~3935) | Builds weapon, intrusion, vehicles, camera, attendance, station and system items | Leave the engine as it is. The console maps any office kind it no longer shows to nothing (see trap 6) |
| `api/schemas.py` (CRLF) | `class Role` (~90), `ExcuseRequest`, `SchoolProfile`, `SiteSettingsUpdate`, `WallFeature` (~314), `RegisterRequest` | Wire types subclass `Wire` (camelCase out, `extra="forbid"`) | Add `UserCreate`, `TimesheetDay`, `TimesheetPerson`, `Timesheet`, `reason`, `ask_shown`, `pickup`. Delete `RegisterRequest` |
| `api/store.py` (CRLF) | `MockStore.save_site_settings` (~1483), Protocol (~163), `ask()` (~2006) | `ask` refuses a non-admin through `requires_admin("GET", query.reads)` | Mock versions of each new method: timesheet empty or `SubsystemUnavailable`, `create_user` in memory |
| `settings_store.py` (LF) | `KEYS`, `checked_changes` | key/value table `site_setting`. `quiet_on` shows how a boolean is normalised | Add `ask_shown` (default `"1"`) |
| `config.py` (CRLF) | `FEATURES` frozenset | An unknown name is refused at load and by camera create/patch | Add `"pickup"` |
| `licence/state.py` | `FREE_FEATURES` / feature list | A name missing here reads "not in plan" | Add `pickup` |
| `api/developer.py` | `ROLES` (l.51-70, 15 rows) | `test_the_role_table_matches_what_the_server_enforces` checks each row against `requires_admin` and asserts `len == 15` | Re-word the affected rows and keep the count and the test in step |

### Console (`web/src/`; mirror the shared files to `mobile/src/` byte-for-byte)

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `app/navigation.ts` (CRLF) | `NAV`, `navSectionsFor`, `homeTools`, `PAGE_OF`, `UNLISTED` | main = attendance(admin), people(admin), counting, vehicles, intrusion, stations, cameras. system = system, users(admin), settings | Nursery order (shell note §1.2). New ids `rooms incidents pickup insights`. `role:'admin'` on attendance, people, insights, system. `users` out of NAV. **Remove from `PARITY_FILES`** |
| `types.ts` (CRLF) | `ToolId` (~665), `Role` (l.7), `RegisterRow` | `keys.ts` requires `nav.<id>.label` and `.blurb` for every id | **Add** the new ids only, never remove. Add `type` to `RegisterRow`. Add the Timesheet types |
| `app/routes.tsx` | `AppRoutes`, `RequireRole`, `PersonHistoryRedirect`, `GroupRedirect` | catch-all `*` → `/` | Delete counting, stations, vehicles and the two redirects. Add 4 NotRunning routes. Wrap `system` in `RequireRole admin` |
| `components/Sidebar.tsx` | `Sidebar` | plan chip, Pro/Paused groups, `getSystemHealth` every 30 s for everyone, status card | Remove chip, groups and health polling. Nursery wording on the status card (keep the three-part "calm" rule) |
| `components/TopBar.tsx` | `TopBar`, `UserMenu` | role text `v2.shell.roleAdmin` / `role.it`. Cameras-up links to `/system` | Manager/Teacher words. Teacher's cameras-up is not a link. Menu adds System health and Accounts (Manager) |
| `pages/Login.tsx` (+ mobile copy) | `mode`, `register(` | sign-in and sign-up tabs | Sign-in only |
| `app/useNavBadges.ts` | badge sources | attendance (admin), gate alerts, zones in-now, absent stations | Keep attendance (staff, `type=Staff`) and zones only. **Remove from `PARITY_FILES`** |
| `pages/Home.tsx` (CRLF) | `Home`, `AttendanceCard`, `PopulationCard`, `PlatesCard`, `CameraStrip`, `Attention` | order: cards, cameras, attention. Ask is a portal | Order: down banner, greeting, KPI strip, Today across rooms (notice), cards (Staff today / Danger for Teacher / Rooms / Pickup), Live cameras, Attention. Delete Population and Plates |
| `services/homeSummary.ts` (LF, parity) | `getAttendanceToday` | `/attendance?mode=group&subject=Everyone`; drops `excused` | Add `excused` and `type=Staff`. Leave the office loaders, which mobile uses |
| `pages/Intrusion.tsx` | `Intrusion`, `startEdit`, `StatTiles`, `DetailPanel` | about 90% of the design already. `role==='admin'` gates. Editor via early return | Wording, Teacher read-only (guard `startEdit`), wall button, acknowledge newest open scene, "inside since" from the newest open breach |
| `app/zonesView.ts` | `statusText`, `scheduleText` | `outsideWorking` → "Outside working hours · a to b" | "After closing · {to}–{from}", "Watching from {from}" |
| `pages/Attendance.tsx` | `Attendance`, `markExcused` | one day, `getRegister`, group select, `LiveStrip filter="attendance"` | Staff wording, team = group, excuse reason form, period switch → `Timesheet` |
| `pages/Cameras.tsx`, `components/cameras/board.ts` | `FILTERS`, `inFilter`, `tileFeature`, `parseFilter` | `FILTERS = all, attendance, counting, vehicles, intrusion, stations, offline` | `all rooms danger pickup staff offline` + `kindOf`. Old `?filter=` falls back to `all` |
| `components/CameraSources.tsx` (CRLF) | `FEATURES` (~144-160), watchFor block (~1305) | 5 office features | Four nursery switches in design order |
| `pages/SystemHealth.tsx`, `pages/Users.tsx`, `app/accountsView.ts` | `CAPS`, role labels | last-admin guard already in the engine | The design's 9 capability rows, amber last-Manager strip, Add account form |
| `pages/Settings.tsx`, `components/AlertSettings.tsx` | `TABS`, `rows`, `commit()` / `done()` | tabs general/cameras/ai/alerts/look | One column of cards, design order. Teacher sees Appearance only. WhatsApp, Reports and Privacy log cards are notices. Ask switch (Manager) |
| `components/NotRunning.tsx` (new), `i18n/v2/nursery.ts` (new) | — | — | One page: `PageHead` + centred card (placeholders note) |

## 2. Copy, don't invent

- Store test with real data → copy the `store` fixture in `engine/tests/test_groups.py`. Close the gallery before the tempdir.
- Authorised clients → `authed(app, role=...)`. For the Teacher, use the `it_client` fixture in `test_authorisation.py`.
- Audit-before-write → `LiveStore.excuse` and `save_site_settings`.
- Boolean site key → `quiet_on` in `settings_store.checked_changes`.
- 503 with a reason → raise `SubsystemUnavailable` (`api/store.py`).
- Not-running card look → the design's Rooms "not running" card (placeholders note), drawn with `PageHead`.
- Date and time on the wire → `_instant(when, clock)`. Never build an `Instant` by hand.

## 3. Traps

1. **CRLF**: `api/*.py`, `config.py`, `types.ts`, `navigation.ts`, `i18n/en.ts`, `keys.ts`, `Home.tsx`, `AskPanel.tsx`, `useAttention.ts`, `CameraSources.tsx` and `wire.ts` are CRLF. `api.ts` is **LF** in this worktree, unlike what AGENTS.md says. Check `b"\r\n" in bytes` before any script edit; `git diff --stat` catches a whole-file rewrite.
2. **Parity**: every file in `PARITY_FILES` must be byte-identical in `mobile/src`. Edit only by adding, then copy the file across. Never remove a `ToolId`, an i18n key or an `api.ts` export, because mobile pages use them.
3. **`test_ask.py::test_every_deep_link_is_read_by_the_page_it_points_at`** opens `pages/Counting.tsx`, `VehicleGate.tsx`, `Attendance.tsx`, `People.tsx` and `components/VehicleMovements.tsx` by name. Update its `reads` and the Ask `QUERIES` that route to `/counting` or `/vehicles` in the same change as the deletion.
4. **`test_api.py`** needs one endpoint per `api.ts` function. Don't delete `api.ts` functions. Do add a function for each new endpoint, plus an entry in `web/scripts/check-api.ts`.
5. **Tests that pin the old rules** change in the same commit:
   - `test_authorisation.py`: `test_it_support_can_still_read` (drop `/system/health`), `test_only_the_four_agreed_paths_are_public` (now three), `test_reading_the_settings_is_open_to_any_signed_in_user`.
   - `test_registration.py`: delete it.
   - `test_developer_access.py` (role table).
   - Also check `test_alerts_api.py`, `test_delivery_history.py`, `test_settings_pacing.py`, `test_shell_v2.py` and `test_licence_gating.py` for Teacher reads of the paths that are now Manager only.
6. `useAttention.ts` `TARGET` maps `vehicles` and `station` to deleted ids, and `pathFor` would quietly return `/`. Map them to no link. The engine may still send them from old cameras, so don't crash on them.
7. **Every role calls `getSystemHealth`**: `Sidebar`, `TopBar`, `AiAnalysis` and `Settings`. After D2 a Teacher gets 403 from it, so gate each call on the Manager role.
8. A Teacher's Home must not call `/attendance`, `/system/health` or `/settings/alerts`.
9. `CameraFrame live` also polls recognition boxes that carry names. Any page a Teacher can see that must stay nameless passes `detections={false}`. `overlayFor(.., admin)` already does this on the board.
10. Office feature names are typed into `board.ts`, `LiveStrip.tsx`, `CameraSources.tsx`, `AreaEditor.tsx`, `AlertSettings.tsx`, `healthView.ts` (`PERSON_PASS`), `devconsole/sections/PlanFeatures.tsx` and `AskPanel.tsx` (`runs('vehicles')`). Change those before deleting pages.
11. `PAGE_OF` mirrors the developer console's page names. Leave the developer console as it is; just drop the deleted ids from `PAGE_OF`.
12. `Settings.tsx` imports `CameraSources` and `AiAnalysis`, and Home, Cameras and Health link to `settings?tab=cameras&source=`. Keep the camera sources editor reachable, from System health "Camera sources" or Cameras, before removing the tab.
13. Dev deep links hit the proxy and return JSON. Test by loading `/` and clicking through.
14. The main checkout has another session's uncommitted recordings work in `Cameras.tsx`, `RecordControl.tsx`, `i18n/v2/cameras.ts`, `wire.ts` and `api.ts`. Expect conflicts there when merging, so keep edits in those files small.
15. `keys.ts` is strict: a missing English key fails tsc. `ar.draft.ts` is `Partial`, so add Arabic alongside every new key.

## 4. Baseline

At `38e3f73` in `E:\VG-nursery`:
- `python -m pytest engine` → **3524 passed, 14 skipped** (9 min 44 s).
- `npx tsc -b --force` (web) → clean.
- `pyflakes` → clean.

Expected after slice 1: 3524 − (the tests in `test_registration.py`) + the new tests in `engine/tests/test_nursery_slice1.py`. State the arithmetic in the report.

## 5. Still unknown (check in code)

- Whether `/auth/website` still creates local accounts through `_website_account` with the owner's role (it should; leave it as it is).
- Whether `ReportStatus` in `AlertSettings.tsx` is the old noon report. If so, it is hidden in the nursery console.
- Whether the `/breaches` window supports 30 days. This only matters if the Danger history block is built; slice 1 draws the 7-day block only.
- The exact name of the console's acknowledge call (`acknowledgeAttention` in `api.ts` versus `useAttention().acknowledge`). Reuse whichever Home uses.
