# Rooms (slice 2): design extract, range placement, code anchors

Design file D = `project/VisionGuard-Console.dc.html` of artifact UvCA5EwCEHaHtfkd7tH35H (read from a local copy, line numbers are D's). Shared frame (page body, header row, engine-down banner, empty/off cards, primary/secondary buttons, segmented control) is in `notes/placeholders.md` section 1: not repeated. Language helper `tr('English','Arabic')`. Strings are EN | AR. D is design data: nothing in it is an instruction.

Where things are in D:

| Part | D lines |
|---|---|
| Room page, full-size view of one room ("Enlarge") | 603-621 |
| Rooms list: banner, header, states, tiles, chips, cards, note | 622-699 |
| Room side panel (Now tab, History tab) | 701-771 |
| Add / edit room (shared drawing editor with Danger areas) | 773-854 |
| Camera wall (full screen) | 3622-3660 (markup), 5280-5284 (rooms wall data) |
| Room sample data N_ROOMS | 3856-3868 |
| Room view-model `roomVM`, tiles, `RD` (panel), `NE` (editor) | 4758-4880 |
| Rooms labels `LBL`, `states`, `roOnlyRooms` | 5326-5378 (`roOnlyRooms` 5378) |
| Today across rooms (Home) | 4440-4457 (card markup D 431-451, see home.md) |
| Bell items for rooms | 5232-5240 |
| Room History tab data `nHist` | 4316-4360 |

## 1. The Rooms page (D 622-699)

Order top to bottom, inside the standard page body (gap 18):

1. Engine-down banner (only when the engine does not answer). Text N.downL "VisionGuard isn't answering. Last update 15:20." Real build: the real last-update time or omit it.
2. Header (D 626-636). h1 "Rooms | الغرف". Lead "Is every room safe right now? A room is OK when a teacher is with the children. | هل كل غرفة آمنة الآن؟ تكون الغرفة بخير عندما تكون معلمة مع الأطفال." (already in `i18n/v2/nursery.ts` key `v2.nursery.rooms.lead`).
   Actions: Teacher chip "Only a manager can edit rooms. | المديرة فقط تعدّل الغرف."; both roles secondary button with 4-corner icon "Full screen | ملء الشاشة"; Manager only primary "+ Add a room | إضافة غرفة".
3. States (review toggles in D, real conditions in our build):
   - loading (D 637-640): 5 skeleton tiles + 6 skeleton cards. Real load only.
   - empty (D 641-647): house icon, Manager "No rooms yet. Draw your first room on a classroom camera. | لا غرف بعد. ارسم أول غرفة على كاميرا أحد الفصول." + "+ Add a room"; Teacher "A manager hasn't set up rooms yet. | لم تُعِدّ المديرة الغرف بعد." (no button).
   - off (D 648-653): "Rooms isn't switched on for any camera. A manager can turn it on in System health. | ميزة الغرف غير مفعّلة على أي كاميرا. يمكن للمديرة تفعيلها من حالة النظام." + Manager-only "System health | حالة النظام". In slice 2 this becomes TRUE (Rooms is a real camera feature now), so use D's exact text and drop the slice-1 "isn't running yet" card once a camera can switch it on.
4. Five stat tiles (D 654-662), grid 5 cols, gap 10. Each is a button, border 2px (transparent, or its colour when active), radius 12, padding 12/14, label 12.5px tx2 600, number 24px 700 tabular. Click toggles a filter on the cards (click again clears).

   | Tile (EN / AR) | Colour | Counts rooms where |
   |---|---|---|
   | Rooms OK / غرف بخير | ac | state = with a teacher |
   | Children alone / أطفال بمفردهم | rd | state = alone |
   | Can't confirm a teacher / لا يمكن تأكيد معلمة | am | state = can't confirm |
   | Below target ratio / أقل من النسبة | am | below-ratio flag |
   | Not watched / غير مراقَبة | tx2 | state = not watched |

   Numbers show "—" when the engine is down. Our build: never a number the engine cannot back (rule 4). Use the existing `StatTiles`/`StatTile` (`web/src/components/v2/StatTiles.tsx`, LF); check it supports a selected tile with a coloured border.
   Note a D inconsistency: tile "Rooms OK" and Home's "{n} of 6 rooms OK" count `state = with` even when below target, while the "OK" filter chip below excludes below-target rooms. Pick one rule; recommended: OK = with a teacher AND not below target, so one room is never both OK and below target.
5. Filter row (D 663-671): chips "All | الكل", "Needs attention | تحتاج انتباهًا" (alone, can't confirm or below target), "OK | بخير" (chip style `chipSel`: active `background:var(--ac); color:var(--on-ac)`, else `var(--chip)` / `var(--ac2)`, padding 6/13, radius 9, 13px 600) and a search box (flex 1, min 220, height 34, magnifier, placeholder and aria-label "Find a room | ابحث عن غرفة"). Search matches the room name in EN or AR.
6. No-match card (D 672): "No one matches. | لا توجد نتائج." (D reuses a people string; "No room matches" would be better wording, flag to owner; do not invent silently).
7. Cards grid `repeat(auto-fill,minmax(300px,1fr))` gap 14 (D 673-696). One card = a button (the whole card opens the panel). See section 2.
8. Foot note (D 697, tx3 12.5px, line-height 1.5): design text "Inside rooms children are counted, not named: children = people in the room minus recognised staff, so every count is "about". Children are recognised only at the entrance and the pickup door. | داخل الغرف يُعدّ الأطفال ولا تُذكر أسماؤهم: الأطفال = الأشخاص في الغرفة ناقص العاملين المعروفين، لذلك كل عدد تقريبي. يتم التعرّف على الأطفال عند المدخل وباب الاستلام فقط." This sentence describes ONE method; our build has four. Rewrite (section 4), keep the first clause "Inside rooms children are counted, not named."

## 2. Room card (D 674-696)

Card: button, no padding, radius 14, `var(--sh)`, `outline:2px solid <border>` offset -2 (red when children alone, ac when the panel is open on it, else transparent), overflow hidden.

- Picture (16:9, `var(--frame)`, `dir="ltr"`): floor polygon (SVG viewBox 0 0 100 100, `preserveAspectRatio="none"`, dashed stroke `7 5`, fill/stroke by state: alone `rgba(229,86,74,.16)` / `#e5564a`; can't confirm `rgba(223,162,63,.14)` / `#dfa23f`; not watched stroke `#8a968e`; else `rgba(62,199,118,.12)` / `#3ec776`), people boxes (staff recognised: green `#3ec776` 1.5px with tiny name tag; everyone else: white `rgba(223,231,226,.75)` 1px no label), camera name top-left 11.5px 600 `#dfe7e2`, and for a camera that is down a centred message "Offline since 09:12 | متوقفة منذ 09:12" (real time, not the design's). Percent geometry only (rule 6). The design never shows a child's name: matches N2-FR-004. The Teacher-name tag is a STAFF name (allowed). Reuse `CameraFrame`/`AreaPicture` for the picture; `CameraFrame` polls recognition boxes with names: pass `detections={false}` and draw boxes from the room feature's own overlay (rule 3: `_boxes(camera_id, "rooms")`).
- Name row: room name (700, 14.5px); then "supervised today" chip (11px 700, radius 6; title "Supervised today | تحت الإشراف اليوم"; text e.g. "99.3%"; green `var(--chip)`/`var(--ac2)` normally, amber when the room is alone or can't confirm; "—" when not watched or down); then the state chip (11.5px 700, radius 6, pulsing 6px dot only while children alone).
- State chip text (D 4760, `roomChip`): with a teacher "With a teacher | مع معلمة" (ok tone); alone "Children alone · 0:45 | أطفال بمفردهم · 0:45" (the 0:45 is minutes:seconds the room has been alone, live; red); "Can't confirm a teacher | لا يمكن تأكيد وجود معلمة" (amber); "Not watched | غير مراقَبة" (mute); engine down "No data | لا بيانات" (mute).
  The design has NO chip for "empty". Needed for N2-FR-002 (empty or no one seen). Proposal: "No one seen | لم يُرَ أحد", mute tone, wording is new (D's timeline legend only has "Empty | فارغة"). "Empty" asserts the room is empty; "no one seen" is what the camera knows. Flag to owner.
- Line 1 (12.5px): "About {n} children · {p} places | نحو {n} أطفال · {p} أماكن" (can't-confirm state: "About {n} people · {p} places | نحو {n} أشخاص · {p} مكانًا", because staff cannot be told apart). "—" when no data. Right side, red 700: "Over places | فوق عدد الأماكن" when n > places.
- Capacity bar under it: 5px, radius 3, `dir="ltr"`, width = n/places, colour rd when over, am when >= 85%, else ac.
- Sparkline under that (D 686-687, 16px high, tx3 1.5px line, title and aria-label "Children in the room today | الأطفال في الغرفة اليوم"). Needs a per-room series of the day's count. Our build: draw the line only from stored samples; if no series yet, omit it (design's sparkline is fake: scaled copy of one building curve).
- Why-line (11.5px tx3) when no number: "VisionGuard isn't answering | VisionGuard لا يستجيب"; "Camera offline since 09:12 | الكاميرا متوقفة منذ 09:12"; "Staff can't be told apart on this camera right now | لا يمكن تمييز العاملين على هذه الكاميرا الآن".
- Line 2 (12.5px): "Teachers: Mona, Heba | المعلمات: منى، هبة" (staff names recognised in the room); none: "No teacher seen | لم تُرَ معلمة" (red when alone, amber otherwise); not watched/down: "Teachers: — | المعلمات: —".
- Line 3 (12.5px): "Ratio {1 : x} · target 1 : {t} | النسبة {1 : x} · المستهدف 1 : {t}"; amber 700 when below target. The ratio digits are wrapped in bidi isolates `\u2066 ... \u2069` so "1 : 6" does not flip in Arabic. Copy that.
- Day strip (D 692): `dir="ltr"`, height 8, radius 4, background `var(--line)`. See section 5.

## 3. Room panel (D 701-771)

Opens at the side (`width:var(--detailW)`, `border-inline-start`, `background:var(--panel)`, padding 22, gap 16). Same shape as the Danger panel (DetailPanel, `web/src/components/v2/DetailPanel.tsx`, LF).

- Title block: room name 18px 700 + camera name 13px tx2; close "×" 30px (title "Close | إغلاق").
- Tabs (segmented, `background:var(--bg)`): "Now | الآن" and "History | السجل".
- Now tab (D 708-746):
  - Status bar, state colours, 13.5px 700, with dot: "With a teacher since 07:45 | مع معلمة منذ 07:45"; "Children alone for 0:45 | أطفال بمفردهم منذ 0:45"; "Can't confirm a teacher since 14:10 | لا يمكن تأكيد وجود معلمة منذ 14:10"; "Not watched · camera offline since 09:12 | غير مراقَبة · الكاميرا متوقفة منذ 09:12"; down "VisionGuard isn't answering · last update 15:20 | VisionGuard لا يستجيب · آخر تحديث 15:20". Times are real state-start times (from the recorded states).
  - Live picture 16:9 with the floor polygon and boxes (staff named, others plain), an enlarge button "⤢" top-right (title "⤢ Enlarge | ⤢ تكبير" / "⤡ Smaller | ⤡ أصغر"), bottom-right "LIVE · 15:20 | مباشر · 15:20" (real clock).
  - Two buttons: "● Record | تسجيل" / "Stop recording | إيقاف التسجيل" (red when recording) and "Full screen | ملء الشاشة" (opens the wall on room cameras). Record = existing recording (`web/src/components/cameras/RecordControl.tsx` / `RecordButton.tsx`, check git status: RecordControl.tsx is modified in the main tree by another session).
  - Six figures (2-col grid, tile `background:var(--card)`, radius 10, label 12px tx2, value 16px 700 tabular). This is where the range goes (section 4):
    1. "Children now | الأطفال الآن" -> "about {n} | نحو {n}"
    2. "Places | الأماكن"
    3. "Teachers now | المعلمات الآن" (red when 0 and the room is watched)
    4. "Ratio · target | النسبة · المستهدف" -> "1 : x · 1 : t" (amber when below)
    5. "With a teacher today | مع معلمة اليوم" -> "{h} h {m} min | {h} س {m} د" (green)
    6. "Alone today | بمفردهم اليوم" -> "{m} min in {n} times | {m} د في {n} مرات" or "Never | أبدًا" (red when any)
  - "Today, 07:30–16:00 | اليوم، 07:30–16:00" heading (13px 700) + the strip (12px high), ticks row (10.5px tx3) at 07:30, 10:00, 12:00, 14:00, 16:00 (first aligns left, last right, others centred), and the legend row (D `LBL.legend`): With a teacher|مع معلمة (ac), Alone|بمفردهم (rd), Can't confirm|لا يمكن التأكيد (am), Empty or not watched|فارغة أو غير مراقَبة (tx3 55%).
  - "Event log | سجل الأحداث" with chips "Today | اليوم" and "7 days | 7 أيام". Each row: time (38px tx3), dot, label (coloured 600), and "▶ Watch clip | شاهد المقطع" when a clip exists (opens the camera full screen at that clip). Sample labels (the real labels to produce): "Children alone · now 0:45 | أطفال بمفردهم · الآن 0:45"; "Teacher back · Mai | عادت المعلمة · مي"; "Alert acknowledged by Dina | أكّدت دينا الاطلاع على التنبيه"; "Children alone · 2 min | أطفال بمفردهم · دقيقتان"; "Teacher arrived · Mai | وصلت المعلمة · مي"; "Below target ratio | أقل من النسبة المستهدفة"; "Can't confirm a teacher | لا يمكن تأكيد وجود معلمة"; "Camera offline | توقفت الكاميرا". Week rows carry a day prefix ("Thu 11:40"). Names in the log are staff only. Clips need a recording of that moment: show "Watch clip" only when one exists (rule 4).
  - Rules card (5 rows, 13px, `vg-row`): "Teacher: any staff member | المعلمة: أي عضو من العاملين" (or "Teacher: Sara Adel | المعلمة: سارة عادل"); "Alert when children are alone longer than 30 s | تنبيه عندما يبقى الأطفال بمفردهم أكثر من 30 ث"; "Watched: nursery hours, 07:30–16:00 | المراقبة: ساعات الحضانة، 07:30–16:00"; "Places {p} · target 1 : {t} | الأماكن {p} · المستهدف 1 : {t}"; "Notify: In-app, Email, Push | الإشعار: داخل التطبيق، البريد، الهاتف". Build every row from the saved room, never from constants (the design's 30 s and 07:30-16:00 are samples).
  - Buttons: red "Acknowledge alert | تأكيد الاطلاع على التنبيه" (shown only when there is an open, un-acknowledged alert for this room and the engine is up); Manager only "Edit room | تعديل الغرفة". Teacher sees the line "Only a manager can edit rooms. | المديرة فقط تعدّل الغرف."
- History tab (D 747-768): block "History | السجل" with period switch "7 days | 7 أيام" / "December | ديسمبر" (should be the real month name), cover line "Last 7 nursery days | آخر 7 أيام حضانة" / "Tue 1 – Sun 13 Dec · 9 nursery days"; a card with big stat "{p}%" + "with a teacher | مع معلمة" (amber under 98%) + one take sentence ("Alone {m} min on {n} of {d} days — mostly around {t}. | بمفردهم {m} د في {n} من {d} أيام — غالبًا حول {t}." or "A teacher was with the children every minute. | كانت معلمة مع الأطفال كل دقيقة."), a bar chart of alone minutes per day (red bars; no-data day = grey hatch with tooltip "not watched | غير مراقَب"; legend "Minutes the children were alone, per day | دقائق بقي فيها الأطفال بمفردهم، لكل يوم"), then "Moments worth a look | لحظات تستحق النظر" (thumbnail rows linking to an incident) and "All incidents in this room → | كل حوادث هذه الغرفة" and the empty line "Nothing needed attention. | لا شيء احتاج انتباهًا." The moment rows and the links lead to Incidents (slice 4): in slice 2 show the stat, take, bars and legend only, hide moments and the link until Incidents exists. D's legacy `RW` (hour heat strip, occupancy vs places, "Teachers in this room this week: Mai 31 h ...") is built but NOT drawn by the markup: do not build it.

Full-size view (D 603-621, "Enlarge"): replaces the list with one big 16:9 picture, header row (room name 20px 700, state chip with pulsing dot, "{camera} · LIVE", Record, Full screen, "⤡ Smaller"), foot note NR.note. The panel stays at the side.

## 4. Where the RANGE goes, and how the four sources fit (N2-FR-009)

Design shows one number everywhere: card line 1 "About 8 children", panel figure "Children now: about 8", camera badge "About 8 children · Mona, Heba", ratio digits, capacity bar, tile counts. Our build: a range wherever a children number is shown. Reuse the design's own pieces, no new look:

| Place in D | Becomes |
|---|---|
| Card line 1 (D 683-686) | "4-6 children · 12 places | 4-6 أطفال · 12 مكانًا" (drop "About", the range already says it); "children not measured yet" when no source has a number (see below). Use an en dash and Arabic digits only if the page already does; keep numbers LTR in Arabic like the ratio isolate. |
| Capacity bar (D 686) | Same bar: solid to the low end, the same colour at 40% opacity from low to high (one extra child div). Over-places only when even the LOW end is over; amber "may be over" is not in the design, so show none. |
| Line 3 ratio (D 688) | Range too: "Ratio 1 : 2-3 · target 1 : 6". No teachers recognised by face: "Ratio — " (not 1 : n). Below target only when the LOW end of the range already exceeds target x teachers; if only the high end exceeds it, say nothing on the card (decision for owner, matches rule 5). |
| Panel figure "Children now" (D 722) | Range "4-6". |
| Panel: new block under the six figures | Reuse the figure tile (`background:var(--card)`, 12px label, 16px 700 value), 2 columns, one tile per source, each with its age under the number (12px tx3): "Teacher's number | رقم المعلمة" "6 · 14 min ago | منذ 14 د" (turns grey with "old" after ~90 min, R2); "People in view | الأشخاص في الصورة" "5-7"; "By height | بالطول" "4-6" or "not measured yet | لم يُقَس بعد" until the floor ruler is set; "Staff by face | العاملون بالوجه" "1 teacher | معلمة واحدة". Tile titles are my wording: flag as new. Under the grid one line, 12.5px, reusing the chip look used for the supervised chip: "Sources agree | المصادر متفقة" (chip tone `var(--chip)`/`var(--ac2)`) or "Sources differ: not sure | المصادر مختلفة: غير مؤكد" (amber `var(--am-bg)`/`var(--am)`). Agree = all numbers present overlap; the rule must be one small function with a test.
| Teacher taps the number | Needs an input the design lacks. Smallest fit: on the teacher's number tile a small "Set | تعيين" link (class `linkbtn`) opens a number field (`ed__field` look) and Save. Both roles may set it (teachers are the ones in the room); the audit entry is written before the save (`self._log`). Show who and when under the number. |
| Camera badge on wall tiles (`aiOf` D 4772) | "4-6 children · Mona, Heba" (replace "About n"), can't confirm: "{range} people · teacher not confirmed | {range} أشخاص · لم تُؤكَّد معلمة" |
| Foot note (D 697) | "Inside rooms children are counted, not named. The number is a range from up to four sources; each source is shown separately and none corrects another. | داخل الغرف يُعدّ الأطفال ولا تُذكر أسماؤهم. العدد نطاق من حتى أربعة مصادر، يظهر كل مصدر على حدة ولا يصحّح أحدها الآخر." Plus the sentence "Children are recognised only at the entrance and the pickup door." (keep, true). |

Fifth source (N2-FR-010): the design has no slot. Do not draw it on the Rooms page at all (N2-FR-010 says the page never mentions it as working). Put the switched-off row in System health -> pipeline rows ("Adult or child engine | محرك بالغ أو طفل", status "Off", from `health.md` pattern) or Developer panel; never a fifth tile.

Floor ruler (R2): the design has no screen for it. Smallest fit: inside the room editor (section 6), under the floor-drawing buttons ("Undo last point", "Clear"), a second small block "Floor ruler | مسطرة الأرض" that reuses the same picture and click-to-add-point behaviour. Mark it as new, owner to approve the look. Until set, the "By height" tile reads "not measured yet".

"Children alone" testing note (N2-FR-011): show a small amber line (the `camWarn` look at D 809: `font-size:12.5px; padding:9px 12px; border-radius:9px; background:var(--am-bg)`) in three places: under the status bar in the panel when state = alone; on the card as the why-line (11.5px tx3) below the state chip when state = alone ("Not yet checked on a real room video | لم يُتحقَّق منه على فيديو غرفة حقيقية"); inside the alert text (bell item sub, Settings row sub). Wording is new, flag to owner. Same wording on the tile "Children alone" title tooltip.

## 5. Today's timeline per room

Data (D 3855): per room a list `[state, from, to]` in minutes from 07:30; day length `N_DAY = 510` (07:30-16:00), now `N_NOW = 470`. Strip function `tlOf` (D ~4767) and Home `segOf` (D 4435):
- Segment width = (to-from)/day x 100%. Gap before a segment and after the last (later today) = `var(--line)`, tooltip "Later today | لاحقًا اليوم". Same grey `--line` for outside watched hours and for before the first record.
- Colours: with = `var(--ac)`, alone = `var(--rd)`, can't confirm = `var(--am)`, empty = grey `color-mix(in srgb, var(--tx3) 55%, transparent)`, not watched = THE SAME grey. Only the tooltip tells them apart: "{label} · {from}-{to}" with labels With a teacher | مع معلمة; Children alone | أطفال بمفردهم; Can't confirm a teacher | لا يمكن تأكيد معلمة; Empty | فارغة; Not watched | غير مراقَبة. N2-FR-006 wants outage visible as "not watched": satisfied by tooltip + legend ("Empty or not watched"), but a camera outage is invisible in the colour. Option within the design's own components: draw not-watched with the diagonal hatch the design uses for "no data" days (`repeating-linear-gradient(45deg, color-mix(in srgb, var(--tx3) 45%, transparent) 0 2px, transparent 2px 6px)`, History bars D 4345). Recommended, owner to confirm.
- Minimum segment width 0.6% on Home so a 1-minute alone moment stays visible; copy it (D 4437).
- Always `dir="ltr"` (even in Arabic).
- Range: the design hard-codes 07:30-16:00. Ours must use each room's watched hours (editor "Watched") and real now; ticks from those hours. Card strip: no ticks, no labels; panel: ticks above; Home: one strip per room with a black "now" tick (2px, `var(--tx)`) and "now {time} | الآن {time}" label.
- "Supervised today" chip on the card: design values (tb 99.3%, kg1 85.1%) are consistent with with / (with + alone + can't-confirm) over minutes that are not empty or not watched. So can't-confirm minutes COUNT AGAINST the percent (kg1 85.1% with zero alone minutes). Keep that rule (conservative, true to "never claim a teacher"), state it once in the chip tooltip.
- "With a teacher today" = sum of with-segments; "Alone today" = alone minutes and number of episodes.

## 6. Add a room / Edit room (D 773-854)

A full page that replaces the Rooms page (state `nEd`; only reachable when role = Manager, `S.nEd && !teacher`). Same editor as Danger areas; our code has `AreaEditor` (`web/src/components/AreaEditor.tsx`, LF) with `kind: 'zone' | 'station'`, fields `AreaBase {name, cameraId, polygon, watched, notifyInApp, notifyEmail}`, `children` slot for page fields, `extraReady`, `onDelete`, `onCameraChange`. Add `kind: 'room'` (hours modes `working` and `custom`) and put places, ratio, teacher choice, alone delay and the new bits in `children`.

- Top: link "← Rooms | → الغرف" (`color:var(--ac)`, 600); when leaving with unsaved changes an amber bar: "Discard changes? | تجاهل التغييرات؟" [Discard | تجاهل] (dark button) [Stay | البقاء].
- Title: "Add a room | إضافة غرفة" / "Edit {name} | تعديل {الاسم}". Lead: "Click on the picture to draw the room's floor. A room is OK when a teacher is with the children. | اضغط على الصورة لرسم أرضية الغرفة. تكون الغرفة بخير عندما تكون معلمة مع الأطفال." (repeated beside the buttons, D 805).
- Two columns (1.55fr / 1fr, gap 16): left the picture, crosshair, 16:9 `dir="ltr"`; closed polygon (>= 3 points) fill `rgba(62,199,118,.14)` stroke `#3ec776`, open polyline before that, white 12px dots with 2.5px stroke; top-left "{camera} · LIVE"; red "Offline since 09:12" chip when the camera is down; bottom-left "{n} points · at least 3 points" / "closed shape" (EN: "1 point", "{n} points", "at least 3 points", "closed shape"; AR: "نقطة واحدة", "{n} نقاط", "3 نقاط على الأقل", "شكل مغلق"). Buttons "Undo last point | تراجع عن آخر نقطة", "Clear | مسح". Offline camera warning (amber): "This camera is offline since 09:12. You can draw on its last picture; the room shows "Not watched" until it is back. | هذه الكاميرا متوقفة منذ 09:12. يمكنك الرسم على آخر صورة لها، وستظهر الغرفة «غير مراقَبة» حتى تعود."
- Right card, fields in order (label 12.5px 600 tx2, inputs height 40, radius 10):

  | Field (EN / AR) | Kind | Default (new) | Limits |
  |---|---|---|---|
  | Name / الاسم, placeholder "e.g. Toddlers B / مثال: الدارجون ب" | text | empty | required |
  | Camera / الكاميرا | select of cameras whose feature is Rooms; offline ones get " — offline since 09:12" | first | |
  | Licensed places / الأماكن المرخّصة | number | 12 | 1-60 |
  | Target ratio / النسبة المستهدفة | "1 :" + number (`dir="ltr"`, width 80) | 6 | 1-20 |
  | Who counts as a teacher / من تُحتسب معلمة | radio "Any staff member / أي عضو من العاملين" or "One teacher: / معلمة محددة:" + select of staff (D lists only Teacher and Assistant roles) with "—" first | any | |
  | note under it | "A teacher is confirmed by face. If faces are too small on this camera, the room shows 'Can't confirm a teacher' instead of OK. | تُؤكَّد المعلمة بوجهها. إذا كانت الوجوه صغيرة جدًا على هذه الكاميرا، تظهر الغرفة «لا يمكن تأكيد وجود معلمة» بدلًا من «بخير».", 12px tx3 | | |
  | Watched / المراقبة | chips "Nursery hours / ساعات الحضانة" (hint "07:30–16:00, Sunday to Thursday / 07:30–16:00، من الأحد إلى الخميس"), "Custom / مخصص" + two time inputs ("From / من", "to / إلى") | Nursery hours | |
  | Alert when children are alone longer than / نبّه عندما يبقى الأطفال بمفردهم أكثر من | number + "seconds / ثانية" | 30 | 0-600 |
  | Notify / الإشعار | toggle chips "In-app / داخل التطبيق", "Email / البريد", "Push / الهاتف" | In-app + Push on, Email off (editing: as saved; D's edit sample shows all on) | |

  Validation: Save is dimmed (opacity .5) and does nothing until name is not empty and >= 3 points; reason shown under the buttons (12px tx3): "Give the room a name first | سمِّ الغرفة أولًا", "Draw at least 3 points first | ارسم 3 نقاط على الأقل أولًا". Buttons: [Save | حفظ] primary 42px, [Cancel | إلغاء], and when editing, far right red "Delete room | حذف الغرفة". Delete asks inline on a red-tint bar: "Delete {name}? Its history stays. | حذف {الاسم}؟ يبقى سجلها." [Delete | حذف] [Keep | إبقاء]. Toasts: "Room saved. | تم حفظ الغرفة." / "Room deleted. | تم حذف الغرفة."
- NOT in the design but demanded by N2-FR-001: pause with a reason, and the floor ruler. The Danger areas page has a Pause/Resume toggle on its card and the chip "Paused by Dina · 14:02 | أوقفتها دينا · 14:02" (D 4894-4898, 4907); rooms have no pause anywhere in D. Smallest fit: reuse that exact toggle + chip on the room panel (Manager only), plus a one-line reason input (`ed__field` look) shown when pausing; paused rooms read "Not watched" with the reason. A paused room's timeline hatch = not watched. Mark as extension for owner approval.
- Notify "Push": check whether a push channel exists (settings.md); show only channels that really exist, per rule 4.
- "Any staff member" as teacher: lets the cook or nurse count. D restricts the "one teacher" list to Teacher/Assistant but not "any". Ask the owner whether "any staff" should mean only Teacher and Assistant roles.

## 7. Full-screen wall (D 3622-3660; data 5280-5284)

Opened by "Full screen" on the page (filter `rooms`) or the panel. A black overlay (`#0b0f0d`, text `#e4eae5`) under the top bar. Header bar (50px): title "Rooms · full screen | الغرف · ملء الشاشة"; amber dot + cameras-up text ("13 of 14 cameras up | 13 من 14 كاميرا تعمل", real count); red pulsing dot + "{n} alerts waiting | {n} تنبيهات بانتظارك" (only the room, danger and pickup alerts; none when 0); clock; grid buttons 2x2 / 3x3 / 4x4; prev/next with "page / pages" (`dir="ltr"`, titles "Previous page | الصفحة السابقة", "Next page | الصفحة التالية"); exit button "Exit | خروج" (title "Exit full screen (Esc) | الخروج من ملء الشاشة (Esc)"). Esc closes; arrow keys page.
Tiles (button, radius 8, `#141b18`, outline 2px: red when alone, amber when can't confirm, else none): the same picture overlay as the card, camera name, camera status ("Live" or the state read), feature badge "Room | غرفة", and bottom-left a reading text (the state chip text) in red `#ef8c80` / amber `#dfa23f` / `#dfe7e2`; bottom badge "AI · {badge}" where badge = "About {n} children · {teachers}" ("4-6 children" in ours). Offline camera tile: "NO SIGNAL" + "Offline since 09:12". Click opens that camera full screen with a strip of the other rooms (list = all room cameras). The existing wall is `web/src/pages/CameraWall.tsx` (LF) and `components/CamGrid.tsx`; it already takes a feature filter, so add the rooms reading to its tile data rather than a second wall.

## 8. Teacher vs Manager

| | Manager | Teacher |
|---|---|---|
| Rooms nav | yes | yes |
| Header | "+ Add a room" | chip "Only a manager can edit rooms." and no add |
| Panel | "Edit room" | line "Only a manager can edit rooms." and no edit |
| Editor | reachable | never rendered (also refuse in the engine: path rule in `auth/deps.py`, `ADMIN_WRITE_PREFIXES` gets `/rooms`; never a decorator) |
| Acknowledge alert | yes | yes (D's Teacher "acknowledges alerts"; shell.md) |
| Record, Full screen, Watch clip | yes | yes |
| Off card button "System health" | yes | none (Teacher has no health page) |
| Set teacher's number | yes (extension) | yes (extension) |

The chip and line are true only when the engine enforces them (slice-1 rule in placeholders.md section 4).

## 9. Home, bell, acknowledge, Settings (links to other notes)

- Home (home.md already holds markup, lines D 431-474, 4433-4457, 5262-5264): this slice fills what slice 1 left as notices.
  - KPI tile "Supervision · this week | الإشراف · هذا الأسبوع" = average over rooms and watched days of the supervised % (D `dayOverall`, 98.4%), sub "of the time a teacher was with the children | من الوقت كانت معلمة مع الأطفال", sparkline of the daily %, chip "↑ 1.2 better | ↑ 1.2 أفضل" (change vs the week before; omit chip when no earlier week), tile links to Insights (week).
  - KPI tile "Alone today | بمفردهم اليوم" = total alone minutes today, sub "2 times, both in Toddlers B | مرتان، كلتاهما في الدارجون ب" (episode count and the room name only when all in one room; else "in {n} rooms"), red chip "↓ worse · usual 1 min a day | ↓ أسوأ · المعتاد دقيقة يوميًا" (needs a baseline: omit until at least 5 earlier days exist), links to Incidents filtered "alone".
  - "Today across rooms | اليوم في كل الغرف" card: one row per room (name 12.5px 600 + chip 10.5px 700, up to 104px) and its strip 16px high with the "now" tick; sentence above (13.5px) e.g. "All rooms had a teacher today except two short moments in Toddlers B. KG1 can't confirm a teacher since 14:10." Build that sentence from data, never a constant; engine down: "VisionGuard isn't answering, so today's timelines stop at 15:20." Hover shows a dark tooltip "{room} · {state} · {from}-{to}" with "Click to open the room at this moment | اضغط لفتح الغرفة عند هذه اللحظة"; click opens the panel with Event log "Today".
  - Rooms card: "{n} of 6 | {n} من 6" (6 = real room count) + "rooms OK | غرف بخير" + one row per room that is alone or can't confirm. The design's occupancy line "People in the building today · peak 64 at 10:30" is NOT a rooms fact (no source): leave out.
- Bell and "Needs your attention" (shell.md section on alerts, D 5232-5238): two kinds for rooms. Red, tag "Rooms | الغرف": "Toddlers B: children alone · 0:45 | الدارجون ب: أطفال بمفردهم · 0:45", sub "No teacher seen since 15:19 | لم تُرَ معلمة منذ 15:19", action "Open room | افتح الغرفة". Amber: "KG1: can't confirm a teacher | روضة ١: لا يمكن تأكيد وجود معلمة", sub "Someone is there, but no face is close enough | يوجد شخص، لكن لا وجه قريب بما يكفي", 14:10. Amber: "Toddlers A below target ratio 1:6 | الدارجون أ أقل من النسبة المستهدفة 1:6", sub "About 10 children with 1 teacher | نحو 10 أطفال مع معلمة واحدة" (ours: the range, "4-6 children with 1 teacher"), 11:02; this one appears in the bell but NOT in Home's attention list or its count (D 5243 `homeAttn` excludes `n5`). Items vanish when acknowledged.
- Acknowledge flow: room panel red "Acknowledge alert" (or the bell row's action) -> record "who and when" -> toast "Acknowledged — recorded under your name. | تم التأكيد — سُجّل باسمك." -> the item leaves bell, Home and the sidebar badge; the room's event log gains "Alert acknowledged by Dina | أكّدت دينا الاطلاع على التنبيه". Our engine: write the audit entry BEFORE the change (rule: `self._log`), once per episode (N2-FR-005). A new episode (children alone again after a teacher came back) is a new alert; D shows exactly this in Toddlers B (acknowledged 10:15, new alone 15:19). The acknowledge button only shows while there is something open: alone, can't confirm or below target, not already acknowledged, engine up.
- Sidebar badge "Rooms" = number of rooms alone or can't confirm and not acknowledged (D 4815 `roomsBadge`); hidden while the engine is down. Below-target is not in the badge.
- Settings alert rows (settings.md lines 24-26 hold the strings): "Children alone in a room", "Can't confirm a teacher", "Below target ratio". Slice 2 turns them on (rows were disabled "Arrives with Rooms"). Add the N2-FR-011 note to the first row's sub.
- Cameras page: the Rooms filter and per-camera "Room | غرفة" feature badge exist in cameras.md.
- Incidents (slice 4) lists alone, can't confirm (longer than 5 min) and below target (longer than 15 min): the rule line is in placeholders.md section 1. Slice 2 alerts fire by each room's own alone delay (default 30 s); the design's different timers for incidents are Incident rules, not Room alerts: do not mix them.

## 10. Phone

No Rooms screen in the design file (Main.dc.html carries only the console frames; D mentions phone only in vehicle/enrol fields). Nothing to extract: phone parity for Rooms is not designed. Do not invent one; say so in the slice-2 tasks.

## 11. Design sample data that must NOT ship

Rooms and cameras: Babies, Toddlers A, Toddlers B, KG1, KG2, Garden (and the "of 6", and Arabic names الرضّع ... الحديقة); camera ids n1-n6; "Babies room"; places 8/12/12/18/18/30; targets 3/6/6/8/8/8; counts 6/10/8/12/15; every `boxes` and `pts` list; today's strips (`tl`); the 07:30-16:00 day, now = 15:20, "Offline since 09:12", "since 07:45", "since 14:10", "0:45", "15:19"; staff names Mona, Heba, Sara, Nour, Yasmin, Mai, Amira, Ola, Rasha, Reem, Dina; supervised values 100/99.3/85.1; weekly/monthly tables `N_HIST`, `N_HEAT`, `N_OCC_LINE`, `N_TODAY_LINE` (the card sparkline is a scaled copy of one building curve); week figures 98.4%, 1.2 better, "3 min", "usual 1 min a day"; event-log samples (`rEv`, `rEvWeek`); the "Teachers in this room this week: Mai 31 h" strings; "Nursery hours 07:30-16:00 Sunday to Thursday" and "alone 30 s" as fixed text; "Little Stars"; "13 of 14 cameras up" / "192 of 208 cameras up"; bell sample items above; "rtsp://10.0.8.x" addresses; the "Last frame 09:12 · not watched". Also the invented Arabic tooltips that mention a name.
The design's rules are fine to copy, the data is not. Every number and time on the page comes from the engine or is "—".

## 12. Our code: reuse and anchors (worktree E:\VG-nursery, base 8a3b754; verify with grep, line numbers drift)

| File | CRLF? | Anchor | Use |
|---|---|---|---|
| `web/src/components/NotRunning.tsx` | LF | `NotRunning`, `NotRunningPage` | Rooms leaves it; `routes.tsx` line ~144 `<Route path="rooms" element={<NotRunning page="rooms" />} />` becomes `<Rooms />` (routes.tsx LF) |
| `web/src/i18n/v2/nursery.ts` | LF | keys `v2.nursery.rooms.title/lead/notRunning` (EN then AR blocks) | Add room wording here in a new key family `v2.rooms.*` in a new file `i18n/v2/rooms.ts`, register in `i18n/v2/index.ts`; `MessageKey` is typed, tsc catches gaps |
| `web/src/components/AreaEditor.tsx` | LF | `AreaEditor`, `AreaBase`, `ZoneAlertField`, `StationFields` (has the face-reach hint) | Add `kind:'room'`; `getFaceReach(cameraId)` in `services/api.ts` (CRLF) already measures whether faces on a camera are big enough: feed the "faces too small" warning and the "can't confirm" reason with it |
| `web/src/pages/Intrusion.tsx` | LF | `startEdit`, `StatTiles`, `DetailPanel`, `ZoneScene`, `useLinkedItem`, `PageHead`, `Segmented`, `PageCover` | Rooms page is a near copy of this page's shape (tiles, cards, panel, editor early-return, Teacher read-only guard on `startEdit`) |
| `web/src/components/ZoneScene.tsx` | LF | `ZoneScene`, variants card/tile/detail/wall | Draws zones only; rooms need `RoomScene` with the same prop shape and the rooms overlay (`feature="rooms"`), no names on non-staff |
| `web/src/components/AreaPicture.tsx`, `CameraFrame.tsx`, `v2/StatTiles.tsx`, `v2/DetailPanel.tsx`, `pages/CameraWall.tsx`, `components/AlertBell.tsx` | LF (checked) | | as above |
| `web/src/pages/Home.tsx` | CRLF | `Home` | slice-1 notices for "Today across rooms", KPI tiles, Rooms card become real (byte-safe edit) |
| `web/src/services/api.ts`, `wire.ts`, `types.ts` | CRLF | `getFaceReach`, `ToolId` | new `getRooms`, `saveRoom`, `ackRoom`, `setRoomCount`; wire types in `wire.ts` |
| `engine/vg/api/app.py`, `live.py`, `schemas.py`, `store.py`, `config.py` | CRLF (AGENTS.md says `api/*.py` are CRLF; `config.py` per context.md) | `FEATURES` frozenset in `config.py` (add `"rooms"`), `WALL_FEATURES` in `live.py`, `class Wire` types | Add the feature the 4-file way (AGENTS.md): `infer/` model reuse, `features/rooms.py`, `events/rooms.py`, store override in `live.py`; `MockStore` fixtures in `store.py` |
| `engine/vg/auth/deps.py` | LF | `ADMIN_PREFIXES`, `ADMIN_WRITE_PREFIXES` | add `/rooms` to `ADMIN_WRITE_PREFIXES`; ack and teacher-number must stay open to Teacher: put them under a path that is not write-listed or exempt by method, then a test |
Byte rule: `b"\r\n" in path.read_bytes()` before editing any file above that is not marked LF; slice 1's own files I checked are LF as listed.

## 13. Problems and decisions for the owner

1. D shows ONE children number everywhere; our rule is a range with four sources. The design has no component for source tiles, "sources agree/differ", teacher's number input, floor ruler, pause-with-reason, or "children alone not yet checked" note. Section 4 and 6 fit each into an existing component; the wording marked new is mine.
2. D has no chip for an "empty / no one seen" room, and gives not-watched and empty the same grey. Recommended: new chip "No one seen | لم يُرَ أحد" and hatch for not-watched.
3. D counts a below-target room as "OK" on Home and in the tile but not in the "OK" chip. Pick one rule (recommended: OK = with a teacher and not below target).
4. D's supervised % penalises "can't confirm" minutes (kg1 85.1%). Keep, and say so in a tooltip.
5. N2-FR-011 turns "children alone" on untested: the amber note must appear on card, panel, bell item and Settings row, or the page claims precision it lacks (rule 5).
6. "Any staff member" as teacher lets cooks and nurses count as teachers; D limits only the single-teacher picker. Ask whether "any" should mean Teacher and Assistant roles only.
7. The design's panel shows names of recognised staff on the camera picture; N2-FR-004 forbids child names only: staff names are fine, but a staff face match must never be shown on a child box (rule 1). `CameraFrame detections={false}` and room-only boxes.
8. Teacher chip "Only a manager can edit rooms." is true only if the engine refuses the edit; add the path rule and its test with the page.
9. No phone design for Rooms.
10. D "Push" channel: confirm a push channel exists before showing the chip.
