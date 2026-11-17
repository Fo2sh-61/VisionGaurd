# Research: Phone v2

Decisions for slice 1. Later slices add theirs here.

## R1 Share logic by moving it, not by copying it twice
- **Decision**: lift the word- and rule-building out of five web components into `app/licenceWords.ts` and `app/askWords.ts`, add them and the existing logic hooks to `PARITY_FILES`.
- **Why**: the diff readers found the banner, key outcomes and Ask wording would otherwise exist twice; a copy drifts (the tokens.css history in `check_parity.py`).
- **Rejected**: copying the web components into mobile and restyling (two copies of logic); importing across apps (they are separate projects by design).

## R2 Ask is a route, not an overlay
- **Decision**: `/ask` is a screen with a back header and no tab bar; Back returns to where it was opened (history), else Home.
- **Why**: the design hides the tabs and gives Ask a back header; a route gives Back for free and survives a reload to an empty chat (the console's rule: not saved).

## R3 Paused feature = the console's notice
- **Decision**: `FeatureGate` as on the console: paused keeps the page with a notice above; never-bought shows the text page to admins, sends IT home.
- **Why**: spec 029 decision; the design's full paused page also uses 30-day maths the owner rejected.

## R4 Landscape by media query
- **Decision**: `@media (orientation: landscape) and (max-height: 540px)` block in `styles/v2.css`; safe areas by `env(safe-area-inset-*)`.
- **Why**: owner wants every screen (16 Nov 2026); the design's fixed 40 px notch padding is a simulation.

## R5 Fonts as the console
- **Decision**: add Noto Sans Arabic to the phone's Google Fonts link, exactly as `web/index.html`; keys and serials use the system monospace stack.
- **Why**: simplest match to the console; system fonts fall back offline. Bundling fonts is a separate decision for both apps.

## R6 Phone-only words in a shared module
- **Decision**: new `i18n/v2/phone.ts` registered in `v2/index.ts` (both apps).
- **Why**: all i18n files are shared already (the `phone.*` keys live in shared `en.ts`); a phone-only file outside the list would break `keys.ts`.

## R7 Stations joins the Tools list now
- **Decision**: add `/stations` to `PHONE_TOOL_PATHS` in slice 1, behind `FeatureGate`; its page stays the honest "on the console" note until slice 4.
- **Why**: the design's Tools list has five rows; the placeholder is true until the real page lands.
