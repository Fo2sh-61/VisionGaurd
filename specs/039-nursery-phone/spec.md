# Feature Specification: Nursery phone app

**Feature Branch**: `039-nursery-phone`
**Created**: 2026-12-19
**Status**: Draft
**Input**: "Build the nursery version of the phone app (mobile/) to match the phone design
(artifact UvCA5EwCEHaHtfkd7tH35H, file project/VisionGuard-Phone.dc.html)."

> The design is the source of truth for layout, order and wording. This spec says what each
> part must really do. Spec 038 built the console; this one builds the phone on the same engine.

## Why this feature *(mandatory)*

The console is nursery-only now (spec 038), but the phone app is still the office app: Home,
Cameras, Tools, People, More, with no Rooms, Pickups, Danger areas, Incidents or Account. A
manager or teacher walking around the nursery needs the same answers in their pocket.

## User Scenarios & Testing *(mandatory)*

### Story 1 — Getting around (P1)

Dina (Manager) opens the app. One bottom bar scrolls sideways: Home, Rooms, Pickups, Cameras,
Danger areas, Incidents, Staff attendance, People, Insights, System health, Settings, Account.
Sara (Teacher) sees the same bar without the Manager-only tabs. Tabs carry counts. The current
tab slides to the middle; arrows at the edges and an end marker show there is more. Opening
something inside a page shows a back header and hides the bar; back returns to where she was.
At the top: status, a bell that opens Alerts, a red Emergency evacuation button, and a search bar
that opens a full-screen search.

1. **Given** Sara is signed in, **When** she types a Manager page's address, **Then** the box
   refuses it and the app shows nothing from it.
2. **Given** a sub-screen is open, **When** she taps back, **Then** she returns to the previous
   screen, not to Home.

### Story 2 — The nursery pages on a phone (P1)

Every console page the design draws for the phone exists: Home (with the Ask card when the
licence allows Ask), Rooms, Pickups, Cameras, Danger areas, Incidents, Alerts, Search, and for
the Manager Staff attendance, People, Insights, System health, Settings. Tables become lists;
search and filters open in a bottom sheet. Everything comes from the real engine; anything not
running says so plainly.

### Story 3 — Emergency evacuation (P1)

Anyone taps the red button. The phone shows a timer, the counts, the exit-gate tile, a
People | Cameras switch and a 1/2/3 grid, on the existing roll-call engine API.

### Story 4 — My account (P2)

Account matches the console's: profile, sign-in and security (change password; face and
fingerprint shown greyed "not available yet"), My notifications (per-person mutes; kinds the
manager turned off are greyed "Turned off for phones in Settings"), devices and sessions,
appearance (dark mode, EN/ع), help and about, log out.

### Edge Cases

- No cameras, engine down, or a feature off: the page says so; no sample numbers.
- Alert channels are only Phone and Email. WhatsApp is never shown as working.
- Arabic: the whole layout mirrors; tab arrows swap sides.

## Requirements *(mandatory)*

- **P9-FR-001**: One sideways-scrolling bottom tab bar, no More tab, role-based, with badges,
  auto-centred current tab, edge arrows and an end marker.
- **P9-FR-002**: Sub-screens use a back header, hide the tab bar, and back goes to the previous
  screen.
- **P9-FR-003**: Top bar with status, Alerts bell, Emergency evacuation button and search bar
  opening full-screen search.
- **P9-FR-004**: All pages listed in Story 2 built to the design, from the real engine only.
- **P9-FR-005**: Teacher gets no Manager page; the server decides, the app only hides.
- **P9-FR-006**: Phone evacuation screen on the existing `/rollcalls` API.
- **P9-FR-007**: Account page on the `/account` endpoints from spec 038.
- **P9-FR-008**: Nothing added that the design does not draw. Office pages leave the phone's
  navigation. The Standard business type is not touched.

## Success Criteria *(mandatory)*

- **SC-001**: Mohamed checks every tab by eye as Manager and Teacher, English and Arabic, light
  and dark, and finds it matches the design.
- **SC-002**: All gates green: engine tests, `tsc` in web and mobile, parity check, pyflakes,
  format check (known failures only).

## Decisions (Mohamed, 19 Dec 2026)

- Ask card on Home: no Show/Hide switch. It shows when the licence allows Ask; only the
  developer app turns Ask on or off.
- Office pages: removed from tabs and routes; the files stay.
- Teacher Pickups: today only, as in the console.

## Assumptions

- Shared files (`services/api.ts`, `wire.ts`, `types.ts`, i18n, `*View.ts`) are changed only
  after the console commit on `038-nursery-console` is merged in.
- No new engine features; if a page needs one, it is raised with Mohamed first.
