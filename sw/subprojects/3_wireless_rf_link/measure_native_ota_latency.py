#!/usr/bin/env python3
"""Zero-Browser Direct Native PlutoSDR #2 Optical Latency Meter (Video + Optional Opus Audio).

Reuses `decode_gray_barcode()` from Stage 2 without running the :8080 HTTP web server:
  PlutoSDR #2 -> leandvb (--buf-factor 2) -> ts_udp_bridge (PID 0x41 + PID 0x42)
  -> Video: GStreamer appsrc -> h264parse -> avdec_h264 (4-thread slice) -> appsink
  -> Audio: OpusAudioRx (48 kHz mono libopus FEC/PLC telemetry in parallel)

Use alongside `native_gray_timer.py --hz 60` running on the host desktop monitor.
"""
import argparse
import collections
import json
import os
import pty
import socket
import statistics
import subprocess
import sys
import threading
import time

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)

import cv2
import gi
import numpy as np

gi.require_version("Gst", "1.0")
from gi.repository import Gst

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STAGE2_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, "..", "2_wired_pluto_loopback"))
for _d in (SCRIPT_DIR, STAGE2_DIR):
    if _d not in sys.path:
        sys.path.insert(0, _d)

from measure_phase_2_3_latency import decode_gray_barcode
from opus_audio_rx import OpusAudioRx


def discover_pluto_uri() -> str:
    out = subprocess.check_output(["lsusb"], text=True)
    for line in out.splitlines():
        if "0456:b673" in line:
            parts = line.split()
            return f"usb:{int(parts[1])}.{int(parts[3].rstrip(':'))}.5"
    raise RuntimeError("No PlutoSDR (0456:b673) found on USB bus!")


def summarize_vals(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0}
    arr = np.array(vals, dtype=np.float64)
    return {
        "n": int(arr.size),
        "mean_ms": round(float(np.mean(arr)), 2),
        "median_ms": round(float(np.median(arr)), 2),
        "std_ms": round(float(np.std(arr)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "min_ms": round(float(np.min(arr)), 2),
        "max_ms": round(float(np.max(arr)), 2),
    }


def iqr_clean(vals: list[float]) -> tuple[list[float], int]:
    if len(vals) < 8:
        return list(vals), 0
    arr = np.array(vals, dtype=np.float64)
    q1, q3 = np.percentile(arr, [25, 75])
    iqr = max(1.0, q3 - q1)
    lo, hi = q1 - 2.5 * iqr, q3 + 2.5 * iqr
    kept = [float(v) for v in vals if lo <= v <= hi]
    return kept, len(vals) - len(kept)


def main() -> int:
    ap = argparse.ArgumentParser(description="Direct Native PlutoSDR Optical Latency Meter")
    ap.add_argument("--label", default="run", help="Run identifier label")
    ap.add_argument("--samples", type=int, default=80, help="Target valid Gray barcode samples")
    ap.add_argument("--timeout", type=float, default=25.0, help="Max sampling timeout seconds")
    ap.add_argument("--settle", type=float, default=2.0, help="Seconds after RF lock before sampling")
    ap.add_argument("--cr", default="7/8")
    ap.add_argument("--fs", type=int, default=4000000)
    ap.add_argument("--sr", type=int, default=2000000)
    ap.add_argument("--rx-b", type=int, default=16384)
    ap.add_argument("--rx-k", type=int, default=12)
    ap.add_argument("--bf", type=int, default=2)
    ap.add_argument("--interval", type=float, default=0.06, help="Min seconds between evaluated frames")
    ap.add_argument("--snapshot", default="", help="Optional path to save one raw/annotated check JPG")
    ap.add_argument("--out-json", default="", help="Optional path to write full JSON summary")
    ap.add_argument("--out-jpg", default="", help="Optional path to save first annotated valid JPG")
    args = ap.parse_args()

    uri = discover_pluto_uri()
    pid = os.getpid()
    vid_sock_path = f"/tmp/gentoo_lat_vid_{pid}.sock"
    aud_sock_path = f"/tmp/gentoo_lat_aud_{pid}.sock"
    for p in (vid_sock_path, aud_sock_path):
        if os.path.exists(p):
            os.unlink(p)

    vid_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    vid_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1048576)
    vid_sock.bind(vid_sock_path)
    vid_sock.settimeout(0.2)

    aud_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    aud_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
    aud_sock.bind(aud_sock_path)
    aud_sock.settimeout(0.05)

    aud_rx = OpusAudioRx(sample_rate=48000, channels=1, framed=True)

    Gst.init(None)
    pipe_str = (
        "appsrc name=src is-live=true format=time do-timestamp=true "
        "caps=video/x-h264,stream-format=byte-stream,alignment=au ! "
        "h264parse ! "
        "avdec_h264 thread-type=slice max-threads=4 output-corrupt=true "
        "discard-corrupted-frames=false lowres=0 skip-frame=0 ! "
        "videoconvert n-threads=4 ! video/x-raw,format=BGR ! "
        "appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false"
    )
    pipeline = Gst.parse_launch(pipe_str)
    appsrc = pipeline.get_by_name("src")
    sink = pipeline.get_by_name("sink")

    lock = threading.Lock()
    latest = {"idx": 0, "bgr": None, "ep_ms": 0.0, "w": 0, "h": 0}
    dt_hist = collections.deque(maxlen=400)
    frm_times = collections.deque(maxlen=120)
    rf = {"lock": 0, "lock_drops": 0, "mer_list": [], "vber_max": 0.0, "cfo_hz": 0.0, "mer_db": 0.0}
    running = True
    t_rx0 = time.monotonic()

    def on_sample(s):
        samp = s.emit("pull-sample")
        if samp is None:
            return Gst.FlowReturn.OK
        ep_ms = time.time() * 1000.0
        now = time.monotonic()
        buf = samp.get_buffer()
        st = samp.get_caps().get_structure(0)
        w, h = st.get_value("width"), st.get_value("height")
        ok, mi = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.OK
        try:
            arr = np.ndarray((h, w, 3), buffer=mi.data, dtype=np.uint8).copy()
        finally:
            buf.unmap(mi)
        with lock:
            if frm_times and latest["idx"] >= 15:
                dt_ms = (now - frm_times[-1]) * 1000.0
                if 0.0 <= dt_ms <= 500.0:
                    dt_hist.append(dt_ms)
            frm_times.append(now)
            latest["idx"] += 1
            latest["bgr"] = arr
            latest["ep_ms"] = ep_ms
            latest["w"] = w
            latest["h"] = h
        return Gst.FlowReturn.OK

    sink.connect("new-sample", on_sample)
    pipeline.set_state(Gst.State.PLAYING)

    master_fd, slave_fd = pty.openpty()
    p_io = subprocess.Popen(
        ["/tmp/pluto_fullduplex_io", "-m", "rx", "-u", uri, "-b", str(args.rx_b), "-k", str(args.rx_k), "-p", "131072"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    p_dv = subprocess.Popen(
        ["/tmp/leandvb", "--s16", "-f", str(args.fs), "--sr", str(args.sr), "--cr", args.cr,
         "--anf", "0", "--sampler", "rrc", "--rrc-rej", "15", "--buf-factor", str(args.bf), "--fd-info", "2"],
        stdin=p_io.stdout, stdout=subprocess.PIPE, stderr=slave_fd, close_fds=True,
    )
    os.close(slave_fd)
    p_io.stdout.close()
    p_br = subprocess.Popen(
        ["/tmp/ts_udp_bridge", vid_sock_path, "0x0041", "--audio-sock", aud_sock_path, "--audio-pid", "0x0042", "--audio-hdr"],
        stdin=p_dv.stdout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    p_dv.stdout.close()

    def vid_loop():
        while running:
            try:
                data = vid_sock.recv(262144)
            except socket.timeout:
                continue
            except OSError:
                break
            if data:
                appsrc.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    def aud_loop():
        while running:
            try:
                dg = aud_sock.recv(8192)
            except socket.timeout:
                continue
            except OSError:
                break
            if dg:
                aud_rx.decode_datagram(dg)

    def pty_loop():
        buf = ""
        had_lock = False
        prev = 0
        while running:
            try:
                ch = os.read(master_fd, 2048).decode(errors="ignore")
            except OSError:
                break
            if not ch:
                break
            buf += ch
            while "\n" in buf:
                ln, buf = buf.split("\n", 1)
                ln = ln.strip()
                el = time.monotonic() - t_rx0
                with lock:
                    if ln.startswith("LOCK "):
                        v = int(ln.split()[1])
                        if v == 1:
                            had_lock = True
                        elif v == 0 and had_lock and prev == 1 and el >= 1.5:
                            rf["lock_drops"] += 1
                        prev = v
                        rf["lock"] = v
                    elif ln.startswith("MER "):
                        try:
                            m = float(ln.split()[1])
                            rf["mer_db"] = m
                            if rf["lock"] == 1:
                                rf["mer_list"].append(m)
                        except ValueError:
                            pass
                    elif ln.startswith("VBER "):
                        try:
                            vb = float(ln.split()[1])
                            if rf["lock"] == 1 and vb > rf["vber_max"]:
                                rf["vber_max"] = vb
                        except ValueError:
                            pass
                    elif ln.startswith("FREQ "):
                        try:
                            rf["cfo_hz"] = float(ln.split()[1])
                        except ValueError:
                            pass

    threading.Thread(target=vid_loop, daemon=True).start()
    threading.Thread(target=aud_loop, daemon=True).start()
    threading.Thread(target=pty_loop, daemon=True).start()

    try:
        # Wait for lock + decoded frames
        tw = time.monotonic()
        while time.monotonic() - tw < 12.0:
            with lock:
                if rf["lock"] == 1 and latest["idx"] >= 20:
                    break
            time.sleep(0.1)
        else:
            print(json.dumps({"label": args.label, "error": "no_rf_lock"}))
            return 2

        time.sleep(args.settle)

        if args.snapshot:
            with lock:
                bgr = None if latest["bgr"] is None else latest["bgr"].copy()
                ep = latest["ep_ms"]
                w, h = latest["w"], latest["h"]
            if bgr is None:
                print(json.dumps({"error": "no_frame"}))
                return 2
            rec, reason, ann = decode_gray_barcode(bgr, ep, annotate=True)
            img_save = ann if ann is not None else bgr
            cv2.imwrite(args.snapshot, img_save, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
            print(json.dumps({"snapshot": args.snapshot, "res": f"{w}x{h}", "reason": reason, "rec": rec, "audio": aud_rx.get_telemetry()}))
            return 0

        # Reset window RF/audio counters after settle
        with lock:
            rf["mer_list"].clear()
            rf["vber_max"] = 0.0
            drops_0 = rf["lock_drops"]
            idx_0 = latest["idx"]
            dt_hist.clear()
        aud_rx.reset_stats()

        t_s0 = time.monotonic()
        last_seen = 0
        last_eval = 0.0
        vals: list[float] = []
        attempts = 0
        reasons: dict[str, int] = {}
        saved_jpg = False

        while len(vals) < args.samples and (time.monotonic() - t_s0) < args.timeout:
            now = time.monotonic()
            if now - last_eval < args.interval:
                time.sleep(0.008)
                continue
            with lock:
                cur_idx = latest["idx"]
                if cur_idx == last_seen or latest["bgr"] is None:
                    cur_bgr = None
                    cur_ep = 0.0
                else:
                    cur_bgr = latest["bgr"].copy()
                    cur_ep = latest["ep_ms"]
                    last_seen = cur_idx
            if cur_bgr is None:
                time.sleep(0.008)
                continue
            last_eval = now
            attempts += 1
            want_ann = bool(args.out_jpg) and not saved_jpg
            rec, reason, ann = decode_gray_barcode(cur_bgr, cur_ep, annotate=want_ann)
            if rec is not None:
                vals.append(float(rec["latency_ms"]))
                if want_ann and ann is not None:
                    cv2.imwrite(args.out_jpg, ann, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                    saved_jpg = True
            else:
                k = reason.split("(")[0]
                reasons[k] = reasons.get(k, 0) + 1

        elapsed = time.monotonic() - t_s0
        with lock:
            w, h = latest["w"], latest["h"]
            frm_win = latest["idx"] - idx_0
            drops_win = rf["lock_drops"] - drops_0
            mer_mean = round(statistics.mean(rf["mer_list"]), 2) if rf["mer_list"] else rf["mer_db"]
            vber_max = rf["vber_max"]
            std_dt = round(float(np.std(dt_hist)), 2) if len(dt_hist) >= 10 else 0.0
        clean_vals, n_out = iqr_clean(vals)
        aud_t = aud_rx.get_telemetry()

        res = {
            "label": args.label,
            "resolution": f"{w}x{h}",
            "elapsed_s": round(elapsed, 2),
            "frames_in_win": frm_win,
            "rx_fps": round(frm_win / max(0.01, elapsed), 2),
            "std_dt_ms": std_dt,
            "attempts": attempts,
            "valid": len(vals),
            "outliers_removed": n_out,
            "reject_reasons": reasons,
            "raw": summarize_vals(vals),
            "clean": summarize_vals(clean_vals),
            "mer_mean_db": mer_mean,
            "vber_max": vber_max,
            "lock_drops": drops_win,
            "audio": aud_t,
        }
        if args.out_json:
            os.makedirs(os.path.dirname(os.path.abspath(args.out_json)), exist_ok=True)
            with open(args.out_json, "w", encoding="utf-8") as f:
                json.dump(res, f, indent=2)
        print("RESULT=" + json.dumps(res))
        return 0
    finally:
        running = False
        pipeline.set_state(Gst.State.NULL)
        for p in (p_br, p_dv, p_io):
            try: p.terminate()
            except Exception: pass
        for p in (p_br, p_dv, p_io):
            try: p.wait(timeout=1.5)
            except Exception: p.kill()
        try: os.close(master_fd)
        except OSError: pass
        for s in (vid_sock, aud_sock):
            try: s.close()
            except OSError: pass
        for p in (vid_sock_path, aud_sock_path):
            if os.path.exists(p):
                os.unlink(p)
        aud_rx.close()


if __name__ == "__main__":
    raise SystemExit(main())
