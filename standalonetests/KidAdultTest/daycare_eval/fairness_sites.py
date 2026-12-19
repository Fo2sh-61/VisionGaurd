"""Stricter "new nursery" test. Camera groups (cut 0.10) are put into nurseries by
eye from camera_groups.jpg:
  A  orange/blue floors, primary-colour tables: groups 43 45 44 46 40 41 42
  B  white walls, wood floor, grey lockers, fisheye: groups 64 68 69
  C  everything else (green play room 39, bookshelf room 65/66, night camera 48, ...)
Small groups not on the sheet join the nursery of the big group they look most
like. Each nursery is scored by a teach taught on the other two only.
Writes probe_newsite.csv for score.py.
Usage: python -P fairness_sites.py <out folder>
"""
import csv
import sys
from pathlib import Path

import numpy as np
import torch
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.stats import rankdata

D = Path(sys.argv[1])
z = np.load(D / "siglip2_features.npz")
F = z["frame_emb"].astype(np.float32)
X = torch.tensor(z["crop_emb"].astype(np.float32))
y = torch.tensor(z["crop_label"].astype(np.float32))
cf, ch, keys = z["crop_frame"], z["crop_h"], z["keys"]
g = fcluster(linkage(F, method="average", metric="cosine"), t=0.10, criterion="distance")

BY_EYE = {**{q: 0 for q in (43, 45, 44, 46, 40, 41, 42)}, **{q: 1 for q in (64, 68, 69)},
          **{q: 2 for q in (39, 66, 65, 48, 1, 55)}}
cent = {q: F[g == q].mean(0) for q in BY_EYE}
site_of_group = {}
for q in set(g):
    if q in BY_EYE:
        site_of_group[q] = BY_EYE[q]
    else:
        c = F[g == q].mean(0)
        site_of_group[q] = BY_EYE[max(cent, key=lambda k: float(c @ cent[k]))]
site = np.array([site_of_group[q] for q in g])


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


def auc(p, lab):
    r = rankdata(p)
    pos = lab == 1
    return (r[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum())


p = np.zeros(len(y))
lab = y.numpy()
print("nursery  pictures  kids  adults   separation  kids right  adults right   (taught on the other two)")
for s, name in enumerate("ABC"):
    test = torch.tensor(site[cf] == s)
    w, b = teach(X[~test], y[~test])
    ps = torch.sigmoid(X[test] @ w * 10 + b).numpy()
    p[test.numpy()] = ps
    ls = lab[test.numpy()]
    print(f"   {name}     {np.sum(site == s):5d}   {int(ls.sum()):5d}  {int((1 - ls).sum()):5d}   {auc(ps, ls):9.1%}  "
          f"{(ps[ls == 1] >= 0.5).mean():10.1%}  {(ps[ls == 0] < 0.5).mean():11.1%}")
print(f"  all three together:            {auc(p, lab):9.1%}  {(p[lab == 1] >= 0.5).mean():10.1%}  "
      f"{(p[lab == 0] < 0.5).mean():11.1%}")
with open(D / "probe_newsite.csv", "w", newline="", encoding="utf-8") as fh:
    wr = csv.writer(fh)
    wr.writerow(["picture", "labelled_as", "box_w", "box_h", "p_child", "all_groups"])
    for i in range(len(y)):
        wr.writerow([keys[cf[i]], "child" if y[i] > 0.5 else "adult", "", int(ch[i]), f"{p[i]:.4f}", ""])
