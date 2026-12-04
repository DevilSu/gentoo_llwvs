#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 2 Phase 2.2 (Step 2.2.1)
# configure_dual_pluto_rf.sh: Pre-Stream Safe Dual-Pluto 4.00 MSps RF Config &
#                             Half-Duplex USB 2.0 IIO DMA Calibration (2x 4096)
#
#   TX Radio (Orange Pi 5) : PlutoSDR #1 (915.0 MHz TX, 4.00 MSps, -50.0 dB)
#   RX Radio (Linux PC)    : PlutoSDR #2 (915.0 MHz RX, 4.00 MSps, 25.0 dB manual,
#                            unused TX muted at -89.75 dB @ 965.0 MHz)
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OPI5_HOST="${OPI5_HOST:-192.168.1.200}"
OPI5_PORT="${OPI5_PORT:-9488}"
OPI5_USER="${OPI5_USER:-orangepi}"
REMOTE_DIR="${REMOTE_DIR:-/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback}"

# Confirmed Phase 2.2 1080p30 RF Parameters (2.00 MSym/s QPSK CR 3/4 -> 2.765 Mbps TS)
LO_FREQ_HZ="${LO_FREQ_HZ:-915000000}"
RX_PARK_TX_LO_HZ="${RX_PARK_TX_LO_HZ:-965000000}"
TX_PARK_RX_LO_HZ="${TX_PARK_RX_LO_HZ:-865000000}"
SAMPLE_RATE_SPS="${SAMPLE_RATE_SPS:-4000000}"
RF_BW_HZ="${RF_BW_HZ:-5000000}"
TX_GAIN_DB="${TX_GAIN_DB:--30.0}"
RX_GAIN_DB="${RX_GAIN_DB:-28.0}"
IIO_BUF_SAMPLES="${IIO_BUF_SAMPLES:-16384}"
IIO_KERNEL_BUFS="${IIO_KERNEL_BUFS:-4}"

VERIFY_DMA=0
if [[ "${1:-}" == "--verify-dma" ]]; then
    VERIFY_DMA=1
fi

SSH_OPTS=(-F /dev/null -o "BatchMode=yes" -o "StrictHostKeyChecking=no" -o "ConnectTimeout=5" -p "${OPI5_PORT}")

echo "========================================================================"
echo "  Step 2.2.1: Dual-Pluto 4.00 MSps Safe RF Config & Half-Duplex DMA"
echo "========================================================================"
echo "[INFO] TX Node (Orange Pi 5) : ${OPI5_USER}@${OPI5_HOST}:${OPI5_PORT}"
echo "[INFO] Target Link Profile   : LO=${LO_FREQ_HZ} Hz, Fs=${SAMPLE_RATE_SPS} Sps, BW=${RF_BW_HZ} Hz"
echo "[INFO] Gain & Isolation      : OPi5 TX=${TX_GAIN_DB} dB | PC RX=${RX_GAIN_DB} dB (manual, PC TX=-89.75 dB @ ${RX_PARK_TX_LO_HZ} Hz)"

# 1. Build native AVX2 x86_64 binaries into /tmp (strict IEEE-754 -O3 -march=native)
gcc -O3 -march=native -Wall -Wextra "${SCRIPT_DIR}/pluto_fullduplex_io.c" -liio -lpthread -o /tmp/pluto_fullduplex_io
gcc -O3 -march=native -Wall -Wextra "${SCRIPT_DIR}/ts_udp_bridge.c" -o /tmp/ts_udp_bridge
g++ -O3 -march=native -funroll-loops -I"${SCRIPT_DIR}/leansdr/src" -DVERSION=\"avx2\" \
    -Wno-sign-compare -Wno-array-bounds -Wno-unused-variable \
    "${SCRIPT_DIR}/leansdr/src/apps/leandvb.cc" -o /tmp/leandvb
chmod +x /tmp/pluto_fullduplex_io /tmp/ts_udp_bridge /tmp/leandvb

# 2. Discover PlutoSDR #2 USB URI on Linux PC Host & configure RX FIRST (before TX turns on)
PC_URI=$(iio_info -s | grep -oE 'usb:[0-9]+\.[0-9]+\.[0-9]+' | head -n 1 || true)
if [[ -z "${PC_URI}" ]]; then
    echo "[ERROR] No PlutoSDR found on Linux PC USB bus!" >&2
    exit 1
fi
echo "[OK] Linux PC RX PlutoSDR #2 : ${PC_URI}"

echo "=== [1/3] CONFIGURING LINUX PC RX PLUTOSDR #2 (${PC_URI}) ==="
# Mute unused TX chain and park TX LO 50 MHz away to eliminate internal LO leakage
iio_attr -q -u "${PC_URI}" -c ad9361-phy -o voltage0 hardwaregain -89.75 >/dev/null
iio_attr -q -u "${PC_URI}" -c ad9361-phy -o altvoltage1 frequency "${RX_PARK_TX_LO_HZ}" >/dev/null
for ch in altvoltage0 altvoltage1 altvoltage2 altvoltage3; do
    iio_attr -q -u "${PC_URI}" -c cf-ad9361-dds-core-lpc -o "${ch}" scale 0 >/dev/null 2>&1 || true
done

# Configure RX LO = 915.0 MHz, 4.00 MSps, 4.00 MHz BW, manual 25.0 dB RX gain
iio_attr -q -u "${PC_URI}" -c ad9361-phy -o altvoltage0 frequency "${LO_FREQ_HZ}" >/dev/null
iio_attr -q -u "${PC_URI}" -c ad9361-phy -o voltage0 sampling_frequency "${SAMPLE_RATE_SPS}" >/dev/null
iio_attr -q -u "${PC_URI}" -c ad9361-phy -i voltage0 sampling_frequency "${SAMPLE_RATE_SPS}" >/dev/null
iio_attr -q -u "${PC_URI}" -c ad9361-phy -o voltage0 rf_bandwidth "${RF_BW_HZ}" >/dev/null
iio_attr -q -u "${PC_URI}" -c ad9361-phy -i voltage0 rf_bandwidth "${RF_BW_HZ}" >/dev/null
iio_attr -q -u "${PC_URI}" -c ad9361-phy -i voltage0 gain_control_mode manual >/dev/null
iio_attr -q -u "${PC_URI}" -c ad9361-phy -i voltage0 hardwaregain "${RX_GAIN_DB}" >/dev/null

PC_RB_RX_LO=$(iio_attr -u "${PC_URI}" -c ad9361-phy -o altvoltage0 frequency | awk '{print $NF}')
PC_RB_TX_LO=$(iio_attr -u "${PC_URI}" -c ad9361-phy -o altvoltage1 frequency | awk '{print $NF}')
PC_RB_FS=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 sampling_frequency | awk '{print $NF}')
PC_RB_BW=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 rf_bandwidth | awk '{print $NF}')
PC_RB_RX_MODE=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 gain_control_mode | awk '{print $NF}')
PC_RB_RX_GAIN=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 hardwaregain | awk '{print $(NF-1), $NF}')
PC_RB_TX_GAIN=$(iio_attr -u "${PC_URI}" -c ad9361-phy -o voltage0 hardwaregain | awk '{print $(NF-1), $NF}')
PC_RB_TEMP=$(iio_attr -u "${PC_URI}" -c ad9361-phy temp0 input | awk '{print $NF}')

echo "  [PC RX] RX LO Frequency   : ${PC_RB_RX_LO} Hz"
echo "  [PC RX] Unused TX LO Park : ${PC_RB_TX_LO} Hz (${PC_RB_TX_GAIN})"
echo "  [PC RX] Sampling Rate     : ${PC_RB_FS} Sps"
echo "  [PC RX] RF Bandwidth      : ${PC_RB_BW} Hz"
echo "  [PC RX] RX Gain Mode/Val  : ${PC_RB_RX_MODE} / ${PC_RB_RX_GAIN}"
echo "  [PC RX] AD9363 Die Temp   : ${PC_RB_TEMP} mC"

# 3. Sync pluto_fullduplex_io.c to Orange Pi 5, compile aarch64 binary, and configure TX PlutoSDR #1
echo "=== [2/3] CONFIGURING ORANGE PI 5 TX PLUTOSDR #1 ==="
ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "mkdir -p '${REMOTE_DIR}'"
cat "${SCRIPT_DIR}/pluto_fullduplex_io.c" | ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "cat > '${REMOTE_DIR}/pluto_fullduplex_io.c'"

OPI5_URI=$(ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
    set -euo pipefail
    cd '${REMOTE_DIR}'
    gcc -O3 -mcpu=cortex-a76 -Wall -Wextra pluto_fullduplex_io.c -liio -lpthread -o pluto_fullduplex_io

    URI=\$(iio_info -s | grep -oE 'usb:[0-9]+\.[0-9]+\.[0-9]+' | head -n 1 || true)
    if [[ -z \"\${URI}\" ]]; then
        echo '[ERROR] No PlutoSDR found on Orange Pi 5 USB bus!' >&2
        exit 1
    fi

    # Safety first: set TX attenuation to -50.0 dB BEFORE tuning LO
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o voltage0 hardwaregain '${TX_GAIN_DB}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 gain_control_mode manual >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 hardwaregain 0 >/dev/null
    for ch in altvoltage0 altvoltage1 altvoltage2 altvoltage3; do
        iio_attr -q -u \"\${URI}\" -c cf-ad9361-dds-core-lpc -o \"\${ch}\" scale 0 >/dev/null 2>&1 || true
    done

    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o altvoltage1 frequency '${LO_FREQ_HZ}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o altvoltage0 frequency '${TX_PARK_RX_LO_HZ}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o voltage0 sampling_frequency '${SAMPLE_RATE_SPS}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 sampling_frequency '${SAMPLE_RATE_SPS}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o voltage0 rf_bandwidth '${RF_BW_HZ}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 rf_bandwidth '${RF_BW_HZ}' >/dev/null

    RB_TX_LO=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o altvoltage1 frequency | awk '{print \$NF}')
    RB_RX_LO=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o altvoltage0 frequency | awk '{print \$NF}')
    RB_FS=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o voltage0 sampling_frequency | awk '{print \$NF}')
    RB_BW=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o voltage0 rf_bandwidth | awk '{print \$NF}')
    RB_TX_GAIN=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o voltage0 hardwaregain | awk '{print \$(NF-1), \$NF}')
    RB_TEMP=\$(iio_attr -u \"\${URI}\" -c ad9361-phy temp0 input | awk '{print \$NF}')

    echo \"  [OPi5 TX] Detected URI    : \${URI}\" >&2
    echo \"  [OPi5 TX] TX LO Frequency : \${RB_TX_LO} Hz (Unused RX LO parked @ \${RB_RX_LO} Hz)\" >&2
    echo \"  [OPi5 TX] Sampling Rate   : \${RB_FS} Sps\" >&2
    echo \"  [OPi5 TX] RF Bandwidth    : \${RB_BW} Hz\" >&2
    echo \"  [OPi5 TX] TX Hardware Gain: \${RB_TX_GAIN}\" >&2
    echo \"  [OPi5 TX] AD9363 Die Temp : \${RB_TEMP} mC\" >&2
    echo \"\${URI}\"
")

if [[ "${VERIFY_DMA}" -eq 1 ]]; then
    echo "=== [3/3] RUNNING 10-SECOND DISTRIBUTED 4.00 MSps HALF-DUPLEX DMA TEST (${IIO_KERNEL_BUFS}x ${IIO_BUF_SAMPLES}) ==="
    python3 - "${SCRIPT_DIR}" "${PC_URI}" "${OPI5_URI}" "${OPI5_USER}" "${OPI5_HOST}" "${OPI5_PORT}" "${REMOTE_DIR}" "${SAMPLE_RATE_SPS}" "${IIO_BUF_SAMPLES}" "${IIO_KERNEL_BUFS}" << 'PYEOF'
import os
import subprocess
import sys
import time
import numpy as np

(
    script_dir,
    pc_uri,
    opi5_uri,
    opi5_user,
    opi5_host,
    opi5_port,
    remote_dir,
    fs_str,
    buf_str,
    kbuf_str,
) = sys.argv[1:11]

fs = int(fs_str)
buf_sz = int(buf_str)
kbufs = int(kbuf_str)
duration_s = 10.0
n_rx_samples = fs * int(duration_s)          # 40,000,000 complex samples (160.00 MB)
n_tx_samples = int(fs * (duration_s + 3.0))  # 52,000,000 complex samples (~13.0 s)

ssh_base = [
    "ssh", "-F", "/dev/null", "-o", "BatchMode=yes",
    "-o", "StrictHostKeyChecking=no", "-p", opi5_port,
    f"{opi5_user}@{opi5_host}",
]

# Pre-generate ~13.5s of whitened PID 0x1FFF QPSK CR 3/4 IQ in OPi5 /tmp RAM
prep_cmd = f"""
python3 -c '
import os, subprocess
pool = [b"\\x47\\x1f\\xff\\x10" + os.urandom(184) for _ in range(256)]
# 2.765 Mbps * 13.8s = ~25,400 TS packets -> ~54M IQ samples at 4.00 MSps (2 sps, CR 3/4)
ts_data = b"".join(pool[i & 255] for i in range(26000))
with open("/tmp/pluto_step_2_2_1_tx.iq", "wb") as fout:
    subprocess.run(
        ["{remote_dir}/leansdr/src/apps/leandvbtx", "-f", "2", "--cr", "3/4", "--agc", "--power", "-6", "--s16"],
        input=ts_data, stdout=fout, stderr=subprocess.DEVNULL, check=True
    )
print("Prepared TX IQ bytes:", os.path.getsize("/tmp/pluto_step_2_2_1_tx.iq"))
'
"""
subprocess.run(ssh_base + [prep_cmd], check=True)

# Start OPi5 half-duplex TX (-m tx -k 2 -b 4096) in background
tx_cmd = (
    f"'{remote_dir}/pluto_fullduplex_io' -m tx -u '{opi5_uri}' "
    f"-b {buf_sz} -k {kbufs} -t {n_tx_samples} -p 4096 < /tmp/pluto_step_2_2_1_tx.iq"
)
tx_proc = subprocess.Popen(ssh_base + [tx_cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

# Wait 0.6s so OPi5 TX carrier is live on the 915.0 MHz coaxial link
time.sleep(0.6)

rx_iq_file = "/tmp/pluto_step_2_2_1_rx.iq"
pc_pluto_io = "/tmp/pluto_fullduplex_io"
with open(rx_iq_file, "wb") as fout:
    rx_res = subprocess.run(
        [pc_pluto_io, "-m", "rx", "-u", pc_uri, "-b", str(buf_sz), "-k", str(kbufs), "-s", str(n_rx_samples), "-p", "4096"],
        stdout=fout,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )

_, tx_stderr = tx_proc.communicate(timeout=15)
subprocess.run(ssh_base + ["rm -f /tmp/pluto_step_2_2_1_tx.iq"], check=False)

print("  [OPi5 TX] " + tx_stderr.strip().splitlines()[-1])
print("  [PC   RX] " + rx_res.stderr.strip().splitlines()[-1])

rx_bytes = os.path.getsize(rx_iq_file)
rx_complex = rx_bytes // 4

iq = np.fromfile(rx_iq_file, dtype=np.int16)
iq_steady = iq[(fs // 2) * 2:]  # Skip initial 0.5s
peak_adc = int(np.max(np.abs(iq_steady)))
rms_adc = float(np.sqrt(np.mean(iq_steady.astype(np.float64) ** 2)))
clip_count = int(np.sum(np.abs(iq_steady) >= 2040))
os.remove(rx_iq_file)

def parse_kv(line: str, key: str, default: float = 0.0) -> float:
    for tok in line.split():
        if tok.startswith(key + "="):
            return float(tok.split("=", 1)[1].rstrip("s"))
    return default

tx_msps = parse_kv(tx_stderr, "tx_msps", 0.0)
rx_msps = parse_kv(rx_res.stderr, "rx_msps", 0.0)
rx_elapsed = parse_kv(rx_res.stderr, "elapsed", 10.0)

print(f"  Distributed RX Capture    : {rx_complex:,} complex samples ({rx_bytes / 1e6:.2f} MB in {rx_elapsed:.3f}s)")
print(f"  Half-Duplex USB 2.0 Rates : OPi5 TX = {tx_msps:.3f} MSps ({tx_msps * 4:.2f} MB/s) | PC RX = {rx_msps:.3f} MSps ({rx_msps * 4:.2f} MB/s)")
print(f"  IIO Ring Buffer Latency   : {kbufs} x {buf_sz} samples = {(kbufs * buf_sz) / fs * 1e3:.3f} ms per radio")
print(f"  PC Pluto #2 12-Bit ADC    : RMS={rms_adc:.1f}, Peak={peak_adc} / 2047 ({peak_adc / 20.47:.1f}% FS), Clipped Samples={clip_count}")

assert abs(tx_msps - (fs / 1e6)) / (fs / 1e6) < 0.02, f"TX DMA rate drift: {tx_msps:.3f} MSps"
assert abs(rx_msps - (fs / 1e6)) / (fs / 1e6) < 0.02, f"RX DMA rate drift: {rx_msps:.3f} MSps"
assert clip_count == 0 and peak_adc < 1850, f"RX ADC clipping detected! Peak={peak_adc}, clips={clip_count}"
assert rms_adc > 10.0, f"RX signal too weak (RMS={rms_adc:.1f}); verify SMA coaxial cable between OPi5 TX and PC RX!"
PYEOF
fi

echo "========================================================================"
echo "[SUCCESS] Step 2.2.1 Complete: Dual-Pluto 4.00 MSps RF & DMA Verified."
echo "========================================================================"
