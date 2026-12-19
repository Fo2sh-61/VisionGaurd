---
license: agpl-3.0
library_name: ultralytics
pipeline_tag: object-detection
tags: [yolo11, ultralytics, object-detection, people, adult-child]
---

# Room 110 adult / child detector (YOLO11n)

Detects people in the Room 110 camera view and labels each one **adult** or
**child** in a single pass. Fine-tuned from Ultralytics YOLO11n (COCO) for the
MyVillage Axis-camera project, where it replaces "person detector + MiVOLO age
estimate", which missed 40 % of the children on held-out frames from this camera.

## Use

```python
from huggingface_hub import hf_hub_download
from ultralytics import YOLO

model = YOLO(hf_hub_download("mjpsm/room110-adult-child-yolo11n", "room110-adult-child.pt"))
results = model.predict("frame.jpg", conf=0.35)
for box, cls in zip(results[0].boxes.xyxy, results[0].boxes.cls):
    print(model.names[int(cls)], box.tolist())   # 'adult' or 'child'
```

Input: a 1280×720 frame from the camera (model runs at 640). Classes: `0 adult`, `1 child`.

## Evaluation (real, held-out frames only)

8 real frames from a camera position never used in training. Each
labelled person is matched to a prediction at IoU ≥ 0.5.

| | this model | baseline: YOLO11n + MiVOLO (age < 18) |
|---|---|---|
| found | 18/18 (100%) | 18/18 (100%) |
| correct class | 17/18 (94%) | 13/18 (72%) |
| child recall | 100% | 60% |
| child precision | 83% | 86% |
| extra boxes | 2 | 0 |
| mean child count error per frame | 0.25 | 0.62 |

These numbers come from the evaluation run, trained **without** the held-out
camera position. The model published here was then retrained with the same
recipe on every labelled frame (about a third more real data), so it has no
untouched test frames of its own.

## Training data: real frames + synthetic recombination

1. Every person in the session's snapshots was found with YOLO11x-seg and
   hand-labelled adult / child (people too close to the lens or cut off at
   the frame edge were masked out).
2. New scenes were generated from those frames, so labels stay exact:
   - **removing people**: a neighbouring frame is aligned to the target
     (ORB features + RANSAC homography, people masked out) and the real
     background behind the person is copied in (per-pixel median of several
     aligned frames, inpainting only for small gaps);
   - **adding people**: children and adults are cut out with their
     segmentation masks and pasted on the floor at new spots, scaled to the
     room's perspective (height vs. foot position) and colour-matched;
   - photometric changes (brightness, contrast, hue, blur, noise, JPEG);
   - a large-model verifier rejected composites showing an unlabelled person.
3. The last camera position of the session was held out entirely for evaluation.

Training: 40 epochs, 640 px, mosaic/scale/flip augmentation, Apple-silicon GPU.

## Limitations — read before using

- **Tiny, single-session dataset.** Trained on 23 labelled frames from one
  ~25-minute session on 2026-12-12, expanded to ~1,400 images synthetically
  (see below). The same few people appear in the training and evaluation
  frames (evaluation uses a later camera position, not new people), so real
  accuracy on new days, people and lighting will be lower than the numbers
  here. Treat this as a first version to improve with more sessions.
- **Room 110 only.** Built for one AXIS M3044-V camera in one room. It will
  not transfer to other rooms or cameras without retraining.
- **People it never learned.** People who couldn't be labelled (right in
  front of the lens, cut off at the frame edge) were masked out in training,
  so the detector has no answer for them and often calls them "child". Expect
  child counts to run high when someone sits right at the camera.
- **Appearance-based.** "Child" means "looks like a child to the labeller",
  judged from height/build in a wide-angle view; teenagers and small adults
  will be confused.
- **Not for identifying anyone.** It does not recognise individuals and must
  not be used for surveillance, discipline, or decisions about a person.
- **Privacy.** The training images are of children and are **not** released.

## License

AGPL-3.0, inherited from Ultralytics YOLO11.
