"""Was the 93 % "cameras it never saw" test fair?

Risk: one real camera split across two picture groups, so the teach saw the
test camera after all. Three checks:
  1. Coarser grouping (fewer, bigger groups merge look-alike rooms): does the
     score hold up?
  2. For each test picture, how alike is the closest picture the teach saw?
  3. A contact sheet of the biggest groups, to look at by eye.
Usage: python -P fairness_check.py <dataset folder> <out folder>
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.stats import rankdata

DATA, D = Path(sys.argv[1]), Path(sys.argv[2])
z = np.load(D / "siglip2_features.npz")
F = z["frame_emb"].astype(np.float32)
X = torch.tensor(z["crop_emb"].astype(np.float32))
y = torch.tensor(z["crop_label"].astype(np.float32))
cf, keys = z["crop_frame"], z["keys"]
L = linkage(F, method="average", metric="cosine")


def teach(Xtr, ytr):
    w = torch.zeros(X.shape[1], requires_grad=True)
    b = torch.zeros(1, requires_grad=True)
    pos = ytr.mean()
    weight = torch.where(ytr > 0.5, 0.5 / pos, 0.5 / (1 - pos))
    opt = torch.optim.LBFGS([w, b], max_iter=200, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        loss = (torch.nn.functional.binary_cross_entropy_with_logits(Xtr @ w * 10 + b, ytr, weight=weight)
                + 1e-3 * (w ** 2).sum())
        loss.backward()
        return loss
    opt.step(closure)
    return w.detach(), b.detach()


def folds_by_group(groups, k=5):
    order = sorted(set(groups), key=lambda q: -np.sum(groups == q))
    load, fold_of = np.zeros(k), {}
    for q in order:
        f = int(load.argmin())
        fold_of[q] = f
        load[f] += np.sum(groups == q)
    return np.array([fold_of[q] for q in groups])


def auc(p, lab):
    r = rankdata(p)
    pos = lab == 1
    return (r[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum())


def score(frame_fold):
    p = np.zeros(len(y))
    nearest = np.zeros(len(F))
    for f in range(5):
        test = torch.tensor(frame_fold[cf] == f)
        w, b = teach(X[~test], y[~test])
        p[test.numpy()] = torch.sigmoid(X[test] @ w * 10 + b).numpy()
        te, tr = frame_fold == f, frame_fold != f
        nearest[te] = (F[te] @ F[tr].T).max(1)
    lab = y.numpy()
    return auc(p, lab), (p[lab == 1] >= 0.5).mean(), (p[lab == 0] < 0.5).mean(), nearest


print("1. Grouping coarser and coarser (fewer groups = look-alike rooms merged, harder test)")
print("   cut   groups  biggest   separation  kids right  adults right  closest seen picture (median / 90th pct)")
for t in (0.10, 0.20, 0.30, 0.40, 0.50):
    g = fcluster(L, t=t, criterion="distance")
    sizes = np.bincount(g)[1:]
    if sizes.max() > 0.45 * len(F):
        print(f"   {t:.2f}  {len(sizes):5d}  {sizes.max():6d}   (one group holds {sizes.max() / len(F):.0%} of pictures: "
              "5 equal parts impossible, stop)")
        break
    a, kr, ar, near = score(folds_by_group(g))
    print(f"   {t:.2f}  {len(sizes):5d}  {sizes.max():6d}   {a:9.1%}  {kr:10.1%}  {ar:11.1%}   "
          f"{np.median(near):.3f} / {np.percentile(near, 90):.3f}")
rng = np.random.default_rng(7)
a, kr, ar, near = score(rng.integers(0, 5, len(F)))
print(f"   random pictures (same cameras):    {a:9.1%}  {kr:10.1%}  {ar:11.1%}   "
      f"{np.median(near):.3f} / {np.percentile(near, 90):.3f}")

# 3. Contact sheet: the 16 biggest groups at the cut used for the 93 %, 5 pictures each.
paths = {}
for split in ("train", "valid", "test"):
    for img in (DATA / split / "images").glob("*.jpg"):
        paths.setdefault(img.name.split(".rf.")[0], img)
g = fcluster(L, t=0.10, criterion="distance")
order = sorted(set(g), key=lambda q: -np.sum(g == q))[:16]
rows = []
for q in order:
    idx = np.where(g == q)[0]
    pick = idx[np.linspace(0, len(idx) - 1, 5).round().astype(int)]
    tiles = []
    for i in pick:
        im = cv2.resize(cv2.imread(str(paths[keys[i]])), (228, 128))
        tiles.append(im)
    row = np.hstack(tiles)
    label = np.full((128, 110, 3), 30, np.uint8)
    cv2.putText(label, f"group {q}", (6, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(label, f"{len(idx)} pics", (6, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1, cv2.LINE_AA)
    rows.append(np.hstack([label, row]))
cv2.imwrite(str(D / "camera_groups.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
print("contact sheet: camera_groups.jpg")
