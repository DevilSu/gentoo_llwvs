#!/usr/bin/env python3
"""Step 2.2.2: Zero-Calibration Blind Carrier Lock Verification Across Two 40 MHz Crystals.

Streams a 2.00 MSym/s (4.00 MSps) whitened DVB-S QPSK CR 3/4 MPEG-TS stream from
Orange Pi 5 PlutoSDR #1 across the 915.0 MHz SMA coaxial jumper into Linux PC
PlutoSDR #2 and verifies < 1.0 s plug-and-play blind Costas lock (+-250 kHz pull-in,
ZERO --tune pre-calibration) with VBER = 0 and 0 sequence drops.
"""
import argparse
import json
import os
import pty
import re
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]
HW_OUT_DIR = REPO_ROOT / "hw" / "subprojects" / "2_wired_pluto_loopback"

OPI5_HOST = os.environ.get("OPI5_HOST", "192.168.1.200")
OPI5_PORT = os.environ.get("OPI5_PORT", "9488")
OPI5_USER = os.environ.get("OPI5_USER", "orangepi")
REMOTE_DIR = "/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback"

SSH_BASE = [
    "ssh", "-F", "/dev/null", "-o", "BatchMode=yes",
    "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=5",
    "-p", OPI5_PORT, f"{OPI5_USER}@{OPI5_HOST}",
]


def discover_usb_uri(remote: bool = False) -> str:
    cmd = ["iio_info", "-s"]
    if remote:
        res = subprocess.run(SSH_BASE + ["iio_info -s"], capture_output=True, text=True, check=True)
    else:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    m = re.search(r"usb:\d+\.\d+\.\d+", res.stdout + res.stderr)
    if not m:
        raise RuntimeError(f"No PlutoSDR USB URI found ({'remote' if remote else 'local'})!")
    return m.group(0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=15.0, help="RX test duration in seconds")
    args = parser.parse_args()

    fs = 4_000_000
    sr = 2_000_000
    lo_hz = 915_000_000.0
    n_rx_samples = int(fs * args.duration)

    print("========================================================================")
    print("  Step 2.2.2: Zero-Calibration Blind Carrier Lock Across Dual 40 MHz TCXOs")
    print("========================================================================")

    # 1. Configure safe RF parameters on both radios (4.00 MSps, 915.0 MHz, -50 dB TX, 25 dB RX)
    subprocess.run([str(SCRIPT_DIR / "configure_dual_pluto_rf.sh")], check=True)

    # Sync updated cbr_ts_pacer.py to Orange Pi 5
    with open(SCRIPT_DIR / "cbr_ts_pacer.py", "rb") as f:
        subprocess.run(SSH_BASE + [f"cat > '{REMOTE_DIR}/cbr_ts_pacer.py' && chmod +x '{REMOTE_DIR}/cbr_ts_pacer.py'"],
                       input=f.read(), check=True)

    pc_uri = discover_usb_uri(remote=False)
    opi5_uri = discover_usb_uri(remote=True)
    print(f"[INFO] Discovered Endpoints : OPi5 TX = {opi5_uri} -> 915.0 MHz Coax -> PC RX = {pc_uri}")

    # Ensure no lingering remote TX processes
    subprocess.run(SSH_BASE + ["pkill -f '[p]luto_fullduplex_io' || true; pkill -f '[l]eandvbtx' || true"], check=False)

    # 2. Launch continuous whitened 2.00 MSym/s QPSK CR 3/4 TX on Orange Pi 5 (pinned to Cortex-A76 cores 4-7)
    tx_duration = args.duration + 4.0
    remote_tx_cmd = (
        f"cd '{REMOTE_DIR}' && "
        f"taskset -c 4-7 python3 cbr_ts_pacer.py --null-only --duration {tx_duration:.1f} --pipe-bytes 65536 | "
        f"taskset -c 4-7 ./leansdr/src/apps/leandvbtx -f 2 --cr 3/4 --rrc-rej 12 --agc --power -6 --s16 | "
        f"taskset -c 4-7 ./pluto_fullduplex_io -m tx -u '{opi5_uri}' -b 32768 -k 4 -p 262144"
    )
    tx_proc = subprocess.Popen(SSH_BASE + [remote_tx_cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(0.6)  # Allow TX carrier to settle on coax

    # 3. Launch ZERO-CALIBRATION BLIND RX on Linux PC (NO --tune argument!)
    pluto_rx_cmd = [
        "/tmp/pluto_fullduplex_io",
        "-m", "rx", "-u", pc_uri, "-b", "16384", "-k", "3",
        "-s", str(n_rx_samples), "-p", "131072",
    ]
    leandvb_cmd = [
        "/tmp/leandvb",
        "--s16", "-f", str(fs), "--sr", str(sr), "--cr", "3/4",
        "--anf", "0", "--sampler", "rrc", "--rrc-rej", "15", "--buf-factor", "4",
        "--fd-info", "2",
    ]

    print(f"[INFO] Starting {args.duration:.1f}s blind RX capture & demodulation (NO --tune hint)...")
    master_fd, slave_fd = pty.openpty()
    t_rx_start = time.monotonic()

    rx_io_proc = subprocess.Popen(pluto_rx_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    demod_proc = subprocess.Popen(
        leandvb_cmd,
        stdin=rx_io_proc.stdout,
        stdout=subprocess.PIPE,
        stderr=slave_fd,
        close_fds=True,
    )
    os.close(slave_fd)
    if rx_io_proc.stdout:
        rx_io_proc.stdout.close()

    # Thread A: Parse real-time line-buffered leandvb PTY telemetry
    lock_state = 0
    first_lock_latency_ms = None
    lock_drops = 0
    had_locked = False
    cfo_samples = []
    mer_samples = []
    vber_steady_samples = []

    lock_events = []

    def _read_pty():
        nonlocal lock_state, first_lock_latency_ms, lock_drops, had_locked
        buf = b""
        while True:
            try:
                chunk = os.read(master_fd, 1024)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line_b, buf = buf.split(b"\n", 1)
                    line = line_b.decode("utf-8", errors="replace").strip()
                    now_s = time.monotonic() - t_rx_start
                    if line.startswith("LOCK "):
                        val = int(line.split()[1])
                        lock_events.append((round(now_s, 3), val))
                        if val == 1 and first_lock_latency_ms is None:
                            first_lock_latency_ms = now_s * 1000.0
                        if val == 1 and now_s >= 1.0:
                            had_locked = True
                        elif val == 0 and now_s >= 1.0 and lock_state == 1:
                            lock_drops += 1
                        lock_state = val
                    elif line.startswith("FREQ ") and lock_state == 1:
                        cfo_samples.append(float(line.split()[1]))
                    elif line.startswith("MER ") and lock_state == 1:
                        mer_samples.append(float(line.split()[1]))
                    elif line.startswith("VBER ") and lock_state == 1:
                        v = float(line.split()[1])
                        if now_s >= 1.5:
                            vber_steady_samples.append(v)
            except OSError:
                break

    # Thread B: Count recovered 0x47 MPEG-TS packets & verify 64-bit monotonic sequence continuity
    ts_pkts_total = 0
    seq_checked = 0
    seq_gaps = 0
    gap_events = []
    prev_seq = None

    def _read_ts():
        nonlocal ts_pkts_total, seq_checked, seq_gaps, prev_seq
        rem = bytearray()
        assert demod_proc.stdout is not None
        while True:
            data = demod_proc.stdout.read(188 * 32)
            if not data:
                break
            now_s = time.monotonic() - t_rx_start
            rem.extend(data)
            # Align to 0x47 sync byte
            while len(rem) >= 376:
                if rem[0] == 0x47 and rem[188] == 0x47:
                    pkt = rem[:188]
                    del rem[:188]
                    ts_pkts_total += 1
                    if pkt[1] == 0x1F and pkt[2] == 0xFF:
                        seq = struct.unpack_from(">Q", pkt, 4)[0]
                        if prev_seq is not None and now_s >= 1.0:
                            if seq != prev_seq + 1:
                                seq_gaps += 1
                                gap_events.append((round(now_s, 3), prev_seq, seq))
                            seq_checked += 1
                        prev_seq = seq
                else:
                    idx = rem.find(0x47, 1)
                    if idx == -1:
                        rem.clear()
                        break
                    del rem[:idx]

    th_pty = threading.Thread(target=_read_pty, daemon=True)
    th_ts = threading.Thread(target=_read_ts, daemon=True)
    th_pty.start()
    th_ts.start()

    demod_proc.wait(timeout=args.duration + 15.0)
    rx_io_stderr = rx_io_proc.communicate(timeout=5.0)[1].decode("utf-8", errors="replace").strip()
    os.close(master_fd)
    th_pty.join(timeout=2.0)
    th_ts.join(timeout=2.0)

    subprocess.run(SSH_BASE + ["pkill -f '[c]br_ts_pacer' || true; pkill -f '[p]luto_fullduplex_io' || true"], check=False)
    try:
        _, tx_err = tx_proc.communicate(timeout=5.0)
    except subprocess.TimeoutExpired:
        tx_proc.kill()
        tx_err = ""

    total_elapsed_s = time.monotonic() - t_rx_start
    mean_cfo_hz = sum(cfo_samples) / len(cfo_samples) if cfo_samples else 0.0
    min_cfo_hz = min(cfo_samples) if cfo_samples else 0.0
    max_cfo_hz = max(cfo_samples) if cfo_samples else 0.0
    cfo_ppm = (mean_cfo_hz / lo_hz) * 1e6

    mean_mer_db = sum(mer_samples) / len(mer_samples) if mer_samples else 0.0
    min_mer_db = min(mer_samples) if mer_samples else 0.0
    max_mer_db = max(mer_samples) if mer_samples else 0.0
    max_vber = max(vber_steady_samples) if vber_steady_samples else 1.0
    ts_pkt_rate = ts_pkts_total / args.duration
    ts_mbps = (ts_pkts_total * 188 * 8) / args.duration / 1e6

    print("------------------------------------------------------------------------")
    print(f"  [PC RX IIO] {rx_io_stderr.splitlines()[-1] if rx_io_stderr else 'N/A'}")
    if tx_err.strip():
        print(f"  [OPi5 TX  ] {tx_err.strip().splitlines()[-1]}")
    print(f"  LOCK State Timeline       : {lock_events}")
    print(f"  Blind Lock Acquisition    : {first_lock_latency_ms:.1f} ms (Target < 1000 ms, 0 pre-tuning)")
    print(f"  Lock Drops Over {args.duration:.0f}s       : {lock_drops}")
    print(f"  Dual-Crystal Natural CFO  : Mean = {mean_cfo_hz:+.1f} Hz ({cfo_ppm:+.2f} ppm @ 915 MHz) | Range = [{min_cfo_hz:+.0f}, {max_cfo_hz:+.0f}] Hz")
    print(f"  Blind Pull-In Headroom    : |{abs(mean_cfo_hz)/1e3:.2f} kHz| / 250.00 kHz ({abs(mean_cfo_hz)/2500.0:.1f}% of window used)")
    print(f"  Modulation Error Ratio    : Mean = {mean_mer_db:.2f} dB (Min {min_mer_db:.1f} dB, Max {max_mer_db:.1f} dB)")
    print(f"  Steady-State Max VBER     : {max_vber:.6f}")
    print(f"  Recovered 0x47 MPEG-TS    : {ts_pkts_total:,} pkts ({ts_pkt_rate:.1f} pkt/s = {ts_mbps:.3f} Mbps, Seq Checked={seq_checked:,}, Gaps={seq_gaps})")
    print("------------------------------------------------------------------------")

    HW_OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_json = HW_OUT_DIR / "step_2_2_2_blind_lock.json"
    out_json.write_text(
        json.dumps(
            {
                "step": "2.2.2",
                "duration_s": args.duration,
                "elapsed_s": round(total_elapsed_s, 3),
                "opi5_tx_uri": opi5_uri,
                "pc_rx_uri": pc_uri,
                "sample_rate_sps": fs,
                "symbol_rate_sps": sr,
                "code_rate": "3/4",
                "blind_lock_latency_ms": round(first_lock_latency_ms or -1.0, 2),
                "lock_drops": lock_drops,
                "mean_cfo_hz": round(mean_cfo_hz, 1),
                "min_cfo_hz": round(min_cfo_hz, 1),
                "max_cfo_hz": round(max_cfo_hz, 1),
                "cfo_ppm_at_915mhz": round(cfo_ppm, 3),
                "pull_in_limit_hz": 250000,
                "mean_mer_db": round(mean_mer_db, 2),
                "min_mer_db": round(min_mer_db, 2),
                "max_mer_db": round(max_mer_db, 2),
                "steady_state_max_vber": max_vber,
                "recovered_ts_packets": ts_pkts_total,
                "recovered_ts_mbps": round(ts_mbps, 4),
                "sequence_checked": seq_checked,
                "sequence_gaps": seq_gaps,
            },
            indent=2,
        )
        + "\n"
    )

    assert first_lock_latency_ms is not None and first_lock_latency_ms < 1000.0, f"Slow/missing blind lock: {first_lock_latency_ms}"
    assert lock_drops == 0, f"Unexpected lock drops: {lock_drops}"
    assert abs(mean_cfo_hz) < 250_000.0, f"CFO out of bounds: {mean_cfo_hz}"
    assert mean_mer_db > 20.0, f"MER below 20 dB: {mean_mer_db:.2f}"
    assert max_vber == 0.0, f"Non-zero VBER: {max_vber}"
    assert seq_gaps == 0 and seq_checked > 20000, f"TS sequence gaps={seq_gaps} (checked={seq_checked})"

    print("[SUCCESS] Step 2.2.2 PASSED: Plug-and-play blind carrier lock verified!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
