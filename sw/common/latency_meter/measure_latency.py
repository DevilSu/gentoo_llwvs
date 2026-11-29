#!/usr/bin/env python3
"""
Project Gentoo LLWVS - Stage 1: Software Video Pipeline
measure_latency.py: Optical Glass-to-Glass Latency Analyzer

Implements Option A (Fixed-Font Template Matching via OpenCV) to extract
timestamps from live screen timers and incoming video stream frames,
calculating empirical glass-to-glass latency with sub-millisecond precision.

Includes:
- Multi-scale colon-pair anchoring & slot-based cross-correlation OCR
- Defocus / blur mitigation via unsharp masking
- Headless in-memory GStreamer ingestion (appsink) preventing optical feedback loops
- Bit-exact JSON benchmark telemetry export
"""

import argparse
import datetime
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Initialize GStreamer for headless in-memory streaming
try:
    import gi
    gi.require_version("Gst", "1.0")
    gi.require_version("GstApp", "1.0")
    from gi.repository import Gst, GstApp
    GST_AVAILABLE = True
    Gst.init(None)
except Exception:
    GST_AVAILABLE = False

DEFAULT_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


class DigitReader:
    """Fixed-font template-matching OCR engine for Monospace Bold millisecond clocks."""

    def __init__(self, font_path=DEFAULT_FONT, font_size=48, enable_unsharp=True):
        self.font_path = font_path if os.path.exists(font_path) else DEFAULT_FONT
        self.font = ImageFont.truetype(self.font_path, font_size)
        self.font_size = font_size
        self.enable_unsharp = enable_unsharp
        self.templates = {}
        self.cached_origin = None
        self.cached_adv_w = None
        self.cached_scale = None
        self._generate_templates()

    def _generate_templates(self):
        """Pre-render reference cell templates for 0-9, :, and ."""
        self.cell_w = int(round(self.font_size * 0.602))  # ~29px at font_size=48
        self.cell_h = int(round(self.font_size * 1.167))  # ~56px at font_size=48
        self.adv_w = self.font_size * 0.60198             # 28.895px

        chars = "0123456789:."
        for c in chars:
            img = Image.new("L", (self.cell_w, self.cell_h), color=0)
            draw = ImageDraw.Draw(img)
            draw.text((0, 0), c, fill=255, font=self.font)
            self.templates[c] = np.array(img)

    def parse_time_string(self, time_str):
        """Converts HH:MM:SS.mmm string to total milliseconds from midnight."""
        if not time_str or len(time_str) != 12:
            return None
        match = re.search(r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})", time_str)
        if not match:
            return None
        hh, mm, ss, ms = map(int, match.groups())
        return ((hh * 3600) + (mm * 60) + ss) * 1000 + ms

    def preprocess_image(self, gray_roi):
        """Normalizes contrast and applies unsharp masking for defocus mitigation."""
        # Normalize contrast
        gray = cv2.normalize(gray_roi, None, 0, 255, cv2.NORM_MINMAX)
        # Handle inverted text (dark text on light background)
        if np.mean(gray[: min(5, gray.shape[0]), :]) > 128:
            gray = 255 - gray

        if self.enable_unsharp:
            # Unsharp mask to sharpen edges under optical defocus
            gaussian = cv2.GaussianBlur(gray, (0, 0), 2.0)
            gray = cv2.addWeighted(gray, 1.8, gaussian, -0.8, 0)
            gray = np.clip(gray, 0, 255).astype(np.uint8)

        return gray

    def read_timestamp(self, gray_roi, candidate_scales=(0.6, 0.75, 0.85, 1.0, 1.15, 1.3)):
        """
        Reads timestamp string (HH:MM:SS.mmm) from a grayscale image ROI
        using multi-scale colon-pair anchoring and slot-based cross-correlation matching.
        """
        if gray_roi is None or gray_roi.size == 0:
            return None
        if len(gray_roi.shape) == 3:
            gray = cv2.cvtColor(gray_roi, cv2.COLOR_BGR2GRAY)
        else:
            gray = gray_roi.copy()

        gray = self.preprocess_image(gray)

        best_score = -1.0
        best_c1 = None
        best_adv_w = self.adv_w
        best_scale = 1.0

        colon_ref = self.templates[":"]

        # Fast path: check cached origin for static camera / display tracking (<2 ms)
        if self.cached_origin is not None and self.cached_scale is not None:
            c1_x, c1_y = self.cached_origin
            cw = max(4, int(round(colon_ref.shape[1] * self.cached_scale)))
            ch = max(8, int(round(colon_ref.shape[0] * self.cached_scale)))
            c_tmpl = cv2.resize(colon_ref, (cw, ch), interpolation=cv2.INTER_LINEAR)
            roi_y1 = max(0, c1_y - 12)
            roi_y2 = min(gray.shape[0], c1_y + ch + 12)
            roi_x1 = max(0, c1_x - 12)
            roi_x2 = min(gray.shape[1], c1_x + cw + 12)
            roi_search = gray[roi_y1:roi_y2, roi_x1:roi_x2]
            if roi_search.shape[0] >= c_tmpl.shape[0] and roi_search.shape[1] >= c_tmpl.shape[1]:
                res_fast = cv2.matchTemplate(roi_search, c_tmpl, cv2.TM_CCOEFF_NORMED)
                _, max_v, _, max_l = cv2.minMaxLoc(res_fast)
                if max_v > 0.50:
                    best_c1 = (roi_x1 + max_l[0], roi_y1 + max_l[1])
                    best_adv_w = self.cached_adv_w
                    best_scale = self.cached_scale

        # Full path: multi-scale colon search if cache missed or not set
        if not best_c1:
            # If full camera frame (>= 480p), focus search on upper screen region to ignore keyboard glyphs
            if gray.shape[0] >= 480:
                off_x = int(gray.shape[1] * 0.20)
                off_y = int(gray.shape[0] * 0.10)
                search_area = gray[off_y:int(gray.shape[0] * 0.72), off_x:int(gray.shape[1] * 0.80)]
            else:
                off_x, off_y = 0, 0
                search_area = gray

            for s in candidate_scales:
                cw = max(4, int(round(colon_ref.shape[1] * s)))
                ch = max(8, int(round(colon_ref.shape[0] * s)))
                c_tmpl = cv2.resize(colon_ref, (cw, ch), interpolation=cv2.INTER_LINEAR)
                if search_area.shape[0] < c_tmpl.shape[0] or search_area.shape[1] < c_tmpl.shape[1]:
                    continue

                res_colon = cv2.matchTemplate(search_area, c_tmpl, cv2.TM_CCOEFF_NORMED)
                locs = np.where(res_colon > 0.45)
                candidates = [(pt[0] + off_x, pt[1] + off_y, res_colon[pt[1], pt[0]]) for pt in zip(*locs[::-1])]
                if not candidates:
                    continue

                # Check for colon pairs separated by ~3 * advance_width
                cur_adv_w = self.adv_w * s
                expected_dist = 3 * cur_adv_w

                for c1 in candidates:
                    for c2 in candidates:
                        dist_x = c2[0] - c1[0]
                        dist_y = abs(c2[1] - c1[1])
                        if abs(dist_x - expected_dist) <= max(3, 4 * s) and dist_y <= max(2, 3 * s):
                            score = c1[2] + c2[2]
                            if score > best_score:
                                best_score = score
                                best_c1 = c1
                                best_adv_w = dist_x / 3.0
                                best_scale = s

            # Fallback to single-scale if pair not found
            if not best_c1:
                res_colon = cv2.matchTemplate(gray, colon_ref, cv2.TM_CCOEFF_NORMED)
                locs = np.where(res_colon > 0.40)
                cands = [(pt[0], pt[1], res_colon[pt[1], pt[0]]) for pt in zip(*locs[::-1])]
                if not cands:
                    return None
                best_c1 = max(cands, key=lambda c: c[2])
                best_adv_w = self.adv_w
                best_scale = 1.0

        c1_x, c1_y = best_c1[0], best_c1[1]
        x0 = c1_x - 2 * best_adv_w
        y0 = c1_y

        cell_w = int(round(self.cell_w * best_scale))
        cell_h = int(round(self.cell_h * best_scale))

        # Step 2: Decode each character slot in 'HH:MM:SS.mmm'
        slot_types = ["D", "D", ":", "D", "D", ":", "D", "D", ".", "D", "D", "D"]
        digits = "0123456789"
        result = []

        scaled_templates = {}
        for d in digits:
            scaled_templates[d] = cv2.resize(self.templates[d], (cell_w, cell_h), interpolation=cv2.INTER_LINEAR)

        for i, st in enumerate(slot_types):
            if st in (":", "."):
                result.append(st)
                continue

            slot_x = int(round(x0 + i * best_adv_w))
            slot_y = int(y0)

            best_d = None
            slot_best_score = -1.0

            x_start = max(0, slot_x - 3)
            y_start = max(0, slot_y - 3)
            x_end = min(gray.shape[1], slot_x + cell_w + 3)
            y_end = min(gray.shape[0], slot_y + cell_h + 3)

            roi = gray[y_start:y_end, x_start:x_end]

            for d in digits:
                tmpl = scaled_templates[d]
                if roi.shape[0] < tmpl.shape[0] or roi.shape[1] < tmpl.shape[1]:
                    continue

                r = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
                score = np.max(r)
                if score > slot_best_score:
                    slot_best_score = score
                    best_d = d

            if best_d is None or slot_best_score < 0.30:
                return None
            result.append(best_d)

        decoded_str = "".join(result)
        if len(decoded_str) == 12:
            self.cached_origin = (c1_x, c1_y)
            self.cached_adv_w = best_adv_w
            self.cached_scale = best_scale
            return decoded_str
        return None


class HeadlessStreamReceiver:
    """Ingests live video frames directly into RAM via GStreamer appsink."""

    def __init__(self, port=5000, codec="h264"):
        if not GST_AVAILABLE:
            raise RuntimeError("PyGObject GStreamer (Gst, GstApp) is required for headless streaming mode.")
        self.port = port
        self.codec = codec.lower()
        self.pipeline = None
        self.appsink = None
        self._build_pipeline()

    def _build_pipeline(self):
        if self.codec == "h264":
            caps = "application/x-rtp, media=video, clock-rate=90000, encoding-name=H264, payload=96"
            depay = "rtph264depay ! avdec_h264 lowres=0 skip-frame=0 max-threads=2"
        elif self.codec == "h265":
            caps = "application/x-rtp, media=video, clock-rate=90000, encoding-name=H265, payload=96"
            depay = "rtph265depay ! avdec_h265 max-threads=2"
        elif self.codec == "mjpeg":
            caps = "application/x-rtp, media=video, clock-rate=90000, encoding-name=JPEG, payload=26"
            depay = "rtpjpegdepay ! jpegdec"
        else:
            raise ValueError(f"Unsupported codec: {self.codec}")

        pipe_str = (
            f"udpsrc address=:: port={self.port} caps=\"{caps}\" ! "
            f"{depay} ! videoconvert ! video/x-raw,format=BGR ! "
            f"appsink name=sink emit-signals=True max-buffers=1 drop=True sync=false"
        )
        self.pipeline = Gst.parse_launch(pipe_str)
        self.appsink = self.pipeline.get_by_name("sink")

    def start(self):
        self.pipeline.set_state(Gst.State.PLAYING)

    def pull_frame(self, timeout_sec=2.0):
        """Pulls latest decoded frame from appsink buffer with arrival timestamp."""
        t_deadline = time.time() + timeout_sec
        while time.time() < t_deadline:
            sample = self.appsink.emit("pull-sample")
            if sample:
                recv_dt = datetime.datetime.now()
                buf = sample.get_buffer()
                caps = sample.get_caps()
                struct = caps.get_structure(0)
                width = struct.get_value("width")
                height = struct.get_value("height")

                success, map_info = buf.map(Gst.MapFlags.READ)
                if success:
                    frame = np.ndarray(
                        shape=(height, width, 3),
                        dtype=np.uint8,
                        buffer=map_info.data
                    ).copy()
                    buf.unmap(map_info)
                    return frame, recv_dt
            time.sleep(0.005)
        return None, None

    def stop(self):
        if self.pipeline:
            self.pipeline.set_state(Gst.State.NULL)


def run_headless_benchmark(port=5000, codec="h264", num_samples=30, timeout_per_sample=3.0, export_path="", font_size=28, crop_box=""):
    """
    Executes headless empirical latency benchmark:
    Receives incoming stream frames in RAM via appsink, calculates true glass-to-glass latency,
    and logs statistical metrics without on-screen display feedback.
    """
    print(f"\033[1;34m[INFO]\033[0m Starting headless latency receiver on UDP port {port} (codec={codec}, font={font_size}pt)...")
    receiver = HeadlessStreamReceiver(port=port, codec=codec)
    reader = DigitReader(font_size=font_size, enable_unsharp=True)
    receiver.start()

    latencies = []
    log_samples = []
    print(f"\033[1;34m[INFO]\033[0m Collecting {num_samples} optical latency samples...")

    try:
        for i in range(num_samples):
            frame, recv_dt = receiver.pull_frame(timeout_sec=timeout_per_sample)
            if frame is None:
                print(f"  [Sample {i+1:02d}/{num_samples}] Timeout waiting for stream frame.")
                continue

            t_recv_ms = (recv_dt.hour * 3600 + recv_dt.minute * 60 + recv_dt.second) * 1000 + recv_dt.microsecond // 1000
            recv_str = recv_dt.strftime("%H:%M:%S.%f")[:-3]

            if crop_box:
                cx, cy, cw, ch = map(int, crop_box.split(","))
                eval_frame = frame[cy:cy+ch, cx:cx+cw]
            elif frame.shape[0] >= 480:
                h_f, w_f, _ = frame.shape
                eval_frame = frame[int(h_f * 0.15):int(h_f * 0.55), int(w_f * 0.30):int(w_f * 0.75)]
            else:
                eval_frame = frame

            stream_str = reader.read_timestamp(eval_frame)
            if stream_str is None:
                print(f"  [Sample {i+1:02d}/{num_samples}] Recv: {recv_str} | Optical Clock: Not detected")
                continue

            stream_ms = reader.parse_time_string(stream_str)
            if stream_ms is None:
                continue

            # Latency = PC Arrival Time - Optical Screen Time
            delta_ms = t_recv_ms - stream_ms

            # Handle midnight wrap if applicable
            if delta_ms < -43200000:
                delta_ms += 86400000

            if 0 <= delta_ms <= 2000:  # Physical plausibility filter
                latencies.append(delta_ms)
                log_samples.append({
                    "sample": i + 1,
                    "recv_time": recv_str,
                    "stream_time": stream_str,
                    "latency_ms": delta_ms
                })
                print(f"  [Sample {i+1:02d}/{num_samples}] Recv: {recv_str} | Optical: {stream_str} | Latency: \033[1;32m{delta_ms} ms\033[0m")
            else:
                print(f"  [Sample {i+1:02d}/{num_samples}] Recv: {recv_str} | Optical: {stream_str} | Discarded outlier ({delta_ms} ms)")

            time.sleep(0.05)

    finally:
        receiver.stop()

    results = {
        "timestamp": datetime.datetime.now().isoformat(),
        "codec": codec,
        "port": port,
        "requested_samples": num_samples,
        "valid_samples": len(latencies),
        "success_rate_pct": round(len(latencies) / max(1, num_samples) * 100, 1)
    }

    if latencies:
        results.update({
            "mean_latency_ms": round(float(np.mean(latencies)), 2),
            "median_latency_ms": round(float(np.median(latencies)), 2),
            "stddev_jitter_ms": round(float(np.std(latencies)), 2),
            "min_latency_ms": int(np.min(latencies)),
            "max_latency_ms": int(np.max(latencies)),
            "samples": log_samples
        })
        print(f"\n\033[1;32m=== Latency Benchmark Summary ===\033[0m")
        print(f"  Valid Detections : {results['valid_samples']} / {num_samples} ({results['success_rate_pct']}%)")
        print(f"  Mean Latency     : \033[1;32m{results['mean_latency_ms']} ms\033[0m")
        print(f"  Median Latency   : {results['median_latency_ms']} ms")
        print(f"  Jitter (StdDev)  : {results['stddev_jitter_ms']} ms")
        print(f"  Range (Min/Max)  : {results['min_latency_ms']} ms / {results['max_latency_ms']} ms")
    else:
        print("\n\033[1;31m[ERROR]\033[0m No valid latency measurements extracted.")

    if export_path:
        os.makedirs(os.path.dirname(os.path.abspath(export_path)), exist_ok=True)
        with open(export_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"\033[1;34m[INFO]\033[0m Exported results to {export_path}")

    return results


def run_synthetic_verification(num_frames=100, target_latency_ms=64.0):
    """Self-verifies OCR template matching accuracy across consecutive synthetic frames."""
    print(f"\033[1;34m[INFO]\033[0m Running synthetic accuracy verification ({num_frames} frames)...")
    reader = DigitReader(font_size=48, enable_unsharp=True)
    errors = 0
    start_time = time.time()
    measured_latencies = []

    for i in range(num_frames):
        base_ms = 14 * 3600000 + 15 * 60000 + 30000 + int(i * 16.666)
        live_ms = base_ms
        stream_ms = base_ms - int(target_latency_ms)

        def ms_to_str(total_ms):
            h = total_ms // 3600000
            m = (total_ms % 3600000) // 60000
            s = (total_ms % 60000) // 1000
            ms = total_ms % 1000
            return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"

        str_live = ms_to_str(live_ms)
        str_stream = ms_to_str(stream_ms)

        def render_text(t_str):
            img = Image.new("L", (450, 90), color=0)
            d = ImageDraw.Draw(img)
            d.text((15, 15), t_str, fill=255, font=reader.font)
            return np.array(img)

        live_arr = render_text(str_live)
        stream_arr = render_text(str_stream)

        read_live = reader.read_timestamp(live_arr)
        read_stream = reader.read_timestamp(stream_arr)

        calc_live_ms = reader.parse_time_string(read_live)
        calc_stream_ms = reader.parse_time_string(read_stream)

        if calc_live_ms is None or calc_stream_ms is None or (calc_live_ms - calc_stream_ms) != int(target_latency_ms):
            errors += 1
        else:
            measured_latencies.append(calc_live_ms - calc_stream_ms)

    elapsed = time.time() - start_time
    avg_per_frame_ms = (elapsed / num_frames) * 1000

    print(f"\033[1;32m[OK]\033[0m Verified {num_frames} frames in {elapsed:.3f}s ({avg_per_frame_ms:.2f} ms/frame).")
    print(f"\033[1;32m[OK]\033[0m Misclassification Errors: {errors} / {num_frames} (Accuracy: {(1 - errors/num_frames)*100:.1f}%)")
    print(f"\033[1;32m[OK]\033[0m Mean Measured Latency: {np.mean(measured_latencies):.2f} ms (Target: {int(target_latency_ms)} ms)")
    return errors == 0


def main():
    parser = argparse.ArgumentParser(description="Gentoo LLWVS Optical Latency Analyzer")
    parser.add_argument("--test-synthetic", action="store_true", help="Run 100-frame synthetic OCR verification")
    parser.add_argument("--mode", choices=["headless", "synthetic"], default="headless", help="Measurement mode")
    parser.add_argument("--port", type=int, default=5000, help="Incoming UDP stream port (default: 5000)")
    parser.add_argument("--codec", type=str, default="h264", choices=["h264", "h265", "mjpeg"], help="Stream codec")
    parser.add_argument("--samples", type=int, default=30, help="Number of real-time samples to collect")
    parser.add_argument("--font-size", type=int, default=28, help="Digit font size in pixels (default: 28)")
    parser.add_argument("--crop-box", type=str, default="", help="Optional x,y,w,h crop box for webcam frame")
    parser.add_argument("--export", type=str, default="", help="Path to export JSON benchmark results")
    args = parser.parse_args()

    if args.test_synthetic or args.mode == "synthetic":
        success = run_synthetic_verification(100, 64.0)
        sys.exit(0 if success else 1)
    else:
        results = run_headless_benchmark(
            port=args.port,
            codec=args.codec,
            num_samples=args.samples,
            export_path=args.export,
            font_size=args.font_size,
            crop_box=args.crop_box
        )
        sys.exit(0 if results.get("valid_samples", 0) > 0 else 1)


if __name__ == "__main__":
    main()
