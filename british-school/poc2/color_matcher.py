"""
HSV color histogram matching for person body regions.

Complements OSNet body Re-ID with an explicit color signal.
Why this matters:
  - OSNet encodes color implicitly but dilutes it with shape/texture features
  - Two people with similar build but different clothing → OSNet scores can be close
  - Explicit HSV histograms add a separable, interpretable signal
  - Ignoring the V (brightness) channel makes it robust to lighting differences

Strategy:
  - Split body crop into torso (15–55% of height) + legs (55–100%)
  - Skip the head region — changes with face direction and adds noise
  - Use central 80% of width to reduce background contamination
  - Extract H + S channels per region (4 histograms total)
  - Similarity via Bhattacharyya coefficient: handles zero bins, range 0→1
"""

import cv2
import numpy as np

HIST_BINS = 16   # per channel per region — enough to distinguish colors,
                 # not so many that lighting shifts cause mismatches

# (name, y_start_fraction, y_end_fraction) within the detected person bbox
BODY_REGIONS = [
    ("torso", 0.15, 0.55),   # shirt/jacket — most distinctive
    ("legs",  0.55, 1.00),   # trousers/skirt — secondary signal
]

WIDTH_MARGIN = 0.10   # trim this fraction from each side to cut background


def extract(frame: np.ndarray, xyxy: np.ndarray) -> np.ndarray | None:
    """
    Extract concatenated HSV histogram descriptor from body regions.
    Output: float32 vector of length 4 * HIST_BINS (H+S per region × 2 regions).
    Returns None if the crop is too small.
    """
    x1, y1, x2, y2 = map(int, xyxy)
    fh, fw = frame.shape[:2]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(fw, x2), min(fh, y2)

    bh = y2 - y1
    bw = x2 - x1
    if bh < 40 or bw < 20:
        return None

    # Trim sides to reduce background
    mx = int(bw * WIDTH_MARGIN)
    cx1 = x1 + mx
    cx2 = x2 - mx
    if cx2 <= cx1:
        cx1, cx2 = x1, x2

    crop_hsv = cv2.cvtColor(frame[y1:y2, cx1:cx2], cv2.COLOR_BGR2HSV)

    parts = []
    for _, ry0, ry1_frac in BODY_REGIONS:
        ry_start = int(ry0 * bh)
        ry_end   = int(ry1_frac * bh)
        region   = crop_hsv[ry_start:ry_end, :, :]

        if region.shape[0] < 4:
            # Region cropped out (person at frame edge) — pad with zeros
            parts.extend([
                np.zeros(HIST_BINS, np.float32),
                np.zeros(HIST_BINS, np.float32),
            ])
            continue

        h_hist = cv2.calcHist([region], [0], None, [HIST_BINS], [0, 180]).flatten()
        s_hist = cv2.calcHist([region], [1], None, [HIST_BINS], [0, 256]).flatten()

        h_hist /= h_hist.sum() + 1e-6   # normalize to probability distribution
        s_hist /= s_hist.sum() + 1e-6

        parts.extend([h_hist.astype(np.float32), s_hist.astype(np.float32)])

    return np.concatenate(parts)


def extract_from_crop(crop: np.ndarray) -> np.ndarray | None:
    """
    Extract HSV histogram descriptor from a pre-cropped BGR person image.
    Used by the background snapshot worker which already holds the cropped image.
    """
    bh, bw = crop.shape[:2]
    if bh < 40 or bw < 20:
        return None

    mx = int(bw * WIDTH_MARGIN)
    cx1 = mx
    cx2 = bw - mx
    if cx2 <= cx1:
        cx1, cx2 = 0, bw

    crop_hsv = cv2.cvtColor(crop[:, cx1:cx2], cv2.COLOR_BGR2HSV)

    parts = []
    for _, ry0, ry1_frac in BODY_REGIONS:
        ry_start = int(ry0 * bh)
        ry_end   = int(ry1_frac * bh)
        region   = crop_hsv[ry_start:ry_end, :, :]

        if region.shape[0] < 4:
            parts.extend([
                np.zeros(HIST_BINS, np.float32),
                np.zeros(HIST_BINS, np.float32),
            ])
            continue

        h_hist = cv2.calcHist([region], [0], None, [HIST_BINS], [0, 180]).flatten()
        s_hist = cv2.calcHist([region], [1], None, [HIST_BINS], [0, 256]).flatten()
        h_hist /= h_hist.sum() + 1e-6
        s_hist /= s_hist.sum() + 1e-6
        parts.extend([h_hist.astype(np.float32), s_hist.astype(np.float32)])

    return np.concatenate(parts)


def similarity(hist_a: np.ndarray, hist_b: np.ndarray) -> float:
    """
    Average Bhattacharyya coefficient across all sub-histograms.
    Each sub-histogram (H or S channel for one body region) is normalized to sum=1,
    so its individual Bhattacharyya score is in [0, 1].
    We average across all sub-histograms → final score in [0, 1].
    This keeps the scale consistent with OSNet cosine similarity for weighted fusion.
    """
    n_parts = len(BODY_REGIONS) * 2   # 2 channels (H + S) per region
    raw = float(np.sum(np.sqrt(np.maximum(hist_a * hist_b, 0.0))))
    return raw / n_parts
