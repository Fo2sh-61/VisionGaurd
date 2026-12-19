"""
Test script — verify both cameras are accessible.

Usage:
    python test_cameras.py --remote http://<remote-ip>:8080/video

Shows both feeds side by side. Press Q to quit.
"""

import argparse
import cv2
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--remote", required=True, help="Remote camera URL (http://ip:port/video)")
    parser.add_argument("--local", type=int, default=0, help="Local webcam index (default 0)")
    args = parser.parse_args()

    print(f"Opening local camera {args.local}...")
    local = cv2.VideoCapture(args.local)
    if not local.isOpened():
        print("FAIL: cannot open local camera")
        return

    print(f"Connecting to remote: {args.remote}...")
    remote = cv2.VideoCapture(args.remote)
    if not remote.isOpened():
        print("FAIL: cannot connect to remote camera")
        print("Check:")
        print("  1. cam_server.py is running on the remote PC")
        print("  2. Both PCs are on the same network")
        print("  3. Firewall allows port 8080 on remote PC")
        local.release()
        return

    print("Both cameras connected. Press Q to quit.\n")

    while True:
        ret1, frame1 = local.read()
        ret2, frame2 = remote.read()

        if ret1:
            cv2.imshow("LOCAL webcam", frame1)
        if ret2:
            cv2.imshow("REMOTE webcam", frame2)

        if not ret1 and not ret2:
            print("Both cameras lost")
            break

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break

    local.release()
    remote.release()
    cv2.destroyAllWindows()
    print("Done.")


if __name__ == "__main__":
    main()
