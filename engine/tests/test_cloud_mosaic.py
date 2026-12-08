"""Spec 037: nine cameras to one picture; 30 cameras are four pictures."""

import cv2
import numpy as np
import pytest

from vg.cloud import mosaic as M


def frame(value, w=1280, h=720):
    return np.full((h, w, 3), value, dtype=np.uint8)


def test_thirty_cameras_are_four_mosaics():
    groups = M.plan_sweep([f"cam-{i}" for i in range(30)])
    assert [len(g) for g in groups] == [9, 9, 9, 3]
    assert groups[3] == ["cam-27", "cam-28", "cam-29"]


def test_mosaic_is_one_3x3_jpeg_with_numbered_tiles():
    inputs = [M.TileInput(f"cam-{i}", f"Room {i}", frame(30 * i)) for i in range(9)]
    m = M.build_mosaic(inputs)
    image = cv2.imdecode(np.frombuffer(m.jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (M.TILE_H * 3, M.TILE_W * 3, 3)
    assert [t.number for t in m.tiles] == list(range(1, 10))
    assert m.tile(5).camera_id == "cam-4"
    # Tile 9 (bottom right) carries its own frame, not another camera's.
    corner = image[-50:, -50:].mean()
    assert abs(corner - 240) < 10


def test_offline_tile_is_marked_and_remembered():
    inputs = [M.TileInput("a", "A", frame(200)), M.TileInput("b", "B", None)]
    m = M.build_mosaic(inputs)
    assert [t.offline for t in m.tiles] == [False, True]
    assert [t.camera_id for t in m.online] == ["a"]
    image = cv2.imdecode(np.frombuffer(m.jpeg, np.uint8), cv2.IMREAD_COLOR)
    grey = image[M.TILE_H // 2 - 100:M.TILE_H // 2 - 60, M.TILE_W + 20:M.TILE_W + 60]
    assert abs(grey.mean() - 90) < 10             # the grey offline tile, not a picture


def test_short_mosaic_leaves_unused_tiles_black():
    m = M.build_mosaic([M.TileInput("a", "A", frame(255))])
    image = cv2.imdecode(np.frombuffer(m.jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert image[-M.TILE_H:, -M.TILE_W:].mean() < 5
    assert len(m.tiles) == 1


def test_too_many_or_none_refused():
    with pytest.raises(ValueError):
        M.build_mosaic([])
    with pytest.raises(ValueError):
        M.build_mosaic([M.TileInput(str(i), "x", frame(1)) for i in range(10)])


def test_non_ascii_label_does_not_break_the_tile():
    m = M.build_mosaic([M.TileInput("a", "غرفة ١", frame(100))])
    assert m.jpeg[:2] == b"\xff\xd8"


def test_alert_frame_is_scaled_not_blurred():
    data = M.encode_frame(frame(0, w=1920, h=1080))
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert image.shape[1] == 1280
