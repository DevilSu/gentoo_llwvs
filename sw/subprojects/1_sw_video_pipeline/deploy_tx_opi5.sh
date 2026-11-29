#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 1: Software Video Pipeline
# deploy_tx_opi5.sh: Orange Pi 5 Deployment & Remote Control Helper
# ==============================================================================

set -euo pipefail

OPI5_HOST="${OPI5_HOST:-192.168.1.200}"
OPI5_PORT="${OPI5_PORT:-9488}"
OPI5_USER="${OPI5_USER:-orangepi}"
REMOTE_DIR="${REMOTE_DIR:-/home/orangepi/Desktop/projects/gentoo_llwvs}"
LOCAL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SSH_OPTS=(-F /dev/null -o "BatchMode=yes" -o "StrictHostKeyChecking=no" -o "ConnectTimeout=5" -p "${OPI5_PORT}")

function log_info() {
    echo -e "\033[1;34m[INFO]\033[0m $*"
}

function log_ok() {
    echo -e "\033[1;32m[OK]\033[0m $*"
}

function log_err() {
    echo -e "\033[1;31m[ERROR]\033[0m $*" >&2
}

function cmd_check() {
    log_info "Connecting to Orange Pi 5 at [${OPI5_HOST}]:${OPI5_PORT}..."
    if ! ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
        echo '=== HOST SYSTEM ==='
        whoami && hostname && uname -a
        echo '=== VIDEO DEVICES ==='
        ls -l /dev/video* 2>/dev/null || echo 'No /dev/video* nodes found'
        echo '=== VPU NODES ==='
        ls -l /dev/video-dec* /dev/video-enc* 2>/dev/null || echo 'No VPU nodes'
        echo '=== CORE TOOLS ==='
        for tool in v4l2-ctl ffmpeg gst-launch-1.0 python3; do
            which \$tool || echo \"\$tool NOT FOUND\"
        done
    "; then
        log_err "Failed to connect to Orange Pi 5."
        exit 1
    fi
    log_ok "Orange Pi 5 environment verified."
}

function cmd_sync() {
    log_info "Syncing local files to Orange Pi 5: ${REMOTE_DIR}..."
    ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "mkdir -p '${REMOTE_DIR}'"
    
    # Sync all files in local directory to remote
    tar -C "${LOCAL_DIR}" -cf - . | ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "tar -C '${REMOTE_DIR}' -xf -"
    log_ok "Synchronization complete."
}

function cmd_run() {
    if [[ $# -eq 0 ]]; then
        log_err "Usage: $0 run <remote_command>"
        exit 1
    fi
    local remote_cmd="$*"
    log_info "Executing on Orange Pi 5: ${remote_cmd}"
    ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "cd '${REMOTE_DIR}' && ${remote_cmd}"
}

function cmd_status() {
    log_info "Checking Orange Pi 5 system status..."
    ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
        echo '--- System Uptime & Load ---'
        uptime
        echo '--- Thermal Zones ---'
        cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null | awk '{printf \"%.1f °C \", \$1/1000}'
        echo ''
        echo '--- Memory ---'
        free -h
        echo '--- Active Streaming Processes ---'
        pgrep -a -f 'python.*tx_streamer' || echo 'No tx_streamer processes running.'
    "
}

function cmd_stop() {
    log_info "Stopping any active tx_streamer processes on Orange Pi 5..."
    ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
        pkill -f '[t]x_streamer' || true
        pkill -f '[g]st-launch.*udpsink' || true
    "
    log_ok "Remote streaming processes stopped."
}

function cmd_shell() {
    log_info "Opening interactive shell on Orange Pi 5..."
    ssh -p "${OPI5_PORT}" "${OPI5_USER}@${OPI5_HOST}" -t "cd '${REMOTE_DIR}'; exec bash -l"
}

function cmd_start_tx() {
    cmd_stop
    cmd_sync
    log_info "Starting tx_streamer on Orange Pi 5 with args: $*"
    ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
        cd '${REMOTE_DIR}'
        nohup python3 tx_streamer.py $* > tx_streamer.log 2>&1 &
        sleep 1
        if pgrep -f 'python.*tx_streamer' > /dev/null; then
            echo '=== tx_streamer started successfully (PID: \$(pgrep -f 'python.*tx_streamer')) ==='
            head -n 10 tx_streamer.log
        else
            echo '=== ERROR: tx_streamer failed to start ==='
            cat tx_streamer.log
            exit 1
        fi
    "
    log_ok "Transmitter running in background on Orange Pi 5."
}

function cmd_logs_tx() {
    ssh "${SSH_OPTS[@]}" "${OPI5_USER}@${OPI5_HOST}" "
        cd '${REMOTE_DIR}'
        if [[ -f tx_streamer.log ]]; then
            tail -n 25 tx_streamer.log
        else
            echo 'No tx_streamer.log found.'
        fi
    "
}

function usage() {
    echo "Usage: $0 {check|sync|run <cmd>|status|stop|shell|start-tx [args]|stop-tx|logs-tx}"
    echo ""
    echo "Commands:"
    echo "  check            Verify peer-to-peer connection and hardware nodes"
    echo "  sync             Synchronize local streamer code to remote directory"
    echo "  run <cmd>        Execute command inside remote project directory"
    echo "  status           Display thermal, CPU, memory, and stream status"
    echo "  stop / stop-tx   Terminate running transmitter processes"
    echo "  start-tx [args]  Sync and launch tx_streamer.py in background on OPi5"
    echo "  logs-tx          View latest logs from remote tx_streamer"
    echo "  shell            Open interactive terminal shell on Orange Pi 5"
    exit 1
}

case "${1:-}" in
    check)    cmd_check ;;
    sync)     cmd_sync ;;
    run)      shift; cmd_run "$@" ;;
    status)   cmd_status ;;
    stop)     cmd_stop ;;
    stop-tx)  cmd_stop ;;
    start-tx) shift; cmd_start_tx "$@" ;;
    logs-tx)  cmd_logs_tx ;;
    shell)    cmd_shell ;;
    *)        usage ;;
esac
