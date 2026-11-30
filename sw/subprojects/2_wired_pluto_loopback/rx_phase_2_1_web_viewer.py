#!/usr/bin/env python3
"""Headless GStreamer MPEG-TS UDP Receiver + Live MJPEG & RF Telemetry Web Viewer.

Listens on:
  - UDP :5004 for RF-recovered MPEG-TS H.264 video from Orange Pi 5 / PlutoSDR
  - UDP :5005 for live JSON demodulator telemetry (LOCK, MER dB, VBER, CFO Hz)
  - HTTP :8080 for:
      GET  /                 -> Live Nord-themed MJPEG + RF Telemetry Dashboard
      GET  /stream.mjpg      -> 30 fps multipart/x-mixed-replace live video
      GET  /api/telemetry    -> Combined RX decode + Pluto RF JSON metrics
      POST /api/reset        -> Reset GStreamer tsdemux pipeline & frame counters
      GET  /api/capture_clip -> Capture N seconds of live frames to .webp & .jpg
"""
import argparse
import collections
import io
import json
import os
import signal
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# Run completely headless without X11/Wayland display probing
os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)

import cv2
import gi
import numpy as np
from PIL import Image

gi.require_version("Gst", "1.0")
from gi.repository import Gst

Gst.init(None)

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Gentoo LLWVS — Phase 2.1 PlutoSDR 915 MHz RF Live Receiver</title>
<style>
  body { background:#2E3440; color:#ECEFF4; font-family:system-ui,-apple-system,sans-serif; margin:0; padding:20px; }
  .wrap { max-width:1040px; margin:0 auto; }
  h1 { color:#88C0D0; font-size:1.35rem; margin:0 0 12px 0; display:flex; align-items:center; justify-content:space-between; }
  .badge { font-size:0.85rem; padding:4px 10px; border-radius:999px; background:#3B4252; color:#A3BE8C; border:1px solid #A3BE8C; }
  .badge.warn { color:#EBCB8B; border-color:#EBCB8B; }
  .grid { display:grid; grid-template-columns:repeat(6, 1fr); gap:10px; margin-bottom:14px; }
  .card { background:#3B4252; border:1px solid #4C566A; border-radius:8px; padding:10px 12px; }
  .label { color:#81A1C1; font-size:0.75rem; text-transform:uppercase; letter-spacing:0.04em; }
  .val { color:#EBCB8B; font-size:1.15rem; font-weight:700; margin-top:4px; font-variant-numeric:tabular-nums; }
  .stage { background:#1e222a; border:2px solid #4C566A; border-radius:10px; overflow:hidden; text-align:center; }
  .stage img { width:100%; max-height:72vh; object-fit:contain; display:block; margin:0 auto; }
</style>
</head>
<body>
<div class="wrap">
  <h1>
    <span>Gentoo LLWVS — 915.0 MHz PlutoSDR Coaxial RF Receiver</span>
    <span id="lockBadge" class="badge warn">WAITING FOR RF LOCK</span>
  </h1>
  <div class="grid">
    <div class="card"><div class="label">Source Mode</div><div class="val" id="vMode">--</div></div>
    <div class="card"><div class="label">RF MER (SNR)</div><div class="val" id="vMer">-- dB</div></div>
    <div class="card"><div class="label">Viterbi BER</div><div class="val" id="vVber">--</div></div>
    <div class="card"><div class="label">Carrier CFO</div><div class="val" id="vCfo">-- Hz</div></div>
    <div class="card"><div class="label">Decoded FPS</div><div class="val" id="vFps">0.0</div></div>
    <div class="card"><div class="label">Decoded Frames</div><div class="val" id="vFrames">0</div></div>
  </div>
  <div class="stage">
    <img src="/stream.mjpg" alt="Live RF Recovered Stream">
  </div>
</div>
<script>
async function poll() {
  try {
    const r = await fetch('/api/telemetry');
    const d = await r.json();
    const rf = d.rf || {};
    document.getElementById('vMode').textContent = rf.mode || 'idle';
    document.getElementById('vMer').textContent = (rf.mer_db !== undefined ? rf.mer_db.toFixed(1) : '--') + ' dB';
    document.getElementById('vVber').textContent = rf.vber !== undefined ? rf.vber.toExponential(1) : '--';
    document.getElementById('vCfo').textContent = (rf.cfo_hz !== undefined ? rf.cfo_hz.toFixed(0) : '--') + ' Hz';
    document.getElementById('vFps').textContent = d.rx_fps.toFixed(1);
    document.getElementById('vFrames').textContent = d.decoded_frames;
    const b = document.getElementById('lockBadge');
    if (rf.lock === 1) {
      b.textContent = 'RF LOCKED (915.0 MHz QPSK)';
      b.className = 'badge';
    } else {
      b.textContent = 'WAITING FOR RF LOCK';
      b.className = 'badge warn';
    }
  } catch (e) {}
}
setInterval(poll, 500);
poll();
</script>
</body>
</html>
"""


class ReceiverState:
    def __init__(self, video_port: int, telemetry_port: int):
        self.video_port = video_port
        self.telemetry_port = telemetry_port
        self.lock = threading.Lock()
        self.frame_cond = threading.Condition(self.lock)

        self.latest_bgr = None
        self.latest_jpeg = self._make_placeholder_jpeg()
        self.decoded_frames = 0
        self.frame_times = collections.deque(maxlen=60)
        self.ring_frames = collections.deque(maxlen=180)  # Last ~6s of (ts, bgr)
        self.rf_telemetry = {}
        self.rf_history = collections.deque(maxlen=300)
        self.pipeline = None
        self._build_pipeline()

    @staticmethod
    def _make_placeholder_jpeg() -> bytes:
        img = np.full((360, 640, 3), (64, 52, 46), dtype=np.uint8)
        cv2.putText(
            img,
            "Waiting for 915.0 MHz PlutoSDR RF Stream (UDP :5004)...",
            (38, 185),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (208, 192, 136),
            2,
            cv2.LINE_AA,
        )
        _, jpg = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        return jpg.tobytes()

    def _build_pipeline(self):
        if self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None

        pipe_str = (
            f"udpsrc port={self.video_port} buffer-size=1048576 ! "
            "tsdemux ! h264parse ! avdec_h264 max-threads=2 ! "
            "videoconvert ! video/x-raw,format=BGR ! "
            "appsink name=sink emit-signals=true max-buffers=2 drop=true sync=false"
        )
        self.pipeline = Gst.parse_launch(pipe_str)
        sink = self.pipeline.get_by_name("sink")
        sink.connect("new-sample", self._on_new_sample)
        self.pipeline.set_state(Gst.State.PLAYING)

    def reset(self):
        with self.lock:
            self.decoded_frames = 0
            self.frame_times.clear()
            self.ring_frames.clear()
            self.rf_history.clear()
            self.rf_telemetry = {}
        self._build_pipeline()

    def _on_new_sample(self, sink):
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.OK
        buf = sample.get_buffer()
        caps = sample.get_caps()
        st = caps.get_structure(0)
        w = st.get_value("width")
        h = st.get_value("height")
        ok, map_info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.OK
        try:
            arr = np.ndarray((h, w, 3), buffer=map_info.data, dtype=np.uint8).copy()
        finally:
            buf.unmap(map_info)

        _, jpg = cv2.imencode(".jpg", arr, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
        now = time.monotonic()
        with self.frame_cond:
            self.latest_bgr = arr
            self.latest_jpeg = jpg.tobytes()
            self.decoded_frames += 1
            self.frame_times.append(now)
            # Store 640x360 RGB copy for fast animated WebP generation
            small_rgb = cv2.cvtColor(cv2.resize(arr, (640, 360), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            self.ring_frames.append((now, small_rgb))
            self.frame_cond.notify_all()
        return Gst.FlowReturn.OK

    def get_fps(self) -> float:
        with self.lock:
            if len(self.frame_times) < 2:
                return 0.0
            span = self.frame_times[-1] - self.frame_times[0]
            if span <= 0 or (time.monotonic() - self.frame_times[-1]) > 2.0:
                return 0.0
            return (len(self.frame_times) - 1) / span

    def telemetry_listener(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", self.telemetry_port))
        while True:
            data, _ = sock.recvfrom(8192)
            try:
                msg = json.loads(data.decode("utf-8"))
                with self.lock:
                    self.rf_telemetry = msg
                    self.rf_history.append(msg)
            except Exception:
                pass

    def export_clip_assets(self, webp_path: str, jpg_path: str, target_fps: int = 15) -> dict:
        with self.lock:
            ring = list(self.ring_frames)
            full_bgr = None if self.latest_bgr is None else self.latest_bgr.copy()

        if full_bgr is None or len(ring) < 5:
            raise RuntimeError(f"Insufficient decoded RF frames in ring buffer ({len(ring)})")

        if jpg_path:
            os.makedirs(os.path.dirname(os.path.abspath(jpg_path)), exist_ok=True)
            cv2.imwrite(jpg_path, full_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])

        if webp_path:
            os.makedirs(os.path.dirname(os.path.abspath(webp_path)), exist_ok=True)
            # Subsample ~30 fps ring to target_fps (e.g. 15 fps -> ~75-90 frames over 5-6s)
            step = max(1, int(round(30.0 / target_fps)))
            selected = [Image.fromarray(rgb) for (_, rgb) in ring[::step]][-75:]
            dur_ms = int(round(1000.0 / target_fps))
            selected[0].save(
                webp_path,
                format="WEBP",
                save_all=True,
                append_images=selected[1:],
                duration=dur_ms,
                loop=0,
                quality=76,
                method=4,
            )

        return {
            "ring_frames_available": len(ring),
            "webp_frames_written": len(selected) if webp_path else 0,
            "webp_bytes": os.path.getsize(webp_path) if webp_path and os.path.exists(webp_path) else 0,
            "jpg_bytes": os.path.getsize(jpg_path) if jpg_path and os.path.exists(jpg_path) else 0,
        }


def make_handler(state: ReceiverState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif parsed.path == "/api/telemetry":
                fps = state.get_fps()
                with state.lock:
                    payload = {
                        "decoded_frames": state.decoded_frames,
                        "rx_fps": round(fps, 2),
                        "rf": state.rf_telemetry,
                        "rf_samples": len(state.rf_history),
                    }
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif parsed.path == "/api/export":
                qs = parse_qs(parsed.query)
                webp_p = qs.get("webp", [""])[0]
                jpg_p = qs.get("jpg", [""])[0]
                try:
                    info = state.export_clip_assets(webp_p, jpg_p)
                    body = json.dumps({"ok": True, **info}).encode("utf-8")
                    self.send_response(200)
                except Exception as exc:
                    body = json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
                    self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            elif parsed.path == "/stream.mjpg":
                self.send_response(200)
                self.send_header("Age", "0")
                self.send_header("Cache-Control", "no-cache, private")
                self.send_header("Pragma", "no-cache")
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                last_sent = -1
                try:
                    while True:
                        with state.frame_cond:
                            if state.decoded_frames == last_sent:
                                state.frame_cond.wait(timeout=0.5)
                            jpg = state.latest_jpeg
                            last_sent = state.decoded_frames
                        self.wfile.write(b"--frame\r\n")
                        self.wfile.write(b"Content-Type: image/jpeg\r\n")
                        self.wfile.write(f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii"))
                        self.wfile.write(jpg)
                        self.wfile.write(b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path == "/api/reset":
                state.reset()
                body = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--http-port", type=int, default=8080)
    parser.add_argument("--video-port", type=int, default=5004)
    parser.add_argument("--telemetry-port", type=int, default=5005)
    args = parser.parse_args()

    state = ReceiverState(args.video_port, args.telemetry_port)
    t_tel = threading.Thread(target=state.telemetry_listener, daemon=True)
    t_tel.start()

    srv = ThreadingHTTPServer(("0.0.0.0", args.http_port), make_handler(state))
    print(f"[WEB VIEWER] Listening on http://0.0.0.0:{args.http_port} (UDP video :{args.video_port}, telemetry :{args.telemetry_port})", flush=True)

    def _shutdown(_s, _f):
        if state.pipeline:
            state.pipeline.set_state(Gst.State.NULL)
        os._exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
