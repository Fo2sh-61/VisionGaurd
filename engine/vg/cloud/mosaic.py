"""Up to nine camera frames in one 3x3 picture, each tile numbered and named.

One picture per nine cameras is what makes the trial fit the free allowance:
30 cameras are 4 requests a sweep (9, 9, 9, 3), not 30. Tiles are numbered 1
to 9, left to right, top to bottom, and the number is drawn on the tile so the
model's answer (`{"tile": 4, ...}`) can be put back on the right camera.

A camera with no fresh frame is drawn as a grey tile saying OFFLINE, and the
mosaic remembers it: the describer drops whatever the model says about that
tile, so an offline camera is never described (spec edge case "camera
offline"). Unused tiles in a short last mosaic are black and unnumbered.

No blur (owner decision, 8 Dec 2026): tiles are the frames as they are, only
scaled down.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np

GRID = 3
PER_MOSAIC = GRID * GRID
TILE_W, TILE_H = 640, 360
JPEG_QUALITY = 80


@dataclass(frozen=True)
class TileInput:
    camera_id: str
    label: str                      # what is written on the tile: the camera's name
    image: np.ndarray | None        # BGR, any size; None = no fresh frame (offline)


@dataclass(frozen=True)
class Tile:
    number: int                     # 1..9, as drawn
    camera_id: str
    label: str
    offline: bool


@dataclass(frozen=True)
class Mosaic:
    jpeg: bytes
    tiles: tuple[Tile, ...]

    def tile(self, number: int) -> Tile | None:
        return next((t for t in self.tiles if t.number == number), None)

    @property
    def online(self) -> tuple[Tile, ...]:
        return tuple(t for t in self.tiles if not t.offline)


def plan_sweep(camera_ids: Sequence[str], per_mosaic: int = PER_MOSAIC) -> list[list[str]]:
    """Cameras in groups of nine, in the order given: 30 -> 9, 9, 9, 3."""
    ids = list(camera_ids)
    return [ids[i:i + per_mosaic] for i in range(0, len(ids), per_mosaic)]


def _fit(image: np.ndarray, w: int, h: int) -> np.ndarray:
    """Scale into w x h keeping the aspect, letterboxed in black."""
    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    ih, iw = image.shape[:2]
    if ih == 0 or iw == 0:
        return canvas
    scale = min(w / iw, h / ih)
    nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
    small = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA)
    x, y = (w - nw) // 2, (h - nh) // 2
    canvas[y:y + nh, x:x + nw] = small[:, :, :3]
    return canvas


def _label(tile: np.ndarray, text: str) -> None:
    """A black band with white text, top left. ASCII only: OpenCV's font has no
    Arabic, and a row of question marks would be a worse label than the id."""
    safe = text.encode("ascii", "replace").decode("ascii")[:40]
    font, scale, thick = cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2
    (tw, th), base = cv2.getTextSize(safe, font, scale, thick)
    cv2.rectangle(tile, (0, 0), (tw + 16, th + base + 12), (0, 0, 0), -1)
    cv2.putText(tile, safe, (8, th + 6), font, scale, (255, 255, 255), thick, cv2.LINE_AA)


def build_mosaic(inputs: Sequence[TileInput], tile_w: int = TILE_W, tile_h: int = TILE_H,
                 quality: int = JPEG_QUALITY) -> Mosaic:
    """At most nine tiles into one JPEG."""
    if not inputs:
        raise ValueError("a mosaic needs at least one camera")
    if len(inputs) > PER_MOSAIC:
        raise ValueError(f"a mosaic holds at most {PER_MOSAIC} cameras, got {len(inputs)}")
    sheet = np.zeros((tile_h * GRID, tile_w * GRID, 3), dtype=np.uint8)
    tiles = []
    for i, item in enumerate(inputs):
        number = i + 1
        offline = item.image is None or getattr(item.image, "size", 0) == 0
        if offline:
            tile = np.full((tile_h, tile_w, 3), 90, dtype=np.uint8)
            font = cv2.FONT_HERSHEY_SIMPLEX
            (tw, th), _ = cv2.getTextSize("OFFLINE", font, 1.6, 3)
            cv2.putText(tile, "OFFLINE", ((tile_w - tw) // 2, (tile_h + th) // 2),
                        font, 1.6, (255, 255, 255), 3, cv2.LINE_AA)
        else:
            tile = _fit(item.image, tile_w, tile_h)
        _label(tile, f"{number} {item.label}")
        row, col = divmod(i, GRID)
        sheet[row * tile_h:(row + 1) * tile_h, col * tile_w:(col + 1) * tile_w] = tile
        tiles.append(Tile(number, item.camera_id, item.label, offline))
    ok, buf = cv2.imencode(".jpg", sheet, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:                                   # pragma: no cover - OpenCV always can
        raise RuntimeError("the mosaic could not be encoded")
    return Mosaic(jpeg=buf.tobytes(), tiles=tuple(tiles))


def encode_frame(image: np.ndarray, max_width: int = 1280, quality: int = 85) -> bytes:
    """One alert frame as JPEG, no wider than `max_width`. Not blurred."""
    h, w = image.shape[:2]
    if w > max_width:
        image = cv2.resize(image, (max_width, max(1, int(h * max_width / w))),
                           interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:                                   # pragma: no cover
        raise RuntimeError("the frame could not be encoded")
    return buf.tobytes()
