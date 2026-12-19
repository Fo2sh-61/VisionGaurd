"""Does the face engine give the same answers on the graphics card as on the processor?

Run this on a machine BEFORE switching its faces to the GPU (`device: auto`
in engine.yaml, spec 040). It reads the same pictures twice - through OpenCV on
the processor, and through TensorRT on the card - and prints, side by side:

  * how many faces each path found, and how many boxes match one-to-one
  * the largest difference in a face's score and in where its box sits
  * how alike the 128 numbers for the same face are (cosine; the settled
    rule is that FP16 must stay at or above 0.995, so nobody is re-enrolled)
  * when a gallery is given: whether both paths name the same person
  * milliseconds per picture for finding, for naming, and in total

    python engine/tools/compare_faces_gpu.py --source path/to/pictures
    python engine/tools/compare_faces_gpu.py --source clip.mp4 --frames 60
    python engine/tools/compare_faces_gpu.py --source rtsp://user:pw@host/stream --frames 30
    python engine/tools/compare_faces_gpu.py --source 0 --frames 30 --gallery engine/data/vg.db
    python engine/tools/compare_faces_gpu.py --source pics --precision fp32

`--source` is a folder of pictures, a video file, a camera number or a stream
address. Exit code 0 means the card path ran and agreed (cosine at or above
0.995, same faces, same names); 1 means it ran and disagreed; 2 means the card
could not be used at all - the reason is printed.

The gallery is copied to a temporary file first, so a live database is never
touched.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "engine"))

from vg.infer import faces as face_module  # noqa: E402

COSINE_FLOOR = 0.995       # the settled bar: FP16 must not need re-enrolment
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass
class Timing:
    find: list[float]
    name: list[float]

    def row(self) -> tuple[float, float, float]:
        find = float(np.mean(self.find)) if self.find else 0.0
        name = float(np.mean(self.name)) if self.name else 0.0
        return find, name, find + name


def frames_from(source: str, count: int):
    """Up to `count` BGR pictures from a folder, a video, a camera or a stream."""
    path = Path(source)
    if path.is_dir():
        files = sorted(f for f in path.iterdir() if f.suffix.lower() in IMAGE_SUFFIXES)
        step = max(1, len(files) // count) if count else 1
        for f in files[::step][:count or None]:
            image = cv2.imread(str(f))
            if image is not None:
                yield f.name, image
        return
    if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
        image = cv2.imread(str(path))
        if image is not None:
            yield path.name, image
        return
    capture = cv2.VideoCapture(int(source) if source.isdigit() else source)
    if not capture.isOpened():
        raise SystemExit(f"Could not open {source!r}.")
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    # A file has a length, so spread the samples over it; a camera does not,
    # so take every 5th picture to get past duplicate frames.
    step = max(1, total // count) if total > 0 else 5
    index = taken = 0
    while taken < count:
        ok, image = capture.read()
        if not ok:
            break
        if index % step == 0:
            yield f"frame {index}", image
            taken += 1
        index += 1
    capture.release()


def iou(a, b) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    union = aw * ah + bw * bh - inter
    return inter / union if union else 0.0


def pair_up(cpu, gpu):
    """Greedy one-to-one pairing of boxes by overlap (at least 0.5)."""
    pairs, used = [], set()
    for c in cpu:
        best, best_i = 0.5, None
        for i, g in enumerate(gpu):
            if i in used:
                continue
            o = iou((c.face.x, c.face.y, c.face.w, c.face.h),
                    (g.face.x, g.face.y, g.face.w, g.face.h))
            if o > best:
                best, best_i = o, i
        if best_i is not None:
            used.add(best_i)
            pairs.append((c, gpu[best_i]))
    return pairs


def observe_timed(pipeline, image, timing: Timing):
    """What `FacePipeline.observe` does, with the two steps timed apart."""
    started = time.perf_counter()
    found = pipeline.detector.detect(image, min_size=face_module.MIN_FACE_PIXELS)[:50]
    timing.find.append((time.perf_counter() - started) * 1000)
    out = []
    started = time.perf_counter()
    for face in found:
        try:
            out.append((face, pipeline.embedder.embed(image, face)))
        except cv2.error:
            continue
    if out:
        timing.name.append((time.perf_counter() - started) * 1000 / len(out))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", required=True, help="folder of pictures, video file, camera number or stream address")
    ap.add_argument("--frames", type=int, default=30, help="how many pictures to read (default 30)")
    ap.add_argument("--precision", choices=face_module.PRECISIONS, default="fp16")
    ap.add_argument("--gallery", help="a VisionGuard database; checks both paths name the same people")
    args = ap.parse_args()

    face_module.configure("cpu")
    cpu = face_module.FacePipeline()
    face_module.configure("gpu", args.precision)
    gpu = face_module.FacePipeline()
    path = face_module.current_path()
    if path is None or not path.on_gpu:
        print(f"The graphics card path could not be used: {path.reason if path else 'unknown'}")
        return 2
    print(f"Card path: {path.describe()}  (engines built in {path.build_seconds:.0f} s this start)")

    gallery = None
    scratch = None
    if args.gallery:
        from vg.identity.gallery import FaceGallery
        scratch = tempfile.TemporaryDirectory()
        copy = Path(scratch.name) / "gallery.db"
        shutil.copyfile(args.gallery, copy)
        gallery = FaceGallery(copy, model=cpu.model_name, threshold=cpu.threshold)
        print(f"Gallery: {gallery.size} people enrolled (a copy; the original is untouched)")

    images = list(frames_from(args.source, args.frames))
    if not images:
        print("No pictures could be read from the source.")
        return 2
    # Warm both paths so first-call set-up is not counted as speed.
    for _, image in images[:3]:
        observe_timed(cpu, image, Timing([], []))
        observe_timed(gpu, image, Timing([], []))

    t_cpu, t_gpu = Timing([], []), Timing([], [])
    n_cpu = n_gpu = n_pairs = 0
    score_diff = box_diff = 0.0
    cosines: list[float] = []        # end to end: each path finds, aligns and names
    same_crop: list[float] = []      # the networks alone: one aligned face, both paths
    decisions = same_name = 0
    size = None
    for label, image in images:
        size = image.shape[1], image.shape[0]
        c = observe_timed(cpu, image, t_cpu)
        g = observe_timed(gpu, image, t_gpu)
        n_cpu += len(c)
        n_gpu += len(g)
        cobs = [type("O", (), {"face": f, "v": v}) for f, v in c]
        gobs = [type("O", (), {"face": f, "v": v}) for f, v in g]
        for a, b in pair_up(cobs, gobs):
            n_pairs += 1
            score_diff = max(score_diff, abs(a.face.confidence - b.face.confidence))
            box_diff = max(box_diff, max(abs(a.face.x - b.face.x), abs(a.face.y - b.face.y),
                                         abs(a.face.w - b.face.w), abs(a.face.h - b.face.h)))
            cosines.append(float(np.dot(a.v, b.v)))
            same_crop.append(float(np.dot(a.v, gpu.embedder.embed(image, a.face))))
            if gallery is not None:
                decisions += 1
                ma, mb = gallery.match(a.v), gallery.match(b.v)
                same_name += int((ma.person.name if ma.matched else None)
                                 == (mb.person.name if mb.matched else None))

    cf, cn, ct = t_cpu.row()
    gf, gn, gt = t_gpu.row()
    lines = [
        f"Pictures read: {len(images)}  (last one {size[0]}x{size[1]})" if size else "",
        f"Faces found:   processor {n_cpu}   card {n_gpu}   matched box-for-box {n_pairs}",
        f"Largest score difference:  {score_diff:.4f}",
        f"Largest box difference:    {box_diff:.0f} px",
    ]
    if cosines:
        lines.append(f"Feature cosine, same aligned face on both:  min {min(same_crop):.5f}   "
                     f"mean {float(np.mean(same_crop)):.5f}   (bar {COSINE_FLOOR}; this is what "
                     "decides whether anyone must be re-enrolled)")
        lines.append(f"Feature cosine, each path end to end:       min {min(cosines):.5f}   "
                     f"mean {float(np.mean(cosines)):.5f}   (finder landmarks differ by a few "
                     "pixels, which moves the crop; for information)")
    else:
        lines.append("Feature cosine:  no face was large enough to compare")
    if gallery is not None:
        lines.append(f"Same name on both paths: {same_name} of {decisions}")
    lines += [
        "",
        f"{'':18}{'find':>10}{'name':>10}{'total':>10}   (ms per picture / per face)",
        f"{'processor':18}{cf:>10.1f}{cn:>10.1f}{ct:>10.1f}",
        f"{'card ' + args.precision:18}{gf:>10.1f}{gn:>10.1f}{gt:>10.1f}",
        f"{'speed-up':18}{(cf / gf if gf else 0):>9.1f}x{(cn / gn if gn else 0):>9.1f}x"
        f"{(ct / gt if gt else 0):>9.1f}x",
    ]
    print("\n".join(l for l in lines if l is not None))

    ok = (n_cpu == n_gpu == n_pairs
          and (not same_crop or min(same_crop) >= COSINE_FLOOR)
          and (gallery is None or same_name == decisions))
    print("\nVerdict:", "the card agrees with the processor." if ok else
          "DIFFERENCES FOUND - do not switch on until they are understood.")
    if gallery is not None:
        gallery.close()
        scratch.cleanup()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
