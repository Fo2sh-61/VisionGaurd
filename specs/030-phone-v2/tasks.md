# Tasks: Phone v2 — slice 1

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [context.md](context.md)
**Tests**: no new engine tests (no engine change). Gates: both `tsc`, parity, pytest count, by-eye check.
Stories: US1 shell + licence, US2 Ask, US3 Home/Tools/More/bell/sign-in. Paths are under `mobile/src` unless named.

## Phase 1: Setup

- [x] T001 Add launch configs `phone-design` and `clip-mobile-it` in `.claude/launch.json` (git-excluded; done)
- [x] T002 Add Noto Sans Arabic to the font link in `mobile/index.html`, as `web/index.html`

## Phase 2: Foundational (shared logic, both apps)

- [x] T003 Create `web/src/app/licenceWords.ts` (banner notes, plan status, key outcome words, request-key links, locked-feature table, sales contacts) and make `web/src/components/LicenceBanner.tsx`, `web/src/pages/Plan.tsx`, `web/src/components/v2/ActivationDialog.tsx`, `web/src/components/v2/LockedFeature.tsx` import it
- [x] T004 Create `web/src/app/askWords.ts` (wordAnswer, Worded, brief/starter rules, meter share, upsell/unreachable words, useClip) and make `web/src/components/v2/AskPanel.tsx` import it
- [x] T005 Create `web/src/app/siteLinks.ts` (SITE, LEARN, Arabic path rule) and make `web/src/components/TopBar.tsx` import it
- [x] T006 Create `web/src/i18n/v2/phone.ts` (design's phone-only words, EN + AR) and register it in `web/src/i18n/v2/index.ts`
- [x] T007 Copy byte-for-byte to `mobile/src`: `app/LicenceContext.tsx`, `app/licenceWords.ts`, `app/askChat.ts`, `app/askWords.ts`, `app/siteLinks.ts`, `app/ToastContext.tsx`, `app/useNavBadges.ts`, `app/useCameraBoard.ts`, `services/navBadges.ts`, `services/homeSummary.ts`, `components/cameras/board.ts`, `i18n/v2/phone.ts`, `i18n/v2/index.ts`
- [x] T008 Add every file of T007 plus `i18n/v2/licence.ts`, `menu.ts`, `sent.ts` to `PARITY_FILES` in `tools/check_parity.py`
- [x] T009 Add a phone `Toast` to `mobile/src/components/ui.tsx` (same props as web's) and its CSS
- [x] T010 Mount `LicenceProvider` and `ToastProvider` in `mobile/src/main.tsx`
- [x] T011 Create `mobile/src/styles/v2.css` (orb, chip, banner, sheet, rows, landscape block, RTL rules) and import it in `mobile/src/main.tsx`
- [x] T012 Gate: `cd web; npx.cmd tsc -b --force`, `cd mobile; npx.cmd tsc -b --force`, `python tools/check_parity.py`

## Phase 3: US1 — shell and licence (P14-FR-901..910)

**Independent test**: admin and IT on `clip-mobile` see the chip, banner, five/four tabs and Plan page as the console says for the same licence.

- [x] T013 [US1] Top bar: plan chip, camera line as a button to `/system`, Ask orb, in `mobile/src/components/TopBar.tsx`
- [x] T014 [P] [US1] Banner drawing of the shared notes in `mobile/src/components/LicenceBanner.tsx`
- [x] T015 [US1] Shell: banner slot, tab bar hidden on `/ask`, design tab pill, Ask header variant in `mobile/src/app/AppShell.tsx` and `mobile/src/components/ScreenHeader.tsx`
- [x] T016 [US1] Screens `/ask`, `/plan`; `/stations` in tool paths, in `mobile/src/app/tabs.ts`
- [x] T017 [P] [US1] Key sheet on `Sheet.tsx` in `mobile/src/components/ActivationSheet.tsx`
- [x] T018 [P] [US1] `FeatureGate` + `RequestKey` (phone drawing) in `mobile/src/components/LockedFeature.tsx`
- [x] T019 [US1] Plan page in `mobile/src/pages/Plan.tsx`
- [x] T020 [US1] Routes `ask`, `plan` (admin), `FeatureGate` on `vehicles` and `stations` in `mobile/src/app/routes.tsx`

## Phase 4: US2 — Ask (P14-FR-920..926)

**Independent test**: a question from Home's card gets the engine's answer, a clip plays, New chat clears, Back returns to Home.

- [x] T021 [US2] Full-screen chat page (hero, brief, starters, messages, clips, typing, meter, out card, input) in `mobile/src/pages/Ask.tsx`
- [x] T022 [US2] Header New chat + plan badge wired from the chat state in `mobile/src/app/AppShell.tsx`

## Phase 5: US3 — Home, Tools, More, bell, sign-in (P14-FR-930..937, -910)

**Independent test**: each screen side by side with the design shows the same sections in the same order with real data.

- [x] T023 [US3] Home in design order (greeting, strip, Ask card, tiles, attention) in `mobile/src/pages/Home.tsx`
- [x] T024 [P] [US3] Tools rows with badge / Pro / Paused / chevron + capability notice in `mobile/src/pages/Tools.tsx`
- [x] T025 [P] [US3] More: card with email + chip, Plan row, system rows, appearance, help + learn, sign out, serial in `mobile/src/pages/More.tsx`
- [x] T026 [P] [US3] Bell screen: design cards, alerts only in `mobile/src/pages/Alerts.tsx`
- [x] T027 [P] [US3] Remove the language picker from `mobile/src/pages/Login.tsx`
- [x] T028 [US3] Remove `useTodayFigures` and old Home/More CSS once nothing reads them (`mobile/src/app/useTodayFigures.ts`, `mobile/src/styles/app.css`)

## Phase 6: Polish

- [x] T029 By-eye pass vs the design: admin/IT, light/dark, EN/AR, portrait/landscape (`clip-mobile`, `clip-mobile-it`, `phone-design`)
- [x] T030 Gates: pytest (no new failures), both `tsc`, parity (+ `--no-fixtures`), `python -m pyflakes engine/vg engine/tools engine/tests`
- [x] T031 Update `STATUS.md` (phone v2 slice 1) and the slice-1 lines of `context.md`
- [x] T031a Review workflow (4 angles, each finding refuted or confirmed): 9 confirmed and fixed - chat cleared on sign-out (both apps), camera line 'none' state, strip stale state, Pro card first, console overlay rule, page/top-bar padding, row heights, AskPanel CRLF restored
- [x] T032 Ask Mohamed to check by eye; commit slice 1 only when he says so (committed 81a7a28 with the slice-2 groundwork and the licence change, 17 Nov)

## Slices 2–4 (detailed at each slice's start)

- [x] T040 Slice 2: owner questions (17 Nov), maps by 5 readers, build by 4 agents, review + skeptics, 6 fixes, quick check on the owner's engine; commit when Mohamed says
- [x] T060 Slice 3: Cameras, wall, one camera, Health, Settings, Accounts, What was sent built (17 Nov); type checks, parity and by-eye check (390x844, 844x390, English) done; 8 fixes from the check; commit when Mohamed says
- [ ] T061 Slice 3 leftovers: console AlertSettings and DeliveryRowView still keep their own copies of rules now in `app/sentView.ts`; the one-camera page keeps asking a no-signal camera for a picture while open; Camera sources shows switched-off cameras as Offline; Bag detection (deferred) reads Needs attention; Arabic not checked by eye
- [x] T080 Slice 4: owner questions (17 Nov: enlarge button, full-screen editor, old pages removed, shared camera picture)
- [x] T081 Slice 4: shared camera picture (CameraFrame, DetectBoxes, PlateGlow, smoothBoxes, ZoneScene, AreaPicture) in both apps
- [x] T082 Slice 4: Car plates, Restricted zones, Work stations and the full-screen editor on the phone; old pages removed, links forwarded
- [x] T083 Slice 4: review (12 fixes), gates, by-eye check (English, upright and sideways; save/delete/import and Arabic not by eye); commit when Mohamed says

## Dependencies

Phase 2 blocks everything. US1 before US2 (Ask needs the shell header). US3's Home needs US2's Ask route only for the card's link. T024–T027 can run side by side.
