# Research: 038 Nursery console

## R1 — How a room camera tells a teacher from a child (14 Dec 2026)

**Decision**: A teacher is established **only by a staff face match** on the room camera. The face
must be at least 80 px wide, matched against **staff only** (never children), and seen within the
last N seconds (default 60 s). Body size or pose may only **block** a "children alone" reading.
For example, an adult-sized body with no matched face makes the room "can't confirm". They never
confirm a teacher. "Children alone" is switched on per room only after that room passes the
recorded acceptance test. Until then the room shows "teacher with the children" or "can't confirm
a teacher".

**Why** (measured on the recorded clips and checked against published work, 6 agents, sources in
the workflow journal `wf_218f5273-968`):

| Option | Result | Verdict |
|---|---|---|
| A. Staff face (models already loaded) | Person ≥ half the frame height gives an 80 px face in ~80% of boxes. Person < 0.3 of frame height: 0 of 250 boxes. | The only cue that can truthfully say "teacher". Needs cameras that see faces. |
| B. `yolov8n-oiv7` Man/Woman/Boy/Girl | 0 of 512 adults called a child, but 31% got no label. Boy/Girl never tested on children. They are appearance labels. | Rejected. Clothing/appearance would name a role (rule 1). |
| C. `yolov8s-pose` body proportions | Usable head-to-body ratio on 16% of people, and 3.8% with ears + shoulder + ankle visible. 53% of boxes are cut by the frame edge. | Too sparse to decide. Allowed only as a veto. |
| D. Calibrated height from the feet point | Literature error ~2.7 cm when standing. No data for sitting or kneeling. Needs new calibration. | Later, only as a veto. |
| Literature | No published child/adult study from a high room camera. The one CCTV head-ratio paper got 35.5% of adults wrong. | Confirms that A plus honest "can't confirm" is the only safe first release. |

**Cost on the Jetson**: staff face check gated to every 5th check ≈ 0.02–0.04 cores per room
camera. Ungated (90 ms per busy frame) it would cut the camera ceiling from ~19 to ~4 at
2 checks/s, so gating is required.

**"Can't confirm a teacher"** is the default. It is shown with its reason when: no staff face in
N s; bad picture or model not loaded; an unmatched adult-sized body; most bodies small, cut off
or seated; room coverage not drawn; any face 50–79 px ("too far"). **"Children alone"** needs all
of these at once: good picture, whole room covered, ≥1 child-sized body, no adult-sized or
unclassifiable body, no possible staff face, and no staff face for N s. Nothing is carried on a
track. The only held fact is "a staff face was matched at time T", with no name, role or ID
attached (rule 2, stations.py `FACE_HOLD_SECONDS` pattern).

**Known dangerous case**: a teacher walks past and leaves, and the hold keeps "present" for up to
N s. Keep N short and require the match inside the room floor, not on the door line.

**Acceptance test (SC-004)**: Mohamed records 1–2 real nursery-like rooms at the real mounting
height, ≥2 h per room. The recording includes ≥10 staged teacher exits, ≥10 teacher
sitting/kneeling with face down, and ≥5 non-staff adults. Someone marks the truth minute by minute.
Pass needs all of:
- 0 wrong "teacher present" on the staged exits, and ≤1 per 1,000 minutes overall
- every exit leaves "present" within N + 10 s
- 0 child or non-staff matched as staff
- under 2% of teacher-present minutes shown as "children alone"
- "children alone" enabled only if it was never wrong in the test.

If more than 50% of teacher-present minutes read "can't confirm", the camera is badly placed:
mount it lower (about 2–2.2 m), facing where teachers stand.

**Not measured** (no footage exists): children, a classroom, a high wall or ceiling view, and the
false-match rate of children against staff faces.

## R2 — Counting children in a room without one single method (15 Dec 2026)

**Decision**: four independent sources, each with its own range, shown side by side (spec
N2-FR-009), plus a switched-off slot for an adult-or-child engine (N2-FR-010).

| Source | Gives | Fails when | Ships |
|---|---|---|---|
| Teacher's number | One tapped number per room, with time and who | Forgotten, stale (greys after ~90 min) | Slice 2 |
| People in view | Smoothed range of bodies over ~10 s (median to high percentile) | Children sitting close merge; false boxes on chairs | Slice 2 |
| Height while walking | Child-sized / adult-sized / unsure per whole, walking body, from a floor ruler | Anyone seated, kneeling, carried or cut by the frame is unsure | Slice 2, after the 3-minute ruler setup |
| Staff recognised | Teachers matched by face in the last ~60 s, room-level only | Face turned away: range widens, never hidden | Slice 2 |
| Door tally (in minus out) | Second estimate where a door is on camera | Carried toddlers, pairs, drift; a thin-line counter gave 15–16 false crossings on the clip | Later, after a real door clip |
| Self-learned height split | Removes the ruler setup | Same cue as walking height | Later |
| Adult-or-child engine | Per-body vote | No ready model fits (below) | Slot only, switched off |

**Measured on the walk-through clip (adults only, no children)**: ByteTrack split one person into
four IDs within ~13 s; the raw count changed on 35–45% of checks, and a 5 s window cut that to
~6%; ~45% of boxes are cut by the frame; whole walking adults vary ~5% in height at one spot.

**Rejected**: pose head ratio (7 usable of 603 adults), face-size and landmark votes (3 whole-body
samples, 40% spread), oiv7 Boy/Girl as a voter, YOLO-World (needs CLIP), subtracting the staff rota,
clamping to the roster, look-alike restart matching, floor-cell occupancy.

**Ready models searched (32 candidates, nothing downloaded)**: none tells 1–5 year olds from adults
on a high room camera under a licence that allows selling. Closest: a SigLIP2 face-age classifier
(Apache-2.0, needs a clear face, heavy) and Paddle PP-LCNet person attributes ("under 18", 6.7 MB,
street-pedestrian data, licence to confirm). Child/adult photo sets exist under CC BY 4.0 but have
no released model. Workflows `wf_2fbe21c1-03c`, `wf_28f12c12-e12`, `wf_74d883c5-027`.
