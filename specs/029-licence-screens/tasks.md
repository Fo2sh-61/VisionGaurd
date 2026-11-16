---
description: "Tasks for spec 029 — plan, licence and account screens"
---

# Tasks: Plan, licence and account screens

**Input**: `specs/029-licence-screens/` — spec, plan, context.md, design-values.md, contracts/
**Read `context.md` first.** Parity files are mirrored in `mobile/src` in the same change.

Stories: **US1** see the plan and activate (FR-801/802, 820-823, 840-842) · **US2** paused and never-bought features (FR-810-813) · **US3** banner and status card (FR-803, 830-833) · **US4** account menu, Ask rail, restyles (FR-850-852) · **US5** What was sent (FR-860-864)

## Phase 1: Setup
- [x] T001 [P] `web/src/i18n/v2/licence.ts`: every spec-029 string, en + ar (design-values.md), registered in `v2/index.ts`; mirror to `mobile/src/i18n/v2/` and add to `tools/check_parity.py`
- [x] T002 [P] Tokens `--gold`, `--gold-bg`, Pro `--bg`/`--panel` under `[data-plan='pro']` (light + dark) in `web/src/styles/tokens.css` + mobile mirror
- [x] T003 [P] `getLicence`, `activateLicence(key)` in `web/src/services/api.ts` + mobile mirror

## Phase 2: Foundational
- [x] T004 `web/src/app/LicenceContext.tsx` (copy SiteContext; `set`, `status`, `justActivated`; `data-plan` on `<html>`), mounted in `web/src/main.tsx` only when signed in
- [x] T005 `web/src/components/v2/ActivationDialog.tsx`: paste (spaces/line breaks kept), Activate, engine outcome in words (activated with date, unchanged, damaged, other box + serial, past date + date, does not fit + reason, no serial), Esc/outside closes

## Phase 3: US1 — see the plan, activate
- [x] T006 [US1] Sidebar chip (Free/Pro; admin → /plan) and Pro wash; avatar ring in `TopBar.tsx`
- [x] T007 [US1] `web/src/pages/Plan.tsx` + route `plan` (RequireRole admin): Free | Pro cards from `licence.features`, places bar, serial, end date, status, "Enter activation code", "Request a key" (mailto with serial/plan/site; WhatsApp/phone links); no price
- [x] T008 [US1] AskPanel and `i18n/v2/home.ts`: Premium/Limited → Pro/Free wording; allowance from the engine

## Phase 4: US2 — paused and never-bought
- [x] T009 [US2] `navigation.ts` `feature?` + Sidebar split: admin-only folded "Pro features", "Paused · licence ended" for all (mirror navigation.ts)
- [x] T010 [US2] `web/src/components/v2/LockedFeature.tsx` + `FeatureGate` in `routes.tsx` on vehicles and stations: not in plan → locked (admin) / home (IT); paused → notice + page, draw/edit disabled in `Stations.tsx`
- [x] T011 [US2] Home: hide PlatesCard unless included/unknown; AskPanel starters drop plates questions
- [x] T012 [US2] `CameraSources.tsx` Pro/Paused tags (Pro disabled); thread `overLimit` through `api.ts` `toSource`/camera mapping + `types.ts`; "Over the Free limit" note on rows and Health camera list

## Phase 5: US3 — banner and status
- [x] T013 [US3] `web/src/components/LicenceBanner.tsx` in `AppShell.tsx`: levels, most severe, "N more", engine dates/days only, IT wording without buttons, success banner once
- [x] T014 [US3] Sidebar status button: paused > attention (alerts, cameras offline, licence ending) > calm

## Phase 6: US4 — account menu, Ask rail, restyles
- [x] T015 [US4] Rebuild `UserMenu` (email, Settings Ctrl+,, Language submenu, Help, plan row admin, Learn more submenu with "VisionGuard · S/N", Log out); remove Health, Accounts, theme rows; Accounts into SYSTEM nav (admin)
- [x] T016 [US4] Ask rail 76 px + fold button, remembered in localStorage (try/catch) — `AskPanel.tsx`, `ask.css`
- [x] T017 [US4] Restyles: page width/title tokens, top-bar date/camera colours, status card size (`shell.css`, `app.css` — check parity list)

## Phase 7: US5 — What was sent
- [x] T018 [US5] Tests first `engine/tests/test_delivery_history.py`: paging + totals + filters; delete/clear/restore admin-only; audit before; queued never cleared; ledger still sees hidden rows (no re-send); purge after retention; secret scan; required routes; LiveStore overrides
- [x] T019 [US5] Engine: `alerts/store.py` deleted_at + ALTER + page/totals/hide/restore/purge; `schemas.py`, `live.py`, `store.py` (Protocol + MockStore on the demo list), `app.py` routes; `wire.ts` + `api.ts` (+ mirrors)
- [x] T020 [US5] Toast action (Undo, 8 s) in `ToastContext.tsx` + `ui.tsx`
- [x] T021 [US5] `web/src/pages/SentLog.tsx` + route `settings/sent`: day groups (site calendar), outcome/recipient filters with engine counts, "Show 20 more · N left", select/delete, clear with confirm, Undo; courier's words kept; keep-days from the engine
- [x] T022 [US5] `AlertSettings.tsx` card: latest 5 of N, admin row trash, "View full history"; shared `DeliveryRowView`

## Phase 8: Polish
- [x] T023 Full checks: `python -m pytest engine`, pyflakes, `python tools/check_parity.py`, `cd web; npx.cmd tsc -b --force`, `git diff --stat` line endings
- [x] T024 By eye on the clip with `-DevSignIn admin` and `it` (quickstart.md), light/dark, Arabic, 768 px height
- [x] T025 `STATUS.md` licence row: screens built

## Dependencies
Setup → Foundational → US1 → (US2, US3, US4 in any order; all touch Sidebar/TopBar, so one at a time) → US5 (independent of the licence; can run any time after Setup) → Polish.
