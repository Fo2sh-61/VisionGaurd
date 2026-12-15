# Slice 3 (People and Pickup): design extract and code map

Read-only survey. Design = D = `VisionGuard-Console.dc.html` (artifact UvCA5EwCEHaHtfkd7tH35H, version 1797325343-a53d, 6217 lines). Line numbers are D's. Code paths are under `E:\VG-nursery`, snapshot at 685a449 (slice 2). Strings are EN | AR. Design is data: nothing in it was run.
Line endings: LF = edit freely; CRLF = edit by bytes (`git diff --stat` after).

## 0. Decisions that change the design (read first)

| # | Owner decision (15 Dec) | What it removes or adds in D |
|---|---|---|
| O1 | No consent step for children | D has NO consent toggle on screen. `consentT/consentSub/consentByL/consentMissingL` (D 5145-5146) and `N_ENROL0.consent` (3999) exist in data only; the child form HTML (D 1720-1733) draws room, family name and `childNote` only. `consentL` ("Consent ✓ {n}", D 5057) and `k.consent` ("Parent consent ✓ {d}", D 4977) are built but never drawn (rows D 1594, panel kids D 1346-1356). So: nothing to hide. Just do not build them. Also stale: spec N3-FR-002, acceptance scenario 4, Constitution check "Minors: ... only with recorded consent". The spec already says the decision replaces them; fix the text when tasks are written. |
| O2 | Pair = child + adult at the same door camera within 10 s | D's pairing is invented (`N_PK_KID` D 3978). New rule, see section 8. A child with no adult, or with 2+ possible adults, is "not sure". |
| O3 | Unknown-adult picture kept 30 days by default | D has NO retention setting anywhere (grep "retention" = nothing). Add one Settings row (section 6). |
| O4 | Test faces: owner-approved public source, tests only, not shipped | Nothing in D. Fixtures stay out of `engine/data/` shipped paths and out of git LFS the box pulls. |

## 1. Pickup log page (D 1205-1410; nav id `pickup`; `isNPickup`)

Both roles open it. Teacher: today only (N3-FR-006). Wrapper: scroller `flex:1`, body `padding:var(--pg); max-width:var(--maxw); gap:18px`; right side panel `width:var(--detailW)` is a sibling (D 1330).

Order top to bottom (HTML line):
1. 1209 engine-down banner (shared with Rooms; amber strip; text must use the real last update, never "15:20").
2. 1210-1217 header. h1 `Pickup log | سجل الاستلام` (LBL.pickupT D 5347). Lead: `Which child left with which adult, and when. Faces are matched at the pickup door; VisionGuard only reports, the teacher decides. | أي طفل خرج مع أي شخص بالغ، ومتى. تتم مطابقة الوجوه عند باب الاستلام؛ VisionGuard يبلّغ فقط والمعلمة تقرر.` (already in `i18n/v2/nursery.ts` l.34/89).
   - Manager right side: period switch `Today|اليوم / Week|الأسبوع / Month|الشهر` (`N.PX.sw` D 4419, 4588) and primary `Export CSV | تصدير CSV` (`t.export`; handler is only a toast in D, D 4958). **Correction to placeholders.md:** the header segmented control is the PERIOD switch, not "Pickups / Morning arrivals". That one is lower (item 8).
   - Teacher: chip `Teachers see today only. | ترى المعلمات اليوم فقط.` (D 5378 roPickup). True once the box enforces it.
3. 1218 early banner (chip colour `var(--chip)` / `var(--ac2)`, 13px/600): `Pickup window starts at 13:30. Earlier arrivals are still listed. | تبدأ نافذة الاستلام الساعة 13:30. يظهر الوصول الأبكر أيضًا.` (D 5331). In D it is a review toggle (`ns==='early'`). Real rule to build: show when today has a row earlier than the pickup window start (Settings). 13:30 must come from Settings, not text.
4. 1219-1233 live door strip. Title with red pulsing dot `Pickup door · live | باب الاستلام · مباشر`; note `Children and adults are matched at the pickup door 13:30–16:30, and at the main entrance 07:30–09:00. | تتم مطابقة الأطفال والبالغين عند باب الاستلام 13:30–16:30، وعند المدخل الرئيسي 07:30–09:00.` (D 5348). Grid is 3 columns (`repeat(3,...)`), one 16:9 tile per camera that has the `pickup` feature (D has 2: n12 "Pickup door", n14 "Pickup door · street side"). Tile: name left, status right `Live | مباشر` (green dot; `camOk`), bottom-left badge `AI · {badge}` (D 1230), bottom-right reading: `Child + adult matched | مطابقة الطفل والبالغ` (n12) or `Watching | مراقبة` (n14) (D 5364). Click opens the camera full view with the list of door cameras. The time windows in the note must be the real Settings windows.
   - Tile overlay (D `AIX` 4768-4777, `aiOf` 4779): dashed door polygon, boxes with labels. n12 sample: adult box label `Ahmed Hassan · grandfather`, child box label `Youssef Hassan`, green; n14 unlabelled grey boxes; unknown adult = amber box `UNKNOWN ADULT | بالغ غير معروف` (D 5352 `unknownBoxL`, panel D 1393). Colours: green `#3ec776` (label text `#0b1f14`), amber `#dfa23f` (`#1f1606`), red `#e5564a` (`#fff`). Rule 3: own overlay `_boxes(camera_id, "pickup")`.
5. 1235 off card: `Pickup log isn't switched on for any camera. A manager can turn it on in System health. | سجل الاستلام غير مفعّل على أي كاميرا. يمكن للمديرة تفعيله من حالة النظام.` Text only. Slice 1 used its own "isn’t running yet" sentence; once the worker exists use this one (now true: a Manager can switch it on in Cameras).
6. 1238-1247 six tiles (grid 6 cols, tile = button, 2px border coloured when selected):

| # | Label EN | AR | Colour | Note | Click |
|---|---|---|---|---|---|
| 1 | `Pickups today` (other day: `Pickups that day | استلام ذلك اليوم`) | `استلام اليوم` | tx | none | clears the tile filter |
| 2 | `Children still here` | `أطفال ما زالوا هنا` | tx | `74 enrolled · 3 not arrived` (fake, build from counts: `{n} enrolled · {m} not arrived` / `{n} مسجّلًا · {m} لم يصلوا`) | switches to Morning arrivals |
| 3 | `Need a look` | `تحتاج نظرة` | amber | `1 not sure · 1 not authorised` / `1 غير متأكد · 1 غير مصرّح` | filter rows `low` or `notauth` |
| 4 | `Unknown adults` | `بالغون غير معروفين` | amber | none | filter unknown |
| 5 | `WhatsApp sent` | `رسائل واتساب أُرسلت` | green | D shows `—` and `WhatsApp not connected | واتساب غير متصل` when not connected | filter sent |
| 6 | `Late pickups` | `استلام متأخر` | red | `after 16:30 | بعد 16:30` | toggles the late filter |

   Tile 5 can never be anything but `—` in this slice (no WhatsApp). Recommendation: draw it exactly as D does when not connected (it is the design's own honest state), or omit it. Do not make it a filter. Tile 6's "16:30" is the pickup window end (Settings), not text.
7. 1248-1275 (normal state only). Two cards, grid `N.PX.cols` (1 column on Today, 2 columns on Week/Month):
   - `Pickup rush | ذروة الاستلام` + right text `Pickup window 13:30–16:30 | نافذة الاستلام 13:30–16:30`; one-line take (D: `Busiest so far 15:00–15:10, with 6 pickups. | الأكثر ازدحامًا حتى الآن 15:00–15:10 بـ6 استلامات.`); 20 bars, one per 10 minutes from 13:30 to 16:40, window shaded, bars after the window red, tooltip `{time} · {v} pickups | {v} استلام`, future bars `later today | لاحقًا اليوم`. Data = count of pickup rows per 10 min. All sample arrays (`N_RUSH` D 3960) must not ship.
   - Week/Month only: `Late pickups by family | الاستلام المتأخر حسب العائلة`, cover = period text, a take line (D: `3 late pickups this week, 2 by the Saleh family.`), columns `Family | العائلة`, `Late pickups | مرات التأخر`, `Latest | الأحدث`; row click goes to that day filtered by family. Samples `N_LATE_FAM` D 3967 must not ship.
   - Both cards are beyond the N3 requirements (they are Insights-like). They are cheap (counts over the same rows); decide to build in slice 3 or defer to slice 5, but do not draw empty. Flag.
8. 1262 views segmented (Manager and Teacher): `Pickups | الاستلام` / `Morning arrivals | الوصول صباحًا`.
9. 1264-1273 filters (Pickups view only): `Date | التاريخ` date input (Manager only, `canDate = !teacher`), `Family | العائلة` select with first option `All families | كل العائلات`, search `Find an adult or family | ابحث عن بالغ أو عائلة` (matches adult name EN+AR, family, child names, the word "unknown"). Past day note (1275): `Showing {d} — as it was recorded that day. | عرض {d} — كما سُجّل في ذلك اليوم.`
10. 1277-1304 Pickups table. Grid `.5fr 1.6fr 1.6fr 1.15fr .35fr 1fr`. Columns: `Time | الوقت`, `Child | الطفل`, `Left with | خرج مع`, `Face match | مطابقة الوجه`, `Clip | مقطع`, **`WhatsApp`** (last column, D 1278). Row:
    - Time: `HH:MM`, tabular.
    - Child: round 30px avatar (amber tint) with initials, `+N` badge for siblings; name line (siblings of one family joined `Youssef & Lina Hassan | يوسف ولينا حسن`, else joined with ` · `); sub-line = room(s). No child: `No child left | لم يخرج أي طفل` (grey).
    - Left with: square 30px avatar (initials, chip colour) or amber `?` for unknown (frame bg, amber outline); name (amber when unknown: `Unknown adult | شخص بالغ غير معروف`); sub `relation · {f} family` e.g. `grandfather · Hassan family | الجد · عائلة حسن`, unknown: `Not on any list | ليس ضمن أي قائمة`; extra chips: amber `Permission ended {d} | انتهى التصريح {d}` and red `⏱ Late · {HH:MM} | متأخر · {HH:MM}`.
    - Face match chip (11.5px/700, radius 6) plus 11px note below. See section 2.
    - Clip: 30x26 `▶` button, `Watch clip | شاهد المقطع`. D shows it on every row; spec assumption says absent where no clip was saved (no dead button).
    - Last column in D: WhatsApp state text (`Not connected | غير متصل` grey when WhatsApp is off; else `Sent ✓`, `Waiting for check`, `Not sent ⚠`, `No message`) and, when the row needs a look, an amber `Acknowledge | تم الاطلاع` button (`canAck`, D 1296). **Slice 3: replace the WhatsApp text by nothing, keep the Acknowledge/check button** (section 4).
    - Row background: selected `var(--chip)`; not authorised and unchecked `var(--rd-bg)`; unknown or not sure and unchecked `var(--am-bg)`; else transparent; hover `var(--panel)`. Row click opens the side panel.
    - Empty row: `No pickups recorded on this day. | لا استلام مسجّل في هذا اليوم.` (D 5331 / 4955); filtered-out: `No one matches. | لا توجد نتائج.` (`t.noMatch`).
    - Footer 1303: `Showing {n} of 23 pickups today · each row is one child leaving with one adult | عرض {n} من 23 استلامًا اليوم · كل صف طفل خرج مع شخص بالغ` (the 23 is fake; use the real day total; other days say "that day").
11. 1305-1333 Morning arrivals view. Search `Find a child | ابحث عن طفل` (max 420px), table grid `1.6fr .9fr .5fr 1.2fr 1fr 1.4fr`: `Child | الطفل`, `Room | الغرفة`, `Arrived | وصل`, `Brought by | أحضره`, `Face match | مطابقة الوجه`, `Now | الآن`. Sorted by arrival time, absent last. `Now` values: `Not arrived | لم يصل` (grey, match `—`), `Still here | ما زال هنا` (green), `Left {t} with {n} | خرج {t} مع {n}` (grey). Row click jumps to that child's pickup row. Footer: `16 of 74 children shown · 71 arrived today, all recognised at the main entrance between 07:30 and 09:00. | عرض 16 من 74 طفلًا · وصل 71 اليوم، وتم التعرّف عليهم جميعًا عند المدخل الرئيسي بين 07:30 و09:00.` (all numbers fake; also "all recognised" is a claim the box cannot make: say how many were recognised and how many were held).
12. Loading: 7 skeleton rows (D 1281-1283); only for a real load.

### Side panel (D 1330-1410, two shapes)

**Known adult (`PD.known`, 1332-1389)**: header 56px initials square, name (18/700), sub `relation · family`, close `×` (`t.close`).
- Flag box (1340-1346), left border 4px: 
  - not authorised, red: title `Not authorised for this child | غير مصرّح له باستلام هذا الطفل`; text `{a}'s permission ended {d}. A clear alert went to the manager and the room teacher at {t}. VisionGuard only reports — the teacher decides what to do. | انتهى تصريح {a} في {d}. أُرسل تنبيه واضح إلى المديرة ومعلمة الغرفة في {t}. VisionGuard يبلّغ فقط — والمعلمة تقرر ما تفعله.`; button `Seen, I am handling it | تمت المشاهدة، سأتابع`.
  - not sure, amber: title `Not sure · {p}% match | غير متأكد · مطابقة {p}%`; text (D 4980) `The child faced away from the camera, so VisionGuard took the nearest match and sent a quiet note to {n}. The WhatsApp message waits until she checks. | كان الطفل يدير وجهه عن الكاميرا، فاختار VisionGuard أقرب مطابقة وأرسل تنبيهًا هادئًا إلى {n}. رسالة واتساب تنتظر حتى تتحقق.` **"faced away" is invented; the reason must be what the box really knew** (score below the line, or no adult, or two adults) and the WhatsApp sentence must go. Button `Looks right, send the message | المطابقة صحيحة، أرسل الرسالة` -> must become a plain confirm (see section 4).
  - done line: `Checked ✓ · message sent to the parents | تم التحقق ✓ · أُرسلت الرسالة للوالدين` -> untrue now. Use `Checked ✓` + who and when (recorded).
- Section `Child who left | الطفل الذي خرج` (`Children who left | الأطفال الذين خرجوا` if 2+) with a card per child (click opens the child's profile): 44px avatar, name, room, match chip, `Arrived {t} with {n} | وصل {t} مع {n}`, `Face photos from {d} | صور الوجه من {d}`. (`Parent consent ✓` is built in D but not drawn: skip.)
- Chips: `Authorised since {d} | مصرّح له منذ {d}`, `Valid until {d} | صالح حتى {d}` (only if the date is still to come), red-on-amber `Permission ended {d}`, and `★ First time this adult picked up | أول مرة يستلم فيها هذا البالغ` (`N.firstTime`, D 5134-ish).
- `Adults allowed to collect {child} | البالغون المسموح لهم باستلام {n}` (first name), list rows `name · relation` left, right `Allowed | مسموح` (green) / `Until {d} | حتى {d}` (green) / `Ended {d} | انتهى {d}` (red).
- Adult history card (`N.HA`, D 4373-4391, shell on 4400): title with period switch (week / month), big stat `{n}/{d}` + `days picked up | أيام استلام`, take line (`Collects {k} on most days, usually {a}–{b}. | يستلم {k} في أغلب الأيام، عادة {a}–{b}.` + `1 late pickup after 16:30.` + `Today was not the usual time. | اليوم لم يكن في الوقت المعتاد.`; ended: `No pickups since the permission ended {d}. Today is the first one.`), a dot-per-day chart (shaded usual band, dashed red 16:30 line labelled `16:30 late | 16:30 تأخير`, red dots when late), legend `Pickup time each day · shaded = usual · dashed = 16:30, late after it | وقت الاستلام كل يوم · المظلل = المعتاد · المتقطع = 16:30، بعده تأخير`, up to 3 clip thumbnails `Left with {k} | خرج معه {k}`. Needs history rows; where there are none: `No pickups yet. | لا استلام بعد.` Beyond N3 core: build the stat, the take and the days list; clip thumbnails only if clips exist.
- 1381-1388 `WhatsApp for this pickup | واتساب لهذا الاستلام` message list + `Resend message | أعد إرسال الرسالة`: **do not build**.
- Buttons: `▶ Watch clip | شاهد المقطع`, Manager only `Open profile | افتح الملف`.

**Unknown adult (`PD.unk`, 1391-1409)**: title `Unknown adult | شخص بالغ غير معروف`, sub `Pickup door · {t} | باب الاستلام · {t}`, 16:9 frame with one amber box labelled `UNKNOWN ADULT`, caption `{camera} · {time}`; note on amber bg `This face is not on the authorised list. Nobody was named and no message was sent. | هذا الوجه ليس ضمن قائمة المصرّح لهم. لم يُذكر أي اسم ولم تُرسل أي رسالة.`; buttons `▶ Watch clip`, `Acknowledge | تم الاطلاع` (if not acked), Manager `+ Add as authorised adult | أضِف كبالغ مصرّح له` (opens Add a person with type adult, camera = the pickup camera, photo 1 = the snapshot, note `Photo 1 is the snapshot from the pickup door at 15:04. | الصورة 1 هي اللقطة من باب الاستلام عند 15:04.` D 5141).
  - Frame here = the kept unknown-adult picture (O3, 30 days). After it is purged the frame must say so (`The picture was deleted after 30 days.` is NEW wording, not in D) and the row stays.

## 2. Match states and colours (D `matchL` 4924-4926, `pkConf` 4927, row colours 4939-4941)

| State (engine) | Chip EN | AR | Chip colours | Note under chip | Row bg |
|---|---|---|---|---|---|
| authorised, sure (`high`) | `Sure · {p}%` | `متأكد · {p}%` | text `--ac` on `--chip` | none | none |
| not authorised (`notauth`) | `Not authorised for this child` | `غير مصرّح له باستلام هذا الطفل` | `--rd` on `--rd-bg` | `Clear alert sent | تم إرسال تنبيه واضح` | `--rd-bg` until checked |
| not sure (`low`) | `Not sure · {p}%` | `غير متأكد · {p}%` | `--am` on `--am-bg` | `Quiet note to {teacher} | تنبيه هادئ إلى {n}` | `--am-bg` until checked |
| unknown adult | chip `No match on the list | لا مطابقة في القائمة` (child cell: `No child left`) | | `--am` on `--am-bg` | none | `--am-bg` until acknowledged |

- "Not authorised" in D is only "permission ended". The reason text sits in the adult cell as the amber chip `Permission ended {d}`. Spec scenario 1 wants the log to say "not authorised · permission ended 30 Jun 2026". Build the reason as data (`reason: 'ended' | 'notLinked'`, `ended_on`), and render: chip = `Not authorised for this child`, note = reason. `notLinked` ("adult is enrolled but not allowed for this child") has NO wording in D: new sentence, flag to owner (suggest `Not on this child's list | ليس ضمن قائمة هذا الطفل`).
- Validity rule in D (4936): `ended = until < today` (the date itself is still valid). Copy it: valid through the `valid until` day.
- Percent: D prints a match percent (98, 71...). The gallery gives a cosine score, not a probability (rule 5). Decide the label before building. Safest: print the score as `Sure` / `Not sure` plus the score as `match {p}%` only if documented in a tooltip that it is a similarity score. Flag.
- Colour tokens: `--ac` green, `--rd` red, `--am` amber, `--tx3` grey, `--chip`, `--rd-bg`, `--am-bg`. Rule 1: green = face. A pickup row is face-only; there is no blue (clothing) here.
- Sort: newest first. Siblings: one adult leaving with two children = ONE row with two children in D (`kids.length > 1`, `+1` badge, "Youssef & Lina"); spec edge case says "every child gets their own pickup row". **Conflict: D groups siblings in one row, the spec wants one row per child.** Owner wording in the spec footer ("each row is one child leaving with one adult") agrees with the spec. Follow the spec (one row per child) and keep the `+N` sibling badge out, or flag. Flag.

## 3. Teacher check flow (D 1340-1346, 4980-4982, 4939-4941)

1. Row or alert for a `low` (not sure) or `notauth` match appears (bell: `Pickup · quiet note`, grey tone; for `notauth` red `Pickup log` item, see section 7).
2. Teacher (or Manager) opens the row. Panel shows the flag box and the button (`Looks right, send the message` for not sure, `Seen, I am handling it` for not authorised).
3. Press -> row marked checked: background clears, button gone, done line shown, toast `Acknowledged — recorded under your name. | تم التأكيد — سُجّل باسمك.` (D 5239 `ACKED`).
4. Slice 3 version: the check is only "a person looked". It must save who and when BEFORE the write (rule 11 style: `self._log(...)` first). It must NOT send a message and must NOT say it did. For a `low` match, a teacher should also be able to say who it really was? D does not draw that (only confirms). Keep to D: confirm only. If the match was wrong, the row stays "not sure" and checked; correction is a later item. Flag as a gap (a wrong "most likely" name can stay in the log forever).
5. Unknown adult row: `Acknowledge` (row button or panel button) -> same record. D also removes the matching bell item `n3`.
6. Teachers may check/ack (Teacher can acknowledge alerts, N1-FR-002). Manager too. Both audited.

## 4. People page (D 1556-1792; nav id `people`; Manager only)

h1 `People | الأشخاص` (D 5351 `staffT`). Lead `Everyone the cameras know by face: staff, children, and the adults allowed to pick them up. Open anyone to see their profile. | كل من تعرفه الكاميرات بالوجه: العاملون والأطفال والبالغون المسموح لهم باستلامهم. افتح أي شخص لرؤية ملفه.` Sub-line `Children are recognised at the entrance and the pickup door only. | يتم التعرّف على الأطفال عند المدخل وباب الاستلام فقط.` Button `+ Add a person | إضافة شخص`. Tabs `Directory | الدليل` / `Teams | الفرق`.

**Directory (1572-1611)**
- Ending tile (button, D 5115): number + `⏳ Permissions ending in 30 days | تصاريح تنتهي خلال 30 يومًا`; click toggles a filter (type = adult, only those ending). Rule in D: `until >= today and until <= 2027-01-12` (hard-coded 30 days window from the design's "today"); real: `today <= until <= today + 30 days`, not already extended.
- Type chips with counts: `All | الكل`, `Staff | العاملون`, `Authorised adults | البالغون المصرّح لهم`, `Children | الأطفال`. Selects: team `All teams | كل الفرق`, family `All families | كل العائلات`. Search `Find a person | ابحث عن شخص`.
- Table cols (7): `Name | الاسم`, `Type | النوع`, `Role or relation | الدور أو الصلة`, `Team or family | الفريق أو العائلة`, `Face photos | صور الوجه`, `Today | اليوم`, actions `Profile | الملف`, `Edit | تعديل`, `Remove | إزالة`.
  - Name cell: avatar (chip colours for staff and adults; amber tint for children), name; child sub-chip `📷 Photos from {d} · retake | صور من {d} · أعد التصوير` when the photos are over about 3 months old (D 5058, rule: `photos < 2026-09-13`, i.e. 3 months); adult chips `Permission ended | انتهى التصريح` (amber) and `⏳ Ends {d} | ينتهي {d}` with a button `Extend | تمديد` (`N.extendL`; D 5115 toast `{n}: permission extended to 30 Jun 2027.` — the extension date is hard-coded in D; real needs a date input or a "+1 year" rule: ask owner).
  - Type text: staff `Staff | عاملة`, adult `Authorised adult | بالغ مصرّح له`, child `Child | طفل`.
  - Role/relation: staff role (`Manager|مديرة`, `Teacher|معلمة`, `Assistant|مساعدة`, `Nurse|ممرضة`, `Driver|سائق`, `Cook|طاهية`); adult relation (`grandfather|الجد`, `grandmother|الجدة`, `mother|الأم`, `father|الأب`, `nanny|المربية`, `driver|السائق`, `aunt|الخالة`); child = room name.
  - Team/family: team `Babies team|فريق الرضّع`, `Toddlers team|فريق الدارجين`, `KG team|فريق الروضة`, `Support|الدعم`; family `{f} family | عائلة {f}`.
  - Face photos: `5/5` (D constant: real = usable photos / 5).
  - Today: staff `Arrived {t} | وصلت {t}`; adult `Picked up {t} | استلم {t}` or `—`; child `Not arrived | لم يصل`, `Left {t} | خرج {t}`, `Arrived {t} | وصل {t}`.
  - Remove asks inline in the row: `Remove {n}? Their face photos are deleted and they stop being recognised. Past records stay. | إزالة {n}؟ تُحذف صور الوجه ويتوقف التعرّف عليه. تبقى السجلات السابقة.` with `Remove` and `Keep | إبقاء`. This text already matches O1 (erase face data and links). "Past records stay" means past pickup rows keep the child/adult NAME as text (snapshot), not a link.
  - Footer `Showing {n} of {m} | عرض {n} من {m}` (m fake 14/60/74/148; use real).
- **Teams tab (1612-1624)**: card per team: team name, `{n} people | {n} أشخاص`, `{n} on site today | {n} في الموقع اليوم`, big `{pct}` + `attendance, last 30 days | الحضور خلال آخر 30 يومًا`, bar, button `See who's in it → | اعرض الأعضاء ←`. Teams D 5121: Babies 3, Toddlers 3, KG 4, Support 4 (sample). The percentages `98%`... are fake: from real sightings or show `—`. Already exists in slice 1 as groups (`getGroups`).

**Profile page (1625-1684; `PF`)**: back `← Back | → رجوع`; header avatar, kind label (`Staff|عاملة`, `Authorised adult|بالغ مصرّح له`, `Child|طفل`), h1 name, sub, status chip (`Allowed to collect | مسموح بالاستلام`, `Permission ended | انتهى التصريح`, child: `Not in today | لم يحضر اليوم`, `Left {t}`, `Here now | هنا الآن`), Manager buttons `Edit | تعديل`, `Remove | إزالة` (inline confirm as above).
- Left column cards: `Today | اليوم` facts; relations list (`Also in the {team} | أيضًا في {t}` staff; adult `Can collect | يمكنه استلام` -> children (click opens child); child `Who can collect {n} | من يمكنه استلام {n}` -> adults with `Ended {d}` red or relation); `Face photos | صور الوجه` with date `Taken {d} | التُقطت {d}`, 5 silhouette slots all ticked, old warning `Over 3 months old. Retake them so matches stay sure as the child grows. | أقدم من 3 أشهر. أعد التصوير لتبقى المطابقة مؤكدة مع نمو الطفل.`, link `Retake photos → | إعادة التصوير`.
- Child facts: `Arrived | وصل` (`{t} with {n} | {t} مع {n}`), `Left | خرج`, `Room | الغرفة`, `Brothers and sisters | الإخوة`. Adult facts: `Pickup | الاستلام` (`Picked up {k} · {t}`, `Not here today | لم يأتِ اليوم`), `Allowed until | مسموح حتى` (`Ended {d}` red, date, `No end date | بلا تاريخ انتهاء`), `Parent numbers | أرقام الوالدين` (masked `+20 1•• ••• ••12`), `WhatsApp | Pickup messages on` (**drop**).
- Right column: staff = staff history (slice 1 `HS`); adult = pickup history card (section 1); child = `Last 7 days | آخر 7 أيام` table cols `Day | اليوم`, `In | دخول`, `Out | خروج`, `Collected by | استلمه` (+ notes `late`, `not authorised`, `not sure`), note `Inside rooms children are counted, not named, so this shows only arrival and pickup. | داخل الغرف يُعدّ الأطفال ولا تُذكر أسماؤهم، لذلك يظهر هنا الوصول والاستلام فقط.` Child last-7-days rows in D are invented from a seed (D 5093): build from real rows only; days with no record show `—`.

## 5. Add a person (D 1685-1790; `NEn`, steps `1 · Who is this? | 1 · من هذا؟`, `2 · Photos | 2 · الصور`, `3 · Saved | 3 · تم الحفظ`)

Title `Enrol a face | تسجيل وجه` (new) or `Edit staff member | تعديل عضو العاملين`, `Edit child | تعديل بيانات طفل`, `Edit authorised adult | تعديل بالغ مصرّح له`. Back link `← People | → الأشخاص`.

**Step 1 (1691-1733)**: heading `Who is this? | من هذا؟`; 3-way segmented `Staff | عاملة`, `Authorised adult | بالغ مصرّح له`, `Child | طفل`; `Full name | الاسم الكامل` (required: Next is disabled-looking at opacity .5 until a name is typed, D `nextOp`). Per kind:
- **Staff**: `Role | الدور` select (Teacher, Assistant, Nurse, Driver, Cook, Manager) and `Team | الفريق` select. (Slice 1 has staff enrol already; keep it.)
- **Authorised adult**: `Relation | الصلة` select (Mother `أم`, Father `أب`, Grandparent `جد أو جدة`, Aunt/Uncle `خالة أو عم`, Nanny `مربية`, Driver `سائق`, Other `أخرى`), `Family name | اسم العائلة` (text; this is what links the adult to the children of that family: D matches adults to children by `family` string), `Parents' WhatsApp numbers | أرقام واتساب الوالدين` (1 to 3 tel inputs, `+ Add a number | إضافة رقم`, placeholder `+20 1•• ••• ••••`, help `These numbers receive the pickup message. Up to 3. | تتلقى هذه الأرقام رسالة الاستلام. حتى 3 أرقام.`), `Valid until (optional) | صالح حتى (اختياري)` date, toggle `Send pickup messages for this adult | أرسل رسائل الاستلام لهذا البالغ` + sub `Parents get one WhatsApp message each time this adult is seen at the pickup door. | يتلقى الوالدان رسالة واتساب واحدة في كل مرة يُرى فيها هذا البالغ عند باب الاستلام.`
- **Child**: `Room | الغرفة` select (all rooms except the garden in D: rooms from slice 2, not a fixed list), `Family name | اسم العائلة`, note `Recognised at the entrance and the pickup door. Retake photos every 3 months as children grow. | يتم التعرّف عليه عند المدخل وباب الاستلام. أعد التصوير كل 3 أشهر لأن الأطفال يكبرون.` No consent control (O1).
- From-snapshot note (adult enrolled from an unknown-adult row): see section 1.
- Buttons: new = `Next: photos | التالي: الصور` + `Cancel | إلغاء`; edit = `Save changes | حفظ التغييرات` + `Retake photos | إعادة التقاط الصور` + `Cancel`.

**Step 2 photos (1735-1776)**: left: `Camera | الكاميرا` select (door cameras: pickup cameras + staff entrance; D `camOpts ['n12','n13','n14']`), live picture with `LIVE | مباشر` badge, hint `Look at the camera, one person at a time | انظر إلى الكاميرا، شخص واحد في كل مرة`, face box overlay, buttons `Capture | التقاط`, `Upload photos | رفع صور`. Right: name + `{n} of 5 usable photos | {n} من 5 صور صالحة`, 5 slots each `✓ Usable | صالحة`, `Waiting for a photo | في انتظار صورة`, or bad with reasons `Face too small — step closer | الوجه صغير جدًا — اقترب`, `Blurry — hold still | مهتزة — اثبت`, `Snapshot | لقطة`, `Retake | إعادة`; `Save | حفظ` (opacity .5, tooltip `Save needs 5 usable photos | يحتاج الحفظ إلى 5 صور صالحة`) and `Cancel`. Leave guard: `Leave without saving? The {n} photos taken so far will be discarded. | المغادرة دون حفظ؟ ستُحذف الصور الملتقطة ({n}).` with `Leave | مغادرة` / `Stay | البقاء`.
- This is exactly the existing Enrolment Studio (floor of 5 photos, `enrolment.py`). Reuse `Enrol.tsx` (615 lines, LF). Only change: types offered.

**Step 3 saved (1777-1788)**: ✓, `{n} can now be recognised. | يمكن الآن التعرّف على {n}.`, adult: `Pickups by this adult are logged, and parents get the WhatsApp message. | يُسجّل استلام هذا البالغ، ويتلقى الوالدان رسالة واتساب.` (**second half untrue now; use `Pickups by this adult are logged.`**), others `Arrivals are logged from the staff entrance camera.` (wrong for a child: say `Arrivals and pickups are logged at the doors.`, NEW wording). Buttons `View in directory | اعرض في الدليل`, `Enrol someone else | تسجيل شخص آخر`.

**Authorised adult <-> children link.** D has no explicit picker: link = same family name (`N_ADULTS.family == N_KIDS.family`, D 4934, 5103). The spec says "linked to their children". **Gap:** a nanny or driver serving two families, or siblings with different surnames, cannot be linked by a family string. Recommend a real `family` table or a `person_link(adult_id, child_id, relation, valid_until)` and keep the family name as a label (section 9). Flag: D draws no UI for linking an adult to a child by name; the minimum without a new design is "family name auto-links all children of that family" plus a Manager-visible list on the profile (`Can collect`). Ask owner which one.
**Permission end date is per adult in D (one `until`)**, not per adult-child pair. For a driver shared by families that is wrong but matches D; keep per adult for slice 3, store it on the link row so per-child is possible later.

## 6. Settings rows, door cameras, health, Home, bell

**Pickup window (Settings > Nursery profile, D 5183 `profRow('pk')`)**: label `Pickup window | نافذة الاستلام`, display `13:30–16:30`, two time inputs, default `pkFrom 13:30, pkTo 16:30` (D 4185). Already a profile key pattern in `settings_store.py` KEYS l.30-32: add `pickup_from`, `pickup_to`.
- **Arrival window**: D hard-codes `07:30–09:00` "at the main entrance" in two sentences (D 5348, 4952) and has NO Settings row. Add one (`Arrival window | نافذة الوصول`, NEW wording) or reuse the nursery hours. Decision needed.
- **Door cameras**: D has no "main entrance" camera and no per-camera window. What D has: the camera feature switch `Pickup door (faces) | باب الاستلام (الوجوه)` (D 5807), camera kind chips `Pickup door | باب الاستلام` (D 5276 count 2), camera kind label `Pickup door` (D 5256), and a separate `Staff entrance` camera (n13) used for staff attendance. Children enrol camera options include n13. The main entrance is never a kind. Recommendation (smallest): one feature `pickup` = "recognises children and adults here"; the two windows decide arrival vs pickup per row (before arrival-end = arrival; inside pickup window = pickup). Owner decision (2) said "the same door camera", so one camera can serve both. The Cameras page already offers the feature (slice 1, `i18n/v2/cameras.ts` l.43/166 `swPickup`).
- **Unknown-adult retention** (NEW): Settings row `Unknown adult pictures are kept for | صور البالغين غير المعروفين تُحفظ لمدة` (NEW wording) default 30 days. Copy `CLIP_DAYS`/`clip_retention_days` (settings_store.py l.30-37): add `unknown_adult_days` and a `UNKNOWN_DAYS = (7, 14, 30, 60, 90)` list. Purge job: delete the picture file and null the path; keep the row.
- **Alert rules** already exist in D 5192-5200 and in slice 1's `AlertSettings.tsx` l.141-143: `Unknown adult at the pickup door | شخص بالغ غير معروف عند باب الاستلام` sub `A face that is not on the authorised list | وجه ليس ضمن قائمة المصرّح لهم`; `Child left with an adult not allowed for them | خرج طفل مع بالغ غير مسموح له` sub `Clear alert to the manager and the room teacher. VisionGuard only reports; the teacher decides. | تنبيه واضح للمديرة ومعلمة الغرفة. VisionGuard يبلّغ فقط والمعلمة تقرر.`; `Pickup match not sure | مطابقة الاستلام غير مؤكدة` sub `Quiet note to the room teacher only, when the face match is low. The parent message waits for her check. | ...` (second sentence must go). Default channels D 4186: unknown In-app+Push, notauth In-app+Push+Email, pkunsure In-app. Slice 3 removes `arrives: 'v2.settings.arrivesPickup'` from those three rows (as slice 2 did for rooms).
- **Parent messages (WhatsApp) card** (D 1857-1883): slice 1 already shows the honest not-connected card (`v2.settings.waLead/waStatus/waNote`, settings.ts l.47-50). Do not change. Do not draw the Connect button, the toggle, bubbles, test send (they exist in D). `Sent` log has a `WhatsApp` channel chip (D 5208): leave it out.
- **System health pipeline row (D 5297)**: `Pickup log | سجل الاستلام` with detail `Pickup door · faces, 13:30–16:30 | باب الاستلام · الوجوه، 13:30–16:30` and status `Keeping up`. Today `live.py` `_pickup_stage()` (~l.5881) says "Not running yet". Replace with the real worker state, same pattern as `_rooms_stage`. Hours from Settings. A start failure must say so here (rule 8).
- **Home** (D 472-477 card; KPI tiles D 4434-4438; slice 1 `Home.tsx` l.85 `NoticeCard name='v2.home.pickupCard'`, l.219-220 tiles `pick` and `unk` with `qosNeedsPickup`):
  - Card `Pickup today | الاستلام اليوم` + `Open | فتح`; big number + `pickups | استلامًا`; last pickup line (D `Youssef & Lina with {n} · 15:12 | يوسف ولينا مع {n} · 15:12` -> built from the newest real row); amber line `{n} unknown adult | بالغ غير معروف`. Click opens Pickup log. Names on the Home card: Manager and Teacher both open Pickup; it already names children, fine, but keep it to the first name.
  - Tiles: `Pickups today | الاستلام اليوم` sub `0 late so far | لا تأخير حتى الآن`, chip `≈ usual | ≈ المعتاد` (needs history; drop the chip until 5 days exist); `Unknown adults | بالغون غير معروفين` sub `at the pickup door today | عند باب الاستلام اليوم`, chip `1 to check | واحد للتحقق` (amber). Click: pickup log (unknown filter).
  - Down: all numbers `—`.
- **Bell and "Needs your attention" items** (D 5232-5240):
  - `n7` red, tag `Pickup log`, title `{child} left with {adult} · not authorised | خرج {child} مع {adult} · غير مصرّح له`, sub `{adult}'s permission ended {d} · {HH:MM} | انتهى تصريح {adult} في {d} · {HH:MM}`, action `Open pickup | افتح الاستلام`.
  - `n3` amber, tag `Pickup log`, title `Unknown adult at the pickup door · {HH:MM} | بالغ غير معروف عند باب الاستلام · {HH:MM}`, sub `Not on the authorised list | ليس ضمن قائمة المصرّح لهم`, action `Open pickup log | افتح سجل الاستلام`.
  - `n8` grey/mute, tag `Pickup · quiet note | الاستلام · تنبيه هادئ`, title `Not sure: {child} with {adult} · {p}% | غير متأكد: {child} مع {adult} · {p}%`, sub `Sent quietly to {teacher} · message waits for her check | ...` (second half untrue: say `Waiting for a teacher's check`, NEW), action `Check match | تحقق من المطابقة`. In D `n8` is in the bell but NOT counted on Home (`homeAttn` removes only `n5`; n8 stays on Home): keep as D.
  - Sidebar badge on `Pickup log` = number of open pickup alerts (D 5246: count of `n3,n7,n8` still open). Hidden when down.
  - Engine: add kinds to `AttentionItem.kind` Literal (`schemas.py` l.1808, CRLF): `"pickup"`. Slice 2 added `"room"`; copy how (grep `kind="room"` in `live.py` `attention()` ~4456).
  - Teacher is told "at once": notauth and unknown go to Manager AND Teachers (N3-FR-005); not sure goes to the room's teacher only in D, but spec says "waits for a teacher's check". With no room-teacher link in the data, send to all Teachers. Flag.
- **Privacy log** (D 3988 `N_PRIV`): a Manager watching a pickup clip is logged (`Sara Adel | watched | Pickup door · 15:04 clip`). Slice 3 should write the same audit entry when anyone plays a pickup clip or opens the unknown-adult picture.
- **Camera wall** note (D 5272): sentence `Faces are matched for staff, children and authorised adults. Inside rooms children are counted, not named.` on the full camera view. Door cameras show names; room cameras never (rule 3, `detections={false}`).

## 7. Existing code anchors (worktree `E:\VG-nursery`, 685a449)

| Need | Where | Ending | Notes |
|---|---|---|---|
| Person store (types, groups, vectors) | `engine/vg/identity/gallery.py` (353 lines) `SCHEMA` l.45-66, `Person` l.92, `add_person` l.165, `remove_person` l.221, `reload` l.300 | LF | `person.type TEXT` free text, `grp`, `detail`. `PersonType` enum is `Student/Staff/Visitor` (`api/schemas.py` l.84, CRLF). FKs are ON (`db.py` l.61), so a link table with `REFERENCES person(id) ON DELETE CASCADE` erases links when a person is removed (O1, N3-FR-002). |
| Enrolment service (5-photo floor, `TOO_SIMILAR`, `MIN_FACE_PIXELS`) | `engine/vg/identity/enrolment.py` `commit()`; API `app.py` l.4761-4882 `/enrolment/sessions...` | LF / CRLF | `StartEnrolmentRequest` (`schemas.py` l.2514): `name`, `type: PersonType`, `group`, `detail`, `person_id`. Child room and family travel today as `group` and `detail`. |
| Directory + remove | `app.py` l.4891-4935 `/people`, `/groups`; `DirectoryPerson` (`schemas.py` l.2590) already has `guardian_name/relation/phone` (old student feature) | CRLF | `store.remove_person(person_id, user.name)` writes the audit first; extend it to erase links and the unknown-adult pictures. |
| Face recognition worker | `engine/vg/features/recognition.py` (397 lines, LF) `RecognitionWorker`, `faces_on(camera_id)` l.395, `_weigh` l.304 | LF | Copy the structure; do NOT make pickup depend on the attendance switch (rule 9). The pickup worker needs its own subscription (`live.py` `_set_watch` ~l.1185-1200: the tuple `("pickup", None, "pickup" in wanted, "Pickup door recognition is not running yet.")` becomes the worker). |
| Match gates | `gallery.py` `match()` l.230, `DEFAULT_MARGIN = 0.06`; threshold from `config.py` | LF | A "not sure" is a gallery miss with a near score, or two near candidates. A margin failure on adults at the door is the natural "not sure" source. |
| Event store pattern | `engine/vg/events/rooms.py` (LF) top docstring + `SCHEMA` + class; `events/sightings.py` | LF | Copy for `events/pickups.py`. |
| Feature worker base | `engine/vg/features/base.py`, `features/rooms.py` | LF | `analyse(frame)`; threading inherited. |
| Camera feature id | `engine/vg/config.py` l.219 `"pickup"` in FEATURES; `schemas.py` l.323 `WallFeature`; `api/developer.py` l.148; `licence/state.py` l.36 `FREE_FEATURES`; `live.py` l.1194, 1258, 1525, 1690 (wall reading `unavailable(...)`) | mixed | The id exists; only the worker is missing. Rooms checklist in `notes/rooms-engine.md` §9 lists every place a feature id must appear. |
| Pipeline row | `live.py` `_pickup_stage` ~l.5881 | CRLF | Replace by real state. |
| Permissions | `auth/deps.py` (LF): `ADMIN_PREFIXES` l.86 has `/enrolment`, `/groups`, `/people`, `/attendance` (all methods, Manager only). `/pickups` is in no list, so both roles can GET and POST it. | LF | Add `"/pickups/export"` to `ADMIN_PREFIXES`. The "Teacher sees today only" rule (N3-FR-006) cannot be a path rule (it is a query): enforce in the handler by role (ignore or 403 a `date` other than today for `it`), and add a test per SC-002. |
| Console People | `web/src/pages/People.tsx` (324 lines), `app/peopleView.ts` (type filter `All|Staff|Visitor`, shared with mobile), `i18n/v2/people.ts` | LF | Slice 1 still reads "staff and registered visitors"; chips All/Staff/Visitor. Filter in the page, add chips Authorised adults / Children. `typeVisitor`, `countByType` used by mobile: parity (`tools/check_parity.py`) copies. |
| Console Enrol | `web/src/pages/Enrol.tsx` (615 lines), `app/enrolGuide.ts` `ENROL_TYPES = ['Staff','Visitor']` (l.17), `EVERYONE` | LF | Add kinds Child / Adult; keep Staff. |
| Console pages/routes | `app/routes.tsx` l.146-148: `pickup` -> `<NotRunning page="pickup" />` (open to both roles), `incidents`, `insights` (admin). `components/NotRunning.tsx` `NotRunningPage` type. | CRLF | Same swap slice 2 did for rooms. |
| Wording | `i18n/v2/nursery.ts` has pickup title/lead/notRunning/reason (l.33-36, 88-91); `i18n/v2/settings.ts` l.25, 34-38, 47-50, 83; `i18n/v2/home.ts` `pickupCard`, `qosPickups`, `qosUnknown`, `qosNeedsPickup`; `i18n/v2/cameras.ts` l.32/43/51/156/166/173 | LF | New file `i18n/v2/pickup.ts` (EN full, AR draft) like `rooms.ts` (469 lines). Keys `v2.pickup.*`; every key typed (`MessageKey`). |
| Nav | `app/navigation.ts` (CRLF) already has `pickup`; `app/useNavBadges.ts` for the badge | | |
| Capability | `useCapability('pickup')` | | `/system/capabilities` must report pickup live/not available with a plain reason. |

## 8. Suggested mechanism (smallest, copy slice 2)

**Types.** Store `Child` and `Adult` as new `person.type` values next to `Staff`. Adding `CHILD = "Child"`, `ADULT = "Adult"` to `PersonType` is additive. The old `Student` and `Visitor` stay readable (mobile still lists them). Existing rows are not migrated.

**Tables (add to the gallery DB so removal cascades, `identity/gallery.py` `SCHEMA`, LF):**
```sql
CREATE TABLE IF NOT EXISTS person_extra (
    person_id   TEXT PRIMARY KEY REFERENCES person(id) ON DELETE CASCADE,
    room_id     TEXT,            -- child: slice-2 room id
    family      TEXT,            -- label shown as "{f} family"
    relation    TEXT,            -- adult: mother, father, grandparent, aunt, nanny, driver, other
    phones      TEXT             -- JSON list, up to 3, stored for later, never sent in this slice
);
CREATE TABLE IF NOT EXISTS person_link (
    adult_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    child_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    valid_from  TEXT NOT NULL,   -- date
    valid_until TEXT,            -- date, null = no end
    PRIMARY KEY (adult_id, child_id)
);
```
Pickup rows live in `engine/vg/events/pickups.py` (copy `events/rooms.py`): `pickup(id, kind 'arrival'|'pickup', camera_id, at, child_id, child_name, adult_id, adult_name, result 'authorised'|'notAuthorised'|'unknownAdult'|'notSure', reason 'ended'|'notLinked'|'noAdult'|'twoAdults'|'lowScore', ended_on, score_child, score_adult, picture_path, clip_ref)` plus `pickup_check(pickup_id, by, at)`. No FK from `pickup` to `person`: the name is a snapshot, so "past records stay" holds after removal. Rows are never deleted; only `picture_path` is purged (30 days).

**Pairing (pure function, testable without a camera; copy the `features/rooms.py` pure-rule style):**
```python
PAIR_WINDOW_S = 10.0

def pair(children, adults, now):
    """children/adults: [(person_id, seen_at, score)] seen at ONE door camera.
    A child is paired only when exactly one adult was seen within 10 s of it."""
    out = []
    for cid, c_at, c_score in children:
        near = [a for a in adults if abs((a[1] - c_at).total_seconds()) <= PAIR_WINDOW_S]
        if len(near) == 1:
            out.append((cid, near[0], "paired"))
        elif not near:
            out.append((cid, None, "noAdult"))      # not sure, held for a teacher
        else:
            out.append((cid, None, "twoAdults"))    # not sure, held for a teacher
    return out
```
Result decision per pair: adult linked to child and `valid_until is None or today <= valid_until` -> authorised (sure only if both scores clear the line, else not sure); linked but ended -> notAuthorised(reason ended, ended_on); not linked -> notAuthorised(reason notLinked). Two siblings with one adult: both rows paired with the same adult (adult counted once, rows per child).

**Rule 2 (tracking never uses recognition):** the pair is decided from the faces seen in the 10 s window only, never carried by a body id after the window.

**Unknown adult problem (important):** a face the gallery does not know could be an unenrolled child as easily as an unenrolled adult. Only call it "unknown adult" when it is seen within the window of a recognised child (an adult leaving with a child) or when the floor ruler (`engine/vg/floor.py`, slice 2) puts the body at adult size. A bare unknown face with no recognised child is not logged as a pickup row. Flag this to the owner: the spec and D both say "unknown adult" without saying how adult is known.

**Endpoints (propose; write the contract file in the plan, copy `contracts/rooms-api.md`):** `GET /pickups?on=YYYY-MM-DD&kind=pickup|arrival&family=&q=` (Teacher: today only, enforced in handler), `GET /pickups/summary?period=today|week|month` (tiles, rush bars, late by family), `GET /pickups/{id}`, `POST /pickups/{id}/check` (both roles; audit first), `GET /pickups/export` (Manager), `GET /pickups/{id}/picture` (unknown adult, Manager+Teacher, audited, 404 after purge). People: `POST/PATCH /people/{id}/extra`, `GET /people/{id}` (profile), `POST /people/{adult}/children/{child}` + `DELETE`, `POST /people/{id}/extend`, `GET /people/ending?days=30`. Wire = `Wire` subclasses, geometry as fractions, times via `_instant`, every write `self._log(...)` first. Degradation = payload, never 5xx (rule 7): `{available: false, reason}`.

## 9. Design sample data that must NOT ship

All of D 3847-3992 and the pickup-related literals:
- `N_NAMES`, `N_STAFF` (14 people incl. Dina Fahmy, Sara Adel, Mona Ali...), `N_ADULTS` (15), `N_KIDS` (16: Youssef Hassan, Lina Hassan, Adam Fawzy, Jana Saleh...), `N_PICKUPS` (D 3897), `N_PICKUPS_DEC10` (3963), `N_PK_KID` (3978, with the made-up scores 98, 71, 95...), `N_RUSH`, `N_RUSH_T`-sourced bars (3958-3961), `N_LATE_FAM` (3967), `N_INC` incident texts (i8 "Adam Fawzy left with Samir Fawzy (driver)...", i9 "Jana Saleh ... 71%"), `N_PRIV` (3988), `N_OCC_LINE`, `N_WHERE`.
- Strings with real-looking people: `Little Stars Nursery`, `Youssef & Lina with {n} · 15:12`, bubbles `bubbleEn/bubbleAr` (D 5205), `+20 1•• ••• ••12`, `Samir's permission ended 30 Jun 2026`, `30 Jun 2027` (extend date), `2026-12-13` (`N_TODAY`), clock `15:20`, `74 enrolled · 3 not arrived`, `16 of 74`, `of 23 pickups`, `71 arrived today`, `Last 7 days` table, team percents `98%/96%/93%/91%`, chart arrays `fam` (Hassan/Saleh pickup minutes, D 4377), `last7` (D 4968), `usual` 60%/40% (D 4970).
- Test faces: O4 (public source, approved by owner, tests only, not shipped).

## 10. Problems and open points (for the owner and the plan)

1. D groups siblings into ONE pickup row; spec says one row per child (edge-case list). Pick one before tasks.
2. "Unknown adult" cannot be told from an unenrolled child by face alone (section 8). Needs the floor ruler or the "with a recognised child" rule.
3. Match percent is a similarity score, not a probability (rule 5). Needs a label decision.
4. "Not authorised" in D covers only ended permissions; "not linked to this child" has no wording; the "faced away" and "quiet note to the room teacher" texts are invented and the room has no assigned teacher (slice 2 "who counts as a teacher" may be any staff). Send to all Teachers.
5. The adult-to-child link is a family-name string in D. No picker is drawn. A nanny or driver for two families, or siblings with different surnames, break it. Recommend `person_link`, ask whether family-name auto-link is enough for slice 3.
6. Main entrance has no camera role, no setting and no window in D (07:30-09:00 is text only). One `pickup` feature plus two windows in Settings is the proposal; the arrival window is a new Settings row (new wording).
7. Retention row for unknown adult pictures does not exist in D: new Settings row, new wording, new purge job.
8. D shows WhatsApp in 5 places that must not ship: table column 6 (D 1278, 1294-1297), tile 5, panel `WhatsApp for this pickup` + `Resend`, enrol `Parents' WhatsApp numbers` + send toggle, saved-step sentence, People profile `WhatsApp: Pickup messages on`, `Sent` log chip. Slice-1 note already says no WhatsApp fields. Spec N3-FR-001 still wants a phone on an adult: keep ONE optional "Phone" field (up to 3 numbers, saved only, label without "WhatsApp" or with the help `Saved for later. No message is sent yet.`, NEW wording).
9. Teacher check records who/when but the design's done line promises a parent message. Replace with `Checked ✓`. A wrong "most likely" adult cannot be corrected in D.
10. Pickup log's extra cards (rush chart, late-by-family) and the adult history chart are beyond N3-FR-004. They are cheap, but they need the Late rule (after the pickup window end). Decide build now or slice 5.
11. Clip column: D draws `▶` on every row. Without a saved clip the button must be absent (spec assumption). Clips for door cameras come from the existing recorder (`ingest/recorder.py`); say plainly when no recording ran.
12. Constitution text still says children's faces "only with recorded consent" (spec Constitution check, Minors line) and acceptance scenario 4 is dead: update when tasks are written. Biometric data of minors: `gallery.py` docstring says vectors only, never images; the kept unknown-adult picture is the FIRST stored face picture in the product. It is an adult's face, 30 days, Manager+Teacher viewable, every view audited (privacy log). Say so in the plan.
13. `PersonType` additions touch `schemas.py` (CRLF) and parity files (`types.ts` CRLF, mobile copy). Mobile People screen must keep building and must not list children (children are a console-only list in this slice): check `peopleView.ts` `TypeFilter`.
14. Teacher is told "Pickup log today only" by a chip: true only once the handler enforces it (section 7).
15. Extension (`Extend`) in D hard-codes 30 Jun 2027. Real needs an owner rule (one year? a date input?). Also the 30-day "ending" window is a design constant; keep 30.
16. All strings read. `N.sentLead` = `Every alert and message from today, and whether it arrived. | كل تنبيه ورسالة من اليوم، وهل وصلت.` (Sent log, slice 1).
17. Gallery "photos older than 3 months" retake prompt needs `face_embedding.created_at` per person (exists) and a rule `now - last photo > 90 days`.
18. `RecognitionWorker` and the pickup worker both run face matching on the same Jetson; capacity note `jetson-nursery-capacity-2026-12`: main-stream door faces cost 2.7 s each. Pickup cameras should be low rate (window-gated: only run inside the two windows, wake otherwise) to stay inside the 14-camera budget.
