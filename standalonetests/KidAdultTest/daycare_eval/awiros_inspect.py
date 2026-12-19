"""Find which of Awiros's 5 age groups means "child", using pictures OUTSIDE the
daycare test (the two nursery-ad stills), so the test answers are never peeked at.
Draws numbered person boxes and prints the 5 age-group chances per box.
Usage: python -P awiros_inspect.py <app folder> <models folder> <out folder> <picture> [<picture> ...]
"""
import sys
from pathlib import Path

APP, MODELS, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(APP))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import onnxruntime as ort  # noqa: E402
import ages  # noqa: E402

sess = ort.InferenceSession(str(MODELS / "awiros_par" / "person-attribute-recognition-model-17-attrs.onnx"),
                            providers=["CPUExecutionProvider"])
names = [o.name for o in sess.get_outputs()]
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
eng = ages.AgeEngine()
for pic in sys.argv[4:]:
    frame = cv2.imread(pic)
    people = eng._drop_double_boxes(eng._find_people(frame))
    img = frame.copy()
    crops = []
    for i, (x1, y1, x2, y2) in enumerate(people):
        crops.append(cv2.resize(cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB), (224, 224)))
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 255), 2)
        cv2.putText(img, str(i), (x1 + 4, y1 + 28), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 4)
        cv2.putText(img, str(i), (x1 + 4, y1 + 28), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
    cv2.imwrite(str(OUT / ("inspect_" + Path(pic).name)), img)
    # The file divides by 255 and normalises itself (its first three steps), and its
    # outputs are already chances that add up to 1: feed raw RGB 0-255, use as is.
    x = np.stack(crops).astype(np.float32).transpose(0, 3, 1, 2)
    outs = dict(zip(names, sess.run(None, {"input": x})))
    p, g = outs["age"], outs["gender"]
    print(Path(pic).name)
    for i in range(len(people)):
        print(f"  box {i}: age groups {np.round(p[i], 2).tolist()}  (gender {np.round(g[i], 2).tolist()})")
