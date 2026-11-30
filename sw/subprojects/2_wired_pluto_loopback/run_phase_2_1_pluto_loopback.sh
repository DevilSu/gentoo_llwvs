#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 2 Phase 2.1 (Steps 2.1.5 & 2.1.6)
# run_phase_2_1_pluto_loopback.sh: Execute Full-Duplex 915.0 MHz PlutoSDR RF
#   Loopback on Orange Pi 5 (--mode recorded | --mode live) and Forward
#   RF-Recovered MPEG-TS + Demodulator Telemetry over Wi-Fi UDP to Linux PC
# ==============================================================================

set -euo pipefail

MODE="recorded"
DURATION="30"
PC_HOST="192.168.1.197"
VIDEO_PORT="5004"
TELEMETRY_PORT="5005"
LO_FREQ_HZ="915000000"
SAMPLE_RATE_SPS="2100000"
SYM_RATE_SPS="1050000"
TX_GAIN_DB="-50.0"
RX_GAIN_DB="30.0"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode)           MODE="$2"; shift 2 ;;
        --duration)       DURATION="$2"; shift 2 ;;
        --pc-host)        PC_HOST="$2"; shift 2 ;;
        --video-port)     VIDEO_PORT="$2"; shift 2 ;;
        --telemetry-port) TELEMETRY_PORT="$2"; shift 2 ;;
        *) echo "[ERROR] Unknown arg: $1" >&2; exit 1 ;;
    esac
done

REMOTE_DIR="/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback"
cd "${REMOTE_DIR}"

URI=$(iio_info -s | grep -oE 'usb:[0-9]+\.[0-9]+\.[0-9]+' | head -n 1)
if [[ -z "${URI}" ]]; then
    echo "[ERROR] PlutoSDR USB context not found on Orange Pi 5!" >&2
    exit 1
fi

# Clean up any prior lingering loopback processes
pkill -f '[p]luto_fullduplex_io' || true
pkill -f '[l]eandvb' || true
pkill -f '[c]br_ts_pacer.py' || true
pkill -f '[g]st-launch-1.0.*v4l2src' || true
sleep 0.2

# 1. Pre-Stream Safe AD9363 Register Configuration
iio_attr -q -u "${URI}" -c ad9361-phy -o voltage0 hardwaregain "${TX_GAIN_DB}" >/dev/null
iio_attr -q -u "${URI}" -c ad9361-phy -i voltage0 gain_control_mode manual >/dev/null
iio_attr -q -u "${URI}" -c ad9361-phy -i voltage0 hardwaregain "${RX_GAIN_DB}" >/dev/null
for ch in altvoltage0 altvoltage1 altvoltage2 altvoltage3; do
    iio_attr -q -u "${URI}" -c cf-ad9361-dds-core-lpc -o "${ch}" scale 0 >/dev/null 2>&1 || true
done
iio_attr -q -u "${URI}" -c ad9361-phy -o altvoltage0 frequency "${LO_FREQ_HZ}" >/dev/null
iio_attr -q -u "${URI}" -c ad9361-phy -o altvoltage1 frequency "${LO_FREQ_HZ}" >/dev/null
iio_attr -q -u "${URI}" -c ad9361-phy -o voltage0 sampling_frequency "${SAMPLE_RATE_SPS}" >/dev/null
iio_attr -q -u "${URI}" -c ad9361-phy -i voltage0 sampling_frequency "${SAMPLE_RATE_SPS}" >/dev/null
iio_attr -q -u "${URI}" -c ad9361-phy -o voltage0 rf_bandwidth "${SAMPLE_RATE_SPS}" >/dev/null
iio_attr -q -u "${URI}" -c ad9361-phy -i voltage0 rf_bandwidth "${SAMPLE_RATE_SPS}" >/dev/null

MAX_RX_SAMPLES=$(( SAMPLE_RATE_SPS * DURATION ))

cleanup() {
    jobs -p | xargs -r kill -TERM 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[OPI5] Starting Phase 2.1 RF Loopback: mode=${MODE}, duration=${DURATION}s, URI=${URI}, LO=${LO_FREQ_HZ}Hz, TX=${TX_GAIN_DB}dB, RX=${RX_GAIN_DB}dB"

# 2. Launch Pipeline (Recorded 5s Clip vs Real-Time Live Webcam) -> Mod -> Pluto 915MHz -> Demod -> Wi-Fi UDP
python3 - "${MODE}" "${DURATION}" "${PC_HOST}" "${VIDEO_PORT}" "${TELEMETRY_PORT}" "${URI}" "${SAMPLE_RATE_SPS}" "${SYM_RATE_SPS}" "${MAX_RX_SAMPLES}" << 'PYEOF'
import json
import os
import pty
import select
import signal
import socket
import subprocess
import sys
import threading
import time

mode, dur_s, pc_host, vport_s, tport_s, uri, fs_s, sr_s, max_samp_s = sys.argv[1:10]
duration = float(dur_s)
vport = int(vport_s)
tport = int(tport_s)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
stop_evt = threading.Event()

gst_proc = None
if mode == "recorded":
    pacer_cmd = [
        "python3", "cbr_ts_pacer.py",
        "--file", "samples/opi5_webcam_5s_ref.ts",
        "--clip-duration", "5.009322",
        "--duration", str(duration + 2.0),
    ]
    pacer_proc = subprocess.Popen(pacer_cmd, stdout=subprocess.PIPE)
elif mode == "live":
    gst_cmd = [
        "gst-launch-1.0", "-q",
        "v4l2src", "device=/dev/video0", "!",
        "image/jpeg,width=1280,height=720,framerate=30/1", "!",
        "mppjpegdec", "!",
        "mpph264enc", "bps=750000", "bps-max=800000", "qp-init=32", "qp-min=22", "qp-max=48",
        "gop=15", "rc-mode=cbr", "profile=baseline", "header-mode=each-idr", "!",
        "h264parse", "config-interval=1", "!",
        "mpegtsmux", "alignment=7", "!",
        "fdsink", "sync=false",
    ]
    gst_proc = subprocess.Popen(gst_cmd, stdout=subprocess.PIPE)
    pacer_cmd = [
        "python3", "cbr_ts_pacer.py",
        "--stdin",
        "--duration", str(duration + 2.0),
    ]
    pacer_proc = subprocess.Popen(pacer_cmd, stdin=gst_proc.stdout, stdout=subprocess.PIPE)
else:
    raise RuntimeError(f"Unsupported mode: {mode}")

mod_proc = subprocess.Popen(
    ["./leansdr/src/apps/leandvbtx", "-f", "2", "--cr", "1/2", "--agc", "--power", "-6", "--s16"],
    stdin=pacer_proc.stdout,
    stdout=subprocess.PIPE,
    stderr=subprocess.DEVNULL,
)

pluto_proc = subprocess.Popen(
    ["./pluto_fullduplex_io", "-u", uri, "-b", "16384", "-k", "4", "-s", max_samp_s],
    stdin=mod_proc.stdout,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)

# Use a pseudo-terminal (PTY) for fd 2 so glibc fdopen(2, "w") inside leandvb flushes line-by-line immediately
info_master_fd, info_slave_fd = pty.openpty()

demod_proc = subprocess.Popen(
    [
        "./leansdr/src/apps/leandvb",
        "--s16", "-f", fs_s, "--sr", sr_s, "--cr", "1/2",
        "--anf", "0", "--sampler", "rrc", "--fd-info", "2",
    ],
    stdin=pluto_proc.stdout,
    stdout=subprocess.PIPE,
    stderr=info_slave_fd,
)
os.close(info_slave_fd)

# Close parent pipe copies so EOF propagates cleanly
if gst_proc and gst_proc.stdout:
    gst_proc.stdout.close()
if pacer_proc.stdout:
    pacer_proc.stdout.close()
if mod_proc.stdout:
    mod_proc.stdout.close()
if pluto_proc.stdout:
    pluto_proc.stdout.close()

state = {
    "mode": mode,
    "lock": 0,
    "mer_db": 0.0,
    "vber": 0.0,
    "cfo_hz": 0.0,
    "ts_bytes_forwarded": 0,
    "opi5_load": 0.0,
    "opi5_temp_c": 0.0,
    "pluto_io_summary": "",
}


def forward_video():
    pkt_chunk = 188 * 7  # 1316 bytes MTU-safe UDP MPEG-TS payload
    buf = bytearray()
    out_fd = demod_proc.stdout.fileno()
    while not stop_evt.is_set():
        r, _, _ = select.select([out_fd], [], [], 0.2)
        if not r:
            continue
        data = os.read(out_fd, 4096)
        if not data:
            break
        buf.extend(data)
        while len(buf) >= pkt_chunk:
            sock.sendto(buf[:pkt_chunk], (pc_host, vport))
            del buf[:pkt_chunk]
            state["ts_bytes_forwarded"] += pkt_chunk
    if buf:
        sock.sendto(buf, (pc_host, vport))
        state["ts_bytes_forwarded"] += len(buf)


def forward_telemetry():
    last_sys = 0.0
    line_buf = b""
    while not stop_evt.is_set():
        r, _, _ = select.select([info_master_fd], [], [], 0.25)
        if not r:
            continue
        try:
            chunk = os.read(info_master_fd, 1024)
        except OSError:
            break
        if not chunk:
            break
        line_buf += chunk
        while b"\n" in line_buf:
            raw_line, line_buf = line_buf.split(b"\n", 1)
            line = raw_line.decode("utf-8", errors="replace").strip()
            parts = line.split()
            if len(parts) >= 2:
                key, val = parts[0], parts[1]
                try:
                    if key == "LOCK":
                        state["lock"] = int(val)
                    elif key == "MER":
                        state["mer_db"] = round(float(val), 2)
                    elif key == "VBER":
                        state["vber"] = float(val)
                    elif key == "FREQ":
                        state["cfo_hz"] = round(float(val), 1)
                except ValueError:
                    pass

        now = time.monotonic()
        if now - last_sys >= 0.5:
            last_sys = now
            try:
                state["opi5_load"] = round(os.getloadavg()[0], 2)
                with open("/sys/class/thermal/thermal_zone0/temp") as tf:
                    state["opi5_temp_c"] = round(int(tf.read().strip()) / 1000.0, 1)
            except Exception:
                pass
            payload = json.dumps(state).encode("utf-8")
            sock.sendto(payload, (pc_host, tport))


t_vid = threading.Thread(target=forward_video, daemon=True)
t_tel = threading.Thread(target=forward_telemetry, daemon=True)
t_vid.start()
t_tel.start()

pluto_stderr = pluto_proc.stderr.read().decode("utf-8", errors="replace").strip()
state["pluto_io_summary"] = pluto_stderr
pluto_proc.wait()

stop_evt.set()
for p in (gst_proc, pacer_proc, mod_proc, demod_proc):
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.kill()

t_vid.join(timeout=1.0)
t_tel.join(timeout=1.0)
os.close(info_master_fd)
try:
    t_out = subprocess.check_output(["iio_attr", "-u", uri, "-c", "ad9361-phy", "temp0", "input"], text=True).strip()
    state["ad9363_temp_c"] = round(int(t_out.split()[-1]) / 1000.0, 1)
except Exception:
    state["ad9363_temp_c"] = None
sock.sendto(json.dumps(state).encode("utf-8"), (pc_host, tport))
print("[OPI5 SUMMARY]", json.dumps(state))
PYEOF
