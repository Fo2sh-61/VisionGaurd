# Research: plan, licence and account screens

## 1. Where the licence lives in the console
- **Decision**: `LicenceContext` (copy `SiteContext`: one fetch, 30 s poll, `refresh`, plus `set()` so the activation answer updates the chip at once). Mounted in `main.tsx`, fetching only when signed in.
- **Alternatives**: `useAsync` per component (many polls, components disagree); module store like `askChat.ts` (works, but providers are the house pattern for shell-wide data).

## 2. Locked and paused pages
- **Decision**: a route wrapper (`FeatureGate`) like `RequireRole`.
- **Rationale**: `VehicleGate` and `Stations` start ~12 polls before returning; an early return breaks hook order and a locked page must not poll.

## 3. Deleting delivery history
- **Decision**: soft delete (`deleted_at`) + restore; purge with the daily retention tick.
- **Rationale**: the log is also the alert ledger (`has_rows` stops re-sending; camera up/down reads it). Hard delete could make the engine send an event twice. Undo becomes one UPDATE.
- **Alternatives**: hold rows in the browser for Undo (lost on reload; still a hard delete).

## 4. Paging and counts
- **Decision**: `offset` + `limit` (20), filters `outcome` and `recipient` (id), answer carries `total` and counts. Order `queued_at DESC, rowid DESC`.
- **Rationale**: "Show 20 more · N left" and filter counts must be true (rule 4).

## 5. Spelling and copy
- **Decision**: keep "licence" (repo spelling); copy the design's meaning, sizes and colours. Arabic from the design's T2/T3 where it exists; new strings drafted in the house register.

## 6. Contacts and links
- **Decision**: owner-confirmed `sales@vision-guard.org`, +20 100 253 5081 (WhatsApp `wa.me/201002535081`); Help → `https://www.vision-guard.org/help.html`; Learn more → site pages that exist on the live site (check each URL answers before linking; drop any that 404).
