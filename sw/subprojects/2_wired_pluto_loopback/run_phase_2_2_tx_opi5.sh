#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 2 Phase 2.2 (Steps 2.2.3 - 2.2.5)
# run_phase_2_2_tx_opi5.sh: Low-Jitter Dedicated Half-Duplex 1080p30 915 MHz TX
#                           (CR 7/8 = 3.225 Mbps TS, gop=60, 4.1 ms 16384 blocks)
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="recorded"
DURATION=30
CODE_RATE="7/8"
WIDTH=1920
HEIGHT=1080
FPS=60
BPS=1700000
BPS_MAX=1900000
QP_MIN=24
QP_MAX=46
IR_ROWS=2
GOP=0
TX_KBUFS=6
TX_PIPE=65536
EXPOSURE=80
USE_LL=1
USE_ZC=1
AUDIO_DEV=""
AUDIO_BPS=32000
AUDIO_FRAME_MS=20
CLIP_PATH="${SCRIPT_DIR}/samples/opi5_webcam_1080p30_5s_ref.ts"
CLIP_DUR="5.009356"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode)      MODE="$2"; shift 2 ;;
        --duration)  DURATION="$2"; shift 2 ;;
        --cr)        CODE_RATE="$2"; shift 2 ;;
        --width)     WIDTH="$2"; shift 2 ;;
        --height)    HEIGHT="$2"; shift 2 ;;
        --fps)       FPS="$2"; shift 2 ;;
        --bps)       BPS="$2"; shift 2 ;;
        --bps-max)   BPS_MAX="$2"; shift 2 ;;
        --qp-min)    QP_MIN="$2"; shift 2 ;;
        --qp-max)    QP_MAX="$2"; shift 2 ;;
        --ir-rows)   IR_ROWS="$2"; shift 2 ;;
        --gop)       GOP="$2"; shift 2 ;;
        --tx-k)      TX_KBUFS="$2"; shift 2 ;;
        --tx-pipe)   TX_PIPE="$2"; shift 2 ;;
        --exposure)       EXPOSURE="$2"; shift 2 ;;
        --audio)          AUDIO_DEV="auto"; shift 1 ;;
        --no-audio)       AUDIO_DEV=""; shift 1 ;;
        --audio-dev)      AUDIO_DEV="$2"; shift 2 ;;
        --audio-bps)      AUDIO_BPS="$2"; shift 2 ;;
        --audio-frame-ms) AUDIO_FRAME_MS="$2"; shift 2 ;;
        --legacy-tx)      USE_LL=0; USE_ZC=0; shift 1 ;;
        --gst-pipe)  USE_ZC=0; shift 1 ;;
        --clip-dur)  CLIP_DUR="$2"; shift 2 ;;
        *) echo "[ERROR] Unknown arg: $1" >&2; exit 1 ;;
    esac
done

cd "${SCRIPT_DIR}"

# Fast 3ms USB URI discovery via lsusb (fallback to iio_info -s)
URI=$(lsusb | awk '/0456:b673/ {printf "usb:%d.%d.5\n", int($2), int($4)}' | head -n 1 || true)
if [[ -z "${URI}" ]]; then
    URI=$(iio_info -s | grep -oE 'usb:[0-9]+\.[0-9]+\.[0-9]+' | head -n 1 || true)
fi
if [[ -z "${URI}" ]]; then
    echo "[ERROR] No PlutoSDR found on Orange Pi 5 USB bus!" >&2
    exit 1
fi

WIFI_IF="wlx4401bb08462e"
WIFI_TX_START=0
if [[ -r "/sys/class/net/${WIFI_IF}/statistics/tx_bytes" ]]; then
    WIFI_TX_START=$(cat "/sys/class/net/${WIFI_IF}/statistics/tx_bytes")
fi
T_START=$(date +%s.%N)

cleanup() {
    pkill -P $$ >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

if [[ "${MODE}" == "recorded" ]]; then
    if [[ ! -s "${CLIP_PATH}" ]]; then
        echo "[ERROR] Missing 1080p30 reference clip: ${CLIP_PATH}" >&2
        exit 1
    fi
    taskset -c 4-7 python3 "${SCRIPT_DIR}/cbr_ts_pacer.py" \
        --file "${CLIP_PATH}" \
        --clip-duration "${CLIP_DUR}" \
        --duration "${DURATION}" \
        --pipe-bytes 32768 | \
    taskset -c 4-7 "${SCRIPT_DIR}/leansdr/src/apps/leandvbtx" \
        -f 2 --cr "${CODE_RATE}" --rrc-rej 12 --agc --power -6 --s16 | \
    taskset -c 4-7 "${SCRIPT_DIR}/pluto_fullduplex_io" \
        -m tx -u "${URI}" -b 16384 -k 10 -p 131072 || true
elif [[ "${MODE}" == "live" ]]; then
    if [[ "${DURATION}" -gt 0 ]]; then
        NUM_BUFS_ARG="num-buffers=$(( (DURATION + 2) * FPS ))"
    else
        NUM_BUFS_ARG=""
    fi
    if [[ "${EXPOSURE}" -gt 0 ]]; then
        v4l2-ctl -d /dev/video0 -c exposure_auto=1 -c exposure_absolute="${EXPOSURE}" >/dev/null 2>&1 || true
    else
        v4l2-ctl -d /dev/video0 -c exposure_auto=3 >/dev/null 2>&1 || true
    fi
    HDR_INT=$(( FPS / 2 ))
    if [[ "${HDR_INT}" -lt 10 ]]; then HDR_INT=10; fi
    if [[ "${GOP}" -le 0 ]]; then
        VSTRIDE=$(( (HEIGHT + 15) / 16 * 16 ))
        STRIP=$(( IR_ROWS * 16 ))
        GOP=$(( (VSTRIDE + STRIP - 1) / STRIP + 1 ))
    fi
    # Step 2.2.6 / 2.3.3: Direct zero-copy V4L2 -> RK3588 MPP MJPEG DEC -> VEPU580 GDR H.264 ENC
    # + zero-buffer leandvbtx_ll (3 lean C binaries, zero GStreamer, zero Python, zero NV12 copy!).
    if [[ "${USE_LL}" -eq 1 && "${USE_ZC}" -eq 1 && -x "${SCRIPT_DIR}/leansdr/src/apps/leandvbtx_ll" ]]; then
        MAX_FRMS_ARG=""
        if [[ "${DURATION}" -gt 0 ]]; then
            MAX_FRMS_ARG="--frames $(( (DURATION + 2) * FPS ))"
        fi
        AUDIO_ARGS=()
        if [[ -n "${AUDIO_DEV}" && "${AUDIO_DEV}" != "none" ]]; then
            AUDIO_ARGS=(--audio-dev "${AUDIO_DEV}" --audio-bps "${AUDIO_BPS}" --audio-frame-ms "${AUDIO_FRAME_MS}")
        fi
        taskset -c 5 "${SCRIPT_DIR}/opi5_mpp_ir_enc" \
            --v4l2 /dev/video0 --v4l2-bufs 2 ${MAX_FRMS_ARG} \
            --width "${WIDTH}" --height "${HEIGHT}" \
            --fps "${FPS}" --bps "${BPS}" --bps-max "${BPS_MAX}" \
            --qp-min "${QP_MIN}" --qp-max "${QP_MAX}" \
            --gop "${GOP}" --ir-rows "${IR_ROWS}" --hdr-interval "${HDR_INT}" --roi-mode 0 \
            "${AUDIO_ARGS[@]}" 2>/tmp/opi5_enc.log | \
        taskset -c 6 "${SCRIPT_DIR}/leansdr/src/apps/leandvbtx_ll" \
            -f 2 --cr "${CODE_RATE}" --rrc-rej 12 --power -6 --s16 \
            --fill --duration "${DURATION}" | \
        taskset -c 7 "${SCRIPT_DIR}/pluto_fullduplex_io" \
            -m tx -u "${URI}" -b 16384 -k "${TX_KBUFS}" -p "${TX_PIPE}" || true
    elif [[ "${USE_LL}" -eq 1 && -x "${SCRIPT_DIR}/leansdr/src/apps/leandvbtx_ll" ]]; then
        (taskset -c 4 gst-launch-1.0 -q \
            v4l2src device=/dev/video0 ${NUM_BUFS_ARG} ! \
            image/jpeg,width=1920,height=1080,framerate=${FPS}/1 ! \
            mppjpegdec ! \
            video/x-raw,format=NV12,width=1920,height=1080 ! \
            fdsink fd=3 sync=false 3>&1 1>/dev/null 2>/dev/null) | \
        taskset -c 5 "${SCRIPT_DIR}/opi5_mpp_ir_enc" \
            --fps "${FPS}" --bps "${BPS}" --bps-max "${BPS_MAX}" --qp-min 26 --qp-max 48 \
            --gop 35 --ir-rows 2 --hdr-interval "${HDR_INT}" --roi-mode 0 2>/dev/null | \
        taskset -c 6 "${SCRIPT_DIR}/leansdr/src/apps/leandvbtx_ll" \
            -f 2 --cr "${CODE_RATE}" --rrc-rej 12 --power -6 --s16 \
            --fill --duration "${DURATION}" | \
        taskset -c 7 "${SCRIPT_DIR}/pluto_fullduplex_io" \
            -m tx -u "${URI}" -b 16384 -k "${TX_KBUFS}" -p "${TX_PIPE}" || true
    else
        (gst-launch-1.0 -q \
            v4l2src device=/dev/video0 ${NUM_BUFS_ARG} ! \
            image/jpeg,width=1920,height=1080,framerate=${FPS}/1 ! \
            mppjpegdec ! \
            video/x-raw,format=NV12,width=1920,height=1080 ! \
            fdsink fd=3 sync=false 3>&1 1>/dev/null 2>/dev/null) | \
        taskset -c 4-7 "${SCRIPT_DIR}/opi5_mpp_ir_enc" \
            --fps "${FPS}" --bps "${BPS}" --bps-max "${BPS_MAX}" --qp-min 26 --qp-max 48 \
            --gop 35 --ir-rows 2 --hdr-interval "${HDR_INT}" --roi-mode 0 2>/dev/null | \
        taskset -c 4-7 python3 "${SCRIPT_DIR}/cbr_ts_pacer.py" \
            --stdin \
            --duration "${DURATION}" \
            --max-buf-pkts 256 \
            --pipe-bytes 8192 | \
        taskset -c 4-7 "${SCRIPT_DIR}/leansdr/src/apps/leandvbtx" \
            -f 2 --cr "${CODE_RATE}" --rrc-rej 12 --agc --power -6 --s16 | \
        taskset -c 4-7 "${SCRIPT_DIR}/pluto_fullduplex_io" \
            -m tx -u "${URI}" -b 16384 -k 12 -p 131072 || true
    fi
elif [[ "${MODE}" == "motion" ]]; then
    if [[ "${DURATION}" -gt 0 ]]; then
        NUM_BUFS_ARG="num-buffers=$(( (DURATION + 2) * 30 ))"
    else
        NUM_BUFS_ARG=""
    fi
    gst-launch-1.0 -q \
        videotestsrc is-live=true pattern=ball ${NUM_BUFS_ARG} ! \
        video/x-raw,format=I420,width=1280,height=720,framerate=30/1 ! \
        clockoverlay valignment=top halignment=left time-format="%Y-%m-%d %H:%M:%S" \
                     font-desc="Monospace Bold 30" shaded-background=true ! \
        timeoverlay valignment=center halignment=center \
                    font-desc="Monospace Bold 54" shaded-background=true ! \
        x264enc threads=4 sliced-threads=true tune=zerolatency speed-preset=ultrafast \
                bitrate=1850 key-int-max=45 vbv-buf-capacity=100 ! \
        h264parse config-interval=1 ! \
        mpegtsmux alignment=1 ! \
        fdsink fd=1 sync=false 2>/dev/null | \
    taskset -c 4-7 python3 "${SCRIPT_DIR}/cbr_ts_pacer.py" \
        --stdin \
        --duration "${DURATION}" \
        --max-buf-pkts 256 \
        --pipe-bytes 8192 | \
    taskset -c 4-7 "${SCRIPT_DIR}/leansdr/src/apps/leandvbtx" \
        -f 2 --cr "${CODE_RATE}" --rrc-rej 12 --agc --power -6 --s16 | \
    taskset -c 4-7 "${SCRIPT_DIR}/pluto_fullduplex_io" \
        -m tx -u "${URI}" -b 16384 -k 10 -p 131072 || true
else
    echo "[ERROR] Invalid --mode '${MODE}'" >&2
    exit 1
fi

T_END=$(date +%s.%N)
WIFI_TX_END="${WIFI_TX_START}"
if [[ -r "/sys/class/net/${WIFI_IF}/statistics/tx_bytes" ]]; then
    WIFI_TX_END=$(cat "/sys/class/net/${WIFI_IF}/statistics/tx_bytes")
fi

LOAD1=$(awk '{print $1}' /proc/loadavg)
SOC_TEMP_MC=$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0)
PLUTO_TEMP_MC=$(iio_attr -u "${URI}" -c ad9361-phy temp0 input 2>/dev/null | awk '{print $NF}' || echo 0)

python3 - "${T_START}" "${T_END}" "${WIFI_TX_START}" "${WIFI_TX_END}" "${LOAD1}" "${SOC_TEMP_MC}" "${PLUTO_TEMP_MC}" "${URI}" << 'PYEOF'
import json, sys
t0, t1, w0, w1, load1, soc_mc, pluto_mc, uri = sys.argv[1:9]
dt = max(0.001, float(t1) - float(t0))
wifi_bytes = max(0, int(w1) - int(w0))
wifi_kbps = (wifi_bytes * 8.0) / dt / 1000.0
print("OPI5_FINAL_JSON=" + json.dumps({
    "opi5_tx_uri": uri,
    "tx_elapsed_s": round(dt, 3),
    "wifi_tx_bytes_delta": wifi_bytes,
    "wifi_tx_kbps": round(wifi_kbps, 2),
    "rk3588_load1": float(load1),
    "rk3588_temp_c": round(int(soc_mc) / 1000.0, 1),
    "opi5_pluto_temp_c": round(int(pluto_mc) / 1000.0, 1),
}))
PYEOF
