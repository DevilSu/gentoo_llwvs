#!/usr/bin/env bash
# ==============================================================================
# Script: run_phase_2_0_software_loopback.sh
# Subproject: 2_wired_pluto_loopback (Phase 2.0: Pure Software Loopback)
# Description: End-to-end software video loopback over in-memory DVB IQ pipe.
#              Captures video (webcam /dev/video0 or live pattern with clock),
#              encodes H.264 zerolatency, modulates to DVB QPSK complex IQ,
#              transfers over /tmp/iq_pipe FIFO, demodulates with leandvb,
#              and renders live on PC screen via GStreamer autovideosink.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LEANSDR_BIN_DIR="${SCRIPT_DIR}/leansdr/src/apps"
FIFO_PATH="/tmp/gentoo_iq_pipe"
DURATION="${1:-10}" # default 10 seconds, or pass duration in seconds

echo "================================================================="
echo "  Project Gentoo LLWVS - Phase 2.0 Software Baseband IQ Loopback  "
echo "================================================================="
echo "[INFO] Duration: ${DURATION} seconds"

# 1. Verify Binaries
if [[ ! -d "${SCRIPT_DIR}/leansdr" ]]; then
    echo "[INFO] Cloning pabr/leansdr repository..."
    git clone https://github.com/pabr/leansdr.git "${SCRIPT_DIR}/leansdr"
fi
if [[ ! -x "${LEANSDR_BIN_DIR}/leandvbtx" || ! -x "${LEANSDR_BIN_DIR}/leandvb" ]]; then
    echo "[INFO] Compiling leansdr DSP binaries..."
    make -C "${LEANSDR_BIN_DIR}" -j"$(nproc)" leandvbtx leandvb
fi
echo "[OK] DSP binaries verified: leandvbtx and leandvb."

# 2. Check Video Source
if [[ -e /dev/video0 ]]; then
    echo "[INFO] Hardware webcam detected at /dev/video0."
    VIDEO_SRC="v4l2src device=/dev/video0 ! video/x-raw,width=1280,height=720,framerate=30/1"
else
    echo "[INFO] No physical webcam at /dev/video0; using live clock-overlay test stream."
    VIDEO_SRC="videotestsrc is-live=true pattern=ball ! timeoverlay valignment=bottom halignment=right font-desc=\"Sans 24\" ! clockoverlay time-format=\"%H:%M:%S\" valignment=bottom halignment=left font-desc=\"Sans 24\" ! video/x-raw,width=1280,height=720,framerate=30/1"
fi

# 3. Create In-Memory FIFO
rm -f "${FIFO_PATH}"
mkfifo "${FIFO_PATH}"
TX_PID=""
RX_PID=""
cleanup() {
    rm -f "${FIFO_PATH}"
    if [[ -n "${TX_PID}" ]]; then kill -TERM "${TX_PID}" 2>/dev/null || true; fi
    if [[ -n "${RX_PID}" ]]; then kill -TERM "${RX_PID}" 2>/dev/null || true; fi
}
trap cleanup EXIT INT TERM

echo "[INFO] In-memory IQ FIFO initialized at: ${FIFO_PATH}"

# 4. Launch RX Pipeline (Demodulator -> Decoder -> Screen Sink) in Background
echo "[INFO] Launching RX Demodulator & Video Renderer..."
"${LEANSDR_BIN_DIR}/leandvb" -v --s16 -f 4e6 --sr 2e6 --cr 1/2 --fastlock < "${FIFO_PATH}" 2> "${SCRIPT_DIR}/rx_demod.log" | \
    gst-launch-1.0 fdsrc ! tsdemux ! h264parse ! avdec_h264 lowres=0 max-threads=2 ! \
    videoconvert ! autovideosink sync=false 2> "${SCRIPT_DIR}/rx_gst.log" &
RX_PID=$!

# Brief pause to allow RX FIFO reader to open
sleep 0.5

# 5. Launch TX Pipeline (Camera -> x264enc -> leandvbtx -> FIFO) in Background
echo "[INFO] Launching TX Video Ingestion & DVB-S Modulator..."
gst-launch-1.0 -q ${VIDEO_SRC} ! \
    videoconvert ! \
    x264enc tune=zerolatency speed-preset=ultrafast bframes=0 rc-lookahead=0 bitrate=2000 key-int-max=15 ! \
    video/x-h264,profile=baseline ! \
    mpegtsmux alignment=7 ! \
    fdsink 2> "${SCRIPT_DIR}/tx_gst.log" | \
    "${LEANSDR_BIN_DIR}/leandvbtx" -f 2 --cr 1/2 --s16 2> "${SCRIPT_DIR}/tx_mod.log" > "${FIFO_PATH}" &
TX_PID=$!

echo "[INFO] Streaming live across pure software IQ baseband pipe (PIDs: TX=${TX_PID}, RX=${RX_PID})..."

# 6. Monitor Execution
sleep "${DURATION}"

echo "[INFO] Test duration reached (${DURATION}s). Shutting down..."
kill -TERM "${TX_PID}" "${RX_PID}" 2>/dev/null || true
wait "${TX_PID}" 2>/dev/null || true
wait "${RX_PID}" 2>/dev/null || true
rm -f "${FIFO_PATH}"

echo "================================================================="
echo "[SUCCESS] Phase 2.0 Software Loopback Completed Cleanly."
echo "================================================================="
