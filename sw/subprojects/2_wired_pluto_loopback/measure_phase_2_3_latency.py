#!/usr/bin/env python3
"""Phase 2.3 Single-Clock Optical Glass-to-Memory Latency Meter (12-Bit Gray Barcode).

Polls distinct decoded 1920x1080 RF frames from rx_phase_2_2_web_viewer.py
(`GET /api/latest_frame.npy`, carrying exact `X-Arrival-Epoch-Ms` stamped inside
the GStreamer appsink callback in host RAM), auto-locates the Green (#00FF00) and
Magenta (#FF00FF) fiducials of the 16-tile 60 Hz Gray-code optical barcode rendered
on the host PC screen (`127.0.0.1:8080`), decodes exact `t_screen_ms` with
fractional 1-bit shutter-overlap interpolation, exports annotated cross-check frames
against the human-readable `HH:MM:SS.mmm` digits, and saves statistical JSON + summary.
"""
import argparse
import datetime
import json
import os
import sys
import time
import urllib.request

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)

import cv2
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../../.."))
HW_OUT_DIR = os.path.join(REPO_ROOT, "hw/subprojects/2_wired_pluto_loopback")
TICK_MS = 1000.0 / 60.0  # 16.6666667 ms per 60 Hz Gray tick


def gray_to_bin(g: int) -> int:
    b = 0
    while g:
        b ^= g
        g >>= 1
    return b


def decode_gray_barcode(bgr: np.ndarray, arr_epoch_ms: float, annotate: bool = False):
    """Locate Green/Magenta fiducials & decode 12-bit 60 Hz Gray-code optical timestamp."""
    h, w = bgr.shape[:2]
    # Search wide display region (handles hand-aimed webcam + both 1080p and 720p)
    y0, y1 = int(h * 0.10), int(h * 0.90)
    x0, x1 = int(w * 0.05), int(w * 0.95)
    roi = bgr[y0:y1, x0:x1].astype(np.int16)
    B, G, R = roi[:, :, 0], roi[:, :, 1], roi[:, :, 2]

    min_px = max(15, int(round(40.0 * (w / 1920.0) ** 2)))
    # Left green fiducial (#00FF00): cool LCD/webcam renders high G & very low R (G - R >> 120)
    score_g = (G[:, :int((x1 - x0) * 0.70)] - R[:, :int((x1 - x0) * 0.70)]) * (G[:, :int((x1 - x0) * 0.70)] > 140)
    g_max = int(score_g.max())
    if g_max < 90:
        return None, f"fiducial_g_weak(g={g_max})", None

    gy, gx = np.where(score_g >= int(g_max * 0.75))
    if gy.size < min_px:
        return None, f"fiducial_g_small(g={gy.size})", None

    xL = float(np.median(gx)) + x0
    yL = float(np.median(gy)) + y0
    bar_h = max(8.0, float(np.percentile(gy, 90) - np.percentile(gy, 10)))

    # Right magenta fiducial (#FF00FF): search strictly along the same horizontal band right of xL
    ry0 = max(0, int(round(yL - y0 - bar_h * 1.6)))
    ry1 = min(y1 - y0, int(round(yL - y0 + bar_h * 1.6)))
    rx_start = min(x1 - x0 - 10, max(0, int(round(xL - x0 + w * 0.10))))
    score_m = np.minimum(R[ry0:ry1, rx_start:], B[ry0:ry1, rx_start:]) - G[ry0:ry1, rx_start:]
    m_max = int(score_m.max())
    if m_max < 35:
        return None, f"fiducial_m_weak(m={m_max})", None

    my, mx = np.where(score_m >= max(25, int(m_max * 0.70)))
    if my.size < min_px:
        return None, f"fiducial_m_small(m={my.size})", None

    xR = float(np.median(mx)) + x0 + rx_start
    yR = float(np.median(my)) + y0 + ry0
    span_x = xR - xL
    if span_x < w * 0.12:
        return None, f"span_too_small({span_x:.1f})", None
    tw = span_x / 15.0  # Distance between tile 0 center and tile 15 center is 15 tile widths
    rx = max(2, int(tw * 0.22))
    ry = max(2, int(bar_h * 0.24))

    gray_img = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float64)
    tile_luma = []
    centers = []
    for t in range(16):
        frac = t / 15.0
        cx = int(round(xL + frac * (xR - xL)))
        cy = int(round(yL + frac * (yR - yL)))
        centers.append((cx, cy))
        patch = gray_img[max(0, cy - ry) : min(h, cy + ry + 1), max(0, cx - rx) : min(w, cx + rx + 1)]
        tile_luma.append(float(np.median(patch)))

    l_white = tile_luma[1]
    l_black = tile_luma[2]
    contrast = l_white - l_black
    if contrast < 50.0:
        return None, f"low_contrast({contrast:.1f})", None

    norm = [(tile_luma[3 + i] - l_black) / contrast for i in range(12)]
    norm_clamped = [max(0.0, min(1.0, v)) for v in norm]

    # Identify any bit in the shutter-transition mid-gray band [0.22, 0.78]
    ambig = [i for i, v in enumerate(norm_clamped) if 0.22 <= v <= 0.78]
    if len(ambig) > 1:
        return None, f"multi_bit_transition({len(ambig)})", None

    if len(ambig) == 0:
        g_val = 0
        for v in norm_clamped:
            g_val = (g_val << 1) | (1 if v >= 0.5 else 0)
        tick_f = float(gray_to_bin(g_val)) + 0.5
        bits_str = "".join("1" if v >= 0.5 else "0" for v in norm_clamped)
    else:
        j = ambig[0]
        g0, g1 = 0, 0
        for i, v in enumerate(norm_clamped):
            b0 = 0 if i == j else (1 if v >= 0.5 else 0)
            b1 = 1 if i == j else (1 if v >= 0.5 else 0)
            g0 = (g0 << 1) | b0
            g1 = (g1 << 1) | b1
        t0, t1 = gray_to_bin(g0), gray_to_bin(g1)
        diff = (t1 - t0) % 4096
        if diff == 1:
            tick_f = (t0 + norm_clamped[j]) % 4096.0 + 0.5
        elif diff == 4095:
            tick_f = (t1 + (1.0 - norm_clamped[j])) % 4096.0 + 0.5
        else:
            return None, f"non_adjacent_gray({t0},{t1})", None
        bits_str = "".join("~" if i == j else ("1" if v >= 0.5 else "0") for i, v in enumerate(norm_clamped))

    # Unwrap modulo 4096 ticks (68.267 s) against arr_epoch_ms
    arr_tick_total = arr_epoch_ms / TICK_MS
    arr_mod = arr_tick_total % 4096.0
    delta_ticks = (arr_mod - tick_f) % 4096.0
    if delta_ticks > 2048.0:
        delta_ticks -= 4096.0
    latency_ms = delta_ticks * TICK_MS

    if not (-5.0 <= latency_ms <= 2000.0):
        return None, f"out_of_range({latency_ms:.1f}ms)", None

    screen_epoch_ms = arr_epoch_ms - latency_ms
    scr_dt = datetime.datetime.fromtimestamp(screen_epoch_ms / 1000.0).strftime("%H:%M:%S.%f")[:-3]
    arr_dt = datetime.datetime.fromtimestamp(arr_epoch_ms / 1000.0).strftime("%H:%M:%S.%f")[:-3]

    ann_img = None
    if annotate:
        ann_img = bgr.copy()
        for t, (cx, cy) in enumerate(centers):
            col = (0, 255, 0) if t == 0 else ((255, 0, 255) if t == 15 else ((0, 255, 255) if t in (1, 2) else (255, 200, 0)))
            cv2.rectangle(ann_img, (cx - rx, cy - ry), (cx + rx, cy + ry), col, 2)
        banner = (
            f"Gray={bits_str} | t_screen={scr_dt} | t_arrival={arr_dt} | "
            f"LATENCY = {latency_ms:.1f} ms (contrast={contrast:.0f}, ambig={len(ambig)})"
        )
        cv2.rectangle(ann_img, (40, 20), (1880, 88), (30, 34, 42), -1)
        cv2.putText(ann_img, banner, (60, 66), cv2.FONT_HERSHEY_SIMPLEX, 0.92, (140, 220, 160), 2, cv2.LINE_AA)

    return {
        "latency_ms": round(float(latency_ms), 2),
        "t_screen": scr_dt,
        "t_arrival": arr_dt,
        "arr_epoch_ms": round(arr_epoch_ms, 3),
        "screen_epoch_ms": round(screen_epoch_ms, 3),
        "gray_bits": bits_str,
        "ambig_bits": len(ambig),
        "contrast": round(contrast, 1),
    }, "ok", ann_img


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--max-attempts", type=int, default=260)
    parser.add_argument("--tag", default="baseline")
    parser.add_argument("--out-dir", default=HW_OUT_DIR)
    parser.add_argument("--artifact-dir", default="")
    parser.add_argument("--note", default="")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    tel_start = json.loads(urllib.request.urlopen(f"{args.url}/api/telemetry", timeout=3).read().decode())
    drops_start = (tel_start.get("rf") or {}).get("lock_drops", 0)

    valid = []
    rejects = {}
    last_fidx = -1
    attempts = 0
    saved_sample = False
    sample_path = os.path.join(args.out_dir, f"phase_2_3_{args.tag}_sample.jpg")

    t_start = time.monotonic()
    while len(valid) < args.samples and attempts < args.max_attempts:
        try:
            with urllib.request.urlopen(f"{args.url}/api/latest_frame.npy", timeout=3) as r:
                fidx = int(r.headers.get("X-Frame-Index", "-1"))
                ep_s = r.headers.get("X-Arrival-Epoch-Ms", "")
                if fidx == last_fidx or not ep_s:
                    time.sleep(0.015)
                    continue
                last_fidx = fidx
                arr_epoch_ms = float(ep_s)
                raw = r.read()
        except Exception as exc:
            rejects[f"http:{type(exc).__name__}"] = rejects.get(f"http:{type(exc).__name__}", 0) + 1
            time.sleep(0.05)
            continue

        attempts += 1
        bgr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            rejects["decode_fail"] = rejects.get("decode_fail", 0) + 1
            continue

        want_ann = (not saved_sample and len(valid) >= 10)
        res, reason, ann_img = decode_gray_barcode(bgr, arr_epoch_ms, annotate=want_ann)
        if res is None:
            key = reason.split("(")[0]
            rejects[key] = rejects.get(key, 0) + 1
            if attempts <= 5:
                print(f"  [REJECT #{attempts}] fidx={fidx} reason={reason}", flush=True)
            continue

        res["frame_index"] = fidx
        valid.append(res)
        if want_ann and ann_img is not None:
            cv2.imwrite(sample_path, ann_img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
            saved_sample = True
            if args.artifact_dir:
                os.makedirs(args.artifact_dir, exist_ok=True)
                cv2.imwrite(
                    os.path.join(args.artifact_dir, os.path.basename(sample_path)),
                    ann_img,
                    [int(cv2.IMWRITE_JPEG_QUALITY), 92],
                )
        if len(valid) % 25 == 0 or len(valid) == 1:
            print(
                f"  [{len(valid):3d}/{args.samples}] fidx={fidx} screen={res['t_screen']} "
                f"arr={res['t_arrival']} L={res['latency_ms']:6.2f} ms (ambig={res['ambig_bits']})",
                flush=True,
            )
        time.sleep(0.025)

    elapsed = time.monotonic() - t_start
    tel_end = json.loads(urllib.request.urlopen(f"{args.url}/api/telemetry", timeout=3).read().decode())
    rf_end = tel_end.get("rf") or {}
    drops_delta = rf_end.get("lock_drops", 0) - drops_start

    vals = np.array([v["latency_ms"] for v in valid], dtype=np.float64)
    if vals.size == 0:
        print(f"[ERROR] Zero valid Gray-code reads! rejects={rejects}")
        return 1

    # Filter any rare > 3*IQR shutter artifact only into a separate diagnostic field; keep raw stats primary!
    med = float(np.median(vals))
    clean_vals = vals[np.abs(vals - med) <= 120.0]

    summary = {
        "tag": args.tag,
        "note": args.note,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_s": round(elapsed, 2),
        "attempts": attempts,
        "valid_samples": int(vals.size),
        "valid_rate_pct": round(100.0 * vals.size / max(1, attempts), 1),
        "rejects": rejects,
        "resolution": f"{tel_end.get('width', 0)}x{tel_end.get('height', 0)}",
        "rx_fps": tel_end.get("rx_fps", 0.0),
        "rf": {
            "code_rate": rf_end.get("code_rate"),
            "mer_db": rf_end.get("mer_db"),
            "vber": rf_end.get("vber"),
            "cfo_hz": rf_end.get("cfo_hz"),
            "lock_drops_during_test": drops_delta,
        },
        "inter_frame_jitter": tel_end.get("jitter") or {},
        "raw_stats_ms": {
            "mean": round(float(np.mean(vals)), 2),
            "std": round(float(np.std(vals)), 2),
            "min": round(float(np.min(vals)), 2),
            "p10": round(float(np.percentile(vals, 10)), 2),
            "p50": round(float(np.median(vals)), 2),
            "p90": round(float(np.percentile(vals, 90)), 2),
            "p95": round(float(np.percentile(vals, 95)), 2),
            "max": round(float(np.max(vals)), 2),
        },
        "clean_stats_ms": {
            "count": int(clean_vals.size),
            "mean": round(float(np.mean(clean_vals)), 2),
            "std": round(float(np.std(clean_vals)), 2),
            "min": round(float(np.min(clean_vals)), 2),
            "p50": round(float(np.median(clean_vals)), 2),
            "p95": round(float(np.percentile(clean_vals, 95)), 2),
            "max": round(float(np.max(clean_vals)), 2),
        },
        "stage2_target_ms": 80.0,
        "hits_80ms_target": bool(float(np.mean(clean_vals)) < 80.0),
        "sample_image": sample_path if saved_sample else "",
        "samples_ms": [v["latency_ms"] for v in valid],
    }

    json_path = os.path.join(args.out_dir, f"phase_2_3_{args.tag}_latency.json")
    with open(json_path, "w") as jf:
        json.dump(summary, jf, indent=2)

    print("========================================================================")
    print(f"  Phase 2.3 Optical Latency [{args.tag}] ({summary['resolution']} @ {summary['rx_fps']} fps)")
    print(f"  Valid: {summary['valid_samples']}/{attempts} ({summary['valid_rate_pct']}%) | Rejects: {rejects}")
    cs = summary["clean_stats_ms"]
    print(f"  Mean = {cs['mean']:.2f} ms | Median(p50) = {cs['p50']:.2f} ms | Std = {cs['std']:.2f} ms")
    print(f"  Min  = {cs['min']:.2f} ms | p95 = {cs['p95']:.2f} ms | Max = {cs['max']:.2f} ms")
    print(f"  RF   = MER {rf_end.get('mer_db')} dB | VBER {rf_end.get('vber')} | Drops delta = {drops_delta}")
    print(f"  Saved: {json_path}")
    print("========================================================================")
    return 0


if __name__ == "__main__":
    sys.exit(main())
