"""
Webcam MJPEG stream server — run this on the REMOTE PC.

Streams the webcam over HTTP so another PC on the network can access it.

Usage:
    python cam_server.py              # default port 8080, camera 0
    python cam_server.py --port 9090  # custom port
    python cam_server.py --cam 1      # second camera

On the MAIN PC, connect with:
    cap = cv2.VideoCapture("http://<remote-ip>:8080/video")
"""

import argparse
import socket
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

import cv2


class MJPEGHandler(BaseHTTPRequestHandler):
    camera = None

    def do_GET(self):
        if self.path != "/video":
            self.send_response(404)
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()

        while True:
            ret, frame = self.camera.read()
            if not ret:
                break
            _, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            data = jpg.tobytes()
            self.wfile.write(b"--frame\r\n")
            self.wfile.write(b"Content-Type: image/jpeg\r\n")
            self.wfile.write(f"Content-Length: {len(data)}\r\n\r\n".encode())
            self.wfile.write(data)
            self.wfile.write(b"\r\n")

    def log_message(self, format, *args):
        pass  # silence per-request logs


def get_local_ip():
    """Get this machine's LAN IP."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    finally:
        s.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--cam", type=int, default=0)
    args = parser.parse_args()

    cap = cv2.VideoCapture(args.cam)
    if not cap.isOpened():
        print(f"Cannot open camera {args.cam}")
        return

    MJPEGHandler.camera = cap
    ip = get_local_ip()

    print(f"Streaming camera {args.cam} at:")
    print(f"  http://{ip}:{args.port}/video")
    print(f"\nOn main PC, test with:")
    print(f"  python test_remote_cam.py --url http://{ip}:{args.port}/video")
    print(f"\nPress Ctrl+C to stop.")

    server = HTTPServer(("0.0.0.0", args.port), MJPEGHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        server.server_close()
        print("Stopped.")


if __name__ == "__main__":
    main()
