#!/usr/bin/env python3
"""Automated Stage 3 Step 3.1.3 Native Optical Latency Sweep (Resolution x FPS x Opus Audio).

Runs paired fixed-exposure (--exposure 80) 915.0 MHz OTA trials using direct GStreamer RX
(`measure_native_ota_latency.py`, zero :8080 browser/webpage overhead) against the user's
fullscreen `native_gray_timer.py --hz 60` desktop display.
"""
import argparse
import json
import os
import subprocess
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
METER = os.path.join(SCRIPT_DIR, "measure_native_ota_latency.py")
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../../.."))
OUT_DIR = os.path.join(REPO_ROOT, "hw/subprojects/3_wireless_rf_link")
OUT_JSON = os.path.join(OUT_DIR, "phase_3_1_3_latency_audio_sweep.json")

OPI_SSH = ["ssh", "-F", "/dev/null", "-p", "9488", "-o", "BatchMode=yes", "orangepi@192.168.1.200"]

MATRIX = [
    # (label, w, h, fps, bps, bps_max, qp_min, qp_max, gop, audio_ms)  # audio_ms: 0=off, 10, 20
    ("1080p60_1p7m_noaud",  1920, 1080, 60, 1700000, 1900000, 24, 46, 35, 0),
    ("1080p60_1p7m_aud20",  1920, 1080, 60, 1700000, 1900000, 24, 46, 35, 20),
    ("1080p60_1p7m_aud10",  1920, 1080, 60, 1700000, 1900000, 24, 46, 35, 10),
    ("1080p60_2p35m_noaud", 1920, 1080, 60, 2350000, 2550000, 24, 46, 35, 0),
    ("1080p60_2p35m_aud20", 1920, 1080, 60, 2350000, 2550000, 24, 46, 35, 20),
    ("1080p60_2p35m_aud10", 1920, 1080, 60, 2350000, 2550000, 24, 46, 35, 10),
    ("720p60_2p35m_noaud",  1280,  720, 60, 2350000, 2550000, 20, 46, 24, 0),
    ("720p60_2p35m_aud20",  1280,  720, 60, 2350000, 2550000, 20, 46, 24, 20),
    ("720p60_2p35m_aud10",  1280,  720, 60, 2350000, 2550000, 20, 46, 24, 10),
    ("480p60_1p7m_noaud",    640,  480, 60, 1700000, 1900000, 20, 46, 16, 0),
    ("480p60_1p7m_aud10",    640,  480, 60, 1700000, 1900000, 20, 46, 16, 10),
    ("1080p30_2p35m_noaud", 1920, 1080, 30, 2350000, 2550000, 24, 46, 35, 0),
    ("1080p30_2p35m_aud10", 1920, 1080, 30, 2350000, 2550000, 24, 46, 35, 10),
    ("720p30_2p35m_noaud",  1280,  720, 30, 2350000, 2550000, 20, 46, 24, 0),
    ("720p30_2p35m_aud10",  1280,  720, 30, 2350000, 2550000, 20, 46, 24, 10),
]


def stop_remote_tx():
    subprocess.run(
        OPI_SSH + ["killall -q opi5_mpp_ir_enc leandvbtx_ll pluto_fullduplex_io || true"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=80, help="Valid frames per run (default 80)")
    ap.add_argument("--exposure", type=int, default=80, help="Fixed V4L2 exposure_absolute (default 80)")
    ap.add_argument("--tx-dur", type=int, default=16, help="Max OPi5 TX duration per trial s")
    ap.add_argument("--cr", default="7/8")
    ap.add_argument("--out", default=OUT_JSON)
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    results = []
    t_all0 = time.monotonic()

    print(f"=== Starting {len(MATRIX)}-point Native OTA Latency A/B Sweep (N={args.samples}/run, exp={args.exposure}, CR {args.cr}) ===", flush=True)
    for idx, (label, w, h, fps, bps, bps_max, qmin, qmax, gop, aud_ms) in enumerate(MATRIX, 1):
        aud_flags = f"--audio --audio-bps 32000 --audio-frame-ms {aud_ms}" if aud_ms > 0 else "--no-audio"
        remote_cmd = (
            f"cd ~/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback && "
            f"bash ./run_phase_2_2_tx_opi5.sh --mode live --duration {args.tx_dur} --cr {args.cr} "
            f"--width {w} --height {h} --fps {fps} --bps {bps} --bps-max {bps_max} "
            f"--qp-min {qmin} --qp-max {qmax} --gop {gop} --ir-rows 2 "
            f"--tx-k 6 --tx-pipe 65536 --exposure {args.exposure} {aud_flags}"
        )
        tx_proc = subprocess.Popen(OPI_SSH + [remote_cmd], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        time.sleep(0.4)

        jpg_path = ""
        if label in ("1080p60_1p7m_aud10", "720p60_2p35m_aud10"):
            jpg_path = os.path.join(OUT_DIR, f"phase_3_1_3_lat_{label}.jpg")

        interval = 0.055 if fps >= 60 else 0.065
        meter_cmd = [
            sys.executable, METER,
            "--label", label,
            "--samples", str(args.samples),
            "--timeout", str(max(12, args.tx_dur - 2)),
            "--settle", "2.0",
            "--interval", str(interval),
            "--cr", args.cr,
        ]
        if jpg_path:
            meter_cmd += ["--out-jpg", jpg_path]

        m_out = subprocess.run(meter_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        rec = {"label": label, "error": "meter_failed", "rc": m_out.returncode}
        for line in m_out.stdout.splitlines():
            if line.startswith("RESULT="):
                rec = json.loads(line[len("RESULT="):])
                break

        # Stop remote TX right away once meter gathered N samples to save time
        stop_remote_tx()
        try:
            tx_stdout, _ = tx_proc.communicate(timeout=4)
        except subprocess.TimeoutExpired:
            tx_proc.kill()
            tx_stdout = ""
        wifi_kbps = None
        for ln in tx_stdout.splitlines():
            if ln.startswith("OPI5_FINAL_JSON="):
                try:
                    wifi_kbps = json.loads(ln[len("OPI5_FINAL_JSON="):]).get("wifi_tx_kbps")
                except Exception:
                    pass

        rec["config"] = {
            "width": w, "height": h, "fps": fps, "bps": bps, "bps_max": bps_max,
            "qp_min": qmin, "qp_max": qmax, "gop": gop, "audio_frame_ms": aud_ms,
            "exposure": args.exposure, "cr": args.cr,
        }
        if wifi_kbps is not None:
            rec["wifi_tx_kbps"] = wifi_kbps
        results.append(rec)

        cl = rec.get("clean", {})
        au = rec.get("audio", {})
        print(
            f"[{idx:02d}/{len(MATRIX)}] {label:<20s} | valid={rec.get('valid',0):2d}/{rec.get('attempts',0):2d} "
            f"(out={rec.get('outliers_removed',0)}) | p50={cl.get('median_ms', -1):6.2f} ms | "
            f"mean={cl.get('mean_ms', -1):6.2f} ms | min={cl.get('min_ms', -1):6.2f} | "
            f"std={cl.get('std_ms', -1):4.2f} | fps={rec.get('rx_fps',0):5.1f} | "
            f"MER={rec.get('mer_mean_db',0):4.1f} | drops={rec.get('lock_drops',0)} | "
            f"VBER={rec.get('vber_max',0):.1e} | aud={au.get('packets',0)} ({au.get('kbps',0):4.1f}k L:{au.get('lost',0)})",
            flush=True,
        )
        time.sleep(0.5)

    payload = {
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_total_s": round(time.monotonic() - t_all0, 1),
        "samples_target": args.samples,
        "exposure": args.exposure,
        "code_rate": args.cr,
        "tx_gain_db": -10.0,
        "runs": results,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"=== SWEEP COMPLETE in {payload['elapsed_total_s']}s -> {args.out} ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
