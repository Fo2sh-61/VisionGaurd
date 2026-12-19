"""
POC2 — Cross-Camera Person Tracking (Body-First)

Controls:
  Click on a person   — mark as TARGET (red box, tracked across cameras)
  C                   — clear target
  Q                   — quit
"""

import argparse
import threading
import time

import cv2

import config
from reader import CameraReader
from inference import MultiCameraEngine


_pending_click = None


def mouse_callback(event, x, y, flags, param):
    global _pending_click
    if event == cv2.EVENT_LBUTTONDOWN:
        _pending_click = (x, y)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-Camera Person Tracking")
    parser.add_argument("--target", type=str, default=None,
                        help="Reference photo of target person")
    args = parser.parse_args()

    readers: dict[str, CameraReader] = {}
    for cam_name, source in config.CAMERAS.items():
        reader = CameraReader(cam_name, source)
        reader.start()
        readers[cam_name] = reader

    engine = MultiCameraEngine()

    if args.target:
        engine.set_target_from_image(args.target)

    running = True

    def camera_loop(cam_name: str, reader: CameraReader):
        while running:
            frame = reader.get_frame()
            if frame is None:
                time.sleep(0.05)
                continue
            engine.process_frame(cam_name, frame)
            time.sleep(0.01)

    for cam_name, reader in readers.items():
        t = threading.Thread(target=camera_loop, args=(cam_name, reader), daemon=True)
        t.start()

    mode = "TARGET SEARCH" if args.target else "TRACK ALL"
    print(f"\n[APP] Mode: {mode}")
    print("[APP] Click on a person to TARGET | C=clear | Q=quit\n")

    win_name = "Smart Campus AI - Cross-Camera Tracking"
    cv2.namedWindow(win_name)
    cv2.setMouseCallback(win_name, mouse_callback)

    global _pending_click

    while True:
        combined = engine.get_combined_display()
        if combined is not None:
            cv2.imshow(win_name, combined)

        key = cv2.waitKey(1) & 0xFF

        if key == ord("q"):
            break
        if key == ord("c"):
            engine.clear_target()

        # Process click — select target
        if _pending_click is not None:
            engine.select_target_at(_pending_click[0], _pending_click[1])
            _pending_click = None

    running = False
    for reader in readers.values():
        reader.stop()
    cv2.destroyAllWindows()
    engine.print_summary()


if __name__ == "__main__":
    main()
