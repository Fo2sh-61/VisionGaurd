# Child / adult model — READY for VisionGuard

**Status:** chosen by Mohamed on 16 Dec 2026 as ready to use in VisionGuard.
**Owner-supplied:** taught in the stand-alone test (`E:\StandaloneTests\KidAdultTest`) with his
approval. This folder is the whole hand-over: copy it, don't import from the test app.

## What it does

Give it one person's box cut from the camera picture. It returns the **chance that the
person is a child, 0 to 1** (not an age). It does not find people: use VG's own person
finder first.

It is two parts:

| Part | File | Size |
|---|---|---|
| Google SigLIP2 base, picture half only (93 M numbers) | `model\vision_model.safetensors` + `config.json` + `preprocessor_config.json` | 372 MB |
| The taught child/adult step | `step\child_adult_step.npz` (`about.json` says what it was taught on) | 4 KB |

`child_adult.py` is the reference reader (about 40 lines): `ChildAdult().chances([crops])`.
Check any copy or port with `python child_adult.py` (GPU) or `python child_adult.py cpu`:
12 saved crops in `check\` must give the same answers as the test app. Today: GPU difference
0.0000, CPU 0.006, same call 12 of 12.

## How good it is (honest numbers)

Scored only on a nursery it never saw: it was taught on two nurseries and tested on the third,
which was held out of every dataset.

| Camera | Kids called child | Adults called adult | Separation* |
|---|---|---|---|
| Colour, ceiling | 89 % | 76 % | about 93 % |
| Black-and-white, ceiling | 87 % | 74 % | 89 % |

\* The chance that a random kid looks more child-like than a random adult (50 % = coin toss).
These numbers use the 0.5 line, which is tunable.

Two independent reviews found no leak between the teaching and test pictures, and no label error.
Full method: `..\README.md` and `..\daycare_eval\retrain_compare.py`.

## Limits — read before building on it

- **Taught on cameras looking down from the ceiling.** At eye level it is often wrong: a girl
  was called an adult, and a man close to the camera was called a child. A camera high on the
  back wall of a class has **never been tested**. Check it on the first real classroom camera.
- **Adults are its weak side**: about 1 in 4 adults was read as a child. In one of the three
  nurseries, half the adults were.
- **Small people are harder.** It is best on people 150 px or taller in a 1138×640 picture.
  Boxes under 24 px on a side were never read.

## Ideas for "is the teacher in the class?" (not tested yet)

- Count someone as an adult only when they are very sure: a chance of a child under about
  0.15. With 20 kids, a loose line turns some child into an "adult" in almost every picture.
- Add size and place: from the back of the class, the teacher usually stands at the front and
  is taller than the seated kids.
- Decide over 30–60 s, not one picture. Say "no teacher" only after a few minutes with no adult.
- The biggest single gain would be a short re-teach on the customer's own camera: a few hundred
  pictures marked teacher / kid. The recipe is `..\daycare_eval\teach_final_p3.py`.

## Running it

- Needs torch, `transformers` (tested 4.51.0), safetensors, numpy, opencv. The reader builds
  the network empty and then fills it, so it does **not** need `accelerate`. numpy 1 or 2 both
  work.
- Speed on the RTX 2080 laptop, half precision: about 60 ms for 3 people. It has not been
  measured on the Jetson. There is no TensorRT build yet. The network is a plain vision
  transformer, so an ONNX → TensorRT FP16 engine should be possible: build it on the target
  machine.
- Read every person crop exactly like this: box cut as it is, BGR → RGB, SigLIP processor
  (squeeze to 224×224, scale to −1..1), `pooler_output`, length 1, then
  `sigmoid(10 · features · weight + bias)`.

## Licences and credit

- SigLIP2: Apache-2.0. Commercial use is fine; keep the licence notice.
- The step was taught on two Roboflow Universe datasets, both CC BY 4.0, so credit is needed:
  "daycare" v2 by Roboflow user daycare (universe.roboflow.com/daycare/daycare) and "Project3"
  v1 by Workspace2 (universe.roboflow.com/workspace2-ys4oh/project3-qcjtr).
- The pictures themselves stay outside VG and are never shipped.
- **Not** MiVOLO: the test app's other model is non-commercial and must not go into VG.
