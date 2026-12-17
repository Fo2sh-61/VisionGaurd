"""Export SigLIP2 vision + the taught step into one ONNX file.

    input  "pixels"  (N, 3, 224, 224) float32 in -1..1
    output "child"   (N,) float32, the chance the person is a child

Run once, by the owner, from the hand-over test app's OWN Python (it needs
transformers 4.51, safetensors and a CUDA torch, none of which a VisionGuard box
has). Never run it on a box and never from VisionGuard's Python.

    python export_child_adult.py <ready_for_vg folder> <output .onnx>

The folder is E:\\StandaloneTests\\KidAdultTest\\ready_for_vg (it holds `model\\` and
`step\\`). The output goes to models/child_adult/child_adult.onnx. The model
inside is FP16, which is why the engine is built strongly typed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import torch
from safetensors.torch import load_file
from transformers import SiglipVisionConfig, SiglipVisionModel


def main(src: Path, out: Path) -> None:
    cfg = SiglipVisionConfig.from_pretrained(src / "model", local_files_only=True)
    cfg._attn_implementation = "eager"
    net = SiglipVisionModel(cfg)
    net.load_state_dict(load_file(str(src / "model" / "vision_model.safetensors")), strict=True)
    net.eval()
    step = np.load(src / "step" / "child_adult_step.npz")

    class Whole(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.net = net
            self.register_buffer("w", torch.tensor(step["weight"], dtype=torch.float32))
            self.b = float(step["bias"][0])
            self.k = float(step["scale"])

        def forward(self, pixels):
            v = self.net(pixel_values=pixels.half()).pooler_output.float()
            v = v / v.norm(dim=-1, keepdim=True)
            return torch.sigmoid(v @ self.w * self.k + self.b)

    model = Whole().eval().cuda()
    model.net.half()
    x = torch.zeros(2, 3, 224, 224, device="cuda")
    torch.onnx.export(
        model, (x,), str(out), input_names=["pixels"], output_names=["child"],
        dynamic_axes={"pixels": {0: "n"}, "child": {0: "n"}}, opset_version=17, dynamo=False)
    print("exported", out, out.stat().st_size // 1_000_000, "MB")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
