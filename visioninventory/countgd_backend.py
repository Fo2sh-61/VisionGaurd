"""CountGD backend: count by visual example, no object name.

Runs in its own Python 3.11 environment (countgd_env), because CountGD pins
torch 2.2 / transformers 4.39. Same interface as vcount.VisualCounter:
set_reference(image, positives, negatives) and count(image, conf, roi=...).

How it is called follows the authors' own code (test_carpk.py and the
Hugging Face demo): exemplar boxes in pixel x1,y1,x2,y2, caption " ." when no
text is given, a box counts if its score > threshold (0.23 by default), no NMS.

Not supported by CountGD: negative examples. They are reported, not faked.
"""
from __future__ import annotations

import argparse
import ast
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

from vcount import CountResult, Detection

HERE = Path(__file__).parent
REPO = HERE / "third_party" / "CountGD"
CKPT = HERE / "models" / "countgd" / "checkpoint_fsc147_best.pth"
BERT = HERE / "models" / "countgd" / "bert-base-uncased"


def _authors_arg_parser():
    """Take get_args_parser() verbatim from the authors' test_carpk.py, without
    running that script (it downloads a dataset at import)."""
    src = (REPO / "test_carpk.py").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "get_args_parser")
    from util.slconfig import DictAction
    ns = {"argparse": argparse, "DictAction": DictAction}
    exec(compile(ast.Module([fn], []), "test_carpk.py", "exec"), ns)
    return ns["get_args_parser"]()


class CountGDCounter:
    supports_negatives = False

    def __init__(self, ckpt: Path = CKPT, device: str = "cuda"):
        for p, what in ((ckpt, "CountGD checkpoint"), (BERT, "bert-base-uncased folder")):
            if not Path(p).exists():
                raise FileNotFoundError(f"{what} missing: {p} (see README.md)")
        sys.path.insert(0, str(REPO))
        cwd = os.getcwd()
        os.chdir(REPO)  # the authors' config and registry use relative paths
        try:
            from util.slconfig import SLConfig
            import datasets_inference.transforms as T
            from models_inference.registry import MODULE_BUILD_FUNCS

            args = _authors_arg_parser().parse_args([])
            args.device = device
            args.pretrain_model_path = str(ckpt)
            cfg = SLConfig.fromfile("config/cfg_fsc147_vit_b.py")
            cfg.merge_from_dict({"text_encoder_type": str(BERT)})
            for k, v in cfg._cfg_dict.to_dict().items():
                if not hasattr(args, k):
                    setattr(args, k, v)
            torch.manual_seed(42)
            model, _, _ = MODULE_BUILD_FUNCS.get(args.modelname)(args)
            state = torch.load(str(ckpt), map_location="cpu")["model"]
            res = model.load_state_dict(state, strict=False)
            self.missing_keys = list(res.missing_keys)
            self.model = model.to(device).eval()
            self.transform = T.Compose([
                T.RandomResize([800], max_size=1333),
                T.ToTensor(),
                T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
            ])
        finally:
            os.chdir(cwd)
        self.device = device
        self.weights = Path(ckpt).name
        self.examples: list = []
        self.ignored_negatives = 0
        self.ref_score = None

    def set_reference(self, image: np.ndarray, positives, negatives=()):
        if not positives:
            raise ValueError("Need at least one positive example box")
        self.examples = [list(map(float, b)) for b in positives]
        self.ignored_negatives = len(negatives)  # CountGD has no negative prompts

    @torch.no_grad()
    def count(self, image: np.ndarray, conf: float = 0.23, iou: float | None = None,
              roi: np.ndarray | None = None, rel: float | None = None, contain=None) -> CountResult:
        if rel is not None:
            raise ValueError("CountGD: relative threshold not implemented; use conf")
        h, w = image.shape[:2]
        pil = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        t0 = time.perf_counter()
        img_t, target = self.transform(pil, {"exemplars": torch.tensor(self.examples)})
        out = self.model(
            img_t.unsqueeze(0).to(self.device),
            [target["exemplars"].to(self.device)],
            [torch.tensor([0]).to(self.device)],
            captions=[" ."],
        )
        logits = out["pred_logits"][0].sigmoid().max(dim=-1).values
        boxes = out["pred_boxes"][0]
        keep = logits > conf
        logits, boxes = logits[keep].cpu().numpy(), boxes[keep].cpu().numpy()
        if self.device == "cuda":
            torch.cuda.synchronize()
        ms = (time.perf_counter() - t0) * 1000
        dets, out_roi = [], 0
        poly = roi.astype(np.float32).reshape(-1, 1, 2) if roi is not None else None
        for (cx, cy, bw, bh), s in zip(boxes, logits):
            x1, y1, x2, y2 = (cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h
            if poly is not None and cv2.pointPolygonTest(poly, (float(cx * w), float(cy * h)), False) < 0:
                out_roi += 1
                continue
            dets.append(Detection((float(x1), float(y1), float(x2), float(y2)), float(s)))
        return CountResult(len(dets), dets, out_roi, 0, ms, (w, h),
                           {"threshold": conf, "ignored_negatives": self.ignored_negatives})
