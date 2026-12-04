#!/usr/bin/env python3
"""Orchestrator & Benchmark Harness for Phase 2.2 (--mode recorded | --mode live).

Validates distributed low-jitter 1080p30 (1920x1080 @ 30 fps) 915.0 MHz DVB-S QPSK
(CR 7/8 = 3.225 Mbps TS or CR 3/4 = 2.765 Mbps TS) streaming from Orange Pi 5 PlutoSDR #1 (TX)
across SMA coax to Linux PC PlutoSDR #2 (RX) with ZERO Wi-Fi video packets, zero-calibration
blind carrier lock, slice-level avdec_h264 + TCP_NODELAY :8080 web preview, inter-frame
arrival jitter telemetry (mean_dt_ms, std_dt_ms, p95_dt_ms), and .webp + .jpg export.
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
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ensure_phase_2_2_viewer(http_port: int) -> None:
    try:
        tel = http_json(f"http://127.0.0.1:{http_port}/api/telemetry")
        if "rx_running" in tel and "jitter" in tel:
            return
    except Exception:
        pass
    subprocess.run(["pkill", "-f", "rx_phase_2_1_web_viewer.py"], check=False)
    subprocess.run(["pkill", "-f", "rx_phase_2_2_web_viewer.py"], check=False)
    time.sleep(0.3)
    viewer_script = os.path.join(SCRIPT_DIR, "rx_phase_2_2_web_viewer.py")
    subprocess.Popen(
        [sys.executable, viewer_script, "--http-port", str(http_port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(30):
        time.sleep(0.2)
        try:
            tel = http_json(f"http://127.0.0.1:{http_port}/api/telemetry")
            if "rx_running" in tel and "jitter" in tel:
                return
        except Exception:
            pass
    raise RuntimeError(f"rx_phase_2_2_web_viewer.py failed to start on :{http_port}")


def sync_opi5_scripts() -> None:
    for fname in ("cbr_ts_pacer.py", "run_phase_2_2_tx_opi5.sh"):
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
    parser.add_argument("--cr", type=str, default="7/8")
    parser.add_argument("--http-port", type=int, default=8080)
    parser.add_argument("--artifact-dir", type=str, default="")
    parser.add_argument("--json-out", type=str, default="")
    parser.add_argument("--keep-rx-alive", action="store_true")
    args = parser.parse_args()

    os.makedirs(HW_OUT_DIR, exist_ok=True)

    print("========================================================================")
    print(
        f"  Phase 2.2 Low-Jitter Dual-Pluto 1080p30 Coax Benchmark "
        f"(mode={args.mode}, cr={args.cr}, duration={args.duration}s)"
    )
    print("========================================================================", flush=True)

    ensure_phase_2_2_viewer(args.http_port)
    # Release PC Pluto #2 USB handle before running configure_dual_pluto_rf.sh
    http_json(f"http://127.0.0.1:{args.http_port}/api/stop_rx", method="POST")
    subprocess.run(SSH_BASE + ["pkill -f '[r]un_phase_2_2_tx_opi5' || true"], check=False)
    time.sleep(0.3)

    subprocess.run([os.path.join(SCRIPT_DIR, "configure_dual_pluto_rf.sh")], check=True)
    sync_opi5_scripts()

    # Launch Orange Pi 5 1080p30 TX first so RF signal is live on coax when blind RX opens
    tx_dur = args.duration + 3
    remote_cmd = (
        f"'{REMOTE_DIR}/run_phase_2_2_tx_opi5.sh' "
        f"--mode {args.mode} --cr '{args.cr}' --duration {tx_dur} --clip-dur 5.009356"
    )
    opi_proc = subprocess.Popen(
        SSH_BASE + [remote_cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(0.6)

    qs_start = urllib.parse.urlencode({"mode": args.mode, "cr": args.cr})
    start_res = http_json(f"http://127.0.0.1:{args.http_port}/api/start_rx?{qs_start}", method="POST")
    if not start_res.get("ok"):
        raise RuntimeError(f"Failed to start PC Pluto #2 RX: {start_res}")
    pc_rx_uri = start_res["pc_rx_uri"]
    print(f"[INFO] PC Pluto #2 Blind RX Active on {pc_rx_uri} -> http://localhost:{args.http_port}", flush=True)

    t0 = time.monotonic()
    mer_samples = []
    cfo_samples = []
    vber_steady_samples = []
    fps_samples = []
    exported_assets = {}
    asset_captured = False

    suffix = "1080p30_recorded_5s" if args.mode == "recorded" else "1080p30_live_webcam"
    jpg_out = os.path.join(HW_OUT_DIR, f"rf_dual_pluto_{suffix}.jpg")
    webp_out = os.path.join(HW_OUT_DIR, f"rf_dual_pluto_{suffix}.webp")

    while True:
        time.sleep(1.0)
        elapsed = time.monotonic() - t0
        if elapsed >= args.duration or opi_proc.poll() is not None:
            break
        try:
            tel = http_json(f"http://127.0.0.1:{args.http_port}/api/telemetry")
        except Exception:
            continue

        rf = tel.get("rf") or {}
        jit = tel.get("jitter") or {}
        lock = rf.get("lock", 0)
        mer = rf.get("mer_db", 0.0)
        vber = rf.get("vber", 0.0)
        cfo = rf.get("cfo_hz", 0.0)
        drops = rf.get("lock_drops", 0)
        frames = tel.get("decoded_frames", 0)
        rx_fps = tel.get("rx_fps", 0.0)
        w = tel.get("width", 0)
        h = tel.get("height", 0)
        p95_dt = jit.get("p95_dt_ms", 0.0)
        std_dt = jit.get("std_dt_ms", 0.0)

        if lock == 1:
            if mer > 0:
                mer_samples.append(mer)
            cfo_samples.append(cfo)
            if elapsed >= 2.0:
                vber_steady_samples.append(vber)
            if rx_fps > 0 and elapsed >= 3.0:
                fps_samples.append(rx_fps)

        if int(elapsed) % 5 == 0 or elapsed < 4.0:
            print(
                f"  [{elapsed:5.1f}s / {args.duration}s] LOCK={lock} (drops={drops}) | "
                f"MER={mer:5.2f} dB | VBER={vber:.6f} | CFO={cfo:+7.1f} Hz | "
                f"Decoded={frames:4d} ({w}x{h} @ {rx_fps:4.1f} fps) | "
                f"dt_std={std_dt:4.1f}ms p95={p95_dt:4.1f}ms",
                flush=True,
            )

        capture_trigger = min(args.duration - 3.0, 14.0)
        if not asset_captured and elapsed >= capture_trigger and frames >= 90:
            qs = urllib.parse.urlencode({"webp": webp_out, "jpg": jpg_out})
            res = http_json(f"http://127.0.0.1:{args.http_port}/api/export?{qs}")
            if res.get("ok"):
                exported_assets = res
                asset_captured = True
                print(
                    f"  [EXPORT] Saved {webp_out} ({res['webp_bytes']} B) & "
                    f"{jpg_out} ({res['jpg_bytes']} B, {res['native_resolution']})",
                    flush=True,
                )

    final_tel = http_json(f"http://127.0.0.1:{args.http_port}/api/telemetry")
    if not asset_captured and final_tel.get("decoded_frames", 0) >= 20:
        qs = urllib.parse.urlencode({"webp": webp_out, "jpg": jpg_out})
        res = http_json(f"http://127.0.0.1:{args.http_port}/api/export?{qs}")
        if res.get("ok"):
            exported_assets = res
            asset_captured = True

    if not args.keep_rx_alive:
        http_json(f"http://127.0.0.1:{args.http_port}/api/stop_rx", method="POST")

    try:
        opi_out, _ = opi_proc.communicate(timeout=12.0)
    except subprocess.TimeoutExpired:
        subprocess.run(SSH_BASE + ["pkill -f '[r]un_phase_2_2_tx_opi5' || true"], check=False)
        opi_proc.kill()
        opi_out = ""

    opi_meta = {}
    for line in opi_out.splitlines():
        if line.startswith("OPI5_FINAL_JSON="):
            opi_meta = json.loads(line.split("=", 1)[1])

    pc_pluto_temp_c = 0.0
    if not args.keep_rx_alive:
        try:
            t_res = subprocess.run(
                ["iio_attr", "-u", pc_rx_uri, "-c", "ad9361-phy", "temp0", "input"],
                capture_output=True, text=True, check=False,
            )
            if t_res.returncode == 0 and t_res.stdout.strip():
                pc_pluto_temp_c = round(int(t_res.stdout.strip().split()[-1]) / 1000.0, 1)
        except Exception:
            pass

    if args.artifact_dir and asset_captured:
        os.makedirs(args.artifact_dir, exist_ok=True)
        for src in (webp_out, jpg_out):
            dst = os.path.join(args.artifact_dir, os.path.basename(src))
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                fo.write(fi.read())

    rf_final = final_tel.get("rf") or {}
    jit_final = final_tel.get("jitter") or {}
    mean_mer = round(sum(mer_samples) / len(mer_samples), 2) if mer_samples else 0.0
    min_mer = round(min(mer_samples), 2) if mer_samples else 0.0
    max_mer = round(max(mer_samples), 2) if mer_samples else 0.0
    mean_cfo = round(sum(cfo_samples) / len(cfo_samples), 1) if cfo_samples else 0.0
    min_cfo = round(min(cfo_samples), 1) if cfo_samples else 0.0
    max_cfo = round(max(cfo_samples), 1) if cfo_samples else 0.0
    max_vber = max(vber_steady_samples) if vber_steady_samples else -1.0
    mean_fps = round(sum(fps_samples) / len(fps_samples), 2) if fps_samples else 0.0

    summary = {
        "subproject": "2_wired_pluto_loopback",
        "phase": f"2.2_dual_pluto_{args.mode}_1080p30_lowjitter",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": args.mode,
        "resolution": f"{final_tel.get('width', 0)}x{final_tel.get('height', 0)}",
        "carrier_freq_hz": 915000000,
        "sample_rate_sps": 4000000,
        "symbol_rate_sps": 2000000,
        "code_rate": args.cr,
        "blind_lock_ms": rf_final.get("first_lock_ms"),
        "lock_drops": rf_final.get("lock_drops", 0),
        "mean_mer_db": mean_mer,
        "min_mer_db": min_mer,
        "max_mer_db": max_mer,
        "mean_cfo_hz": mean_cfo,
        "cfo_range_hz": [min_cfo, max_cfo],
        "steady_state_max_vber": max_vber,
        "decoded_frames_total": final_tel.get("decoded_frames", 0),
        "mean_decoded_fps": mean_fps,
        "inter_frame_jitter": jit_final,
        "pc_rx_uri": pc_rx_uri,
        "pc_pluto_temp_c": pc_pluto_temp_c,
        "opi5_tx_telemetry": opi_meta,
        "exported_assets": exported_assets,
        "live_web_viewer_urls": [
            f"http://localhost:{args.http_port}",
            f"http://{PC_LAN_IP}:{args.http_port}",
            f"http://100.122.199.31:{args.http_port}",
            f"http://localhost:{args.http_port}/timer",
        ],
    }

    if args.json_out:
        json_path = args.json_out
    else:
        json_name = (
            "phase_2_2_recorded_benchmark.json"
            if args.mode == "recorded"
            else "phase_2_2_lowjitter_benchmark.json"
        )
        json_path = os.path.join(HW_OUT_DIR, json_name)
    with open(json_path, "w") as jf:
        json.dump(summary, jf, indent=2)

    print("------------------------------------------------------------------------")
    print(json.dumps(summary, indent=2))
    print("------------------------------------------------------------------------")

    assert rf_final.get("first_lock_ms") is not None, f"Never achieved blind RF lock!\n{opi_out}"
    assert rf_final.get("lock_drops", 0) == 0, f"Unexpected lock drops: {rf_final.get('lock_drops')}"
    assert mean_mer >= 20.0, f"MER below 20 dB: {mean_mer}"
    assert max_vber < 1e-4, f"Steady-state VBER above 1e-4: {max_vber}"
    assert final_tel.get("width") == 1920 and final_tel.get("height") == 1080, "Decoded resolution != 1920x1080!"
    assert final_tel.get("decoded_frames", 0) >= int(args.duration * 22), "Too few decoded 1080p frames!"
    assert opi_meta.get("wifi_tx_kbps", 999.0) < 15.0, f"Unexpected OPi5 Wi-Fi TX traffic: {opi_meta}"
    assert asset_captured, "Failed to export .webp / .jpg assets!"
    p95_dt = jit_final.get("p95_dt_ms", 999.0)
    assert 20.0 <= p95_dt < 48.0, f"Inter-frame p95_dt_ms above 48.0 ms target: {jit_final}"

    print(f"[SUCCESS] Phase 2.2 Low-Jitter ({args.mode} 1080p30) Passed! Summary written to {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
