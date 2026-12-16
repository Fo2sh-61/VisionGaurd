---
description: "Slice 1 tasks: nursery console frame"
---

# Tasks: Nursery console, Slice 1

**Input**: `specs/038-nursery-console/`. Read `context.md` first, then the matching `notes/<area>.md` for exact EN/AR strings.

**Where**: worktree `E:\VG-nursery`, branch `038-nursery-console`. Never touch `E:\VisionGuard`.

**Story**: Slice 1 is one user story (US1, P1, four acceptance scenarios). Its tasks are grouped by area so each group can be checked on its own.

**Tests**: every engine change ships with its test (AGENTS.md). The console has no unit tests; it is checked with tsc, parity and by eye.

**Line endings**: before any scripted edit, check `b"\r\n" in bytes` (context.md trap 1), then run `git diff --stat`.

## Phase 1: Setup

- [x] T001 Junction `mobile\node_modules` → `E:\VisionGuard\mobile\node_modules` in `E:\VG-nursery\mobile` (same as web; remove later with non-recursive `[IO.Directory]::Delete`). Confirm `cd mobile; npx.cmd tsc -b --force` is clean as a baseline.

## Phase 2: Foundational (engine + shared files; blocks every page)

- [x] T002 Teacher paths: in `engine/vg/auth/deps.py`, add `/system/health`, `/audit`, `/settings/alerts`, `/path` and `/count` to `ADMIN_PREFIXES`, and remove `/auth/register` from `PUBLIC_PATHS`. Update the rows of `engine/vg/api/developer.py` `ROLES` so they still match, and keep the row count and its test in step.
- [x] T003 Close sign-up and add account creation:
  - Delete `register`, `_SignupThrottle`, `_signups` and the `SELF_SIGNUP_ROLE` use in `engine/vg/api/app.py`.
  - Delete `RegisterRequest` in `engine/vg/api/schemas.py`.
  - Add `UserCreate` and `POST /users`, which writes the `_log` audit entry first, then calls `create_user` (409 / 422 / 503).
  - Add the MockStore version in `engine/vg/api/store.py`.
  - Delete `engine/tests/test_registration.py`.
- [x] T004 Ask switch:
  - Add `ask_shown` to `KEYS` and `checked_changes` in `engine/vg/settings_store.py`.
  - Add `ask_shown` to `SchoolProfile` and `SiteSettingsUpdate` in `schemas.py`.
  - Carry it in `live.py` `school_profile` / `save_site_settings` and in the MockStore.
  - Refuse every `/ask*` endpoint in `app.py` with `SubsystemUnavailable("Ask is switched off by a manager.")` when it is off.
- [x] T005 Staff attendance in the engine:
  - Add an optional `type` to `GET /attendance` and `/attendance/export`, and work the counts out again from the filtered rows (`live.py` `attendance`).
  - Add `ExcuseRequest.reason` (200 characters or fewer) and put it in the audit detail (`excuse`).
  - Add `GET /attendance/timesheet` (31 days or fewer) with `Timesheet`, `TimesheetPerson` and `TimesheetDay` in `schemas.py`, built through `_register` for each working day. Hours are `seenHours` (first to last seen).
  - Add the MockStore versions.
- [x] T006 Pickup feature and Health rows:
  - Add `"pickup"` to `engine/vg/config.py` `FEATURES`, to `WallFeature`, to `WALL_FEATURES` / `_wall_features` and to the licence feature list in `engine/vg/licence/state.py`.
  - Make `_apply_features` give `FeatureNote(running=False, reason="Pickup door recognition is not running yet.")` and an `unavailable` wall reading.
  - In `LiveStore.health()`, add the Danger areas and Staff attendance rows (real), and Rooms and Pickup log ("Not running yet"). Drop Plate reading and Work stations.
- [x] T007 Tests for T002–T006 in the new file `engine/tests/test_nursery_slice1.py`. They cover:
  - a Teacher gets 403 on each new Manager-only path, and can still reach `/attention`, `/zones`, `/settings/school` and `/system/capabilities`;
  - `/auth/register` returns 401;
  - `POST /users` writes the audit entry before the account, refuses a Teacher, and returns 409 for a duplicate;
  - `ask_shown` survives a reload and `/ask` returns 503 when it is off;
  - `type=Staff` counts are staff-only;
  - the timesheet's hours run first to last seen, and a range over 31 days returns 422;
  - the excuse reason is in the audit;
  - a `pickup` camera saves and reads as not running;
  - the Health rows are present and Health stays 200.
  For a store with real data, copy the `store` fixture in `test_groups.py`.
- [x] T008 Fix the tests that pinned the old rules:
  - `engine/tests/test_authorisation.py`: `test_it_support_can_still_read`, `test_only_the_four_agreed_paths_are_public` and `test_reading_the_settings_is_open_to_any_signed_in_user`.
  - `test_developer_access.py`.
  - `test_camera_wall.py`.
  - Also check `test_alerts_api.py`, `test_delivery_history.py`, `test_settings_pacing.py`, `test_shell_v2.py` and `test_licence_gating.py`.
  - Then run `python -m pytest engine`: green.
- [x] T009 Shared console files, add-only:
  - `web/src/types.ts`: new `ToolId`s `rooms`, `incidents`, `pickup`, `insights`; `RegisterRow.type`; the Timesheet types.
  - `web/src/services/api.ts` and `wire.ts`: `createUser`, `getTimesheet`, the attendance `type` parameter, the excuse `reason`, `askShown` on the school profile.
  - Delete `register` from `api.ts` and from its callers (trap 4); it is the one function whose endpoint is gone.
  - `web/src/services/homeSummary.ts`: `excused` and `type=Staff`.
  - `web/scripts/check-api.ts`: the new routes.
- [x] T010 Wording, add or reword only:
  - New `web/src/i18n/v2/nursery.ts`, spread through `i18n/v2/index.ts`. It holds the nav labels and blurbs, Manager / Teacher, the NotRunning wording, the KPI and card strings, and Settings card strings, in EN and AR from the notes.
  - Reword the existing keys (`zones`, `cameras`, `attendance`, `health`, `home`, `shell`) to the design's words in `en.ts`, `ar.draft.ts` and `i18n/v2/*.ts`.
  - Never delete a key.
- [x] T011 Parity:
  - Copy every changed `PARITY_FILES` file byte-for-byte to `mobile/src/`.
  - Remove `app/navigation.ts` and `app/useNavBadges.ts` from `tools/check_parity.py` `PARITY_FILES`, with the comment "console is nursery-only; phone nursery spec pending (038)".
  - Remove the sign-up tab from `mobile/src/pages/Login.tsx`.
  - Run `python tools/check_parity.py` and `cd mobile; npx.cmd tsc -b --force`: both green.

## Phase 3: US1, Shell (nav, sign-in, office pages out)

Goal: acceptance scenarios 1, 3 and 4.

- [x] T012 [US1] `web/src/app/navigation.ts`: the nursery `NAV` from `notes/shell.md` §1.2.
  - `role:'admin'` on attendance, people, insights and system.
  - Take `users` out of NAV.
  - Remove counting, vehicles and stations from `NAV`, `homeTools` and `PAGE_OF`.
- [x] T013 [US1] `web/src/app/routes.tsx`:
  - Delete counting, stations, vehicles, `people/groups/:name`, `people/history/:name`, `PersonHistoryRedirect` and `GroupRedirect`.
  - Add `rooms`, `incidents`, `pickup` and `insights`, each rendering the new `web/src/components/NotRunning.tsx` (PageHead plus the centred card from `notes/placeholders.md`).
  - Wrap `system` in `RequireRole role="admin"`.
- [x] T014 [US1] `web/src/components/Sidebar.tsx`:
  - Remove the plan chip, the Paused and Pro groups, and the `getSystemHealth` / `getCameraSources` polling.
  - Show the nursery status card wording, keeping the three-part calm rule.
  - Badges come only from Danger areas (zones in-now) and Staff attendance (`type=Staff`), in `web/src/app/useNavBadges.ts`.
- [x] T015 [US1] `web/src/components/TopBar.tsx`:
  - Manager / Teacher role words.
  - For a Teacher, cameras-up is not a link.
  - `UserMenu` gains System health and Accounts (Manager only) and keeps Plan, language, theme and sign out.
  - No search box and no evacuation button.
  - Gate every remaining `getSystemHealth` call on the Manager role (`AiAnalysis.tsx`, `Settings.tsx`), per trap 7.
- [x] T016 [US1] `web/src/pages/Login.tsx`: sign-in only (remove `mode`, `register` and the sign-up keys' use). Leave out the design's device line.
- [x] T017 [US1] Delete the office pages and their components from `web/src`:
  - `pages/Counting.tsx`, `VehicleGate.tsx`, `Stations.tsx`;
  - `components/Vehicle*.tsx`, `PlateEditor.tsx`, `components/plates/*.tsx` (keep `plates/kit.ts`, `Plate.tsx`, `PlateGlow.tsx`);
  - `app/populationView.ts`, `app/stationsView.ts` (web copies only);
  - their css `@import`s.
  - Fix `web/src/app/useAttention.ts` so `vehicles` and `station` give no link (trap 6).
  - Fix `devicePrefs.ts` `START_PAGES`.
  - Update `engine/tests/test_ask.py` `reads` and the Ask `QUERIES` that pointed at the deleted pages (trap 3).

## Phase 4: US1, Home

- [x] T018 [US1] `web/src/pages/Home.tsx` (CRLF): put the parts in design order (`notes/home.md` §1).
  - Down banner.
  - Greeting with the nursery name, or the nursery wording when no name is set.
  - KPI strip: Staff on time is real for a Manager and reads "—" "Manager only" for a Teacher with no call; the other four read "—" "Not running yet".
  - Today across rooms: one notice.
  - Cards: Staff today (Manager, with `excused`), Danger areas (Teacher, from `getZoneCards`), and Rooms and Pickup as notices.
  - Live cameras, titled "Live cameras" through a new optional `title` prop on `components/v2/LiveStrip.tsx`.
  - Attention with nursery tags.
  - Delete `PopulationCard`, `PlatesCard` and the vehicles starters in `components/v2/AskPanel.tsx`.
  - Hide Ask entirely when `askShown` is false.

## Phase 5: US1, Danger areas (scenario 2)

- [x] T019 [US1] `web/src/pages/Intrusion.tsx` + `web/src/app/zonesView.ts` + `components/AreaEditor.tsx`:
  - Design wording, including "After closing · {to}–{from}" and "Watching from {from}".
  - The Teacher is read-only: the read-only sentence shows, and `startEdit` is guarded, so there is no Add, switch, Pause or Edit.
  - Wall button (cameras wall, danger filter).
  - "Someone inside since HH:MM" from the newest open breach.
  - Acknowledge the newest open scene through `/attention/intrusion:<sceneId>/ack`, hidden when there is nothing to acknowledge.
  - The editor offers no Push chip.
  - No sample data.

## Phase 6: US1, Staff attendance

- [x] T020 [US1] `web/src/pages/Attendance.tsx`:
  - Staff wording.
  - `type=Staff` everywhere: register, export, badge.
  - Team = group, filtered to groups that have staff.
  - The arrivals badge counts staff first seen today.
  - Excuse form with a reason.
  - Roll call hidden.
  - Period switch Today / Last week / Last month, the last two showing the new `web/src/components/Timesheet.tsx`. Its header reads "Seen hours", the footer "first to last seen", and nothing says "payroll".

## Phase 7: US1, Cameras

- [x] T021 [US1] `web/src/components/cameras/board.ts`:
  - Filters `all rooms danger pickup staff offline`, plus `kindOf(features)`.
  - `tileFeature` follows the chip.
  - Old `?filter=` values fall back to `all`.
  - Rooms tiles read "Not running yet", and pickup tiles read the engine's reason.
  - Update `BoardTile.tsx`, `CameraView.tsx` (the footer keeps only the true sentence) and `pages/Cameras.tsx` (lead, search placeholder, chips).
- [x] T022 [US1] `web/src/components/CameraSources.tsx` (CRLF): `FEATURES` = Rooms (counting), Danger areas (intrusion), Staff attendance (faces), Pickup door (faces), in the design's order. Remove vehicles, stations and the gate block.

## Phase 8: US1, System health and Accounts

- [x] T023 [US1] `web/src/pages/SystemHealth.tsx` + `app/healthView.ts`:
  - Nursery wording and the new pipeline rows.
  - A "Camera sources" link that keeps the sources editor reachable (trap 12).
  - No sample numbers.
- [x] T024 [US1] `web/src/pages/Users.tsx` + `app/accountsView.ts`:
  - Manager / Teacher labels.
  - The design's 9 capability rows, matching the real path rules.
  - Amber last-Manager strip.
  - "Add account" form calling `createUser`.

## Phase 9: US1, Settings

- [x] T025 [US1] `web/src/pages/Settings.tsx` + `components/AlertSettings.tsx`: one column of cards in the design's order (`notes/settings.md` §1), with no tabs.
  - Nursery profile: existing keys only; pickup window and ratio are left out.
  - Alerts: real rows only (Danger area entered, Camera offline); the unbuilt rows are disabled with "Arrives with Rooms / Pickup".
  - Recipients: as they are now.
  - WhatsApp: "Not connected yet" strip and explanation, with no Connect button, switch or test.
  - What was sent: no WhatsApp chip.
  - Reports and Privacy log: plain notices.
  - Appearance & language, plus the Manager-only "Show Ask VisionGuard" switch.
  - A Teacher sees Appearance & language only.
  - Move the cameras and AI tabs' content behind System health or Cameras links.

## Phase 9b: Owner decision, 14 Dec (supersedes T004 and the Ask switch in T025)

- [x] T031 Ask is controlled ONLY from the developer app (plan.md D4).
  - Remove everything T004 added: the `ask_shown` key, the `SchoolProfile` / `SiteSettingsUpdate` fields, the `/ask*` 503 gate, and its tests.
  - Remove the "Show Ask VisionGuard" switch from Settings (T025).
  - Add `ask_on` to `S.Licence` in `api/live.py` (`licence()`) and `schemas.py`; it is false only when the developer `feature_modes["ask"] == "off"`. Mirror it in `wire.ts` and `types.ts` and copy them to mobile.
  - The console hides every Ask entry point (Home Ask panel, starters, links) when `licence.askOn === false`.
  - Reword the developer app's Ask row note in `web/src/devconsole/sections/PlanFeatures.tsx`: "Off hides Ask everywhere on this box."
  - Tests: off → `askOn` false and `/ask` unavailable; plan/on → true.
  - Done 15 Dec, wider than written: the phone app hides its Ask button, Home card and page too (`askOn` in `LicenceContext`, shown only when the engine says on). Off takes effect within 30 s, no reload.

## Phase 10: Polish and checks

- [x] T026 Grep `web/src` for leftover sample strings (`Little Stars`, `Dina`, `Sara`, `15:20`, `Restricted`, `zone` in visible text, `payroll`) and for the deleted ids (`counting`, `vehicles`, `stations` in NAV and routes). Fix what you find.
- [x] T027 Run the gates and record the numbers in the report:
  - `python -m pytest engine` (state the arithmetic against 3,524 passed and 14 skipped);
  - `npx.cmd tsc -b --force` in web and in mobile;
  - `python -m pyflakes engine/vg engine/tools engine/tests`;
  - `python tools/check_parity.py`;
  - `git diff --stat`, to catch line-ending rewrites.
- [x] T028 By eye, before showing Mohamed: `.\dev.ps1 up -AllowSystemPython -DevSignIn admin` (real camera added in Settings), then `-DevSignIn it`. Walk `quickstart.md` §2 in the browser pane, in EN and AR, light and dark. Fix what you find, then hand over to Mohamed.
- [x] T029 Update `STATUS.md` (CRLF) with a short "Nursery console slice 1" entry. Commit on `038-nursery-console` only, never `main`. Remove the node_modules junctions at the end.
- [ ] T030 After Mohamed's OK only: deliver to the Jetson over SSH. Back up `engine/` and `web/dist` first, restart the service, and check `/healthz` and that the console opens. Then remind him about the GPU FP16 face engine, without starting it.

## Dependencies

- T001 → T002–T006, which can run in parallel by file: deps/developer, app register, settings, attendance, features.
- T007 and T008 come after T002–T006.
- T009 → T010 → T011.
- T012–T017 come after T011.
- T018–T025 come after T012–T017. T018–T025 touch different files and can run in parallel, except that T021 and T022 should follow T010.
- T026–T028 come after everything above. T029 comes after Mohamed's check. T030 comes after his OK.

## Parallel examples

- Engine: T002, T004, T005 and T006 together (`app.py` is shared, so merge carefully, or run them one after another for `app.py` hunks).
- Pages: T019 (Intrusion), T020 (Attendance), T021 and T022 (Cameras), and T023 and T024 (Health and Users) together, after the shell.

## Implementation strategy

- MVP = Phases 1–3. That gives the nursery nav, the Teacher limits, sign-up closed and the office pages gone, which is already showable.
- Then the pages in order Home → Danger → Staff → Cameras → Health → Settings, running the gates after each.
