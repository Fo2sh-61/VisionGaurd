# Box acceptance test — one day before buying for the compound

**Goal:** prove that one box runs 40 cameras for 24 hours with the same detection
quality as the development laptop, before buying boxes for the compound.
Written 17 Nov 2026 for the shortlist in `docs/edge-box-comparison.html`
(Sigma Fighter B65 first, RTX 3060 12GB build second).

Every number this test produces replaces an estimate on that page.

## Before the box arrives (on the laptop, 10 minutes)

Record what the laptop sees on the labelled test footage (`engine/data/footage`, kept on the owner's PC). This is the reference the box
must match.

```powershell
New-Item -ItemType Directory -Force runs
python engine/tools/compare_detections.py --record runs/laptop.json
```

Create `runs/` the same way on the box before the quick checks. The tool does
not create the folder itself.

## Morning — set up (about 1 hour)

1. Install NVIDIA's driver, Python, the CUDA build of torch, and the llama.cpp
   server built for this machine's CUDA (`engine/vg/ask/local.py` explains why it
   must match).
2. Copy the repository and `models/` over. Build the TensorRT engines on the box.
   They never travel between machines.

   ```powershell
   python engine/tools/build_engines.py
   ```
3. Check that everything is in place, and that the tests pass here too:

   ```powershell
   .\dev.ps1 doctor -AllowSystemPython
   python -m pytest engine
   ```

**Pass:** doctor shows CUDA, every engine builds, and pytest gives the same count
as on the laptop with no new failures.

## Late morning — quick checks (about 1 hour)

| # | What | Command | Pass if |
|---|---|---|---|
| 1 | Speed of person detection | `python engine/tools/benchmark.py` | p95 well under the 250 ms budget, and faster than the laptop's 16.6 ms |
| 2 | What 40 cameras cost | `python engine/tools/benchmark.py --site 40 --mix "person=1.0@2,faces=0.15@5,plates=0.05@5" --cores 8` (set `--cores` to the box's real core count: 8 for the B65, 6 for the i5-12400F) | Cores needed is at most 70% of the box |
| 3 | Same detections as the laptop | `python engine/tools/compare_detections.py --record runs/box.json`, then `python engine/tools/compare_detections.py --diff runs/laptop.json runs/box.json` | The same people, faces and plates are found. Boxes may move by a few pixels (the gate check allowed up to 11 px); a missing or extra detection is a fail |
| 4 | Ask quality and speed | `python engine/tools/ask_corpus.py --provider local --corpus holdout` | 98% or better (the laptop's score), each answer in about a second |
| 5 | Decoding cost | `python engine/tools/benchmark.py --decode --clip engine/data/footage/nvr/nvr-ch1-sub.mp4` | About 1–2 ms a frame, as on the laptop |

Stop here if 1–4 fail. A box that fails these will not get better over 24 hours.

## Afternoon to next afternoon — 24-hour run with real cameras

1. Start the engine the way the site will run it: the desktop shortcut on
   Windows, or `./launch.sh` on Ubuntu. Leave it in the room and cabinet where it
   will really live, with the UPS connected.
2. Add 40 cameras from the NVR, all on the **sub-stream**. Turn on the compound's
   real features: person detection everywhere, faces on 6 gates, plates on 2.
3. Log the graphics chip once a minute for the whole run:

   ```powershell
   nvidia-smi --query-gpu=timestamp,temperature.gpu,utilization.gpu,memory.used,power.draw --format=csv -l 60 -f runs/gpu-24h.csv
   ```
4. Open System Health every few hours, and once at the evening rush. Ask Ask a
   few questions during the busy hour, while all cameras are running.

**Pass, all of these:**

| Check | Pass if |
|---|---|
| Workers behind | No feature shows "behind" for more than 1 minute at a time |
| Dropped frames | Under 1% on every camera |
| Graphics chip temperature | Stays under 83 °C, including the hottest hour of the day |
| Graphics memory | Stays under 90%, and does not keep climbing hour after hour |
| Restarts | The engine never restarts on its own; no camera stays on NO SIGNAL while the NVR is fine |
| Ask under load | Still answers while the 40 cameras run, without detection falling behind |

## Last 30 minutes — power tests

1. **Short cut:** switch the mains off at the wall for 2 minutes. The UPS must
   carry the box and the switch, and nothing may stop.
2. **Long cut:** shut the UPS off, wait a minute, then turn the power back. The
   box must start by itself ("Restore on AC power loss" set to On in the BIOS),
   VisionGuard must start by itself, and every camera must come back within
   5 minutes.

## Result

Fill this in and keep it with `specs/009-workload-placement/measurements.md`.

| | Measured | Pass? |
|---|---|---|
| Person detection p95 (ms) | | |
| Cores needed for 40 cameras / cores in the box | | |
| Detections changed vs the laptop | | |
| Ask hold-out score / seconds per answer | | |
| Hottest graphics chip temperature (°C) | | |
| Highest graphics memory (GB of 8 or 12) | | |
| Dropped frames, worst camera (%) | | |
| Came back by itself after the long cut | | |

**Decision:** all pass → buy one box for the 40 cameras. Speed passes but 40
cameras don't fit → find the camera count that does, and buy two boxes. Quality
(check 3) fails → don't buy; find out why first.

## Open question

The NVR may not have 40 cameras on it yet. If not, add each available channel's
sub-stream more than once until there are 40, if the NVR allows several
connections per channel, and note that in the result.
