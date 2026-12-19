"""Does teaching with Project3 added make the child/adult step better on a nursery it never saw?

Project3 films the same nurseries as the daycare set, so the fair test must hold out a
WHOLE nursery from BOTH sets at once. Nurseries A/B/C are the by-eye ones from
fairness_sites.py (copied below). A Project3 picture gets the nursery of the daycare
picture it looks most like (grey vs grey); a whole clip gets its pictures' majority;
Project3 train pictures (turned/blurred by Roboflow) take their clip's nursery, and
clips with no valid/test picture are left out of teaching.

Recipes compared (same logistic step as the app, kids and adults weighted equally):
  old        daycare only                                (today's app model)
  +p3        daycare + Project3 valid/test               (plain pictures)
  +p3all     daycare + Project3 valid/test + train       (adds turned/blurred pictures)
  +p3all+g   +p3all, plus every daycare person again in grey 416 px
Each is scored on the held-out nursery, in colour (daycare) and in grey (Project3
valid/test). Writes retrain_compare.json.
Usage: python -P retrain_compare.py <daycare_eval folder>
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.stats import rankdata

D = Path(sys.argv[1])
z = np.load(D / "siglip2_features.npz")
F = z["frame_emb"].astype(np.float32)
DX = torch.tensor(z["crop_emb"].astype(np.float32))
Dy = torch.tensor(z["crop_label"].astype(np.float32))
Dcf, Dkeys = z["crop_frame"], list(z["keys"])
DXg = torch.tensor(np.load(D / "daycare_grey416.npz")["crop_emb"].astype(np.float32))

# ---- daycare nurseries, exactly as fairness_sites.py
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
Dsite_frame = np.array([site_of_group[q] for q in g])
Dsite = Dsite_frame[Dcf]
site_of_key = dict(zip(Dkeys, Dsite_frame))

# ---- Project3 nurseries
p = np.load(D / "project3_features.npz")
PX = torch.tensor(p["crop_emb"].astype(np.float32))
Py = torch.tensor(p["crop_label"].astype(np.float32))
Pcf = p["crop_frame"]
fsplit, fclip, fnear = p["frame_split"], p["frame_clip"], p["frame_near"]
clip_votes = {}
for i in range(len(fsplit)):
    if fsplit[i] != "train":
        clip_votes.setdefault(fclip[i], []).append(site_of_key[fnear[i]])
clip_site = {c: Counter(v).most_common(1)[0][0] for c, v in clip_votes.items()}
mixed = {c: dict(Counter(v)) for c, v in clip_votes.items() if len(set(v)) > 1}
Psite_frame = np.array([clip_site.get(c, -1) for c in fclip])
Psite = Psite_frame[Pcf]
Psplit = fsplit[Pcf]
print("Project3 clips per nursery:", {"ABC"[s]: sum(v == s for v in clip_site.values()) for s in range(3)},
      "| clips whose pictures point to two nurseries:", mixed)
print("Project3 people per nursery (valid/test):",
      {"ABC"[s]: int(((Psite == s) & (Psplit != "train")).sum()) for s in range(3)},
      "| train people with no nursery (left out):", int(((Psite == -1) & (Psplit == "train")).sum()))


def teach(X, y):
    w = torch.zeros(X.shape[1], requires_grad=True)
    b = torch.zeros(1, requires_grad=True)
    pos = y.mean()
    weight = torch.where(y > 0.5, 0.5 / pos, 0.5 / (1 - pos))
    opt = torch.optim.LBFGS([w, b], max_iter=200, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        loss = (torch.nn.functional.binary_cross_entropy_with_logits(X @ w * 10 + b, y, weight=weight)
                + 1e-3 * (w ** 2).sum())
        loss.backward()
        return loss
    opt.step(closure)
    return w.detach(), b.detach()


def auc(pr, lab):
    r = rankdata(pr)
    pos = lab == 1
    return (r[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum())


def score(pr, lab):
    return {"separation": 100 * auc(pr, lab), "kids_right": 100 * float((pr[lab == 1] >= 0.5).mean()),
            "adults_right": 100 * float((pr[lab == 0] < 0.5).mean()), "kids": int(lab.sum()),
            "adults": int((1 - lab).sum())}


RECIPES = {"old": (False, False, False), "+p3": (True, False, False),
           "+p3all": (True, True, False), "+p3all+g": (True, True, True)}
eval_p3 = Psplit != "train"
results = {}
for name, (use_p3, use_train, use_grey) in RECIPES.items():
    pc, pg = np.zeros(len(Dy)), np.zeros(len(Py))
    per = {}
    for s in range(3):
        Xs, ys = [DX[Dsite != s]], [Dy[Dsite != s]]
        if use_grey:
            Xs.append(DXg[Dsite != s])
            ys.append(Dy[Dsite != s])
        if use_p3:
            m = (Psite != s) & (Psite != -1) & (eval_p3 | use_train)
            Xs.append(PX[m])
            ys.append(Py[m])
        w, b = teach(torch.cat(Xs), torch.cat(ys))
        dm, pm = Dsite == s, (Psite == s) & eval_p3
        pc[dm] = torch.sigmoid(DX[dm] @ w * 10 + b).numpy()
        pg[pm] = torch.sigmoid(PX[pm] @ w * 10 + b).numpy()
        per["ABC"[s]] = {"colour": score(pc[dm], Dy.numpy()[dm]),
                         "grey": score(pg[pm], Py.numpy()[pm]) if pm.sum() and Py.numpy()[pm].min() == 0 else None}
    pm = eval_p3 & (Psite != -1)
    results[name] = {"colour": score(pc, Dy.numpy()), "grey": score(pg[pm], Py.numpy()[pm]), "per_nursery": per}
    c, gr = results[name]["colour"], results[name]["grey"]
    print(f"{name:9} | new nursery, colour: separation {c['separation']:5.1f} %  kids {c['kids_right']:5.1f} %  "
          f"adults {c['adults_right']:5.1f} % | new nursery, grey: separation {gr['separation']:5.1f} %  "
          f"kids {gr['kids_right']:5.1f} %  adults {gr['adults_right']:5.1f} %")
    for k, v in per.items():
        gv = v["grey"]
        print(f"          nursery {k}: colour adults {v['colour']['adults_right']:5.1f} % kids {v['colour']['kids_right']:5.1f} %"
              + (f" | grey adults {gv['adults_right']:5.1f} % kids {gv['kids_right']:5.1f} % ({gv['adults']} adults)" if gv else ""))
(D / "retrain_compare.json").write_text(json.dumps(results, indent=1))
