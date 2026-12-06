#!/usr/bin/env python3
"""Project Gentoo LLWVS - Stage 3 Step 3.1.3 Automated 60 s OTA Video + Opus Audio Benchmark.

Samples http://127.0.0.1:8080/api/telemetry at 1 Hz over a 60 s steady-state window while
simultaneously reading the live HTTP PCM stream from GET /audio.pcm (48 kHz mono S16_LE).
Writes empirical JSON results to hw/subprojects/3_wireless_rf_link/phase_3_1_3_audio_bench_60s.json.
"""
import argparse
import json
import os
import statistics
import threading
import time
import urllib.request


def fetch_json(url: str, timeout: float = 2.0) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser(description="Stage 3 Step 3.1.3 60 s OTA A+V bench")
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--wait-lock", type=float, default=15.0)
    ap.add_argument("--settle", type=float, default=2.0)
    ap.add_argument(
        "--out",
        default="/home/devilsu/Desktop/share_512GB/projects_with_AI/gentoo_llwvs/"
                "hw/subprojects/3_wireless_rf_link/phase_3_1_3_audio_bench_60s.json",
    )
    args = ap.parse_args()

    telem_url = f"{args.base_url}/api/telemetry"
    pcm_url = f"{args.base_url}/audio.pcm"

    t_wait = time.monotonic()
    locked = False
    last_d = {}
    while time.monotonic() - t_wait < args.wait_lock:
        try:
            d = fetch_json(telem_url, timeout=1.5)
            last_d = d
            if d.get("rf", {}).get("lock") == 1 and d.get("audio", {}).get("packets", 0) >= 10:
                locked = True
                break
        except Exception:
            pass
        time.sleep(0.25)

    if not locked:
        raise RuntimeError(f"Did not achieve RF lock + audio packets within {args.wait_lock}s; last={last_d}")

    time.sleep(args.settle)

    pcm_bytes = 0
    pcm_chunks = 0
    pcm_headers: dict[str, str] = {}
    stop_pcm = False

    def pcm_client():
        nonlocal pcm_bytes, pcm_chunks, pcm_headers
        try:
            with urllib.request.urlopen(pcm_url, timeout=5.0) as resp:
                pcm_headers = dict(resp.headers.items())
                while not stop_pcm:
                    chunk = resp.read(3840)
                    if not chunk:
                        break
                    pcm_bytes += len(chunk)
                    pcm_chunks += 1
        except Exception as exc:
            pcm_headers["error"] = str(exc)

    pt = threading.Thread(target=pcm_client, daemon=True)
    pt.start()

    t_start_data = fetch_json(telem_url, timeout=1.5)
    t0 = time.monotonic()

    samples = []
    for s in range(args.seconds):
        target = t0 + (s + 1) * 1.0
        dt = target - time.monotonic()
        if dt > 0:
            time.sleep(dt)
        d = fetch_json(telem_url, timeout=1.5)
        samples.append({
            "t_s": round(time.monotonic() - t0, 2),
            "lock": d["rf"].get("lock", 0),
            "lock_drops": d["rf"].get("lock_drops", 0),
            "mer_db": d["rf"].get("mer_db", 0.0),
            "vber": d["rf"].get("vber", 0.0),
            "cfo_hz": d["rf"].get("cfo_hz", 0.0),
            "decoded_frames": d["decoded_frames"],
            "rx_fps": d["rx_fps"],
            "std_dt_ms": d["jitter"].get("std_dt_ms", 0.0),
            "p95_dt_ms": d["jitter"].get("p95_dt_ms", 0.0),
            "aud_pkts": d["audio"].get("packets", 0),
            "aud_lost": d["audio"].get("lost", 0),
            "aud_fec": d["audio"].get("fec_recovered", 0),
            "aud_plc": d["audio"].get("plc_frames", 0),
            "aud_err": d["audio"].get("decode_errors", 0),
            "aud_kbps": d["audio"].get("kbps", 0.0),
            "aud_rms_dbfs": d["audio"].get("rms_dbfs", -60.0),
            "aud_peak_dbfs": d["audio"].get("peak_dbfs", -60.0),
        })

    elapsed = time.monotonic() - t0
    stop_pcm = True
    pt.join(timeout=1.5)

    end_d = samples[-1]
    frames_win = end_d["decoded_frames"] - t_start_data["decoded_frames"]
    drops_win = end_d["lock_drops"] - t_start_data["rf"].get("lock_drops", 0)
    aud_pkts_win = end_d["aud_pkts"] - t_start_data["audio"].get("packets", 0)
    aud_lost_win = end_d["aud_lost"] - t_start_data["audio"].get("lost", 0)
    aud_fec_win = end_d["aud_fec"] - t_start_data["audio"].get("fec_recovered", 0)
    aud_plc_win = end_d["aud_plc"] - t_start_data["audio"].get("plc_frames", 0)
    aud_err_win = end_d["aud_err"] - t_start_data["audio"].get("decode_errors", 0)
    mers = [x["mer_db"] for x in samples]
    vbers = [x["vber"] for x in samples]
    akbps = [x["aud_kbps"] for x in samples]

    summary = {
        "test": f"stage3_step_3_1_3_ota_915mhz_opus_{args.seconds}s",
        "window_s": round(elapsed, 3),
        "first_lock_ms": t_start_data["rf"].get("first_lock_ms"),
        "resolution": f"{t_start_data['width']}x{t_start_data['height']}",
        "video_frames_in_window": frames_win,
        "video_avg_fps": round(frames_win / elapsed, 2),
        "lock_drops_in_window": drops_win,
        "mer_mean_db": round(statistics.mean(mers), 2),
        "mer_min_db": round(min(mers), 2),
        "mer_max_db": round(max(mers), 2),
        "vber_max": max(vbers),
        "std_dt_ms_final": end_d["std_dt_ms"],
        "p95_dt_ms_final": end_d["p95_dt_ms"],
        "audio_pkts_in_window": aud_pkts_win,
        "audio_pkt_rate_hz": round(aud_pkts_win / elapsed, 2),
        "audio_lost_in_window": aud_lost_win,
        "audio_fec_in_window": aud_fec_win,
        "audio_plc_in_window": aud_plc_win,
        "audio_decode_errors_in_window": aud_err_win,
        "audio_opus_kbps_mean": round(statistics.mean(akbps), 2),
        "audio_rms_dbfs_min": min(x["aud_rms_dbfs"] for x in samples),
        "audio_rms_dbfs_max": max(x["aud_rms_dbfs"] for x in samples),
        "audio_peak_dbfs_max": max(x["aud_peak_dbfs"] for x in samples),
        "http_audio_pcm_bytes": pcm_bytes,
        "http_audio_pcm_chunks": pcm_chunks,
        "http_audio_pcm_rate_Bps": round(pcm_bytes / elapsed, 1),
        "http_audio_pcm_headers": {
            k: v for k, v in pcm_headers.items()
            if k.lower().startswith(("content-", "x-audio-", "error"))
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "samples": samples}, f, indent=2)
    print("BENCH_SUMMARY=" + json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
