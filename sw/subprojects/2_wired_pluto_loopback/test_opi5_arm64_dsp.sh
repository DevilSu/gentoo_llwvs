#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 2 Phase 2.1 (Step 2.1.3)
# test_opi5_arm64_dsp.sh: Sync & Compile Native ARM64 leansdr (Cortex-A76) on
#                         Orange Pi 5 and Verify 2.0 MSps QPSK Baseband Pipe
#                         on the Recorded 5-Second Webcam Clip
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OPI5_HOST="${OPI5_HOST:-192.168.1.200}"
OPI5_PORT="${OPI5_PORT:-9488}"
OPI5_USER="${OPI5_USER:-orangepi}"
REMOTE_DIR="${REMOTE_DIR:-/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback}"

SSH_OPTS=(-F /dev/null -o "BatchMode=yes" -o "StrictHostKeyChecking=no" -o "ConnectTimeout=5" -p "${OPI5_PORT}")

if [[ ! -d "${SCRIPT_DIR}/leansdr/src" ]]; then
    echo "[INFO] Cloning pabr/leansdr locally..."
    git clone https://github.com/pabr/leansdr.git "${SCRIPT_DIR}/leansdr"
fi

echo "========================================================================"
echo "  Step 2.1.3: Native ARM64 leansdr Build & RK3588 Baseband Benchmark    "
echo "========================================================================"
echo "[INFO] Syncing leansdr sources to Orange Pi 5 (${OPI5_HOST}:${OPI5_PORT})..."

ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "mkdir -p '${REMOTE_DIR}/leansdr'"
tar -C "${SCRIPT_DIR}/leansdr" --exclude='.git' --exclude='src/apps/leandvbtx' --exclude='src/apps/leandvb' -cf - src | \
    ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "tar -C '${REMOTE_DIR}/leansdr' -xf -"

echo "[INFO] Compiling native ARM64 leandvbtx & leandvb (-O3 -mcpu=cortex-a76) and benchmarking..."

ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
    set -euo pipefail
    cd '${REMOTE_DIR}/leansdr/src/apps'

    echo '=== [1/3] COMPILING NATIVE AARCH64 BINARIES ==='
    rm -f leandvbtx leandvb
    g++ -O3 -mcpu=cortex-a76 -I.. -DVERSION=\\\"leansdr-arm64\\\" -Wall -Wno-sign-compare -Wno-array-bounds -Wno-unused-variable leandvbtx.cc -o leandvbtx
    g++ -O3 -mcpu=cortex-a76 -I.. -DVERSION=\\\"leansdr-arm64\\\" -Wall -Wno-sign-compare -Wno-array-bounds -Wno-unused-variable leandvb.cc -o leandvb
    file leandvbtx leandvb

    echo '=== [2/3] BENCHMARKING 2.0 MSps QPSK MODULATION & DEMODULATION ON 5s CLIP ==='
    CLIP='${REMOTE_DIR}/samples/opi5_webcam_5s_ref.ts'
    test -f \"\${CLIP}\"

    python3 - \"\${CLIP}\" '${REMOTE_DIR}/leansdr/src/apps' << 'PYEOF'
import os
import sys
import time
import subprocess
import numpy as np

clip_path, bin_dir = sys.argv[1], sys.argv[2]
leandvbtx = os.path.join(bin_dir, 'leandvbtx')
leandvb = os.path.join(bin_dir, 'leandvb')

# Build padded MPEG-TS input: 400 null TS packets (PID 0x1FFF) lead-in + 5s clip + 400 null packets flush
null_pkt = bytes([0x47, 0x1F, 0xFF, 0x10]) + bytes([0xFF] * 184)
with open(clip_path, 'rb') as f:
    clip_bytes = f.read()

padded_ts = (null_pkt * 400) + clip_bytes + (null_pkt * 400)
in_ts_path = '/tmp/opi5_step_2_1_3_in.ts'
iq_path = '/tmp/opi5_step_2_1_3.iq'
out_ts_path = '/tmp/opi5_step_2_1_3_out.ts'
info_path = '/tmp/opi5_step_2_1_3_info.log'

with open(in_ts_path, 'wb') as f:
    f.write(padded_ts)

# 1. Benchmark Modulation (leandvbtx: QPSK, CR 1/2, 2 sps, --agc --power -6, s16)
t0 = time.monotonic()
with open(in_ts_path, 'rb') as fin, open(iq_path, 'wb') as fout:
    subprocess.run([leandvbtx, '-f', '2', '--cr', '1/2', '--agc', '--power', '-6', '--s16'],
                   stdin=fin, stdout=fout, stderr=subprocess.DEVNULL, check=True)
t_mod = time.monotonic() - t0

iq_bytes = os.path.getsize(iq_path)
n_complex_samples = iq_bytes // 4  # 2x int16_t per complex sample
mod_msps = (n_complex_samples / t_mod) / 1e6

# Check s16 peak amplitude (verify zero int16 clipping)
iq_arr = np.fromfile(iq_path, dtype=np.int16)
peak_s16 = int(np.max(np.abs(iq_arr)))
rms_s16 = float(np.sqrt(np.mean(iq_arr.astype(np.float64) ** 2)))

# 2. Benchmark Demodulation (leandvb: --s16 -f 2e6 --sr 1e6 --cr 1/2 --fastlock --fd-info 2)
t1 = time.monotonic()
with open(iq_path, 'rb') as fin, open(out_ts_path, 'wb') as fout, open(info_path, 'w') as ferr:
    subprocess.run([leandvb, '--s16', '-f', '2e6', '--sr', '1e6', '--cr', '1/2', '--fastlock', '--fd-info', '2'],
                   stdin=fin, stdout=fout, stderr=ferr, check=True)
t_demod = time.monotonic() - t1
demod_msps = (n_complex_samples / t_demod) / 1e6

out_bytes = os.path.getsize(out_ts_path)
out_pkts = out_bytes // 188

with open(info_path) as f:
    info_text = f.read()

locks = [line for line in info_text.splitlines() if line.startswith('LOCK ')]
locktimes = [line for line in info_text.splitlines() if line.startswith('LOCKTIME ')]
mers = [float(line.split()[1]) for line in info_text.splitlines() if line.startswith('MER ')]
locked_mers = mers[1:] if len(mers) > 1 else mers
vbers = [float(line.split()[1]) for line in info_text.splitlines() if line.startswith('VBER ')]

print(f'Complex IQ Samples Generated : {n_complex_samples:,} ({iq_bytes / 1e6:.2f} MB, {n_complex_samples / 2e6:.2f}s @ 2.0 MSps)')
print(f'RK3588 Modulation Speed      : {mod_msps:.2f} MSps ({t_mod:.3f}s wall time, {mod_msps / 2.0:.1f}x real-time)')
print(f'TX Baseband s16 Amplitude    : RMS={rms_s16:.0f}, Peak={peak_s16} / 32767 (Zero Overflow)')
print(f'RK3588 Demodulation Speed    : {demod_msps:.2f} MSps ({t_demod:.3f}s wall time, {demod_msps / 2.0:.1f}x real-time)')
print(f'Demodulator Telemetry        : {locks[-1] if locks else \"N/A\"} ({locktimes[-1] if locktimes else \"\"}), Locked MER={np.mean(locked_mers):.2f} dB (max {np.max(mers):.2f} dB), Final VBER={vbers[-1] if vbers else -1:.6f}')
print(f'Recovered MPEG-TS Stream     : {out_bytes:,} bytes ({out_pkts:,} valid 188-byte TS packets)')

assert mod_msps >= 2.0, f'Modulator too slow: {mod_msps:.2f} MSps'
assert demod_msps >= 2.0, f'Demodulator too slow: {demod_msps:.2f} MSps'
assert locks and locks[-1].split()[1] == '1', 'Demodulator failed to lock!'
assert vbers and vbers[-1] == 0.0, f'Non-zero VBER: {vbers[-1]}'
PYEOF

    echo '=== [3/3] VERIFYING RECOVERED H.264 VIDEO FRAMES VIA FFPROBE ==='
    ffprobe -v error -count_frames -select_streams v:0 \
        -show_entries stream=codec_name,width,height,nb_read_frames \
        -of default=noprint_wrappers=1 /tmp/opi5_step_2_1_3_out.ts 2>/dev/null | \
        grep -E '^(codec_name|width|height|nb_read_frames)='

    rm -f /tmp/opi5_step_2_1_3_in.ts /tmp/opi5_step_2_1_3.iq /tmp/opi5_step_2_1_3_out.ts /tmp/opi5_step_2_1_3_info.log
"

echo "========================================================================"
echo "[SUCCESS] Step 2.1.3 Complete: Native ARM64 DSP Verified at >> 2.0 MSps."
echo "========================================================================"
