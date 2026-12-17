# Teacher in class (queued after slice 5) — owner decisions, 16 Dec 2026

Model: the owner-supplied child/adult reader, `E:\StandaloneTests\KidAdultTest\ready_for_vg\`
(read `HANDOFF.md` there). SigLIP2 base vision (Apache-2.0) + a taught step; returns the chance a
person crop is a child. Approved by the owner for VG on 16 Dec 2026. Credit the two CC BY 4.0
Roboflow datasets named in the hand-over. Never MiVOLO.

## What the owner asked

- One camera per classroom, high on the back wall (middle or corner): children from behind, the
  teacher at the front.
- VG tells staff whether a teacher is in the class, and for how long there has not been one.
- It must never say a teacher is present when there is none (a missed empty class is the failure
  that matters).
- Run on the GPU (TensorRT FP16 where possible), never the CPU.
- Merge it into the app however serves this best.

## Decisions

1. **Wording**: a sure adult reads "Adult with the children". A recognised staff face still reads
   "Teacher in class" (the existing `withTeacher`).
2. **Rule change (overrides N2-FR-008)**: presence is a staff face OR a very sure adult. The model
   may confirm presence on its own.
3. **Alert**: "no teacher in the class" raises after **1 minute** with no face and no sure adult;
   the room shows "No teacher seen · m:ss" counting up at once.
4. **Order**: built after slice 5.
5. **No size rule**: presence comes only from the model's output and staff face recognition;
   body height or box size is not used (far people look shorter).

## Plan sketch (to confirm when building)

- Lives inside Rooms (`features/rooms.py`), not a new page: same states, a new reader in
  `engine/vg/infer/child_adult.py`; model files under `models/child_adult/` (git-ignored weights).
- "Very sure adult" = the same body (followed by nearest feet, no tracker id, no name) reads child
  chance < 0.15 in most of its reads over several seconds. **No height or size rule** (owner,
  16 Dec: far people look shorter, so size would mislead; rely only on the model and face
  recognition). Unsure counts as no adult.
- GPU: export ONNX once (the test app's own venv has transformers), build a TensorRT FP16 engine on
  the target machine; preprocessing in numpy (224x224 bilinear, scale to -1..1); check against the
  12 crops in `check/`. No CPU fallback: if the engine cannot run, Rooms says so plainly.
- Never tested on a back-wall camera; first real classroom camera is the check. Jetson cost not
  measured.

Built: see plan-teacher-in-class.md

Phone: the phone app has no per-room page yet, so it does not show the teacher timer or the "Adult with the children" chip. mobile/src/app/roomsView.ts only carries the same helpers as the console so the two stay equal when a phone room page is built. Parity checks compare files, not screens.
