# <span style="color: #88C0D0;">**Stage 3 — Phase 3.1 Execution Blueprint: First Over-the-Air Walk-Around Test (`phase_3_1.md`)**</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `3_wireless_rf_link` (Stage 3 of 5) |
| <span style="color: #EBCB8B;">**Parent Blueprint**</span> | [`overall.md`](overall.md) |
| <span style="color: #EBCB8B;">**Predecessor**</span> | [`../2_wired_pluto_loopback/summary.md`](../2_wired_pluto_loopback/summary.md) |
| <span style="color: #EBCB8B;">**Target Mode**</span> | Live `1920x1080 @ 60 fps` zero-copy `VEPU580` GDR (`--exposure 0` auto-exposure), `915.0 MHz` (`CR 7/8` bench, `CR 3/4` & `2/3` walk-around) |
| <span style="color: #EBCB8B;">**Master Evidence Log**</span> | [`backup_evidences.md`](backup_evidences.md) (per `RULE-EVID-001`) |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #88C0D0;">**IN PROGRESS — Steps 3.1.1–3.1.3 PASS (`24.2 dB` MER, `114.8 ms` native `1080p60`, live Opus `PID 0x42` `+1.0 ms` p50); Next: Step 3.1.4 Battery Walk-Around**</span> |

---

## <span style="color: #88C0D0;">**1. Hardware Pre-Flight Checklist (Manual Steps)**</span>

1. Confirm all TX/RX processes are stopped on both Orange Pi 5 and Linux PC host.
2. Disconnect the yellow SMA coaxial jumper between **PlutoSDR #1 TX** and **PlutoSDR #2 RX**.
3. Attach matched **`915 MHz` SMA antennas** (oriented **vertically** — same polarization at both ends!) to:
   - **PlutoSDR #1 (`usb:1.3.5` on OPi5)**: `TX` SMA port *(leave `RX` idle or `50 ohm`/antenna loaded)*.
   - **PlutoSDR #2 (`usb:1.2.5` on Host PC)**: `RX` SMA port *(unused TX remains muted at `-89.75 dB @ 965.0 MHz`)*.
   - *(If your antennas are `2.4 GHz`-only, tell the assistant so LO is retuned to `2450.0 MHz` or a quiet Wi-Fi gap channel first.)*
4. For the walk-around step (Step 3.1.4), have a **`5 V / 3–4 A` USB-C PD power bank** ready for the Orange Pi 5 (supplies OPi5 + NexiGo webcam + PlutoSDR #1).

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

### <span style="color: #81A1C1;">**2.2b Step 3.1.2b: Bitrate Sweep, Native RX Window & Direct OTA Optical Latency Verification**</span>
- **Scope**:
  - Sweep `2.6 / 2.8 Mbps` video bitrate (`+53%` inside `3.225 Mbps` `CR 7/8` pipe) at both `1080p60` (`0.57 s` GDR sweep) and `720p60` (`qp_min=20`, `gop=24`, **`0.38 s` GDR sweep**, `3.4x` bits/pixel, `5.01 ms` zero-copy dec+enc) using new `--width/--height/--qp-min/--qp-max/--gop` flags in `run_phase_2_2_tx_opi5.sh`.
  - Deploy standalone zero-browser, zero-JPEG native GStreamer window player [`run_ota_rx_window.py`](../../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py) (auto-releases `:8080` from `usb:1.2.5`) and native OpenCV optical stopwatch [`native_gray_timer.py`](../../sw/subprojects/3_wireless_rf_link/native_gray_timer.py) (`cv2.imshow`, glare-free bottom strip `0.82–0.93h`).
  - Measure `100`-frame single-clock OTA optical latency across Chrome and native `cv2.imshow` (`1080p60 @ 1.7M`, `1080p60 @ 2.6M`, `720p60 @ 2.6M`) plus no-SDR RTP controls.
- **Result**: **VERIFIED PASS** (`300/302` valid native reads, `0` outliers, `0` drops, `VBER = 0.0`, `MER = 23.7–24.9 dB`). Direct native medians: **`114.80 ms`** (`1080p60 @ 1.7M`, mean `117.07 ms`), **`117.80 ms`** (`720p60 @ 2.6M`, mean `118.70 ms`, **`99.17 ms` min!**), **`123.24 ms`** (`1080p60 @ 2.6M`, mean `126.73 ms`) — proving **`16.2–26.3 ms`** saved over Chrome (`134.9–146.0 ms`) and **`~0 ms`** RF penalty vs coax.

### <span style="color: #81A1C1;">**2.3 Step 3.1.3: Live Webcam Mic Audio Multiplexing (`PID 0x0042` Opus over `915.0 MHz` OTA)**</span>
- **Scope** *(reordered ahead of battery walk-around per DVS request, see [`telepresence_scoping.md`](../reference/telepresence_scoping.md))*:
  - Capture live mono audio from the already-enumerated NexiGo USB webcam microphone on Orange Pi 5 (**ALSA `plughw:3,0`** — `card 3: NexiGo HD Webcam USB Audio`).
  - Encode with **Opus** (`48 kHz` mono, **`32 kbps`**, `10–20 ms` frames, built-in Packet Loss Concealment for RF fade resilience) — build `libopus` locally into the subproject prefix if `libopus-dev` is absent (zero `sudo`), or feed via a tiny isolated `alsasrc ! opusenc` stream.
  - Multiplex Opus frames into our custom zero-holdback MPEG-TS stream on **`PID 0x0042`** (registering stream in `PMT 0x0020`, `~75–150 kbps` TS wire cost = **`2.3–4.7%`** of `3.225 Mbps` `CR 7/8`, **`< 0.5 ms`** video latency impact; leaves `> 2.4 Mbps` for video).
  - Extend [`ts_udp_bridge.c`](../../sw/subprojects/2_wired_pluto_loopback/ts_udp_bridge.c) to route `PID 0x0042` exact-PES audio payloads to a second `AF_UNIX` `SOCK_DGRAM` socket (`--audio-sock`, `--audio-hdr`), decoded via shared [`opus_audio_rx.py`](../../sw/subprojects/3_wireless_rf_link/opus_audio_rx.py) (`libopus` RFC 6716 LBRR FEC + bounded PLC + 33-bit `PTS` long-fade loss tracking), and played live in **both** the native window [`run_ota_rx_window.py`](../../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py) (`pulsesink` `buffer-time=25 ms`, `--no-audio`, auto-rearm `:8080`) **and** the `:8080` webpage [`rx_phase_2_2_web_viewer.py`](../../sw/subprojects/2_wired_pluto_loopback/rx_phase_2_2_web_viewer.py) (`GET /audio.pcm` + Web Audio API `20 ms` lead / `58 ms` cap / `1.008×` drift trim, **Enable Audio / Mute** button, volume slider, VU bar).
  - Verify `60 s` live `915.0 MHz` OTA benchtop stream carrying **simultaneous `720p60`/`1080p60` video + live mic audio** plus a zero-browser resolution × FPS × audio optical latency A/B sweep ([`run_latency_audio_sweep.py`](../../sw/subprojects/3_wireless_rf_link/run_latency_audio_sweep.py)).
- **Result (`2026-12-06`)**: **VERIFIED PASS** *(user-approved)*. Zero-warning `dlopen("libopus.so.0")` ALSA thread inside `opi5_mpp_ir_enc.c` (`hw:CARD=Webcam,DEV=0` `48 kHz` 2ch→mono, `0` ALSA xruns); offline FEC/PLC injection reconstructed `98/98` frames (`fec_recovered=2`, `plc_frames=2`); `60 s` OTA bench delivered `3,539` `720p60` frames, `2,950` Opus pkts (`29.2 kbps`, `0` decode errors, `peak=-5.0 dBFS`, `5.67 MB` over `/audio.pcm`, `22.81 dB` MER, `VBER=0.0`, `2.15 kbps` Wi-Fi, `1` brief auto-recovered re-lock at `t=36 s` w/ `2` PLC frames); `10 s` native smoke test logged `554` AUs + `461` Opus pkts (`0` lost); `15`-point zero-browser A/B latency sweep (`1,200/1,204` valid, **`0` drops, `VBER=0.0`, `3,741/3,741` Opus pkts `0` lost**) proved **`-1.25 ms` mean / `-2.07 ms` p50** (`20 ms` Opus) and **`+1.22 ms` mean / `+1.00 ms` p50** (`10 ms` Opus) — plus a new **`480p60` `106.9 ms` p50 (`85.1 ms` min)** wireless record.

### <span style="color: #81A1C1;">**2.4 Step 3.1.4: Detached Battery-Powered Walk-Around Test & Live Telemetry Log (Video + Audio)**</span>
- **Scope**:
  - Launch OPi5 TX detached (`nohup ... </dev/null >/tmp/ota_tx.log 2>&1 &`) so both **video (`PID 0x41`) and audio (`PID 0x42`) continue uninterrupted even if OPi5 walks outside Wi-Fi range**.
  - Set `TX = 0.0 dB` (`~+2 to +7 dBm` unamplified), switch to **`--cr 3/4`** (`2.765 Mbps`, `bps = 2000000` for `720p60` or `1800000` for `1080p60` + `~75–150 kbps` Opus audio, `+2.0 dB` extra fade margin), watch & listen in [`run_ota_rx_window.py`](../../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py) (or `:8080`).
  - Walk slowly: same room (`3–5 m`) → doorway (`8–10 m`) → behind 1 interior wall → behind 2 walls / out of lock → return to line-of-sight.
  - Record live `1 Hz` CSV/JSON telemetry trace (`t_s, rx_fps, lock, lock_drops, mer_db, vber, cfo_hz, audio_pkts`) and capture visual recovery snapshots.
- **Pass Criteria**: Continuous smooth video (`std_dt < 6 ms`) and intelligible audio across the room, automatic blind re-lock (`< 1.5 s`) when returning from complete wall blockage, and clean top-to-bottom **`0.38 s` (`720p60`) / `0.57 s` (`1080p60`) GDR recovery with zero IDR stall**.

### <span style="color: #81A1C1;">**2.5 Step 3.1.5: Quick `CR 2/3` & `1/2` Comparison at Boundary Room**</span>
- **Scope**: Stand at the spot where `CR 3/4` begins showing non-zero `VBER`, then drop to `--cr 2/3` (`bps = 1500000` + Opus) and `--cr 1/2` (`bps = 1050000` + Opus), verifying the extra `+1.2 dB` / `+3.2 dB` sensitivity margin recovers `VBER = 0.0` with uninterrupted voice audio.
- **Pass Criteria**: Logged side-by-side table of `MER`, `VBER`, `rx_fps`, and audio continuity across `CR 7/8`, `3/4`, `2/3`, `1/2` in `blueprints/3_wireless_rf_link/backup_evidences.md`.

---

## <span style="color: #88C0D0;">**3. Verification Checklist**</span>

| Step | Task | Target Metric | Status |
| :---: | :--- | :--- | :---: |
| **3.1.1** | Antennas + OTA gain & `slow_attack` AGC | Zero ADC clips, clean noise floor, `>= 25 dB` SNR @ `1 m` | <span style="color: #A3BE8C;">**PASS (`+43.8 dB` SNR, `24.3 dB` MER)**</span> ([Evid](backup_evidences.md#step-311-pre-configure-ota-rf-gains--slow_attack-agc-9150-mhz-benchtop)) |
| **3.1.2** | `60 s` stationary OTA `1080p60` (`CR 7/8`) | `MER >= 18 dB`, `VBER = 0`, `0` drops, `< 10 kbps` Wi-Fi | <span style="color: #A3BE8C;">**PASS (`3,601` frms, `24.2 dB` MER, `0` drops)**</span> ([Evid](backup_evidences.md#step-312-stationary-60-s-over-the-air-1080p60-link--stability-check-cr-78)) |
| **3.1.2b** | `2.6M` sweep + native RX window + 6-run OTA latency | `0` drops, `VBER = 0`, direct `cv2.imshow` vs Chrome timing | <span style="color: #A3BE8C;">**PASS (`114.8 ms` `1080p` / `117.8 ms` `720p` p50)**</span> ([Evid](backup_evidences.md#step-312b-panning-bitrate-sweep-720p60--1080p60--26-mbps-native-window-player--6-run-ota-optical-latency-benchmark-chrome-vs-native-cv2imshow)) |
| **3.1.3** | **Webcam mic Opus audio (`PID 0x0042`, native + `:8080`)** | Clean `32 kbps` audio, `<= +2 ms` video impact, FEC/PLC | <span style="color: #A3BE8C;">**PASS (`+1.0 ms` p50, `1,200/1,204` A/B, `0` drops)**</span> ([Evid](backup_evidences.md#step-313-live-webcam-mic-audio-multiplexing-pid-0x0042-opus-over-9150-mhz-ota)) |
| **3.1.4** | **Detached battery walk-around (`CR 3/4`, A+V)** | Smooth A+V + `< 1.5 s` blind re-lock + `0.38–0.57 s` GDR heal | <span style="color: #88C0D0;">**NEXT UP**</span> |
| **3.1.5** | Boundary-room `CR 2/3` & `1/2` check | Quantified `VBER` & audio recovery margin in `backup_evidences.md` | <span style="color: #EBCB8B;">**Pending**</span> |
