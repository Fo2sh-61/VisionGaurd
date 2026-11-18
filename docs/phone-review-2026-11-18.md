# Phone app review — 18 Nov 2026

**What was done.** Five reviewers each read one part of `mobile/src`, and a second
reviewer per part tried to prove every claim wrong: 80 claimed, 4 disproved, 76
kept (59 confirmed in the code, 10 "probably" that could not be fully proven).
Duplicates are merged below, which leaves about 55 distinct problems. On top of that, the
phone app was opened on the recorded clip at 375 px wide, in English and in
Arabic, and all 21 pages were checked. The 8 most serious claims were re-checked by
hand, and the camera-edit bug was proven against the running engine.

**"Console too"** means the same file is shared with the desktop console
(`check_parity.py` holds them identical), so fixing it fixes both.
**"Uncommitted"** means the bug is in another session's unsaved work on this
branch.

---

## Fix first (8) — all fixed 18 Nov, not yet committed

All eight are fixed in both apps where the file is shared. New check:
`cd web && npm run check:api` (camera edit is sent once-encoded; Ask waits at
least 120 s); it fails on the old code. By eye on the clip: the "engine not
answering yet" screen, then signing in by itself; two-tap Remove; empty add
forms; System health still refreshing. **Not seen by eye:** an IT account on
System health, a slow or refused Ask answer, and the station foot ring (it
needs someone standing in the station).

| # | Problem | Where | Console too |
|---|---|---|---|
| 1 | **Editing a camera never works.** `editCamera` turns the changes into text, then `request()` turns that text into text again, so the engine receives a string and refuses it (422). Proven live: the same request sent correctly gets an answer, sent the app's way gets 422. The user sees `PATCH /sources/… failed (422)` in English. | `services/api.ts:1531` | **yes** |
| 2 | **The phone's Add-camera form invents values.** It opens pre-filled with `192.168.1.50`, `admin` and `rtsp://192.168.1.150:554/stream1`, and "Add" on a scanned device saves a made-up `rtsp://<ip>:554/stream1` and marks it Added without opening the stream. The console removed all of this. The phone copy is old: 456 lines differ from the console's. | `components/CameraSources.tsx:82, 283` | no |
| 3 | **Same old copy: no admin check, no licence check, stale feature list.** An IT account sees the full add/edit/remove editor, and every action is then refused. Features offered include `track` and `lostitems` but not `stations`. **Remove** deletes a camera in one tap, with no confirmation. | `CameraSources.tsx:187, 500` | no |
| 4 | **Polled pages drop every answer that is slow.** Each refresh tick cancels the request still in flight. If the engine takes longer to answer than the refresh interval (camera board 2 s, System health 3 s), nothing is ever shown and "loading" never ends. Under load on a Jetson, these are the pages that freeze. | `app/useAsync.ts:81-112` | **yes** |
| 5 | **Changing a filter shows the old answer under the new label.** `useAsync` keeps the old data and doesn't show "loading" when the question changes. Picking another day on Work stations shows the previous day's figures under the new date. | `useAsync.ts:87`, `pages/Stations.tsx:79` | **yes** |
| 6 | **Engine slow to start = sign-in page, for good.** If `/auth/me` fails for any reason (engine down, 500), the app decides you are signed out. It never checks again, and it never says the engine can't be reached. Seen live during this review, with dev sign-in on. | `app/AuthContext.tsx:76` | **yes** |
| 7 | **Ask says "engine unreachable" when it isn't.** Ask uses the normal 15 s time limit, but the local model can take longer. Every failure (time-out, 403, 429) is shown as "cannot reach the engine", which is untrue (rule 4). | `app/askChat.ts:156`, `api.ts` `ask()` | **yes** |
| 8 | **New station foot ring is drawn off-screen.** Boxes are already percentages, and the new code multiplies them by 100 again, so every ring lands at thousands of percent and never shows. | `pages/Stations.tsx:588` — **uncommitted** | no |

## Shows something untrue or out of date

- **Live boxes stick after a failed poll.** The last boxes stay drawn indefinitely. — `CameraFrame.tsx:522` (console too)
- **Switching camera in the same frame keeps the old camera's boxes** until the new poll lands, or for good if that poll fails (probable). — `CameraFrame.tsx:503` (console too)
- **Restricted zones: "ZONE CLEAR" stays up after the engine stops answering.** "Unavailable" only shows if the very first load failed. — `ZoneScene.tsx:452`
- **Camera headcount tiles keep the last count** when the count poll fails, with nothing marked stale. — `CamGrid.tsx:158`
- **Enlarged camera says LIVE** based on a flag from when the page opened, not on a picture actually arriving. — `CameraModal.tsx:67`
- **Population: history errors are hidden.** A failed history load reads as "nothing recorded". — `Counting.tsx:41`
- **Lost-bag boxes are drawn green**, the face colour, because `boxColor()` paints any labelled box green. That breaks rule 1's colours. — `format.ts:252` (console too)
- **Smoothed boxes ignore changes** to name, score, track id and plate text when the position hasn't moved. — `smoothBoxes.ts:74` (console too)
- **Recording button for camera B can show camera A's state** after a quick switch. — `cameras/RecordControl.tsx:38`
- **Sent log: "Show more" + changing the filter** adds the old filter's rows under the new one. "Select all shown" can then delete rows that don't match the filter on screen. — `SentLog.tsx:73` (console too)
- **Station figures add live seconds to a past day's totals.** — `stationsView.ts:66` (console too)
- **Station editor shows the old camera's "face big enough" note** after the camera is changed. — `Stations.tsx:125` (console too)
- **New station editor can open with "One person" on and nobody picked.** — `AreaEditor.tsx:98` — **uncommitted**
- **"Today" falls back to the UTC date** until the site answers, and Home's greeting uses the phone's clock, not the site's. — `SiteContext.tsx:101` (console too)
- **Durations round into nonsense:** 3,599.6 seconds prints "60 minutes", 7,199 seconds prints "1h 60m", and a negative value prints "-5 seconds". — `format.ts:187` (console too)
- **Plate import time-out says "failed"** even though the engine may still be importing the rows. — `plates/RegisterPanel.tsx:270`

## Buttons that fail silently or can be pressed twice

- **Home "Acknowledge":** a failure gives no message, and a double tap sends it twice. — `Home.tsx:335` (console too)
- **Weapons Confirm / False alarm** can be pressed again while the entry still shows as pending, and nothing confirms the decision. — `Weapons.tsx:99`
- **Alert recipient "Remove"** deletes at once, with no confirmation. — `AlertSettings.tsx:398` (console too)
- **Camera setup: failed loads are silent.** The header then says "0 cameras from 0 sources". — `CameraSources.tsx:237`
- **Enrol: when several photos are uploaded, one photo's error is wiped out** by the next one. — `Enrol.tsx:212`
- **Drawing a zone or station:** Close, Back or Escape throws away the drawn points with no "discard changes?". — `AreaEditor.tsx:277`
- **Validation errors (422)** reach the user as English `POST /path failed (422)`. — `http.ts:148` (console too)

## Track person (deferred in v2, but still reachable at `/track`)

- **Footage search never finishes on screen.** It is started once and never checked again, so it stays on "Looking… 0 of N" forever. — `TrackPerson.tsx:1704`
- **Opening a second clip keeps playing the first.** — `TrackPerson.tsx:1003`
- **"Back to the cameras" bounces you straight back** to the followed person. — `TrackPerson.tsx:203`
- **The path result is labelled with the current inputs**, not the ones it was searched with. — `TrackPerson.tsx:752`
- **Footage times use the phone's time zone**, while the path search uses the site's. — `TrackPerson.tsx:1343`
- **Clips may not play on iPhone:** `autoPlay` without `playsInline`/`muted` (probable). — `TrackPerson.tsx:1068`

## Phone-specific

- **iPhone zooms the page** when you tap the Ask box (15 px font), the licence key box (14 px), camera setup inputs (12.5 px) and the station day picker (14 px). iOS needs 16 px. — `v2.css:553-555`, `stations.css:378`
- **Small tap targets on most pages:** 5–11 buttons per page are under 44 × 44 px (wall page buttons 36 px, "All cameras" 25 px, chips 36 px, "Acknowledge" 28 px). Measured with `tools/phone_audit.js`.
- **Car plates traffic bars:** the numbers are only in a hover tooltip, which a touch screen never shows. — `plates/Summary.tsx:85`
- **Polling never pauses** with the screen off or the tab in the background, and runs on the sign-in page too (camera list every 5 s, plus others). It wastes battery and data, and adds load on the box. — `CameraContext.tsx:138`, `useAsync.ts:111` (console too)
- **Home asks for the same alert list three times** every 15 s, and the three copies can disagree for up to 15 s after an acknowledge. — `Home.tsx:55` (console too)
- **After signing in, Tools and the bell can say "not available" for up to 30 s**, because they were loaded while you were signed out. — `CapabilityContext.tsx:44` (console too)
- **Plate import picker:** some Android pickers grey out `.csv` / `.xlsx` files because only file extensions are listed (probable). — `RegisterPanel.tsx:288`
- **Phone photos are uploaded full size**, with a 30 s limit (probable). — `Enrol.tsx:213`

## Arabic

- **A real (release) build has no Arabic.** `ar.ts` is empty, and the drafts only show while developing. In a release, tapping العربية flips the layout right-to-left but the text stays English. This is deliberate (the drafts are unreviewed), but the button does nothing a user would expect — **your decision**.
- **The engine's own sentences arrive in English**, even in Arabic. Seen live: System health ("Camera ingest: 2 of 3 streams decoding…") and Car plates ("No exit camera is configured…").
- **12 System health keys have no Arabic** (4 of them show on screen). — `i18n/v2/health.ts`
- **Hard-coded English** in CameraModal ("LIVE", "No signal…"), RecordButton, CameraSources ("Could not remove"), LostItems, Weapons, most of Track person, the sign-up hint, and "Checking your session…".

## What is fine

- Type check clean; the web/phone parity check passes (74 files identical).
- No page scrolls sideways at 375 px, in English or Arabic.
- Leaving a page stops its polling. Checked on 10 pages: only the app's normal camera-list check keeps running.
- All 21 pages load on real data with no crash.

## Disproved (not bugs)

The test-alert "queued" wording, a daylight-saving issue in "Today/Yesterday",
attendance alert links for IT accounts, and Persian digits in plate editing.
