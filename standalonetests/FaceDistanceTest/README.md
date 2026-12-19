# Face distance test

A small program that answers one question: **how far away from the webcam can
VisionGuard's face engine still name a face?**

It is a standalone copy of VisionGuard's face engine. It uses the same two
models (YuNet finds faces, SFace recognises them) and the same rules. It shares
nothing with VisionGuard: no code, no database, no files. Everything it writes
stays in this folder.

Checked against VisionGuard's code on 13 Dec 2026: the numbers you gave (0.60,
0.10, 3 looks, 1.5 s, 50 px, 80 px) all match. One more rule from VisionGuard is
used too: frames less than 0.3 s apart count as one look. Face sizes use the
smaller side of the face box, as VisionGuard does.

## Setup

```
pip install -r requirements.txt
```

## Start

Open a terminal in `E:\StandaloneTests\FaceDistanceTest` and run:

```
python face_distance_test.py
```

The window first shows "Opening the webcam..." with moving dots, so you can see
it is working. It never freezes.

Options (all optional):

| Option | What it does |
|---|---|
| `--camera 1` | Use webcam number 1 instead of 0 |
| `--width 1280 --height 720` | Ask for a picture size. Without them, the biggest size the webcam gives is used |
| `--no-mirror` | Show the picture like a normal camera, not like a mirror |
| `--enrol-timer 20` | Seconds to walk to your spot after pressing E (default 10, 0 = no timer) |
| `--auto-seconds 45` | Length of the auto enrolment window (default 30 s) |
| `--vg-sizes` | Use VisionGuard's size rule: name only from 80 px (see below) |
| `--gpu fp16` | Start with the face models on the graphics card (`fp32` or `fp16`, see below) |

The picture is mirrored on screen by default, like a selfie. Only the display is
mirrored. Recognition and saved photos always use the real, unmirrored picture.

### Picture size: this is not VisionGuard's size

This test uses the biggest size the webcam gives (1280x720 here). VisionGuard
opens this webcam at its default, usually 640x480. Faces have fewer pixels
there, so VisionGuard names people only from a shorter distance. How much
shorter depends on the webcam, so measure it: to get VisionGuard's number, run:

```
python face_distance_test.py --width 640 --height 480
```

## How to test distance

1. Press **E** and enrol yourself, close to the camera (see "Enrolling" below).
2. Stand **exactly 1 m** from the webcam, look straight at the camera, and
   press **C**. The program takes the middle value of the face width over the
   last 1 s of frames, so one odd frame cannot spoil it. The calibration is kept
   for this run only.
3. Walk **backwards slowly**. Stop for a second or two every half metre.
   A name needs three separate looks over at least 1.5 s, so do not rush.
4. Press **Q** when done. The summary shows how far you got.

Press **S** at any time to save a picture of the window.

## What the colours mean

| Colour | Label | Meaning |
|---|---|---|
| Green | the person's name and a score | Name confirmed in the **last 3 s** (see below) |
| Amber | `checking 2 of 3` | It matches, but is not confirmed yet, so **no name is shown yet** |
| Amber | `too small to name` | Only with `--vg-sizes`: face is 50 px to 79 px |
| Amber | `too far` | Only with `--vg-sizes`: face is under 50 px |
| Red | `not recognised` | Nobody enrolled looks like this face, or not clearly enough |
| Grey | `other face` | Other faces, ignored while you are enrolling |
| Amber / green | `this face` | The face being watched during enrolment |

Face sizes use the **smaller side** of the face box (so a face 140 px wide and
120 px tall counts as 120 px). Faces under 24 px are ignored.

### Far faces (changed 14 Dec 2026, your request)

By default **any face the detector finds can be named**, however small, as long
as the score (0.60), margin (0.10) and 3 looks pass. VisionGuard itself refuses
to name a face under 80 px. When a face under 80 px is shown, the side panel
says "VisionGuard would not name this face". To test VisionGuard exactly as it
is, start with `--vg-sizes`.

Small faces give less reliable scores, so a wrong name is more likely far away.
With only one person enrolled there is no runner-up to compare against, so
enrol a second person to make the far test fair.

### What green means

Green means the name was confirmed **in the last 3 seconds**: 3 separate looks
over at least 1.5 s, each with a score of at least 0.60, at least 0.10 clear of
the next person (and, with `--vg-sizes`, a face at least 80 px on its smaller side).

This is **stricter than VisionGuard, on purpose.** VisionGuard keeps a name for
up to 30 s after confirming it, so when you walk backwards it could still show a
name the camera can no longer really confirm. Here the name is earned again at
every distance. Near the limit the box can flick between green and red. That
flicking itself shows you are at the edge.

VisionGuard's attendance box is looser (one frame is enough there). This test
shows only the strict, sure result. A name is shown only when it is certain;
there is no early guess.

## Auto enrolment (the person does nothing)

Press **A** (or the "Auto enrol" button). It uses the same **enrol timer** as
**E** (10 s unless changed with **+** / **-**): walk to your spot; it starts when
the count on screen reaches 0. For reception, set the timer to **0** (press **-**
until "off"): then it starts at once. The app makes no sounds.

For 30 s the program quietly takes every clear look
of the **biggest face**: no instructions, no sounds. The side panel shows the
seconds left, how many looks were taken and why a frame was not used.

- A look is used only if the face is clear (detector sure, not cut off, not
  moving, not too dark, not turned more than 40 degrees; blur is judged from
  80 px up).
- A look that does not resemble the others (score under 0.40) is treated as
  another person and not used, so someone walking past does not get mixed in.
- If two faces are almost the same size, no look is taken (unsure who).
- When the time is up it keeps up to **10 looks, as different from each other
  as possible** (never two more than 0.92 alike, VisionGuard's rule), and asks
  for the name. Someone standing still gives looks that are nearly the same:
  then it keeps at least 3 of the best ones anyway. Only if there was no clear
  look at all is nothing saved.
- If the face already matches someone enrolled, the panel says so.
- **[** and **]** change the window by 5 s (5 to 120 s). **Esc** cancels.

Not in VisionGuard. VisionGuard asks for 5 guided photos.

## Enrolling

### Enrolling from far away (timer)

Press **E** and a countdown starts (10 s unless changed): walk to your spot and
face the camera. Enrolment starts when the big count on screen reaches 0; the app
makes no sounds. **+** and **-** change the timer by 5 s (0 to 120 s),
in the live view or during the countdown; the side panel shows it. Press **E**
again to start at once, **Esc** to cancel.

From far away the face is small, so **enrolment takes faces of any size** the
detector finds (not VisionGuard: it needs 80 px; `--vg-sizes` brings that
back). The blur check only applies to faces of 80 px and up, because a far face
is always slightly soft. Small faces wobble a pixel or two even when you stand
still, so movement under 3 px is allowed.

### The five photos

The program takes 5 photos by itself, one for each pose: front,
left, right, up, down. The front photo is always first. You do not press
anything. A big instruction at the top tells you what to do, and the side shows
`3 of 5 done`. **Esc** cancels and throws the photos away.

Follow the instructions:

- "Stand in front of the camera": no face seen.
- "One person at a time": a second face is at least 80 px (VisionGuard's rule),
  even if it is smaller than yours.
- "Come closer": your face is too small (only with `--vg-sizes`: under 80 px).
- "Step back a little": your face touches the picture edge, fills too much of
  it, or is cut off.
- "Face the camera", "Turn a little to the left", "Turn a little to the right",
  "Look slightly up", "Look slightly down": the next pose needed.
- "Turn back a little", "Keep your chin level", "Keep facing forward": you went
  too far, or the other direction is off.
- "Turn a little further ...": the photo was too like another one.
- "More light on your face": too dark, or the detector is not sure it sees a
  face.
- "Hold still": see the extra checks below.
- "Hold it there": you are in the right pose. Keep still while the photo is
  taken.
- "All five photos taken": done.

If the same instruction stays for 20 s with no new photo, a small tip appears
under it, for example "Try facing the window". The program never gives up by
itself.

When all 5 are done, an "Enrolment complete" screen shows the photos with a
quality number each. Type the name, press **Enter** to save, or **Esc** to
discard. If the name already exists, press Enter a second time to replace it.

**Type names in English letters.** The OpenCV text box cannot show other
alphabets.

### Extra checks that are NOT in VisionGuard

These are added for this test only. VisionGuard does not do them.

- **Sharpness (blur):** a face with a sharpness number under 25 is refused
  ("Hold still").
- **Light:** a face with a mean grey level under 45 (scale 0-255) is refused
  ("More light on your face").
- **Movement:** if the face moves more than 6 % of its width between two
  frames, it waits ("Hold still").
- **Edge:** a box within 2 % of the picture edge counts as cut off.
- **Too close:** a face taller than 60 % of the picture is refused.
- **Tiny faces:** faces under 24 px are ignored. (VisionGuard draws nothing
  under 50 px.)
- **Five fixed pose slots,** with the front photo first.
- **The 3-second window** for green (see above).

Everything else (one face only, at least 80 px, detector sure, not too similar
to another photo, quality score) matches VisionGuard.

**Photos:** VisionGuard never stores face photos, only numbers. This test saves
the 5 photos in `gallery/<name>/`. Do not copy that folder into VisionGuard.

## CPU or graphics card (GPU)

Not in VisionGuard. VisionGuard runs both face models on the processor (CPU) through
OpenCV. Press **G** (or the "CPU / GPU" button) to run the **same two models** on the
graphics card through TensorRT, the engine the Jetson uses:

- **CPU** - OpenCV, exactly as VisionGuard.
- **GPU FP32** - full precision. Gives the same faces and the same scores as the CPU.
- **GPU FP16** - half precision, what the Jetson normally uses. Scores move by about
  0.001 at most.

The side panel shows which engine is on and how long it takes to find the faces in one
picture and to turn one face into numbers. Switching starts the 3 looks again, so every
name has to be earned on the new engine. People enrolled on one engine are recognised
on the others.

The first switch ever takes about a minute per model while TensorRT builds its engines;
after that it takes a few seconds. They are kept in `models/tensorrt/`, together with
two copies of the model files: the face finder with its input size left open (the
original is fixed at 640x640), and the half-precision copies. The weights are the same,
nothing is downloaded, and the original `.onnx` files are never changed. Delete the
folder to rebuild. It needs an NVIDIA card plus the `tensorrt` and `torch` (CUDA)
packages. Without them, G says why and stays on the CPU.

The code is in `trt_faces.py`. It copies OpenCV's own steps (padding, colour order,
box decoding, overlap removal) so that only the place the models run changes.

## Other keys

| Key | What it does |
|---|---|
| **E** | Enrol a person (after the timer) |
| **+** / **-** | Enrol timer longer / shorter by 5 s |
| **A** | Auto enrolment: 30 s of quiet looks, then type the name |
| **[** / **]** | Auto enrolment window shorter / longer by 5 s |
| **C** | Calibrate: press at exactly 1 m |
| **S** | Save a snapshot |
| **D** | Delete a person (pick with 1 to 9 or click, then **Y** to delete, **N** to keep) |
| **G** | Switch the face engine: CPU, GPU FP32, GPU FP16, back to CPU |
| **Q** | Quit and show the summary |

The buttons on the right do the same. Closing the window also quits. The delete
list shows up to 9 people.

## The side panel

For the biggest face it shows face width in px, the smaller side in px,
the estimated distance in m, the score (needs 0.60) and margin (needs 0.10),
how many looks (of 3) and how many seconds (of 1.5 s), the status, FPS, and
the camera size in px.

## Where files go

```
gallery/<name>/     front.jpg left.jpg right.jpg up.jpg down.jpg   (auto: auto-01.jpg ... face crops)
                    embeddings.npy   person.json
logs/               face_distance_<date>.csv   enrolments_<date>.csv
                    summary_<date>_<time>.txt
snapshots/          snapshot_<date>_<time>.png
models/tensorrt/    GPU engines and model copies (made on first G press)
```

- `gallery/` is the enrolled people: 5 photos, their numbers, and a small info file.
- `logs/face_distance_<date>.csv`: one line per second for the biggest face
  (time, person, face width, size, estimated distance, score, margin, status).
- `logs/enrolments_<date>.csv`: one line per enrolment.
- `logs/summary_<date>_<time>.txt`: the full summary text, saved when you quit.

## Reading the summary

- **Farthest distance** each person was still named (green), the
  **smallest face width in px** at that point, and the **seconds green** per
  person.
- Where **too small to name** started and where **too far** started: the
  distance in m, with the face width and smaller side in px.
- The **camera size** in px.
- **Average FPS** (pictures handled per second). Time spent waiting on screens
  (enrolment name box, delete list, summary) is not counted.

**Distances are estimates.** They come from how wide your face looks compared
with the width at 1 m. They are not measured. The 1 m calibration is kept only
for the current run, so press **C** at 1 m every time you start. Without it the
summary gives face widths only and says "distance unknown - press C at 1 m next
time".

## Webcam busy

If you see "The webcam is in use by another program. Close it and press R to
retry.", another program (Teams, Zoom, the browser, VisionGuard) has the webcam.
Close it, then press **R**. If nothing else is using it, check that the webcam is
switched on. **Q** quits.
