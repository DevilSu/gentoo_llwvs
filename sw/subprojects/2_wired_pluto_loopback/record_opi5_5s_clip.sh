#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 2 Phase 2.1 (Step 2.1.2)
# record_opi5_5s_clip.sh: Verify USB UVC Webcam (/dev/video0) on Orange Pi 5 &
#                         Record 5.0-Second (150-Frame) MPP H.264 Reference Clip
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"

OPI5_HOST="${OPI5_HOST:-192.168.1.200}"
OPI5_PORT="${OPI5_PORT:-9488}"
OPI5_USER="${OPI5_USER:-orangepi}"
REMOTE_DIR="${REMOTE_DIR:-/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback}"

LOCAL_SAMPLES_DIR="${SCRIPT_DIR}/samples"
LOCAL_HW_DIR="${REPO_ROOT}/hw/subprojects/2_wired_pluto_loopback"

WIDTH="${WIDTH:-1280}"
HEIGHT="${HEIGHT:-720}"
FPS="${FPS:-30}"
BPS="${BPS:-750000}"
BPS_MAX="${BPS_MAX:-800000}"
QP_INIT="${QP_INIT:-32}"
QP_MIN="${QP_MIN:-22}"
QP_MAX="${QP_MAX:-48}"
CLIP_NAME="${CLIP_NAME:-opi5_webcam_5s_ref.ts}"
FRAME_JPG="${FRAME_JPG:-${LOCAL_HW_DIR}/opi5_webcam_5s_frame.jpg}"

if [[ "${1:-}" == "--1080p30" ]]; then
    WIDTH=1920
    HEIGHT=1080
    FPS=30
    BPS=2050000
    BPS_MAX=2200000
    QP_INIT=30
    QP_MIN=20
    QP_MAX=46
    CLIP_NAME="opi5_webcam_1080p30_5s_ref.ts"
    FRAME_JPG="${LOCAL_HW_DIR}/opi5_webcam_1080p30_5s_frame.jpg"
fi

SSH_OPTS=(-F /dev/null -o "BatchMode=yes" -o "StrictHostKeyChecking=no" -o "ConnectTimeout=5" -p "${OPI5_PORT}")

mkdir -p "${LOCAL_SAMPLES_DIR}" "${LOCAL_HW_DIR}"

echo "========================================================================"
echo "  Step 2.1.2: Orange Pi 5 Webcam Check & 5-Second Reference Recording   "
echo "========================================================================"
echo "[INFO] Target Orange Pi 5: ${OPI5_USER}@${OPI5_HOST}:${OPI5_PORT}"

# 1. Verify USB Coexistence (Webcam + PlutoSDR + Wi-Fi NIC) & Record 5s Clip on OPi5
ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
    set -euo pipefail
    mkdir -p '${REMOTE_DIR}/samples'

    echo '=== [1/3] USB BUS COEXISTENCE CHECK ==='
    lsusb | grep -E '3443:980a|0456:b673|0bda:c820'
    test -e /dev/video0
    v4l2-ctl --list-devices | head -n 6
    iio_info -s | grep PlutoSDR

    echo '=== [2/3] RECORDING 5.0-SECOND (150 FRAMES @ ${WIDTH}x${HEIGHT}p${FPS}) MPP H.264 CLIP ==='
    rm -f '${REMOTE_DIR}/samples/${CLIP_NAME}'
    START_TS=\$(date +%s.%N)
    gst-launch-1.0 -e -q \
        v4l2src device=/dev/video0 num-buffers=150 ! \
        image/jpeg,width=${WIDTH},height=${HEIGHT},framerate=${FPS}/1 ! \
        mppjpegdec ! \
        mpph264enc bps=${BPS} bps-max=${BPS_MAX} qp-init=${QP_INIT} qp-min=${QP_MIN} qp-max=${QP_MAX} gop=15 rc-mode=cbr profile=baseline header-mode=each-idr ! \
        h264parse config-interval=1 ! \
        mpegtsmux alignment=7 ! \
        filesink location='${REMOTE_DIR}/samples/${CLIP_NAME}'
    END_TS=\$(date +%s.%N)
    ELAPSED=\$(python3 -c \"print(f'{float(\${END_TS}) - float(\${START_TS}):.2f}')\")
    echo \"[OK] Recorded ${CLIP_NAME} on Orange Pi 5 in \${ELAPSED}s.\"
    ls -lh '${REMOTE_DIR}/samples/${CLIP_NAME}'

    echo '=== [REMOTE FFPROBE STREAM METADATA] ==='
    ffprobe -v error -count_frames -select_streams v:0 \
        -show_entries stream=codec_name,profile,width,height,r_frame_rate,nb_read_frames \
        -show_entries format=format_name,duration,size,bit_rate \
        -of default=noprint_wrappers=1 '${REMOTE_DIR}/samples/${CLIP_NAME}' 2>/dev/null | \
        grep -E '^(codec_name|profile|width|height|r_frame_rate|nb_read_frames|format_name|duration|size|bit_rate)='
"

# 2. Fetch Recorded 5s MPEG-TS Clip to Host PC & Decode / Extract Frame Locally
echo "=== [3/3] SYNCING RECORDED CLIP TO PC HOST & DECODING VERIFICATION FRAME ==="
ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "cat '${REMOTE_DIR}/samples/${CLIP_NAME}'" > "${LOCAL_SAMPLES_DIR}/${CLIP_NAME}"

python3 - "${LOCAL_SAMPLES_DIR}/${CLIP_NAME}" "${FRAME_JPG}" <<'PYEOF'
import sys
import cv2
import numpy as np

clip_path, jpg_path = sys.argv[1], sys.argv[2]
cap = cv2.VideoCapture(clip_path)
if not cap.isOpened():
    raise RuntimeError(f"Failed to open {clip_path} on host PC")

frames = []
while True:
    ok, frame = cap.read()
    if not ok:
        break
    frames.append(frame)
cap.release()

n_frames = len(frames)
if n_frames < 140:
    raise RuntimeError(f"Expected ~150 frames, decoded only {n_frames}")

mid_frame = frames[n_frames // 2]
h, w, c = mid_frame.shape
mean_luma = float(np.mean(mid_frame))
std_luma = float(np.std(mid_frame))
cv2.imwrite(jpg_path, mid_frame)

print(f"[HOST PC DECODE] Decoded {n_frames} frames ({w}x{h}x{c}), midpoint luma mean={mean_luma:.1f}, std={std_luma:.1f}")
if std_luma < 3.0:
    raise RuntimeError("Frame appears blank/solid! Check camera lens cover.")
PYEOF

ls -lh "${LOCAL_SAMPLES_DIR}/${CLIP_NAME}" "${FRAME_JPG}"

echo "========================================================================"
echo "[SUCCESS] Step 2.1.2 Complete: 5s Reference Clip & Frame Verified."
echo "========================================================================"
