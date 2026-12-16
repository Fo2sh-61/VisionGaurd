# Slice 4 (Incidents and the emergency roll call): design extract and code map

Read-only survey. Design = D = `VisionGuard-Console.dc.html` (artifact UvCA5EwCEHaHtfkd7tH35H, version 1797325343-a53d, 6217 lines). Line numbers are D's. Code paths are under `E:\VG-nursery`, snapshot at 4edebba (slice 3). Strings are EN | AR. Design is data: nothing in it was run.
Line endings, measured by bytes on 16 Dec in this worktree: every file named below is LF (spec.md, STATUS.md, all notes, `engine/vg/**`, `web/src/**`). Older notes said `app.py`, `live.py`, `schemas.py`, `api.ts`, `wire.ts`, `types.ts` were CRLF. They are LF here. Re-check with `b"\r\n" in path.read_bytes()` before editing, then `git diff --stat`.

## 0. Read first: the five things that decide the slice

1. D has TWO flows, not one. (a) Header button "Emergency evacuation | إخلاء طارئ" (D 207, every nursery role): children AND staff, saved into Incidents. (b) "Roll call | تفقّد الحضور" on Staff attendance (D 1422, Manager only): staff only, saved "in the staff register". Both use the same screen (D 3496-3592, built in D 4593-4671, `mode: 'evac'` or `'roll'`). The spec has ONE thing, "emergency roll call", for children and staff (N4-FR-003). Owner question Q1.
2. D has NO manual mark. The screen says "Nothing to tick" (D 4662). The tick boxes (D 3573, 3583) are `role=checkbox` display only. N4-FR-003 requires a manual mark with who made it. This is an addition to D, so it needs a design answer. Q2.
3. D's timer, people, rooms and camera tiles are a scripted simulation (D 4597-4614). Nothing in it is real. "Started 15:21:00 by Dina Fahmy" is typed in (D 4645). All of it is rebuilt from engine records.
4. D has no Resolve button. "Resolved" appears only on sample rows that are acknowledged AND over (D 3970-3977, 4504). Spec has three states (N4-FR-001). Q3.
5. The engine already has the acknowledge path Home uses: `attention_ack` (item id, who, when) in `engine/vg/alerts/store.py` 821-833, `LiveStore.acknowledge` in `api/live.py` 4720, `POST /attention/{id}/ack` in `api/app.py` 5735. Incidents must write the SAME row, so Home, the bell and Incidents never disagree. D does this too (D 4519, 4526). There is no stored note, no stored resolve, no period history beyond each source store, no exit door, no roll call table. Those are the new engine work.

## 1. Owner decisions that change D (apply before building)

| # | Source | What it changes in D |
|---|---|---|
| O1 | N2-FR-011 (15 Dec) | Every "children alone" incident and its detail panel must say the rule has not yet been checked on a real room video. D shows no such line. |
| O2 | N2-FR-004 | Room incidents never name a child, and the room clip never labels one. D's room rows are fine (room name only). The pickup rows (below) do name children: they come from the pickup door, which is allowed (N3-FR-003). |
| O3 | Slice 3 decision 7 | "Unknown adult" is a switched-off slot. D's tile "Unknown adults", chip "Unknown adult" and sample rows i3, w2, w11 (D 3970, 3973, 3976) must not claim it works. Q8. |
| O4 | Slice 3 decision 1 and N3-FR-003 | Children are recognised only at doors marked arrival or pickup. D's evacuation matches children by face at "exit gates" (D 3529). There is no exit door kind: `pickup_door.kind` is `arrival | pickup` only (`events/pickups.py` 66-72, 77). Q4. |
| O5 | N1-FR-008 | No parent-message claim anywhere. See section 7. |
| O6 | AGENTS rule 4, rule 5 | No sample row, no fake toast, no dead button, no precision the code lacks. |
| O7 | Constitution "Human decides" | Nothing is deleted from incident history. D has no delete; keep it that way. Roll-call records are kept too. |
| O8 | Slice 3 owner decision 5 | One row per child. The roll call lists each child once. |

## 2. The Incidents page (D 1118-1203)

Markup is D 1118-1203. Logic is D 4494-4533. Strings are D 4495-4505, 4525-4533, 4708-4717.

### 2.1 Frame
- Route `incidents`. D shows it to BOTH roles (nav D 5248, `teacher` only trims the period and notes). Today the console route is Manager-only (`web/src/app/routes.tsx` 147, `RequireRole role="admin"`, still `NotRunning`). The spec's Teacher list omits Incidents (spec 29-31, N1-FR-002). Q5.
- Page padding `var(--pg)`, max width `var(--maxw)`, column gap 18. Page is a flex row: list column (`flex:1`) plus detail panel (width `var(--detailW)`, border at inline-start, `--panel` bg, padding 22, gap 16) only when a row is selected (D 1166-1167).
- No loading, off, empty or down state exists in D (placeholders.md 32). Wording for those is mine, to be flagged, never claimed from D. Needed: engine down, source not running (for example unknown-adult slot), and no incidents in the period. The "none" row is D 1161: `t.noMatch` = "No one matches. | لا توجد نتائج." (D 3712, 3721). That reads wrong for incidents ("No one"). Use a new string. Q10.

### 2.2 Header (D 1122-1132)
| Piece | EN | AR | Notes |
|---|---|---|---|
| h1 | Incidents | الحوادث | `var(--h1)`, weight 700 |
| Lead | Everything that needed attention, with what was done. | كل ما احتاج انتباهًا، وما الذي فُعل. | then tx3 span "· {period cover}" |
| Teacher chip | Teachers see today only. A manager adds notes. | ترى المعلمات اليوم فقط. تضيف المديرة الملاحظات. | `--panel` bg, `--tx2`, 12.5px, max 280 (D 1128, 4533) |
| Period switch (Manager) | Today / Week / Month | اليوم / الأسبوع / الشهر | segmented, 3px pad, active = `--card` + shadow (D 4419) |
| Primary button | Export CSV | تصدير CSV | `--ac` bg, `--on-ac` text (D 1130, 3712, 3721) |

Cover line (D 3925-3929): "Today, Sun 13 Dec · 07:30–15:20 | اليوم، الأحد 13 ديسمبر · 07:30–15:20"; week "Sun 6 – Thu 10 Dec, 5 nursery days"; month "Tue 1 – Sun 13 Dec, 9 nursery days". All typed dates. Rebuild from the real clock and the site's hours (`LiveStore.hours()`, `clock.local`).

Period meaning in D (D 4499): Today = today; **Week = every earlier day only, NOT today**; Month = everything. Spec scenario 1 says "yesterday ... week view". Q6.

### 2.3 Five tiles (D 1133-1140, 4526-4528)
Grid 5 equal columns, gap 10. Tile: radius 12, padding 12x14, `--card`, 2px border (transparent unless active; active border = the tile colour), shadow `--sh`. Label 12.5px weight 600 `--tx2`. Number 24px weight 700, tabular.

| Tile (EN \| AR) | Colour | Count | Click |
|---|---|---|---|
| Open \| مفتوحة | `--rd` | open and not acknowledged, ALL periods | toggles "open only", forces period Today and kind All |
| Children alone \| أطفال بمفردهم | `--rd` | kind alone in the period | toggles kind filter alone |
| Danger areas \| مناطق الخطر | `--rd` | kind danger | toggles kind danger |
| Unknown adults \| بالغون غير معروفين | `--am` | kind unknown | toggles kind unknown |
| Average response \| متوسط الاستجابة | `--tx` | typed: 24 s today, 38 s week, 36 s month (D 4526) | toggles sort "slowest first" |

Do NOT ship: the 24 / 38 / 36 numbers. Real value = mean of (acknowledged at minus raised at) over acknowledged incidents in the period; none acknowledged = "-" with no figure. Unit sits beside the number: "24 s | 24 ث" (D uses `tr(' s', ' ث')`). Rule 5: say it is the mean of N acknowledged incidents. Unknown-adult tile: Q8.

### 2.4 Filter row (D 1141-1148, 4529-4530)
- Kind chips, 9 of them, in this order (D 4529): All | الكل; Children alone | أطفال بمفردهم; Can't confirm a teacher | لا يمكن تأكيد معلمة; Below target ratio | أقل من النسبة المستهدفة; Danger area entered | دخول منطقة خطر; Unknown adult | بالغ غير معروف; Not authorised for this child | غير مصرّح له بهذا الطفل; Pickup not sure | استلام غير مؤكد; Camera offline | توقف كاميرا.
- **There is no chip for "Emergency evacuation | إخلاء طارئ"**, though the kind exists (D 4495) and is saved there (D 4670). Add one. Q1.
- Chip: padding 6x12, radius 9, 12.5px weight 600. On = `--ac` bg + `--on-ac`. Off = `--chip` bg + `--ac2`.
- Room select: aria "Room"; first option "All rooms and areas | كل الغرف والمناطق" (D 4717); options = rooms, danger areas, then "pickup" (D 4530). Real: from the box's rooms and areas. The pickup door and cameras need an entry too.
- Search box (height 34, magnifier icon): placeholder "Find an incident | ابحث عن حادثة" (D 4717). Matches kind label plus place name only (D 4501). Note text is not searched.
- When "slowest" sort is on, a banner: "Sorted by slowest response | مرتبة حسب الأبطأ استجابة" (`--chip` bg, `--ac2`, 13px weight 600; D 1149, 4531). Slowest uses `secs`; unacknowledged rows sort as 0 (D 4502).

### 2.5 Table (D 1150-1163, 4506-4508, 4531)
Row = a button, grid `36px | 1.8fr | 1.3fr | 92px | 1.5fr | 24px`, gap 12, padding 10x16, bottom border `--line`. Selected row bg `--chip`. Hover `--panel`.
1. 32x32 icon tile, radius 9, tone by kind (below), 17px icon. Icons are `ICON[kind]` path strings (D 4425-4426).
2. Title (14px, weight 600, one line, ellipsis) = "{kind label} · {place}", with the kind label again below in 12px `--tx3`. So the kind appears twice (D 1154, 4507). Keep, it is the design.
3. When = "{Today | day name} {HH:MM}" then " · {length}" if any (D 4507). Length strings in D are English words replaced for Arabic by string replace: "0:45 so far", "1 h 10 min so far", "2 min" (D 3970-3977, 4507). Build real lengths. Arabic: "حتى الآن", "د", "س". Write a proper formatter; do not copy the `.replace('h','س')` trick (it breaks "so far").
4. Thumbnail 84px wide, 16:9, `--frame` bg, `dir=ltr`, radius 6 (D 1156). D paints sample boxes (`aiOf`, D 4508). Real rule: show a thumbnail ONLY where a clip or picture really exists. Camera-offline rows have none (D 4508 `clip: kind !== 'camera'`). Room and pickup moments have no clip today (only `zone_scene.clip_path` does, `events/zones.py` 49-60, capped at 3 clips per camera, 88). Spec Assumptions: "Where no clip exists, the 'watch clip' button is absent rather than dead." The column should be empty then, not a grey placeholder.
5. Status badge (below).
6. 16px note icon (a speech-box path `M4 4h16v12H8l-4 4z`) only when a note exists; title "Manager note | ملاحظة المديرة" (D 1158).

Row kinds, tone, EN | AR (D 4495-4496):
| Kind | EN | AR | Tone |
|---|---|---|---|
| alone | Children alone | أطفال بمفردهم | red |
| unconf | Can't confirm a teacher | لا يمكن تأكيد معلمة | amber |
| ratio | Below target ratio | أقل من النسبة المستهدفة | amber |
| danger | Danger area entered | دخول منطقة خطر | red |
| unknown | Unknown adult | بالغ غير معروف | amber |
| camera | Camera offline | توقف كاميرا | grey (mute) |
| evac | Emergency evacuation | إخلاء طارئ | red |
| notauth | Not authorised for this child | غير مصرّح له بهذا الطفل | red |
| pkunsure | Pickup not sure | استلام غير مؤكد | amber |

Status badge (D 4504): padding 3x9, radius 7, 12px weight 600.
| State | EN | AR | Tone |
|---|---|---|---|
| open | Open | مفتوح | red |
| acknowledged | Acknowledged by {w} in {s} | أكّدته {w} خلال {s} | amber |
| resolved | Resolved · {w} in {s} | تمت المعالجة · {w} خلال {s} | green |
Time {s}: under 60 s = "{s} s | {s} ث"; otherwise minutes rounded = "{m} min | {m} د" (D 4503). D shows first names (`nm`). Real data has full account names; decide first-name only to match, Q11.

Colours (D 3702-3703, 4296): red = text `--rd` on `--rd-bg` (light #a5372c on #f7e3e0; dark #d97e70 on #41302c). Amber = `--am` on `--am-bg` (light #8a6a14 on #f3ecd9; dark #cfa955 on #3a3527). Green = `--ac` on `--chip` (light #33705b on #dfe9e0; dark #5cae91 on #2a3d34). Grey = `--tx2` on `--line` (light #57655d on #e0e7e1; dark #a3b0a8 on #2e3933).

Footer (D 1162, 4531-4532): "{n} incidents · {period}" | "{n} حوادث · {period}" then the rule line:
"Listed when it lasts: can't confirm a teacher longer than 5 min, below target ratio longer than 15 min." | "تُدرج عند استمرارها: عدم تأكيد معلمة أكثر من 5 د، أقل من النسبة أكثر من 15 د."
That line CONFLICTS with the spec (N4-FR-001: every alert becomes an incident) and with Assumptions (ratio delay default 5 min, alone delay default 60 s; D's own Alerts text says "30 s" for alone). A fixed 5/15 minutes would hide alerts that already went to the bell. Q7. Also "{n} incidents" has no singular for 1.

### 2.6 Detail panel (D 1166-1202, 4510-4523)
Order, top to bottom:
1. Header: 34x34 kind tile + title ("{kind} · {place}", 17px weight 700) + when line (13px `--tx2`), and a 30x30 "×" close button (aria "Close | إغلاق", `t.close`).
2. Status badge (12.5px weight 600, padding 4x11, radius 7).
3. "Clip | المقطع" (13px weight 700): 16:9 `--frame` box radius 12, centred play button 48px, bottom row = clip time, a progress track 38% filled (typed), camera name. D draws sample boxes with a dashed zone polygon. Real: this whole block only when a saved clip exists. Else absent (spec Assumptions). Play opens the camera full view with the clip label "{Today} {HH:MM}" (D 4522). The progress bar at 38% is a prop. Rule 4.
4. "The room around the moment | الغرفة حول اللحظة" (only for room incidents, D 4515-4517): a 12px coloured strip of the room's states from 10 minutes before to 12 minutes after, with start and end clock labels. Colours: with teacher `--ac`, alone `--rd`, can't confirm `--am`, else `--line`. **For past days D fakes the strip** (45% green, then red of length x 5%, then green; D 4516). Do not ship that. Real source: `room_segment` (`events/rooms.py` 74-83), which is kept per day. If the segments are gone, hide the block.
5. Card with two rows: "Room | الغرفة" = place (for non-room kinds D still uses the label "Room"); "Acknowledgement | التأكيد" = "Not acknowledged yet | لم يتم التأكيد بعد" or "Acknowledged by {w} in {s} · {HH:MM} | أكّدته {w} خلال {s} · {HH:MM}".
6. "Manager note | ملاحظة المديرة": Manager gets a textarea (min height 84, radius 10, placeholder "What happened, and what was done | ما الذي حدث، وما الذي فُعل"), Teacher gets read-only text, or "No note yet. | لا ملاحظة بعد." Saves on change (D 4520 `onChange`). Real needs a save call. Who wrote it and when must be recorded (audit entry first, AGENTS idiom). D shows no author or time. Q12 (does the note keep who and when; D does not show it).
7. Buttons row: red "Acknowledge | تأكيد الاطلاع" (`--rd` bg, white, weight 700) only when open, any role; outlined "Download incident file (PDF) | تنزيل ملف الحادثة (PDF)". After ack: toast "Acknowledged — recorded under your name. | تم التأكيد — سُجّل باسمك." (D 4727).

Details D leaves out, so decisions are needed: what the pickup rows show in the panel (child, adult, result, reason; the note is just the sample sentence D 3970 i8/i9), the "check" a teacher makes on a pickup row (Q9), and the O1 notice on alone rows.

### 2.7 Behaviour worth copying exactly
- Opening from elsewhere sets filters (D `go('incidents', {...})`): see section 5. State names in D: `incPeriod, incKind, incRoom, incQ, incSel, incSort, incOpenOnly, incNotes` (D 4190). Changing the period clears the selection (D 4525).
- Teacher: period forced to Today, no switch, no note editing (D 4498, 4520).
- A selected row survives filter changes only if still listed (D does not check; fix).

## 3. The emergency screen (D 3496-3592, 4593-4671)

### 3.1 Where it starts
| Entry | Where (D) | Who | Opens |
|---|---|---|---|
| "Emergency evacuation \| إخلاء طارئ" button | top bar, right of "N of N cameras up", left of the bell (D 207). 34px high, 1.5px `--line` border, red running-figure icon, hover border `--rd`, weight 700 13px | both roles (`isNU` only) | mode evac: children + staff |
| "Roll call \| تفقّد الحضور" button | Staff attendance header, left of "Download" (D 1422). Tooltip "Tick off who is in the building, for drills and emergencies \| تأكد من كل من في المبنى، للتدريبات والطوارئ" (D 5028) | Manager (page is Manager only) | mode roll: staff only |
The phone has nothing (phone app is out of scope). Nothing on Home, Health, Settings or reports starts it. The earlier notes say: evacuation button absent until slice 4 (shell.md 108), Roll call button hidden (staffatt.md 68, tasks.md 141). Both come back or stay hidden in this slice: Q1.

### 3.2 The screen
Full-screen layer, `position:absolute; top:46px` (below the window bar), z 9, `--bg`, inset 3px ring in the band colour (D 3498).
- **Band** (height 58, white text): 32px icon tile; title + a pulsing white dot in evac mode; line "Started 15:21:00 by Dina Fahmy | بدأته دينا فهمي 15:21:00" (12px, 88% opacity; typed in D 4645); a timer chip: label "Running | جارٍ" (becomes "✓ All out in | ✓ خرج الجميع خلال" on done) and mm:ss in JetBrains Mono 17px weight 800; a white end button on the right: "End evacuation | إنهاء الإخلاء" / "End roll call | إنهاء التفقد".
  Band colours: evac light #b8372b, dark #a8352b; roll light #33705b, dark #2f6b55 (D 4642).
  Titles: evac "Emergency evacuation | إخلاء طارئ"; roll "Staff roll call | تفقّد العاملين". Icons: evac a warning triangle; roll a ticked clipboard.
- **End confirmation bar** (`--rd-bg`, shown after End): text, red button, "Keep going | متابعة".
  - Done and roll: "Everyone is out. End the roll call and save it in the staff register? | خرج الجميع. إنهاء التفقد وحفظه في سجل العاملين؟"
  - Done and evac: "Everyone is out safely in {t}. End the evacuation and save it in Incidents? | خرج الجميع بأمان خلال {t}. إنهاء الإخلاء وحفظه في الحوادث؟"
  - Not done, roll: "{n} staff are not out yet. End the roll call anyway? | {n} من العاملين لم يخرجوا بعد. إنهاء التفقد على أي حال؟"
  - Not done, evac: "{n} people are not out yet. End the evacuation anyway? It will be saved in Incidents. | {n} أشخاص لم يخرجوا بعد. إنهاء الإخلاء على أي حال؟ سيُحفظ في الحوادث."
  - Toasts: "Roll call saved. | تم حفظ التفقد." and "Emergency evacuation saved in Incidents · {t}. | تم حفظ الإخلاء الطارئ في الحوادث · {t}."
- **Done banner** (`--chip`, green tick disc): evac "Everyone is out safely · total time {t} · {c} children and {s} staff matched at the gates | خرج الجميع بأمان · الوقت الكلي {t} · {c} طفلًا و{s} من العاملين عند البوابات"; roll "Every staff member is out · total time {t} | خرج جميع العاملين · الوقت الكلي {t}". Evac adds "The garden camera is offline: check it by hand, then end the evacuation. | كاميرا الحديقة متوقفة: تحقق منها يدويًا، ثم أنهِ الإخلاء." (typed).
- **Stat cards** (D 3519-3546). Evac: 4 cards. Roll: 2 cards.
  - "Still inside | ما زالوا بالداخل": count, chips "{n} children | {n} أطفال", "{n} staff | {n} عاملين", "{n} places | {n} أماكن"; when 0 "nobody left inside | لا أحد بالداخل", chip "all clear ✓ | الكل خارج ✓". Red, else green.
  - "Children out | الأطفال في الخارج": "{a} of {b} | {a} من {b}", progress bar + percent chip, chip "matched by face | بمطابقة الوجه". Green.
  - "Staff out | العاملون في الخارج": same shape.
  - "Check by hand | تحقق يدويًا": number of offline places, chips "Garden | الحديقة" and "camera offline | الكاميرا متوقفة" (typed). Amber.
  - Roll only: "Staff still inside | عاملون ما زالوا بالداخل" (chip "not seen at the gate yet | لم يُروا عند البوابة بعد"; zero = "everyone is out | الجميع في الخارج") and "Staff out | العاملون في الخارج".
  - Number 30px weight 800. A red card has a 6% red tint (D 4640).
- **Camera grid** (evac only, left, D 3548-3563). Title "Cameras | الكاميرات"; legend: "Main exit gate | بوابة المخرج الرئيسي", "{n} with people | {n} فيها أشخاص", "{n} offline | {n} متوقفة", "{n} empty | {n} خالية"; grid size switch "Grid | الشبكة" with 3 sizes "Large tiles | مربعات كبيرة", "Medium tiles | مربعات متوسطة", "Small tiles | مربعات صغيرة" (default 4 columns). Each tile: feed, top badge, name and state. Badges: "PEOPLE INSIDE | أشخاص بالداخل" (red), "● LIVE | ● مباشر" (grey), "CHECK BY HAND | تحقق يدويًا" (amber), exit tile "EXIT GATE · COUNTING OUT | بوابة الخروج · تعدّ الخارجين" (green) with a dashed line "Gate line · faces matched here | خط البوابة · تُطابق الوجوه هنا" and "Last out: {n} · {k} · {t} | آخر خروج: {n} · {k} · {t}". States: "{n} people | {n} أشخاص", "1 person | شخص واحد", "Empty ✓ | خالية ✓", "Offline | متوقفة", "{n} out here | {n} خرجوا من هنا". Offline: "No signal since 09:12 | لا إشارة منذ 09:12" (typed). Click opens that camera ("Open camera | فتح الكاميرا").
- **People panel** (right in evac, 380px; full width in roll). Header "Who is out | من خرج" (roll: "Staff roll call | تفقّد العاملين") and a pulsing green "AUTOMATIC | تلقائي". Sub: evac "Marked out by face at the exit gates. Nothing to tick. | يُسجَّلون عند مطابقة الوجه عند بوابات الخروج. لا حاجة للتأشير."; roll "Marked out by face at the staff entrance. | يُسجَّلون عند مطابقة الوجه عند مدخل العاملين."
  - Top block, sticky, red: "Not out yet · {n} | لم يخرجوا بعد · {n}", then groups per place (place name + "{n} · on camera now | {n} · على الكاميرا الآن", or "at the gate | عند البوابة"), then each person with an empty red-bordered 20px box, name, and kind (child / teacher / assistant / manager / cook = طفل / معلمة / مساعدة / مديرة / طاهية).
  - Bottom block, sticky, green: "Out safely · {n} | خرجوا بأمان · {n}" plus "Main exit 12 · Pickup door 4 ..." gate counts; each row: ticked green box, name, "· kind", gate name, clock time (HH:MM:SS, LTR). Gates: "Main exit | المخرج الرئيسي", "Pickup door | باب الاستلام", "Staff entrance | مدخل العاملين".
  - Newest out is at the top.
- The layer hides nothing else; the bell and header stay under it (z-index 9 vs. full-screen camera z 10, D 6202).

### 3.3 What the timer and list do in D
`evac = {mode, confirm, at, now}`; elapsed = now - at in seconds (D 4609). Everyone is on a fixed timetable of seconds from the start (D 4608-4609: 3 s + 2.7 s apart, last at 204 s). No real event moves anyone. "Live" ticking is the only real part (a clock).

### 3.4 What the real thing must be (from N4-FR-003 and the engine)
- One server-side roll call record: started by (account name), started at, ended by, ended at, final list. Must survive a page reload, and a second signed-in user must see the same one. Audit entry BEFORE the write (AGENTS idiom). Both roles may start and end it (spec). A permission by path in `engine/vg/auth/deps.py` (`OPERATOR_WRITE_PATTERNS`, 152-230), never a decorator; reading stays open to both roles.
- People list: "children and staff present today". Staff present = today's attendance (first seen, not excused). Children present = arrived today at an arrival door and not yet picked up (`pickup_event` kinds arrival and pickup, `events/pickups.py` 40-60). A child whose face was never read at the arrival door is NOT on the list. The screen must say so plainly (rule 4). Q13.
- "Out" = a recognised face at an exit door while the roll call runs. Staff: staff entrance or any attendance camera. Children: only pickup or arrival doors (O4). Q4.
- Manual mark: a person ticks someone out by hand; the row says "marked by hand by {name} at {HH:MM}" and stays distinguishable from "matched by face". Q2.
- Not-out groups by room: D groups by where the person "is on camera now" (D 4619). That is a claim nobody can make: room cameras never name a child (N2-FR-004), and rule 2 forbids carrying names by tracking. Group by the child's own room from People (N3-FR-001), headed "{room}" with no "on camera now". Staff have no room: one group "Staff | العاملون". Q14.
- Camera grid with "PEOPLE INSIDE" counts: D counts people per camera from sample numbers. The engine has per-room people-in-view counts for watched rooms only (slice 2). Q15.
- End: ask for confirmation when anyone is still not out (copy D's wording, section 3.2). The ended record becomes an incident of kind evac. N4-FR-001 lists "roll call" among the incident kinds.

## 4. Where Incidents is linked from (all of D)

| From | D line | What it does |
|---|---|---|
| Sidebar "Incidents \| الحوادث" | 5248 | Badge = open and not acknowledged (hidden while the engine is down, hidden when 0) |
| Bell popover footer | 3479, 4707, 4708 | "See all in Incidents → \| اعرض الكل في الحوادث ←"; `go('incidents', {incSel: null})` |
| Home attention list | 5229-5240 | Acknowledge there = acknowledge the incident (same ids n1..n8). Home is slice 1. |
| Rooms, one room, "Moments" list | 4346-4347 | Each moment opens that incident (`incSel`, period today or week); "All incidents in this room | كل حوادث هذه الغرفة" goes to month, that room, all kinds |
| Rooms, History tab alone bars | 4548 | week, kind alone, that room |
| Rooms, heat map cell | 4461 | period, alone, that room |
| Danger area, "entries" list | 4400-4401 | Opens that entry; "All entries in Incidents | كل مرات الدخول في الحوادث" = month, that area, kind danger |
| Insights tile "Alone today" | 4434 | today, alone |
| Insights incidents bars | 4481 | the period, all kinds |
| Insights "Average response" | 4484 | the period, slowest sort |
| Search (Ctrl K) | 4691 | group "Incidents | الحوادث", up to 4 hits, kind + place, opens that incident |
| Staff attendance (Roll call) | 1422, 4568 | see 3.1 |
Slice 4 owns Incidents and the overlay. Rooms (slice 2) and Danger areas links are already built or absent: shell.md 106 and danger.md 114 say the bell footer and "All entries in Incidents" are absent until this slice. Insights and Search are slice 5 (N5-FR-004). The search box and the "Mark all read" bell action are not slice 4.
Health (D) and Settings do not link to Incidents. Settings "Alerts" has nine rules (D 5188-5196: alone, unconf, ratio, danger, unknown, notauth, pkunsure, camera, daily report). Each rule's In-app chip decides whether Home lists the item. Incidents should list an alert whatever the chip says; Q16.

## 5. What this needs in the engine (code map)

Present and reusable (all LF):
- `engine/vg/alerts/store.py` 821-833 `ack`, `acked`: table `attention_ack(item_id, by_who, at)`. Gives "who" and "when". Time to acknowledge = ack `at` minus the incident's raised time. The ack table has no incident kind, no note, no resolve.
- `engine/vg/api/live.py` 4528 `attention()` (derived each read; only today's items; only kinds whose In-app chip is on; minus acked), 4720 `acknowledge()`. `_acked_ids` 2319. Item ids: `room:{room}:{kind}:{epoch}` (live.py 2219), `pickup:{row.id}`, `intrusion:{scene.id}`, `weapon:{id}`, camera `camera_item_id`.
- Sources of history: `room_alert` (id, room, kind alone|unconfirmed|ratio, started_at, raised_at, ended_at; `events/rooms.py` 93-102, `alerts_since` 534); `zone_scene` (start, end, peak, clip path and state; `events/zones.py` 49-60, clip states 81); `pickup_event` (result authorised|notAuthorised|notSure, reason, checked_by, checked_at; `events/pickups.py` 40-60, `CHECKABLE` 79); camera outages (`alerts/events.py` `camera_down`, `offline_cameras` 239-300; the camera rows in the delivery log, `alerts/store.py` 787 `last_camera_events`).
- Wire shape to copy: `AttentionItem` (`api/schemas.py` 1809-1828) and its console type; slice 3's pickup wire for the pattern.
- Permissions: `auth/deps.py` `ADMIN_PREFIXES` 86, `ADMIN_WRITE_PREFIXES` 124, `OPERATOR_WRITE_PATTERNS`. `/attention` is already open to both roles for writes (app.py 5743-5750).
- Console: `web/src/app/routes.tsx` 147 (`NotRunning page="incidents"`, Manager only), `web/src/components/NotRunning.tsx`, `AlertBell.tsx`, `TopBar.tsx`, `Sidebar.tsx`. Pickup's pages under `web/src/components/pickup/` and `rooms/` are the model for a v2 page.

New (does not exist):
1. An incident source that joins the four stores into one list with: kind, place, raised, ended (or "so far"), status, acknowledged by, acknowledged at, note, clip availability. History for week and month must survive after today. `attention()` only reads today, so a new reader over the stores is needed; do not copy rows into a second store that can drift (the AGENTS line about Home applies).
2. A note store: incident id, text, who, when. Writing it needs an audit entry first. Manager only (by path).
3. A roll-call store: record, per-person marks with how (face at a door, or by hand and who), start/end with who. Plus the exit door question (O4).
4. Incident kinds not raised by anything today: unknown adult (switched-off slot), roll call/evacuation (comes from item 3), "Pickup not sure" and "not authorised" are raised by slice 3 and fit. "Camera offline" exists.
5. CSV export; PDF incident file. Neither exists. D's toasts are fake (D 4521, 4525).

## 6. Sample data and typed values that must NOT ship

- `N_INC` rows i1-i9 and w1-w12 (D 3969-3978): all of them, with their notes ("Mai stepped out to the toilet..." D 3972; "Uncle visiting from Alexandria..." 3973; "Snack trolley arrived late..." 3975; i8, i9 pickup sentences 3970), names (Mai, Sara, Dina, Adam Fawzy, Samir Fawzy, Jana Saleh, Nadia Saleh) and their Arabic copies (D 4505).
- Counts and averages: 24 / 38 / 36 s (D 4526); "4 things needed attention today; 3 are still open." (D 4482); "Children alone is the most common incident; danger areas peaked on Wednesday." (D 4482).
- `N_PER` dates (D 3925-3929) and all day keys ("Thu 10", "Wed 9" ...).
- The fake room strip for past days (D 4516); the sample boxes and zone polygon on row thumbnails and the clip (D 4508, 4517); the 38% progress bar (D 1178).
- Evacuation: `staffOut`, `KF`/`KL`/`KAR` children's names, `seq` timetable, `spots`, "Garden camera ... No signal since 09:12", "Started 15:21:00 by Dina Fahmy", fixed `T = 134` (D 4597-4645, 4648, 4627), hard-coded rooms (`KROOM`), `N_WHERE` (D 3980).
- Dummy toasts: "Incident file downloaded (PDF)." (D 4521), "Incidents exported (CSV)." (D 4525). They claim a file that nothing made. Either build the file or leave the button out (rule 4).
- The privacy log rows "Incident file · Toddlers B · 10:14" and "watched ... clip" (D 3987). That log is not real yet (settings.md 63). Do not pretend it is; if a clip view or file download is built, say how it is logged, or say plainly it is not logged yet. Q17.

## 7. Parent-message and WhatsApp claims that must not ship
Incidents and the roll call screens contain no WhatsApp text in D. The claims live next door and arrive here through shared ids:
- Bell and Home item n8 (D 5236): "Sent quietly to Sara Adel · message waits for her check | أُرسل بهدوء إلى سارة عادل · الرسالة تنتظر تحققها" and the Pickup-not-sure incident i9 that it is the same thing as. Never say a message waits for the teacher's check or was sent quietly (N1-FR-008). Say "waits for a teacher's check" only about the check, never about a parent message.
- Alerts rule "Pickup match not sure" sub-line "Quiet note ... The parent message waits for her check. | ... رسالة الوالدين تنتظر تحققها." (D 5191-5194, rule pkunsure) is slice 1's card; make sure the same words do not appear in the incident detail.
- The Pickup log's "WhatsApp" column (D 1278) and `waL` (D 4929) are slice 3, already handled there.
- Reports and incident notices must carry no child's name and no picture when they leave the box (N5-FR-003; ALLOWED_FACTS in `alerts/events.py` 44-66 has `room`, never a child). Pickup incidents in the console do show the child and adult (door camera, allowed by slice 3).
- Nothing in the roll call may say a parent was told.

## 8. Conflicts, D vs spec vs owner decisions (one place)

| # | D says | Spec or decision says | Proposed |
|---|---|---|---|
| C1 | Two flows: evac (all, saved to Incidents) and staff roll call (saved to "staff register") | One emergency roll call, both roles, children and staff, saved as an incident (N4-FR-001/003) | One flow (the evacuation screen). Staff-only mode is optional and only a filter. Q1 |
| C2 | No manual mark, "Nothing to tick" | Manual mark with who (N4-FR-003) | Follow the spec; design the control. Q2 |
| C3 | Teacher sees Incidents (today only, no notes) | Teacher list omits Incidents (spec 29-31, N1-FR-002); route is Manager only now (routes.tsx 147); search for Teacher includes incidents (D 4694) | Q5 |
| C4 | Week excludes today | Scenario 1 wants "yesterday" in the week view | Q6 |
| C5 | Only long can't-confirm (5 min) and ratio (15 min) are listed | Every alert is an incident (N4-FR-001); ratio delay 5 min default (Assumptions) | List every alert that was raised. Q7 |
| C6 | Unknown adult is a live kind with a tile and sample rows | Slice 3 decision 7: switched-off slot | Q8 |
| C7 | Exit "gates" match children by face | Children are recognised only at arrival or pickup doors (N3-FR-003) | Q4 |
| C8 | Alone alert default 30 s (D Alerts text) | Assumptions: 60 s default; N2-FR-011 notice on every alone alert | Use the room's real delay; add the "not yet checked on real video" line |
| C9 | A person is "on camera now" in a room | N2-FR-004, rule 2 | Group by the child's own room from People. Q14 |
| C10 | Roll call "saved in the staff register" | No such register exists | Say what is true: the record is kept in Incidents. |
| C11 | Pickup check (slice 3) does not change incident count in D (D 5242 vs 5246) | Engine drops the item once checked | A checked pickup incident counts as acknowledged, by the checker. Q9 |
| C12 | Acknowledge only; no Resolve | Three states (N4-FR-001) | Q3 |
| C13 | Evac "Cameras" grid shows people per camera | Honest counts only (rule 5) | Q15 |
| C14 | Notes have no author or time | Audit and rule 11 spirit | Store and show who and when |

## 9. Owner questions (recommended answer each)

1. **One flow or two?** D has "Emergency evacuation" (header, children and staff) and a staff-only "Roll call" (Staff attendance). The spec has one "emergency roll call". Recommend: ship one, the header button, label "Emergency evacuation | إخلاء طارئ" as D draws it, for both roles. Keep the Staff attendance Roll call button hidden. Add the "Emergency evacuation" chip to the Incidents filters.
2. **Manual mark.** D says "Nothing to tick" but the spec needs a hand mark. Recommend: tapping a name in "Not out yet" asks "Mark {name} as out?", then moves them to "Out safely" with "marked by hand by {who}" instead of a gate name. Anyone can do it, both roles. A mark can be undone by the same person for 10 seconds, nothing else is deleted.
3. **Resolved.** Recommend no new button: resolved = acknowledged AND the situation ended (that is what D's samples show). An ended but unacknowledged incident stays "Open". An acknowledged one that is still going stays "Acknowledged".
4. **Which doors count as "exit doors"?** Recommend: no new door type. The roll call counts a recognised face at any door already marked arrival or pickup (children and adults), and staff faces at any attendance camera. The screen says "Only people seen at a marked door are counted out." Everyone else stays "Not out yet" until marked by hand. If you want a true exit-door kind, it is a slice-3 change (door table) and children's faces at a non-pickup door.
5. **Teacher and Incidents.** D lets a Teacher open Incidents (today only, no notes). The spec's Teacher list leaves it out. Recommend: follow D. A Teacher can read today and acknowledge, a Manager adds notes. Update the spec line 29-31, N1-FR-002, and the route (`RequireRole` off, path rule for notes).
6. **"Week".** D = earlier days only. Recommend: Week = the last 7 days including today, Month = this calendar month including today; the cover line says the dates.
7. **Which alerts become incidents?** Recommend: every alert that was raised (rooms, pickup, danger, camera) becomes one, with no 5/15-minute filter, and the footer rule line is dropped. If you want the filter, tell me; I would then show the raised-but-short ones nowhere, which hides what the bell already showed.
8. **Unknown adult.** It is a switched-off slot. Recommend: remove the tile and the chip until the owner's adult-or-child model exists; the Average-response tile takes its place in the row (four tiles).
9. **Pickup incidents and the teacher's check.** Recommend: the teacher's check on a Not-authorised or Not-sure pickup row IS the acknowledgement (who = checker, time = check time). The incident panel shows the child, adult, result and reason and a link "Open in Pickup log".
10. **Wording for empty and not-running states** (D has none). Recommend: "Nothing needed attention in this period. | لم يحتج شيء إلى انتباه في هذه الفترة." for empty, and a plain amber notice for a source that is down, naming it.
11. **Names in the status badge.** Recommend: first name only, as D shows, full name in the detail panel.
12. **Notes.** Recommend: a Manager note keeps its writer and time and shows "Dina Fahmy · 15:31" under the box. Teachers only read. Saved when the box loses focus, with a small "Saved" mark (D has none).
13. **Who is "in the building".** Recommend: children seen at an arrival door today and not yet picked up, plus staff seen today and not excused. Add one line on the screen: "Children whose face was not read at the door today are not on this list." and a manual "Add someone" for the rest. Without it, a child missed at the door is invisible in an emergency.
14. **Not-out grouping.** Recommend: children by their room (People), staff in one group, no "on camera now". 
15. **Camera grid.** Recommend: slice 4 ships the list, the counts and the timer first. The grid shows only each camera's real live picture and its real online or offline state ("Check by hand" for offline), with NO "people inside" number. People counts per room can come later from the room counter. 
16. **In-app switch.** Home hides an alert if its In-app chip is off. Recommend: Incidents lists it anyway; the chip only controls Home and the bell.
17. **Clips and PDF and CSV.** Recommend: watch-clip only where a saved clip exists (danger areas today); no PDF in this slice (leave the button out); a real CSV for Managers (kind, place, times, status, who, seconds) with no child's name; and a plain line "Views of clips are not logged yet" until the privacy log exists.
