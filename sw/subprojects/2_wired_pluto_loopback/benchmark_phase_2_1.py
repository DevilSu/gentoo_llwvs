#!/usr/bin/env python3
"""Orchestrator & Benchmark Harness for Phase 2.1 (--mode recorded | --mode live).

1. Syncs cbr_ts_pacer.py & run_phase_2_1_pluto_loopback.sh to Orange Pi 5.
2. Verifies rx_phase_2_1_web_viewer.py (:8080) is running on the Linux PC host
   and resets its tsdemux pipeline via POST /api/reset.
3. Launches run_phase_2_1_pluto_loopback.sh on the Orange Pi 5 for --duration seconds.
4. Polls http://127.0.0.1:8080/api/telemetry every second, exports an animated
   looping .webp + .jpg keyframe of the RF-recovered video, and writes structured
   benchmark JSON results.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../../.."))
HW_OUT_DIR = os.path.join(REPO_ROOT, "hw/subprojects/2_wired_pluto_loopback")

OPI5_HOST = os.environ.get("OPI5_HOST", "192.168.1.200")
OPI5_PORT = os.environ.get("OPI5_PORT", "9488")
OPI5_USER = os.environ.get("OPI5_USER", "orangepi")
PC_LAN_IP = os.environ.get("PC_LAN_IP", "192.168.1.197")
REMOTE_DIR = "/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback"

SSH_BASE = [
    "ssh", "-F", "/dev/null",
    "-o", "BatchMode=yes",
    "-o", "StrictHostKeyChecking=no",
    "-o", "ConnectTimeout=5",
    "-p", OPI5_PORT,
    f"{OPI5_USER}@{OPI5_HOST}",
]


def http_json(url: str, method: str = "GET") -> dict:
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=4.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ensure_web_viewer(http_port: int) -> None:
    try:
        http_json(f"http://127.0.0.1:{http_port}/api/telemetry")
        return
    except Exception:
        pass
    viewer_script = os.path.join(SCRIPT_DIR, "rx_phase_2_1_web_viewer.py")
    subprocess.Popen(
        [sys.executable, viewer_script, "--http-port", str(http_port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(25):
        time.sleep(0.2)
        try:
            http_json(f"http://127.0.0.1:{http_port}/api/telemetry")
            return
        except Exception:
            pass
    raise RuntimeError(f"rx_phase_2_1_web_viewer.py failed to start on port {http_port}")


def sync_opi5_scripts() -> None:
    for fname in ("cbr_ts_pacer.py", "run_phase_2_1_pluto_loopback.sh"):
        local_p = os.path.join(SCRIPT_DIR, fname)
        with open(local_p, "rb") as f:
            subprocess.run(
                SSH_BASE + [f"cat > '{REMOTE_DIR}/{fname}' && chmod +x '{REMOTE_DIR}/{fname}'"],
                input=f.read(),
                check=True,
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["recorded", "live"], default="recorded")
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--http-port", type=int, default=8080)
    parser.add_argument("--artifact-dir", type=str, default="")
    args = parser.parse_args()

    os.makedirs(HW_OUT_DIR, exist_ok=True)

    print("========================================================================")
    print(f"  Phase 2.1 RF Loopback Benchmark (mode={args.mode}, duration={args.duration}s)")
    print("========================================================================", flush=True)

    sync_opi5_scripts()
    ensure_web_viewer(args.http_port)
    http_json(f"http://127.0.0.1:{args.http_port}/api/reset", method="POST")

    remote_cmd = (
        f"'{REMOTE_DIR}/run_phase_2_1_pluto_loopback.sh' "
        f"--mode {args.mode} --duration {args.duration} --pc-host {PC_LAN_IP}"
    )
    opi_proc = subprocess.Popen(
        SSH_BASE + [remote_cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    t0 = time.monotonic()
    first_lock_s = None
    lock_drops = 0
    had_lock = False
    mer_samples = []
    cfo_samples = []
    vber_samples = []
    fps_samples = []
    exported_assets = {}
    asset_captured = False

    suffix = "recorded_5s" if args.mode == "recorded" else "live_webcam"
    jpg_out = os.path.join(HW_OUT_DIR, f"rf_recovered_{suffix}.jpg")
    webp_out = os.path.join(HW_OUT_DIR, f"rf_recovered_{suffix}.webp")

    while opi_proc.poll() is None:
        time.sleep(1.0)
        elapsed = time.monotonic() - t0
        try:
            tel = http_json(f"http://127.0.0.1:{args.http_port}/api/telemetry")
        except Exception:
            continue

        rf = tel.get("rf") or {}
        lock = rf.get("lock", 0)
        mer = rf.get("mer_db", 0.0)
        vber = rf.get("vber", 0.0)
        cfo = rf.get("cfo_hz", 0.0)
        frames = tel.get("decoded_frames", 0)
        rx_fps = tel.get("rx_fps", 0.0)

        if lock == 1:
            if first_lock_s is None:
                first_lock_s = round(elapsed, 2)
            had_lock = True
            if mer > 0:
                mer_samples.append(mer)
            cfo_samples.append(cfo)
            vber_samples.append(vber)
            if rx_fps > 0:
                fps_samples.append(rx_fps)
        elif had_lock and elapsed < (args.duration - 1.5):
            lock_drops += 1

        if int(elapsed) % 5 == 0 or elapsed < 4.0:
            print(
                f"  [{elapsed:5.1f}s / {args.duration}s] LOCK={lock} | MER={mer:5.2f} dB | "
                f"VBER={vber:.6f} | CFO={cfo:+6.1f} Hz | Decoded={frames:4d} frames ({rx_fps:4.1f} fps)",
                flush=True,
            )

        # Capture 5s looping animated WebP + JPG once ring buffer is warm
        capture_trigger = min(args.duration - 3.0, 14.0)
        if not asset_captured and elapsed >= capture_trigger and frames >= 90:
            qs = urllib.parse.urlencode({"webp": webp_out, "jpg": jpg_out})
            res = http_json(f"http://127.0.0.1:{args.http_port}/api/export?{qs}")
            if res.get("ok"):
                exported_assets = res
                asset_captured = True
                print(f"  [EXPORT] Saved {webp_out} ({res['webp_bytes']} B) & {jpg_out} ({res['jpg_bytes']} B)", flush=True)

    opi_out, _ = opi_proc.communicate(timeout=10)
    total_elapsed = round(time.monotonic() - t0, 2)
    final_tel = http_json(f"http://127.0.0.1:{args.http_port}/api/telemetry")

    if not asset_captured and final_tel.get("decoded_frames", 0) >= 20:
        qs = urllib.parse.urlencode({"webp": webp_out, "jpg": jpg_out})
        res = http_json(f"http://127.0.0.1:{args.http_port}/api/export?{qs}")
        if res.get("ok"):
            exported_assets = res
            asset_captured = True

    if args.artifact_dir and asset_captured:
        os.makedirs(args.artifact_dir, exist_ok=True)
        for src in (webp_out, jpg_out):
            dst = os.path.join(args.artifact_dir, os.path.basename(src))
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                fo.write(fi.read())

    mean_mer = round(sum(mer_samples) / len(mer_samples), 2) if mer_samples else 0.0
    max_mer = round(max(mer_samples), 2) if mer_samples else 0.0
    mean_cfo = round(sum(cfo_samples) / len(cfo_samples), 1) if cfo_samples else 0.0
    max_vber = max(vber_samples[-max(1, len(vber_samples) // 2) :]) if vber_samples else -1.0
    mean_fps = round(sum(fps_samples) / len(fps_samples), 2) if fps_samples else 0.0

    summary = {
        "subproject": "2_wired_pluto_loopback",
        "phase": f"2.1_{args.mode}_rf_loopback",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": args.mode,
        "carrier_freq_hz": 915000000,
        "sample_rate_sps": 2100000,
        "symbol_rate_sps": 1050000,
        "tx_gain_db": -50.0,
        "rx_gain_db": 30.0,
        "duration_requested_s": args.duration,
        "duration_elapsed_s": total_elapsed,
        "first_lock_time_s": first_lock_s,
        "lock_drops": lock_drops,
        "mean_mer_db": mean_mer,
        "max_mer_db": max_mer,
        "mean_cfo_hz": mean_cfo,
        "steady_state_max_vber": max_vber,
        "decoded_frames_total": final_tel.get("decoded_frames", 0),
        "mean_decoded_fps": mean_fps,
        "opi5_rf_final": final_tel.get("rf", {}),
        "exported_assets": exported_assets,
        "live_web_viewer_urls": [
            f"http://localhost:{args.http_port}",
            f"http://{PC_LAN_IP}:{args.http_port}",
            f"http://100.122.199.31:{args.http_port}",
        ],
    }

    json_name = "phase_2_1_recorded_benchmark.json" if args.mode == "recorded" else "phase_2_1_benchmark.json"
    json_path = os.path.join(HW_OUT_DIR, json_name)
    with open(json_path, "w") as jf:
        json.dump(summary, jf, indent=2)

    print("------------------------------------------------------------------------")
    print(json.dumps(summary, indent=2))
    print("------------------------------------------------------------------------")

    assert had_lock, f"RF Demodulator never achieved LOCK! OPi5 output:\n{opi_out}"
    assert mean_mer >= 18.0, f"MER below threshold: {mean_mer} dB"
    assert final_tel.get("decoded_frames", 0) >= int(args.duration * 20), "Too few decoded video frames!"
    assert asset_captured, "Failed to export animated WebP / JPG assets!"

    print(f"[SUCCESS] Phase 2.1 ({args.mode}) Passed! Summary written to {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
