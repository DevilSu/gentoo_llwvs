# <span style="color: #88C0D0;">**Stage 3 — Phase 3.1 Execution Blueprint: First Over-the-Air Walk-Around Test (`phase_3_1.md`)**</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `3_wireless_rf_link` (Stage 3 of 5) |
| <span style="color: #EBCB8B;">**Parent Blueprint**</span> | [`overall.md`](overall.md) |
| <span style="color: #EBCB8B;">**Predecessor**</span> | [`../2_wired_pluto_loopback/summary.md`](../2_wired_pluto_loopback/summary.md) |
| <span style="color: #EBCB8B;">**Target Mode**</span> | Live `1920x1080 @ 60 fps` zero-copy `VEPU580` GDR (`--exposure 0` auto-exposure), `915.0 MHz` (`CR 7/8` bench, `CR 3/4` & `2/3` walk-around) |
| <span style="color: #EBCB8B;">**Master Evidence Log**</span> | [`backup_evidences.md`](backup_evidences.md) *(to be initialized upon Step 3.1.1 completion)* |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #EBCB8B;">**DRAFT — Awaiting Antenna Connection**</span> |

---

## <span style="color: #88C0D0;">**1. Hardware Pre-Flight Checklist (Manual Steps)**</span>

1. Confirm all TX/RX processes are stopped on both Orange Pi 5 and Linux PC host.
2. Disconnect the yellow SMA coaxial jumper between **PlutoSDR #1 TX** and **PlutoSDR #2 RX**.
3. Attach matched **`915 MHz` SMA antennas** (oriented **vertically** — same polarization at both ends!) to:
   - **PlutoSDR #1 (`usb:1.3.5` on OPi5)**: `TX` SMA port *(leave `RX` idle or `50 ohm`/antenna loaded)*.
   - **PlutoSDR #2 (`usb:1.2.5` on Host PC)**: `RX` SMA port *(unused TX remains muted at `-89.75 dB @ 965.0 MHz`)*.
   - *(If your antennas are `2.4 GHz`-only, tell the assistant so LO is retuned to `2450.0 MHz` or a quiet Wi-Fi gap channel first.)*
4. For the walk-around step (Step 3.1.3), have a **`5 V / 3–4 A` USB-C PD power bank** ready for the Orange Pi 5 (supplies OPi5 + NexiGo webcam + PlutoSDR #1).

---

## <span style="color: #88C0D0;">**2. Step-by-Step Execution Plan**</span>

### <span style="color: #81A1C1;">**2.1 Step 3.1.1: Pre-Configure OTA RF Gains & `slow_attack` AGC (`1 m` Benchtop)**</span>
- **Scope**: Add an OTA RF configuration helper (`sw/subprojects/3_wireless_rf_link/setup_ota_rf.sh`) or extend `run_phase_2_2_tx_opi5.sh` with `--tx-gain`, `--lo-mhz`, and `--rx-agc slow_attack`.
- **Safe Power Ramp**:
  - Start Pluto #1 TX at **`-20.0 dB`** (conservative check while antennas sit `~1–2 m` apart).
  - Switch Pluto #2 RX from `manual` (`28 dB`) to **`slow_attack` AGC** (`in_voltage0_gain_control_mode = slow_attack`), keeping unused Pluto #2 TX muted at `-89.75 dB @ 965.0 MHz`.
  - Verify `915.0 MHz` ambient noise floor RSSI with TX off (`expect ~-85 to -95 dBm`), then confirm clean TX carrier & RSSI delta (`>= +25 dB` SNR) without ADC clipping.
- **Pass Criteria**: Safe antenna termination confirmed, `slow_attack` active, zero RX ADC saturation, clean noise floor logged.

### <span style="color: #81A1C1;">**2.2 Step 3.1.2: `1–2 m` Stationary OTA `1080p60` Link & `60 s` Stability Check**</span>
- **Scope**: Launch Stage 2's zero-copy `1080p60` `VEPU580` GDR pipeline (`--mode live --fps 60 --cr 7/8 --bps 1700000 --bps-max 1900000 --tx-k 6 --tx-pipe 65536 --exposure 0`) over the air at `TX = -10.0 dB` (ramping to `0.0 dB` if `MER < 18 dB`).
- **Pass Criteria**: `MER >= 18.0 dB`, `VBER = 0.000000`, `0` lock drops over `60 s` (`~3,600` frames @ `60 fps`), OPi5 Wi-Fi TX `< 10 kbps` (zero Wi-Fi video), natural room brightness under `--exposure 0`.

### <span style="color: #81A1C1;">**2.3 Step 3.1.3: Detached Battery-Powered Walk-Around Test & Live Telemetry Log**</span>
- **Scope**:
  - Launch OPi5 TX detached (`nohup ... </dev/null >/tmp/ota_tx.log 2>&1 &`) so the stream **continues uninterrupted even if OPi5 walks outside Wi-Fi range**.
  - Set `TX = 0.0 dB` (`~+2 to +7 dBm` unamplified), switch to **`--cr 3/4`** (`2.765 Mbps`, `bps = 1600000`, `+2.0 dB` extra fade margin), open `:8080` directly on the host PC (or Tailscale on phone/laptop).
  - Walk slowly: same room (`3–5 m`) → doorway (`8–10 m`) → behind 1 interior wall → behind 2 walls / out of lock → return to line-of-sight.
  - Record live `1 Hz` CSV/JSON telemetry trace (`t_s, rx_fps, lock, lock_drops, mer_db, vber, cfo_hz, rssi_dbm, rx_gain_db`) and capture visual recovery snapshots.
- **Pass Criteria**: Continuous smooth video across the room (`std_dt < 6 ms`), automatic blind re-lock (`< 1.5 s`) when returning from complete wall blockage, and clean top-to-bottom **`0.57 s` GDR recovery with zero IDR stall**.

### <span style="color: #81A1C1;">**2.4 Step 3.1.4: Quick `CR 2/3` & `1/2` Comparison at Boundary Room**</span>
- **Scope**: Stand at the spot where `CR 3/4` begins showing non-zero `VBER`, then drop to `--cr 2/3` (`bps = 1400000`) and `--cr 1/2` (`bps = 1050000`), verifying the extra `+1.2 dB` / `+3.2 dB` sensitivity margin recovers `VBER = 0.0`.
- **Pass Criteria**: Logged side-by-side table of `MER`, `VBER`, and `rx_fps` across `CR 7/8`, `3/4`, `2/3`, `1/2` in `blueprints/3_wireless_rf_link/backup_evidences.md`.

---

## <span style="color: #88C0D0;">**3. Verification Checklist**</span>

| Step | Task | Target Metric | Status |
| :---: | :--- | :--- | :---: |
| **3.1.1** | Antennas + OTA gain & `slow_attack` AGC | Zero ADC clips, clean noise floor, `>= 25 dB` SNR @ `1 m` | <span style="color: #EBCB8B;">**Pending**</span> |
| **3.1.2** | `60 s` stationary OTA `1080p60` (`CR 7/8`) | `MER >= 18 dB`, `VBER = 0`, `0` drops, `< 10 kbps` Wi-Fi | <span style="color: #EBCB8B;">**Pending**</span> |
| **3.1.3** | Detached battery walk-around (`CR 3/4`) | Smooth walking feed + `< 1.5 s` blind re-lock + `0.57 s` GDR heal | <span style="color: #EBCB8B;">**Pending**</span> |
| **3.1.4** | Boundary-room `CR 2/3` & `1/2` check | Quantified `VBER` recovery margin logged in `backup_evidences.md` | <span style="color: #EBCB8B;">**Pending**</span> |
