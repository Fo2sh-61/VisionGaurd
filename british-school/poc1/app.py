"""
app.py — Entry point (main thread)
Single responsibility: display loop + keypress handling.

cv2.imshow() and cv2.waitKey() MUST stay in main() on Windows — the Win32 GUI
event loop (message pump) is bound to the thread that created the window.
Calling imshow from a background thread causes silent failure or crash.

Controls:
  Q — quit
  R — reset IN/OUT counts to zero (also clears track history in Phase 4+)
"""

import cv2

from reader import FrameReader
from inference import InferenceEngine


def main() -> None:
    reader = FrameReader()
    engine = InferenceEngine()
    engine.set_reader(reader)

    reader.start()
    engine.start()

    while True:
        frame = engine.get_display_frame()
        if frame is not None:
            cv2.imshow("Smart Campus AI \u2014 Camera 07  [Q=quit  R=reset]", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("r"):
            engine.reset_counts()

    reader.stop()
    engine.stop()
    cv2.destroyAllWindows()
    engine.print_summary()


if __name__ == "__main__":
    main()
