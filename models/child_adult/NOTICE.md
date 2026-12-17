# Child / adult model: notice and credits

`child_adult.onnx` answers one question about a picture of one person: how likely is it a child (0 to 1).
It is not an age and it does not find people.

## What it is made of

- **SigLIP2 base** (vision half only), by Google. Licence: Apache-2.0
  (https://www.apache.org/licenses/LICENSE-2.0). Changes: the vision half was cut out, run in half
  precision and joined to the taught step below in one ONNX file.
- **A small taught step** (4 KB) on top of it, taught in the owner's stand-alone test.

## What the taught step was taught on (CC BY 4.0)

- "daycare", version 2, by Roboflow user *daycare*: https://universe.roboflow.com/daycare/daycare
- "Project3", version 1, by *Workspace2*: https://universe.roboflow.com/workspace2-ys4oh/project3-qcjtr

Both are licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The pictures are **not**
shipped with VisionGuard; only the taught step, which is numbers, is.

## Where it came from

Owner-supplied. Approved by the owner for VisionGuard on 16 Dec 2026. It is **not** MiVOLO and must
never be swapped for it. The weights file and the engine built from it are git-ignored; only this
notice is tracked.
