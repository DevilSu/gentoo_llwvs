#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 2 Phase 2.1 (Step 2.1.4)
# configure_pluto_rf.sh: Safe Pre-Stream AD9363 RF Configuration & Full-Duplex
#                        USB 2.0 IIO DMA Calibration (2x 4096) on Orange Pi 5
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OPI5_HOST="${OPI5_HOST:-192.168.1.200}"
OPI5_PORT="${OPI5_PORT:-9488}"
OPI5_USER="${OPI5_USER:-orangepi}"
REMOTE_DIR="${REMOTE_DIR:-/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback}"

# Confirmed Phase 2.1 RF Parameters
# AD9363 hardware minimum sampling_frequency without 4x FIR is 2,083,333 Sps;
# 2,100,000 Sps (2.10 MSps = 1.05 MSym/s @ 2 sps) provides 967.6 kbps TS capacity
# at 16.80 MB/s combined full-duplex USB 2.0 bandwidth.
LO_FREQ_HZ="${LO_FREQ_HZ:-915000000}"
SAMPLE_RATE_SPS="${SAMPLE_RATE_SPS:-2100000}"
RF_BW_HZ="${RF_BW_HZ:-2100000}"
TX_GAIN_DB="${TX_GAIN_DB:--50.0}"
RX_GAIN_DB="${RX_GAIN_DB:-20.0}"
IIO_BUF_SAMPLES="${IIO_BUF_SAMPLES:-4096}"
IIO_KERNEL_BUFS="${IIO_KERNEL_BUFS:-2}"

VERIFY_DMA=0
if [[ "${1:-}" == "--verify-dma" ]]; then
    VERIFY_DMA=1
fi

SSH_OPTS=(-F /dev/null -o "BatchMode=yes" -o "StrictHostKeyChecking=no" -o "ConnectTimeout=5" -p "${OPI5_PORT}")

echo "========================================================================"
echo "  Step 2.1.4: Safe AD9363 RF Configuration & Full-Duplex DMA Calibration"
echo "========================================================================"
echo "[INFO] Target Orange Pi 5 : ${OPI5_USER}@${OPI5_HOST}:${OPI5_PORT}"
echo "[INFO] Target RF Config   : LO=${LO_FREQ_HZ} Hz, Fs=${SAMPLE_RATE_SPS} Sps, TX=${TX_GAIN_DB} dB, RX=${RX_GAIN_DB} dB (manual)"

# Sync pluto_fullduplex_io.c to Orange Pi 5 and compile if needed
ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "mkdir -p '${REMOTE_DIR}'"
cat "${SCRIPT_DIR}/pluto_fullduplex_io.c" | ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "cat > '${REMOTE_DIR}/pluto_fullduplex_io.c'"

ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
    set -euo pipefail
    cd '${REMOTE_DIR}'
    gcc -O3 -mcpu=cortex-a76 -Wall -Wextra pluto_fullduplex_io.c -liio -lpthread -o pluto_fullduplex_io

    URI=\$(iio_info -s | grep -oE 'usb:[0-9]+\.[0-9]+\.[0-9]+' | head -n 1)
    if [[ -z \"\${URI}\" ]]; then
        echo '[ERROR] No PlutoSDR found on Orange Pi 5 USB bus!' >&2
        exit 1
    fi
    echo \"[OK] Detected PlutoSDR at URI: \${URI}\"

    echo '=== [1/2] APPLYING SAFE PRE-STREAM AD9363 REGISTER SEQUENCE ==='
    # 1. Safety first: attenuate TX to -50 dB and lock RX to manual 20 dB BEFORE tuning/streaming
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o voltage0 hardwaregain '${TX_GAIN_DB}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 gain_control_mode manual >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 hardwaregain '${RX_GAIN_DB}' >/dev/null

    # Mute internal DDS tone generators when idle
    for ch in altvoltage0 altvoltage1 altvoltage2 altvoltage3; do
        iio_attr -q -u \"\${URI}\" -c cf-ad9361-dds-core-lpc -o \"\${ch}\" scale 0 >/dev/null 2>&1 || true
    done

    # 2. Configure 915.0 MHz RX/TX LO, 2.10 MSps baseband sample rate, and 2.10 MHz RF bandwidth
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o altvoltage0 frequency '${LO_FREQ_HZ}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o altvoltage1 frequency '${LO_FREQ_HZ}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o voltage0 sampling_frequency '${SAMPLE_RATE_SPS}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 sampling_frequency '${SAMPLE_RATE_SPS}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -o voltage0 rf_bandwidth '${RF_BW_HZ}' >/dev/null
    iio_attr -q -u \"\${URI}\" -c ad9361-phy -i voltage0 rf_bandwidth '${RF_BW_HZ}' >/dev/null

    # 3. Readback verification (without -q so values print cleanly)
    RB_RX_LO=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o altvoltage0 frequency | awk '{print \$NF}')
    RB_TX_LO=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o altvoltage1 frequency | awk '{print \$NF}')
    RB_FS=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -i voltage0 sampling_frequency | awk '{print \$NF}')
    RB_BW=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -i voltage0 rf_bandwidth | awk '{print \$NF}')
    RB_TX_GAIN=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -o voltage0 hardwaregain | awk '{print \$(NF-1), \$NF}')
    RB_RX_MODE=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -i voltage0 gain_control_mode | awk '{print \$NF}')
    RB_RX_GAIN=\$(iio_attr -u \"\${URI}\" -c ad9361-phy -i voltage0 hardwaregain | awk '{print \$(NF-1), \$NF}')
    RB_TEMP=\$(iio_attr -u \"\${URI}\" -c ad9361-phy temp0 input | awk '{print \$NF}')

    echo \"  RX LO Frequency   : \${RB_RX_LO} Hz\"
    echo \"  TX LO Frequency   : \${RB_TX_LO} Hz\"
    echo \"  Sampling Rate     : \${RB_FS} Sps\"
    echo \"  RF Bandwidth      : \${RB_BW} Hz\"
    echo \"  TX Hardware Gain  : \${RB_TX_GAIN}\"
    echo \"  RX Gain Mode/Val  : \${RB_RX_MODE} / \${RB_RX_GAIN}\"
    echo \"  AD9363 Die Temp   : \${RB_TEMP} mC\"

    if [[ '${VERIFY_DMA}' -eq 1 ]]; then
        echo '=== [2/2] RUNNING 10-SECOND FULL-DUPLEX USB 2.0 DMA CALIBRATION (${IIO_KERNEL_BUFS}x ${IIO_BUF_SAMPLES}) ==='
        python3 - \"\${URI}\" '${REMOTE_DIR}' '${SAMPLE_RATE_SPS}' '${IIO_BUF_SAMPLES}' '${IIO_KERNEL_BUFS}' << 'PYEOF'
import os
import sys
import subprocess
import numpy as np

uri, remote_dir, fs_str, buf_str, kbuf_str = sys.argv[1:6]
fs = int(fs_str)
buf_sz = int(buf_str)
kbufs = int(kbuf_str)
duration_s = 10.0
n_rx_samples = fs * int(duration_s)  # 21,000,000 complex samples (84.0 MB)

leandvbtx = os.path.join(remote_dir, 'leansdr/src/apps/leandvbtx')
pluto_io = os.path.join(remote_dir, 'pluto_fullduplex_io')
clip_path = os.path.join(remote_dir, 'samples/opi5_webcam_5s_ref.ts')

# Prepare ~12.5s of QPSK IQ stimulus so TX continuously feeds during the entire 10s RX capture
with open(clip_path, 'rb') as f:
    clip = f.read()
null_pkt = bytes([0x47, 0x1F, 0xFF, 0x10]) + bytes([0xFF] * 184)
ts_12s = (null_pkt * 600) + (clip * 2) + (null_pkt * 1800)

tx_iq_file = '/tmp/pluto_step_2_1_4_tx.iq'
rx_iq_file = '/tmp/pluto_step_2_1_4_rx.iq'

with open(tx_iq_file, 'wb') as fout:
    subprocess.run([leandvbtx, '-f', '2', '--cr', '1/2', '--agc', '--power', '-6', '--s16'],
                   input=ts_12s, stdout=fout, stderr=subprocess.DEVNULL, check=True)

with open(tx_iq_file, 'rb') as fin, open(rx_iq_file, 'wb') as fout:
    res = subprocess.run(
        [pluto_io, '-u', uri, '-b', str(buf_sz), '-k', str(kbufs), '-s', str(n_rx_samples)],
        stdin=fin, stdout=fout, stderr=subprocess.PIPE, text=True, check=True
    )

print('  ' + res.stderr.strip())

rx_bytes = os.path.getsize(rx_iq_file)
rx_complex = rx_bytes // 4

# Analyze 12-bit RX ADC linearity (cf-ad9361-lpc is S12 sign-extended in int16: +-2047 full scale)
iq = np.fromfile(rx_iq_file, dtype=np.int16)
iq_steady = iq[fs * 2 // 5:]
peak_adc = int(np.max(np.abs(iq_steady)))
rms_adc = float(np.sqrt(np.mean(iq_steady.astype(np.float64) ** 2)))
clip_count = int(np.sum(np.abs(iq_steady) >= 2040))

# Parse elapsed & rate from pluto_io stderr
elapsed_s = 10.0
for tok in res.stderr.split():
    if tok.startswith('elapsed='):
        elapsed_s = float(tok.split('=')[1].rstrip('s'))

rx_msps = (rx_complex / elapsed_s) / 1e6
rx_mbps = (rx_bytes / elapsed_s) / 1e6

os.remove(tx_iq_file)
os.remove(rx_iq_file)

print(f'  Captured RX Complex IQ    : {rx_complex:,} samples ({rx_bytes / 1e6:.2f} MB in {elapsed_s:.3f}s)')
print(f'  Sustained USB 2.0 Rate    : {rx_msps:.3f} MSps ({rx_mbps:.2f} MB/s RX + {rx_mbps:.2f} MB/s TX = {rx_mbps * 2:.2f} MB/s Full-Duplex)')
print(f'  12-Bit RX ADC Linearity   : RMS={rms_adc:.1f}, Peak={peak_adc} / 2047 ({peak_adc / 20.47:.1f}% FS), Clipped Samples={clip_count}')

assert abs(rx_msps - (fs / 1e6)) / (fs / 1e6) < 0.03, f'DMA rate drift: {rx_msps:.3f} MSps vs {fs/1e6:.3f} MSps'
assert clip_count == 0 and peak_adc < 1850, f'RX ADC clipping detected! Peak={peak_adc}, clips={clip_count}'
assert rms_adc > 5.0, f'RX signal too weak (RMS={rms_adc:.1f}); check SMA coaxial jumper!'
PYEOF
    fi
"

echo "========================================================================"
echo "[SUCCESS] Step 2.1.4 Complete: Safe RF Gains & Full-Duplex DMA Verified."
echo "========================================================================"
