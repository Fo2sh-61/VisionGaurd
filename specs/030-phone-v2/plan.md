# Implementation Plan: Phone v2

**Branch**: `console-v2-jetson` | **Date**: 16 Nov 2026 | **Spec**: [spec.md](spec.md)

## Summary

Rebuild `mobile/src` to the phone design in four slices, each checked by eye before the next.
The rule that keeps it small: **logic is shared, looks are written twice.** Anything that decides
what is true or what words say it — licence state, banner notes, key outcomes, Ask wording, Home
figures, tool badges — is lifted into a file both apps hold byte-for-byte (`tools/check_parity.py`).
The phone then only draws. No engine change is planned.

Slice 1 is planned in detail here; slices 2–4 get their detailed plan, owner questions and tasks at
the start of each slice (they reuse the same pattern and add to this file).

## Technical Context

**Language**: TypeScript 5 / React 18 (Vite), phone app `mobile/`, console `web/`
**Engine**: unchanged (FastAPI). Calls used already exist in shared `services/api.ts`.
**Tests**: `python -m pytest engine` (no new engine tests expected), `npx.cmd tsc -b --force` in
`web` and `mobile`, `python tools/check_parity.py`, by-eye check with `clip-mobile` /
`clip-mobile-it` against the design served by `phone-design`.
**Targets**: 360–430 px wide phones, portrait and landscape (≈360 px high), Arabic RTL, dark.

## Constitution Check

| Rule | How this plan keeps it |
|---|---|
| 4 never untrue | Every value from the engine; shared word builders; design mock never copied (P14-FR-992) |
| 5 no false precision | Home tiles reuse the console's `homeSummary` (no % without capacity, "added across cameras") |
| 3 own overlay | Home strip tiles draw each camera's own feature boxes, never names (console rule) |
| 6 fractions | Slice 4 editor copies the console's `AreaEditor` maths |
| 7/8 degradation | Unknown licence draws nothing; engine down says so |
| server decides | Phone hides; `/plan`, activation, drawing stay admin-only on the server |

Gate: passes. No new complexity beyond moving existing logic into shared files.

## Slice 1 — design

### Shared files (new, on the parity list, identical in both apps)

| File | What | From |
|---|---|---|
| `app/LicenceContext.tsx` | plan, status(feature), runs(feature), activated | byte copy of web |
| `app/licenceWords.ts` | banner notes, plan status text/tone, key refusal/ok text, request-a-key links, locked-feature table, sales contacts | lifted out of web `LicenceBanner`, `Plan`, `ActivationDialog`, `LockedFeature` |
| `app/askChat.ts` | conversation state, send, closing "yes", usage | byte copy of web |
| `app/askWords.ts` | `wordAnswer`, brief/starter rules, meter share, `useClip` | lifted out of web `AskPanel` |
| `app/ToastContext.tsx` | one toast slot | byte copy of web (phone `ui.tsx` gains its own `Toast`) |
| `app/useNavBadges.ts` + `services/navBadges.ts` | Tools count badges | byte copy of web |
| `app/useCameraBoard.ts` + `components/cameras/board.ts` | per-camera state and reading for the Home strip | byte copy of web |
| `services/homeSummary.ts` | Attendance / Population / Plates figures for Home | byte copy of web |
| `i18n/v2/licence.ts`, `menu.ts`, `sent.ts` | already identical; join the list | — |
| `i18n/v2/phone.ts` | the design's phone-only words (Tools/More sub-lines, back, help group, no alerts …) | design table T / T2 |

The web components that lose logic (`LicenceBanner`, `Plan`, `ActivationDialog`, `LockedFeature`,
`AskPanel`) import it back; their behaviour and markup do not change.

### Phone files

| File | Change |
|---|---|
| `main.tsx` | mount `LicenceProvider` and `ToastProvider` (console order) |
| `app/AppShell.tsx` | banner slot under the header; hide tab bar on `/ask`; Ask header variant |
| `app/tabs.ts` | screens `/ask` (no tab bar), `/plan` (More), add `/stations` to tool paths |
| `app/routes.tsx` | `ask`, `plan` (admin), `FeatureGate` on `vehicles` and `stations` |
| `components/TopBar.tsx` | plan chip, camera line as a button, Ask orb |
| `components/ScreenHeader.tsx` | optional orb + plan badge + New chat (Ask) |
| `components/LicenceBanner.tsx` (new) | phone drawing of the shared notes |
| `components/ActivationSheet.tsx` (new) | key sheet on `Sheet.tsx` |
| `components/LockedFeature.tsx` (new) | `FeatureGate`, `RequestKey`, phone drawing |
| `components/AskOrb.tsx` (new) | the orb span (one place for its classes) |
| `pages/Plan.tsx` (new) | Free/Pro cards stacked (side by side in landscape), facts as rows |
| `pages/Ask.tsx` (new) | full-screen chat: hero, brief, starters, messages, clips, input, meter |
| `pages/Home.tsx` | rewrite in design order: greeting, strip, Ask card, tiles, attention |
| `pages/Tools.tsx` | design rows with badge / Pro / Paused / chevron + capability notice |
| `pages/More.tsx` | account card with email + chip, Plan row, system rows, appearance, help, sign out, serial |
| `pages/Alerts.tsx` | design cards; sent-message list removed (moves to Settings in slice 3) |
| `pages/Login.tsx` | language picker removed |
| `styles/v2.css` (new) | every new class; landscape block; RTL rules; Ask orb from web `ask.css` |
| `index.html` | Noto Sans Arabic beside Albert Sans (as the console) |

### Order of work in slice 1

1. Shared files + parity list; web imports them back; both `tsc` clean, parity clean.
2. Shell: providers, top bar, banner, tabs, back header, landscape shell.
3. Licence: Plan page, FeatureGate, activation sheet, request a key.
4. Ask page.
5. Home, Tools, More, bell, sign-in.
6. By-eye pass against the design: admin/IT, light/dark, EN/AR, portrait/landscape.

## Slices 2–4 — outline (detailed at each slice's start)

- **Slice 2**: port console v2 Attendance, People (groups, enrol), Population logic; phone layouts with
  details as full screens; shared `StatTiles`/`Segmented` logic stays per app (markup). Owner questions:
  enrol photo scores, detail full screen vs sheet.
- **Slice 3**: Cameras, wall, one camera (portrait + landscape), Health, Settings, Accounts, What was
  sent (`SentLog` logic shared). Owner questions: camera feature panel scope, Settings site profile,
  Accounts self-role, wall rotation.
- **Slice 4**: Car plates (console `components/plates/*` logic), Zones, Stations, `AreaEditor` with
  touch handles. Owner questions: zones switch for guards, gate-camera enlarge, deleting old plate pieces.

## Project Structure

```text
specs/030-phone-v2/   spec.md, plan.md, research.md, quickstart.md, context.md, tasks.md
mobile/src/           app/, components/, pages/, styles/, i18n/v2/phone.ts (new)
web/src/              five components import lifted logic; nothing else
tools/check_parity.py PARITY_FILES grows by the shared files above
```

## Complexity Tracking

None. The shared files are moves of existing code, not new mechanisms.
