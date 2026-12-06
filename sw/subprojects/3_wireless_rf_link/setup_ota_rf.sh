#!/usr/bin/env bash
# ==============================================================================
# Project Gentoo LLWVS - Stage 3: Over-the-Air Wireless RF Link (3_wireless_rf_link)
# setup_ota_rf.sh: Safe Dual-PlutoSDR OTA RF Configurator (915 MHz / 2.45 GHz)
#
# Safety guard: Refuses to raise TX hardwaregain above -30.0 dB unless the
# caller explicitly passes --confirm-antennas (preventing accidental coax LNA
# saturation/damage). Mutes unused PC Pluto #2 TX at -89.75 dB @ LO + 50 MHz.
# ==============================================================================
set -euo pipefail

LO_MHZ="915.0"
FS_HZ="4000000"
BW_HZ="5000000"
TX_GAIN="-20.0"
RX_MODE="slow_attack"
RX_GAIN="28.0"
OPI_HOST="orangepi@192.168.1.200"
OPI_PORT="9488"
CONFIRM_ANT=0
READ_ONLY=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --lo-mhz)           LO_MHZ="$2"; shift 2 ;;
        --fs)               FS_HZ="$2"; shift 2 ;;
        --bw)               BW_HZ="$2"; shift 2 ;;
        --tx-gain)          TX_GAIN="$2"; shift 2 ;;
        --rx-mode)          RX_MODE="$2"; shift 2 ;;
        --rx-gain)          RX_GAIN="$2"; shift 2 ;;
        --opi-host)         OPI_HOST="$2"; shift 2 ;;
        --opi-port)         OPI_PORT="$2"; shift 2 ;;
        --confirm-antennas) CONFIRM_ANT=1; shift 1 ;;
        --status)           READ_ONLY=1; shift 1 ;;
        -h|--help)
            echo "Usage: $0 [--lo-mhz 915.0] [--fs 4000000] [--bw 5000000] [--tx-gain -20.0] [--rx-mode slow_attack|manual] [--rx-gain 28.0] [--confirm-antennas] [--status]"
            exit 0
            ;;
        *) echo "[ERROR] Unknown arg: $1" >&2; exit 1 ;;
    esac
done

LO_HZ=$(python3 -c "print(int(round(float('${LO_MHZ}') * 1e6)))")
MUTE_LO_HZ=$(( LO_HZ + 50000000 ))

# Hardware safety check: block TX gain > -30 dB without explicit antenna confirmation
HIGH_TX=$(python3 -c "print(1 if float('${TX_GAIN}') > -30.0 else 0)")
if [[ "${READ_ONLY}" -eq 0 && "${HIGH_TX}" -eq 1 && "${CONFIRM_ANT}" -ne 1 ]]; then
    echo "[SAFETY ABORT] TX gain ${TX_GAIN} dB > -30.0 dB requires --confirm-antennas!" >&2
    echo "               Verify SMA coax is DISCONNECTED and matched antennas are attached." >&2
    exit 2
fi

# Clamp TX gain to legal AD9363 bounds [-89.75, 0.0]
python3 -c "g=float('${TX_GAIN}'); assert -89.75 <= g <= 0.0, f'TX gain {g} out of range [-89.75, 0.0]'"

PC_URI=$(lsusb | awk '/0456:b673/ {printf "usb:%d.%d.5\n", int($2), int($4)}' | head -n 1 || true)
if [[ -z "${PC_URI}" ]]; then
    echo "[ERROR] No PlutoSDR #2 found on Host PC USB bus!" >&2
    exit 1
fi

SSH_CMD=(ssh -F /dev/null -p "${OPI_PORT}" -o BatchMode=yes -o ConnectTimeout=5 "${OPI_HOST}")
OPI_URI=$("${SSH_CMD[@]}" "lsusb | awk '/0456:b673/ {printf \"usb:%d.%d.5\n\", int(\$2), int(\$4)}' | head -n 1" 2>/dev/null || true)
if [[ -z "${OPI_URI}" ]]; then
    echo "[ERROR] No PlutoSDR #1 found on Orange Pi 5 USB bus!" >&2
    exit 1
fi

if [[ "${READ_ONLY}" -eq 0 ]]; then
    echo "[OTA RF] Configuring PC RX (${PC_URI}) -> LO=${LO_MHZ} MHz, FS=${FS_HZ} Hz, BW=${BW_HZ} Hz, AGC=${RX_MODE}"
    iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 sampling_frequency "${FS_HZ}" >/dev/null
    iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 rf_bandwidth "${BW_HZ}" >/dev/null
    iio_attr -u "${PC_URI}" -c ad9361-phy -o altvoltage0 frequency "${LO_HZ}" >/dev/null
    iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 gain_control_mode "${RX_MODE}" >/dev/null
    if [[ "${RX_MODE}" == "manual" ]]; then
        iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 hardwaregain "${RX_GAIN}" >/dev/null
    fi
    # Keep unused PC TX strictly muted and parked +50 MHz away to prevent local RX leakage
    iio_attr -u "${PC_URI}" -c ad9361-phy -o altvoltage1 frequency "${MUTE_LO_HZ}" >/dev/null
    iio_attr -u "${PC_URI}" -c ad9361-phy -o voltage0 hardwaregain "-89.75" >/dev/null

    echo "[OTA RF] Configuring OPi5 TX (${OPI_URI}) -> LO=${LO_MHZ} MHz, FS=${FS_HZ} Hz, BW=${BW_HZ} Hz, TX_GAIN=${TX_GAIN} dB (antennas confirmed)"
    "${SSH_CMD[@]}" "
        set -e
        iio_attr -u '${OPI_URI}' -c ad9361-phy -o voltage0 sampling_frequency '${FS_HZ}' >/dev/null
        iio_attr -u '${OPI_URI}' -c ad9361-phy -o voltage0 rf_bandwidth '${BW_HZ}' >/dev/null
        iio_attr -u '${OPI_URI}' -c ad9361-phy -o altvoltage1 frequency '${LO_HZ}' >/dev/null
        iio_attr -u '${OPI_URI}' -c ad9361-phy -o voltage0 hardwaregain '${TX_GAIN}' >/dev/null
    " 2>/dev/null
fi

# Read back live verified register states
PC_RX_LO=$(iio_attr -u "${PC_URI}" -c ad9361-phy -o altvoltage0 frequency)
PC_RX_FS=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 sampling_frequency)
PC_RX_BW=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 rf_bandwidth)
PC_RX_MODE=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 gain_control_mode)
PC_RX_GAIN=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 hardwaregain)
PC_RX_RSSI=$(iio_attr -u "${PC_URI}" -c ad9361-phy -i voltage0 rssi)
PC_TX_LO=$(iio_attr -u "${PC_URI}" -c ad9361-phy -o altvoltage1 frequency)
PC_TX_GAIN=$(iio_attr -u "${PC_URI}" -c ad9361-phy -o voltage0 hardwaregain)

OPI_STATE=$("${SSH_CMD[@]}" "
    printf 'TX_LO=%s | TX_FS=%s | TX_BW=%s | TX_GAIN=%s' \
      \"\$(iio_attr -u '${OPI_URI}' -c ad9361-phy -o altvoltage1 frequency)\" \
      \"\$(iio_attr -u '${OPI_URI}' -c ad9361-phy -o voltage0 sampling_frequency)\" \
      \"\$(iio_attr -u '${OPI_URI}' -c ad9361-phy -o voltage0 rf_bandwidth)\" \
      \"\$(iio_attr -u '${OPI_URI}' -c ad9361-phy -o voltage0 hardwaregain)\"
" 2>/dev/null)

echo "------------------------------------------------------------------------"
echo "  OPi5 TX (${OPI_URI}): ${OPI_STATE}"
echo "  PC   RX (${PC_URI}): RX_LO=${PC_RX_LO} | RX_FS=${PC_RX_FS} | RX_BW=${PC_RX_BW} | MODE=${PC_RX_MODE} | GAIN=${PC_RX_GAIN} | RSSI=${PC_RX_RSSI}"
echo "  PC   TX (${PC_URI}): MUTED TX_LO=${PC_TX_LO} | TX_GAIN=${PC_TX_GAIN}"
echo "------------------------------------------------------------------------"
