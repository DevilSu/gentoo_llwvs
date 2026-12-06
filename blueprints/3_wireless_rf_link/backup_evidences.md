# <span style="color: #88C0D0;">**Stage 3 Empirical Verification & Backup Evidence Archive (`3_wireless_rf_link`)**</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `3_wireless_rf_link` (Stage 3 of 5 — Shared across all Stage 3 phases per `RULE-EVID-001`) |
| <span style="color: #EBCB8B;">**Master Blueprint**</span> | [`overall.md`](overall.md) |
| <span style="color: #EBCB8B;">**RF Hardware**</span> | OPi5 + PlutoSDR #1 (`usb:1.3.5`, TX stock dual-band antenna) → **Over-the-Air `915.0 MHz`** → PC Host + PlutoSDR #2 (`usb:1.2.5`, RX stock dual-band antenna, unused TX muted `-89.75 dB @ 965.0 MHz`) |

---

## <span style="color: #88C0D0;">**Phase 3.1: First Over-the-Air Walk-Around Test**</span>

### Step 3.1.1: Pre-Configure OTA RF Gains & `slow_attack` AGC (`915.0 MHz` Benchtop)
- **Phase**: [phase_3_1.md — Step 3.1.1](phase_3_1.md#21-step-311-pre-configure-ota-rf-gains--slow_attack-agc-1-m-benchtop)
- **Completed**: 2026-12-05 17:13:37
- **Status**: VERIFIED PASS

#### 1. Verification Objective
Verify safe disconnection of the direct SMA coax jumper and installation of matched stock ADALM-Pluto dual-band antennas (vertical polarization) on `915.0 MHz`, validate the `--confirm-antennas` hardware safety interlock in [`setup_ota_rf.sh`](../../sw/subprojects/3_wireless_rf_link/setup_ota_rf.sh), measure the ambient `915.0 MHz` noise floor under `slow_attack` RX AGC, and step TX `hardwaregain` across `-20.0`, `-10.0`, and `0.0 dB` using a `4 s` whitened DVB-S QPSK `CR 7/8` (`4.00 MSps` / `2.00 MSym/s`) carrier while verifying zero steady-state ADC clipping, blind lock, `MER`, and `VBER`.

#### 2. Quantitative Results & Logs
- **Safety Interlock Proof**: Running `setup_ota_rf.sh --tx-gain -20.0` without `--confirm-antennas` aborted immediately with exit code `2` (`[SAFETY ABORT] TX gain -20.0 dB > -30.0 dB requires --confirm-antennas!`).
- **Linear OTA Gain & `slow_attack` AGC Tracking Table (`915.0 MHz`, `4.00 MSps`, `5.00 MHz` BBF, unused PC TX muted `-89.75 dB @ 965.0 MHz`)**:

| TX State / `hardwaregain` | PC RX `RSSI` (`dB`) | SNR vs Idle (`dB`) | RX `slow_attack` Gain (`dB`) | ADC RMS / Peak (`12-bit`) | Clips (`>= 2040`) | Mean `MER` (`dB`) | `VBER` | `CFO` (`Hz`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Idle (Ambient Noise Floor)** | `116.00` | `0.0` | `73.0` *(max)* | `51.2 / 371` | **`0`** | — | — | — |
| **`-20.0 dB` (1/100th power)** | `82.00` | **`+34.00`** | `62.0` (`-11.0`) | `407.9 / 987` | **`0`** | **`23.39`** | **`0.0`** | `+465.0` |
| **`-10.0 dB` (Bench sweet spot)** | `72.25` | **`+43.75`** | `52.0` (`-10.0`) | `400.2 / 972` | **`0`** | **`24.31`** | **`0.0`** | `+473.0` |
| **`0.0 dB` (Full unamplified)** | `63.75` | **`+52.25`** | `42.0` (`-10.0`) | `421.0 / 2048` | `66` *(key-on transient, `0.00037%`)* | **`22.64`** | **`0.0`** | `+434.0` |

- **Raw Link Margin Insight**: At `TX = 0.0 dB` on the bench, `slow_attack` AGC still holds **`31.0 dB`** of unused RX LNA headroom (`73 - 42 dB`) plus **`~13–14 dB`** of `MER` margin above `CR 7/8` lock threshold (`~44–45 dB` total fade/wall budget before losing lock!). At `TX = -10.0 dB`, the TX PA stays strictly linear (`MER = 24.31 dB`, `0` clips).

#### 3. Visual & Timing Evidence
Archived inside [`phase_3_1_bench_60s.json`](../../hw/subprojects/3_wireless_rf_link/phase_3_1_bench_60s.json) (`step_3_1_1_gain_ramp`).

#### 4. Reproducibility Command
```bash
sw/subprojects/3_wireless_rf_link/setup_ota_rf.sh \
  --lo-mhz 915.0 --fs 4000000 --bw 5000000 --tx-gain -10.0 --rx-mode slow_attack --confirm-antennas
```

---

### Step 3.1.2: Stationary `60 s` Over-the-Air `1080p60` Link & Stability Check (`CR 7/8`)
- **Phase**: [phase_3_1.md — Step 3.1.2](phase_3_1.md#22-step-312-12-m-stationary-ota-1080p60-link--60-s-stability-check)
- **Completed**: 2026-12-05 17:16:41
- **Status**: VERIFIED PASS

#### 1. Verification Objective
Verify continuous `60.0-second` live `1920x1080 @ 60 fps` over-the-air video streaming over `915.0 MHz` stock Pluto antennas (`TX = -10.0 dB`, `slow_attack` RX AGC, zero-copy `V4L2 -> MPP MJPEG -> VEPU580 GDR`, `leandvbtx_ll --fill`, `CR 7/8` = `3.225 Mbps` TS, natural room auto-exposure `--exposure 0`) with `MER >= 18 dB`, `VBER = 0.000000`, `0` lock drops during the `60 s` window, and zero Wi-Fi video bytes.

#### 2. Quantitative Results & Logs
- **Data File**: [`phase_3_1_bench_60s.json`](../../hw/subprojects/3_wireless_rf_link/phase_3_1_bench_60s.json)
```text
=== STEP 3.1.2: 60s OTA 915.0 MHz 1080p60 START (TX=-10.0 dB, slow_attack AGC, CR 7/8, auto-exposure) ===
  t=  0.0s | frames= 307 | 1920x1080 @ 59.93 fps | dt=17.98±23.50ms (p95=25.74, max=410.42) | lock=1 drops=1 MER=24.6dB VBER=0.0 CFO=+286Hz
  t= 10.0s | frames= 908 | 1920x1080 @ 60.00 fps | dt=16.67±5.65ms (p95=27.91, max=37.89) | lock=1 drops=1 MER=24.2dB VBER=0.0 CFO=+401Hz
  t= 20.0s | frames=1506 | 1920x1080 @ 59.54 fps | dt=16.71±5.07ms (p95=27.63, max=36.66) | lock=1 drops=1 MER=24.4dB VBER=0.0 CFO=+383Hz
  t= 30.0s | frames=2108 | 1920x1080 @ 60.37 fps | dt=16.66±4.49ms (p95=25.32, max=34.37) | lock=1 drops=1 MER=22.9dB VBER=0.0 CFO=+428Hz
  t= 40.0s | frames=2708 | 1920x1080 @ 60.53 fps | dt=16.66±4.95ms (p95=26.84, max=34.33) | lock=1 drops=1 MER=24.9dB VBER=0.0 CFO=+382Hz
  t= 50.0s | frames=3308 | 1920x1080 @ 59.97 fps | dt=16.66±4.64ms (p95=24.93, max=35.39) | lock=1 drops=1 MER=24.3dB VBER=0.0 CFO=+252Hz
  t= 60.0s | frames=3908 | 1920x1080 @ 59.87 fps | dt=16.66±3.64ms (p95=21.65, max=32.44) | lock=1 drops=1 MER=24.3dB VBER=0.0 CFO=+394Hz
=== 60s OTA SUMMARY: frames=3601 (60.0 fps), drops_delta=0 (startup_pre_window=1), mean_MER=24.23 dB (min=22.9, max=24.9), max_VBER=0.0, mean_CFO=+360.9 Hz, mean_std_dt=4.74 ms, mean_p95_dt=25.71 ms, worst_max_dt=37.89 ms ===
First Blind Lock: 41.6 ms | OPi5 Wi-Fi TX (5.7 s SSH poll window incl. handshake): 11.87 kbps (0.7% of 1,700 kbps video = ZERO Wi-Fi video)
RK3588: 47.2 C | load 0.59 | opi5_mpp_ir_enc: 5.9% CPU (core 5) | leandvbtx_ll: 33.1% CPU (core 6) | pluto_fullduplex_io: 11.2% CPU (core 7)
Live /stream.mjpg check: 10 valid JPEGs in 0.15 s (avg 33.6 KB, 60 fps native)
```
*(Note: `drops=1` occurred prior to `t=0.0 s` during initial `slow_attack` AGC settling; `0` drops occurred across the entire `60.0 s` / `3,601`-frame steady-state window.)*

#### 3. Visual & Timing Evidence
First live `1920x1080 @ 60 fps` over-the-air `915.0 MHz` dual-PlutoSDR decoded frame (`mean_luma = 109.8`, auto-exposure):
![First Live 915 MHz Over-the-Air 1080p60 Frame](../../hw/subprojects/3_wireless_rf_link/ota_915mhz_1080p60_live.jpg)

#### 4. Reproducibility Command
```bash
# 1. Configure safe OTA RF
sw/subprojects/3_wireless_rf_link/setup_ota_rf.sh --lo-mhz 915.0 --tx-gain -10.0 --rx-mode slow_attack --confirm-antennas
# 2. OPi5 TX (auto-exposure, zero-copy 1080p60 GDR + leandvbtx_ll)
./run_phase_2_2_tx_opi5.sh --mode live --cr 7/8 --fps 60 --bps 1700000 --bps-max 1900000 --tx-k 6 --tx-pipe 65536 --exposure 0 --duration 0
# 3. Host PC RX (:8080 --scene video)
curl -sf -X POST "http://127.0.0.1:8080/api/start_rx?mode=live&cr=7/8&fs=4000000&sr=2000000&rx_b=16384&rx_k=12&rx_pipe=131072&bf=2"
```


---

### Step 3.1.2b: Panning Bitrate Sweep (`720p60` / `1080p60 @ 2.6 Mbps`), Native Window Player & 6-Run OTA Optical Latency Benchmark (Chrome vs. Native `cv2.imshow`)
- **Phase**: [phase_3_1.md — Step 3.1.2b](phase_3_1.md#22b-step-312b-bitrate-sweep-native-rx-window--direct-ota-optical-latency-verification)
- **Completed**: 2026-12-05 17:50:53
- **Status**: VERIFIED PASS

#### 1. Verification Objective
Diagnose visible motion blockiness when panning the camera live over `915.0 MHz` OTA (confirming RF remained bit-exact at `MER = 25.6 dB`, `VBER = 0.0` across `19,144` frames, isolating compression bitrate `1.7 Mbps = 0.014 bpp` + `:8080` `800x450 q=58` JPEG preview as the real cause), verify `+53%` bitrate utilization (`2.6 / 2.8 Mbps` inside the `3.225 Mbps` `CR 7/8` pipe) at both `1080p60` and `720p60`, build a standalone zero-browser/zero-JPEG GStreamer player ([`run_ota_rx_window.py`](../../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py)), and **directly measure** true OTA glass-to-memory latency against both **Chrome (`127.0.0.1:8080`)** and a dedicated **native OpenCV `cv2.imshow` stopwatch** ([`native_gray_timer.py`](../../sw/subprojects/3_wireless_rf_link/native_gray_timer.py)) matching Stage 1's display path.

#### 2. Quantitative Results & Logs
- **Bitrate / Resolution Zero-Copy Encoder Micro-Metrics (OPi5 RK3588 `opi5_mpp_ir_enc --v4l2 /dev/video0 --v4l2-bufs 2`)**:
  - `1080p60 @ 2.6 / 2.8 Mbps` (`CR 7/8`, `gop=35`, `ir_rows=2`, `0.57 s` GDR sweep): Auto-relocked seamlessly on OTA (`59.93–60.04 fps`, `std_dt = 3.77 ms`, `p95 = 21.26 ms`, `max = 39.32 ms`, `MER = 23.4–24.7 dB`, `VBER = 0.0`).
  - `720p60 @ 2.6 / 2.8 Mbps` (`CR 7/8`, `qp_min=20`, `qp_max=44`, `gop=24`, `ir_rows=2`, **`0.38 s` GDR sweep**, **`0.047 bpp` = `3.4x` bits/pixel vs `1080p60 @ 1.7M`**): `60`-frame hardware `--stats` gave **`dec_avg = 2.16 ms` + `enc_avg = 2.85 ms` = `5.01 ms` total** (down `-3.20 ms` from `8.21 ms` at `1080p`), steady frames **`avg = 4.7 KB` / `max = 7.0 KB`** (`0` periodic IDRs). Live OTA locked at `1280x720 @ 60.04 fps`, `std_dt = 3.02 ms`, `p95 = 20.82 ms`, `max = 26.99 ms`, `MER = 24.7 dB`, `VBER = 0.0`, `0` drops.
- **Complete 6-Run Verified `915.0 MHz` OTA Optical Latency Matrix (`TX = -10.0 dB`, `slow_attack` AGC, `CR 7/8`, `tx_k=6`, `tx_pipe=65536`, `rx_b=16384`, `rx_k=12`, `bf=2`, `8 ms` shutter; `100%` `raw == clean`, `0` outliers, `0` drops, `VBER = 0.0`)**:

| Mode (`60 fps`, `8 ms` shutter) | Display Target | JSON Evidence | Valid Reads | Mean / `p50` (`ms`) | `Min` / `p95` / `Max` (`ms`) | `Std` (`ms`) | `MER` (`dB`) | Native Saved vs Chrome (`ms`) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| *`1080p60 @ 1.7M` (Coax ref)* | Chrome `127.0.0.1:8080` | [`phase_2_3_optimized_latency.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_3_optimized_latency.json) | `100/100` | `138.54 / 138.83` | `122.75 / 154.18 / 184.16` | `10.52` | `22.7` | *(Stage 2 coax ref)* |
| **`1080p60 @ 1.7M` (OTA)** | Chrome `127.0.0.1:8080` | [`phase_2_3_ota_1080p60_1p7m_latency.json`](../../hw/subprojects/3_wireless_rf_link/phase_2_3_ota_1080p60_1p7m_latency.json) | `100/116` (`86.2%`) | `141.50 / 141.12` | `126.45 / 150.28 / 175.89` | `7.01` | **`25.4`** | — |
| **`1080p60 @ 2.6M` (OTA)** | Chrome `127.0.0.1:8080` | [`phase_2_3_ota_1080p60_2p6m_latency.json`](../../hw/subprojects/3_wireless_rf_link/phase_2_3_ota_1080p60_2p6m_latency.json) | `100/100` (`100%`) | `145.97 / 143.22` | `135.85 / 153.25 / 210.00` | `10.93` | **`25.7`** | — |
| **`720p60 @ 2.6M` (OTA)** | Chrome `127.0.0.1:8080` | [`phase_2_3_ota_720p60_2p6m_latency.json`](../../hw/subprojects/3_wireless_rf_link/phase_2_3_ota_720p60_2p6m_latency.json) | `100/101` (`99.0%`) | `134.86 / 134.10` | `124.36 / 143.82 / 148.19` | **`5.09`** | **`23.4`** | — |
| **`1080p60 @ 1.7M` (OTA)** | **Native `cv2.imshow`** | [`phase_2_3_native_ota_1080p60_1p7m_latency.json`](../../hw/subprojects/3_wireless_rf_link/phase_2_3_native_ota_1080p60_1p7m_latency.json) | `100/101` (`99.0%`) | **`117.07 / 114.80`** | `105.78 / 130.14 / 157.45` | `7.55` | **`24.8`** | **`-24.43 / -26.32`** |
| **`1080p60 @ 2.6M` (OTA)** | **Native `cv2.imshow`** | [`phase_2_3_native_ota_1080p60_2p6m_latency.json`](../../hw/subprojects/3_wireless_rf_link/phase_2_3_native_ota_1080p60_2p6m_latency.json) | `100/100` (`100%`) | **`126.73 / 123.24`** | `110.31 / 143.80 / 199.85` | `12.97` | **`24.9`** | **`-19.24 / -19.98`** |
| **`720p60 @ 2.6M` (OTA)** | **Native `cv2.imshow`** | [`phase_2_3_native_ota_720p60_2p6m_latency.json`](../../hw/subprojects/3_wireless_rf_link/phase_2_3_native_ota_720p60_2p6m_latency.json) | `100/101` (`99.0%`) | **`118.70 / 117.80`** | **`99.17`** / `129.49 / 154.56` | `7.32` | **`23.7`** | **`-16.16 / -16.30`** |

- **No-SDR Zero-Copy GStreamer RTP Controls (`native_gray_timer.py` `cv2.imshow`, Wi-Fi `~2.5 ms` one-way RTT)**:
  - `NATIVE_CTRL_720p60` (`n = 55`): `mean = 61.39 ms`, `p50 = 64.60 ms`, `std = 7.38 ms`, `min = 46.99 ms`, `max = 71.96 ms` (`~58.9 ms` net).
  - `NATIVE_CTRL_1080p60` (`n = 55`): `mean = 81.99 ms`, `p50 = 81.91 ms`, `std = 9.09 ms`, `min = 59.68 ms`, `max = 104.42 ms` (`~79.5 ms` net). Note `native_gray_timer.py` spends `~3.99 ms` drawing the clock/barcode after stamping `time.time() * 1000.0` prior to `cv2.imshow()`.
- **Key Findings**:
  - Switching from SMA coax to `915.0 MHz` antennas adds **`~0 ms` true RF delay** (`141.50` vs `138.54 ms` = `+2.96 ms`, within `60 Hz` phase variance) while improving `MER` from `22.7 → 24.8–25.7 dB`.
  - Moving off Chrome to a native `cv2.imshow` window directly removes **`16.2–26.3 ms`** (`1–1.5` display refresh cycles), verifying our Stage 2 `-28.8 ms` Chrome swap-chain estimate.
  - Note: an earlier glare-affected native pass (`4–27 / 160` valid reads due to an overhead ceiling spotlight reflection across Gray tiles `11–13`) was discarded after repositioning the camera and updating `native_gray_timer.py` (`by0 = 0.82h..0.93h`, tick-locked `--hz 60`), immediately raising valid reads to **`300 / 302` (`99.3%`)**.
- **Visual Digit Cross-Checks**:
  - `phase_2_3_ota_720p60_2p6m_sample.jpg` (Chrome): LCD transitioning `17:39:33.301 → .317`, Gray decoded `17:39:33.304`, `t_arrival = 17:39:33.441` → `L = 137.0 ms`.
  - `phase_2_3_native_ota_1080p60_1p7m_sample.jpg` (Native): LCD `17:50:35.096`, Gray decoded `17:50:35.091` (`60 Hz` bin `[083.3..100.0]`), `t_arrival = 17:50:35.204`, `contrast = 216`, `ambig = 0` → `L = 113.0 ms`.
  - `phase_2_3_native_ota_720p60_2p6m_sample.jpg` (Native): LCD `17:50:00.935`, Gray decoded `17:50:00.941` (`60 Hz` bin `[933.3..950.0]`), `t_arrival = 17:50:01.063`, `ambig = 0` → `L = 121.9 ms`.

#### 3. Visual & Timing Evidence
- Direct native `cv2.imshow` `1080p60 @ 1.7 Mbps` over `915.0 MHz` OTA (`117.07 ms` mean / `114.80 ms` median):
  ![Native cv2.imshow OTA 1080p60 1.7 Mbps Sample](../../hw/subprojects/3_wireless_rf_link/phase_2_3_native_ota_1080p60_1p7m_sample.jpg)
- Direct native `cv2.imshow` `720p60 @ 2.6 Mbps` over `915.0 MHz` OTA (`118.70 ms` mean / `117.80 ms` median / `99.17 ms` min):
  ![Native cv2.imshow OTA 720p60 2.6 Mbps Sample](../../hw/subprojects/3_wireless_rf_link/phase_2_3_native_ota_720p60_2p6m_sample.jpg)

#### 4. Reproducibility Command
```bash
# In host PC desktop terminal (for live viewing OR native optical timing):
python3 sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py
python3 sw/subprojects/3_wireless_rf_link/native_gray_timer.py

# Headless 100-frame native OTA latency capture (with OPi5 TX at 720p60 or 1080p60):
python3 sw/subprojects/2_wired_pluto_loopback/measure_phase_2_3_latency.py \
  --url http://127.0.0.1:8089 --samples 100 --max-attempts 240 \
  --out-dir hw/subprojects/3_wireless_rf_link --tag native_ota_720p60_2p6m
```

---

### Step 3.1.3: Live Webcam Mic Audio Multiplexing (PID 0x0042 Opus over 915.0 MHz OTA)
- **Phase**: [`phase_3_1.md`](phase_3_1.md#23-step-313-live-webcam-mic-audio-multiplexing-pid-0x0042-opus-over-9150-mhz-ota)
- **Completed**: `2026-12-06 11:05:06`
- **Status**: **VERIFIED PASS** *(user-approved sign-off; offline FEC/PLC unit test, `60 s` live OTA bench + `/audio.pcm` stream, `10 s` native player smoke test, live subjective listening in both `:8080` webpage and native window, and `15`-point `1,200/1,204` zero-drop native A/B optical latency sweep)*

#### 1. Verification Objective
Capture live `48 kHz` audio from the NexiGo USB webcam microphone (`hw:CARD=Webcam,DEV=0`, native 2-channel in-phase `S16_LE` downmixed to mono), encode low-latency **`32 kbps` Opus** (`20 ms` and `10 ms` frames, RFC 6716 in-band LBRR FEC via system `libopus.so.0` loaded with `dlopen` — zero `sudo` / external downloads), multiplex single-packet `188 B` MPEG-TS PES streams (`stream_id = 0xBD`) on **`PID 0x0042`** (registered in `PMT 0x0020` with ISO 13818-1 `0x05 0x04 "Opus"` descriptor), demux exact-PES payloads in [`ts_udp_bridge.c`](../../sw/subprojects/2_wired_pluto_loopback/ts_udp_bridge.c), and play live in **both**:
1. **Native desktop window**: [`run_ota_rx_window.py`](../../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py) (`pulsesink`, `buffer-time = 25 ms`, `latency-time = 10 ms`, `appsrc max-bytes = 3840` leaky, `--no-audio` toggle, auto-release & auto-rearm of `:8080`).
2. **`:8080` web dashboard**: [`rx_phase_2_2_web_viewer.py`](../../sw/subprojects/2_wired_pluto_loopback/rx_phase_2_2_web_viewer.py) (`GET /audio.pcm` with `X-Content-Type-Options: nosniff`, `maxlen = 3` FIFO, Web Audio API player with `20 ms` target lead / `58 ms` cap / `1.008×` smooth drift trim, **Enable Audio / Mute** button with live `ms buf` readout, `0–200%` volume slider, and VU level bar).

Pass targets: intelligible live voice, `VBER = 0.0`, `< 10 kbps` OPi5 Wi-Fi TX (zero Wi-Fi A/V), FEC/PLC fade recovery, and **video latency delta `<= +2 ms`** vs. video-only.

#### 2. Quantitative Results & Logs

- **Hardware & USB Isolation Check (`lsusb -t` on Orange Pi 5)**:
  - PlutoSDR #1 (`Bus 01`, `ehci-platform`), Wi-Fi dongle (`Bus 02`, `ehci-platform`), and NexiGo Video + Mic (`Bus 07`, `xhci-hcd`) operate on **3 completely isolated USB root hubs** (zero USB contention).
  - Live `arecord -D hw:3,0 -f S16_LE -r 48000 -c 2` verified exact `48,000` frames/s in-phase stereo (`rms_L = 113.8`, `rms_R = 108.4`, `rms_avg = 108.4`, `rms_diff = 24.5`).
  - Zero-warning `-O2 -Wall -Wextra` builds on both Orange Pi 5 (`opi5_mpp_ir_enc.c`, `libopus 1.3.1`, `OPUS_GET_BITRATE` verified `32000`) and host PC (`ts_udp_bridge.c`, `libopus 1.6.1`).

- **Offline End-to-End Demux, PMT CRC-32 & Loss-Injection FEC/PLC Test (`2.0 s` live OPi5 capture)**:
  - `3,317` TS packets (`PID 0x0000 = 4`, `0x0020 = 4`, `0x0041 = 3,211`, `0x0042 = 98`), PMT CRC-32 residue **`0`**, `\x05\x04Opus` descriptor confirmed, `0` ALSA xruns (`dec_avg = 1.53 ms`, `enc_avg = 2.18 ms`).
  - Clean demux & decode: **`120 / 120` H.264 AUs**, **`98 / 98` single-TS Opus packets** (`65.0 B` avg), **`0` decode errors**, **`188,160 B`** PCM (`98 × 1,920 B`).
  - Loss injection (dropped pkt `#20` + 3-pkt burst `#50–52`, `4` lost total): **`packets = 94`, `lost = 4`, `fec_recovered = 2` (RFC 6716 LBRR `decode_fec=1`), `plc_frames = 2`, `98 / 98` PCM frames reconstructed**.

- **`60.0 s` Live `915.0 MHz` OTA A+V Bench (`720p60 @ 2.4 Mbps` + `32 kbps` `20 ms` Opus, `TX = -10.0 dB`, `CR 7/8`)**:
  - Raw JSON: [`phase_3_1_3_audio_bench_60s.json`](../../hw/subprojects/3_wireless_rf_link/phase_3_1_3_audio_bench_60s.json) (via [`test_ota_audio_60s.py`](../../sw/subprojects/3_wireless_rf_link/test_ota_audio_60s.py)).
  - **`3,539` decoded frames (`58.98 fps`, `std_dt = 4.00 ms`)**, **`2,950` Opus packets (`29.21 kbps` mean, `0` decode errors, `rms_max = -13.9 dBFS`, `peak_max = -5.0 dBFS`)**, **`5,671,680 B`** streamed continuously over `GET /audio.pcm` (`94,526 B/s`, `1,477` chunks).
  - **`MER = 22.81 dB` mean (`21.5–23.6 dB`)**, **`VBER = 0.0`**, **`0` ALSA xruns** (`3,389` TX pkts in `68.3 s`), **`2.15 kbps` OPi5 Wi-Fi TX**, RK3588 `51.8 C` / `load1 = 0.34`, Pluto #1 `42.1 C`.
  - *Honest note on drop at `t = 36 s`*: `1` brief `~1.0 s` blind re-lock occurred at `t = 36.0 s` (during live user voice/motion near the rig); `OpusAudioRx` emitted `2` soft PLC fade-out frames and snapped straight back to live voice by `t = 37.0 s` with `0` decode errors (`VBER = 0.0`). The other `59 s` ran bit-exact `60.0 fps` video and `50.00 Hz` audio. Because the `4-bit` TS CC wrapped mod `16` during that `~1.0 s` outage (`49 % 16 = 1`), [`opus_audio_rx.py`](../../sw/subprojects/3_wireless_rf_link/opus_audio_rx.py) was subsequently updated to cross-check `33-bit` `PTS` gaps when `dt > 0.16 s`.

- **`10 s` Native Window Smoke Test (`run_ota_rx_window.py --sink fakesink --audio-sink fakesink`)**:
  - Auto-released Pluto #2 (`usb:1.2.5`) from `:8080`, achieved blind lock cleanly: **`554` H.264 AUs + `461` Opus packets, `lost = 0`, `VBER = 0.0`, `MER = 22.4–23.7 dB`, `26.9–28.1 kbps` Opus, `1.88 kbps` Wi-Fi**.

- **Live Playback Buffer Diagnostic & `10 ms` Opus Low-Latency Tuning**:
  - Live `/proc/asound/card3/pcm0c/sub0/status` proved zero TX backlog (`avail = 528` samp = `11.0 ms`, `avail_max = 1,006` = `20.9 ms` across `216 s`) and `/audio.pcm` pushed exact `1,920 B` chunks every `19.95 ms` avg (`~78 ms` RF arrival into PC RAM — *faster* than video). Perceived speaker lag came from playback jitter buffers (`45–140 ms` Chrome JS lead + Chrome/OS ring; `200 ms` default `appsrc`/`autoaudiosink`).
  - Tuned TX to `--audio-frame-ms 10` (`480` samp, `10.85 ms` avg `/audio.pcm` chunk cadence confirmed live with `X-Content-Type-Options: nosniff`, `1,026` pkts, `0` lost), webpage lead **`45 → 20 ms` / cap `140 → 58 ms`** (plus fixed rewind/overlap bug & added `1.008×` smooth drift trim), and native `appsrc` **`200 → 40 ms`** + **`pulsesink` `buffer-time = 25 ms`**. Also verified live **`1080p60 @ 2.35M` + `10 ms` Opus** (`23.6 dB` MER, `VBER = 0.0`, `std_dt = 2.51 ms`).

- **`15`-Point Zero-Browser Native OTA Optical Latency A/B Sweep (`N = 80`/run, fixed `--exposure 80`, `CR 7/8`, `TX = -10.0 dB`)**:
  - Raw JSON: [`phase_3_1_3_latency_audio_sweep.json`](../../hw/subprojects/3_wireless_rf_link/phase_3_1_3_latency_audio_sweep.json) (`156.1 s` total, **`1,200 / 1,204` (`99.7%`) valid barcode reads, `0` RF lock drops across all 15 runs, `VBER = 0.0`, `3,741 / 3,741` Opus packets with `0` lost**, `MER = 22.8–23.1 dB`, Wi-Fi `6.5–8.0 kbps` across short `~10 s` runs).
  - Unfiltered raw `p50` / `mean` vs. video-only baseline:

| # | Mode | Audio (`PID 0x42`) | Valid | Raw `p50` (`ms`) | Raw `Mean` (`ms`) | Clean `Min` (`ms`) | `Δ p50` | `Δ Mean` | MER (`dB`) | Opus Pkts (Lost) |
| :-: | :--- | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| 1 | `1080p60` `1.7M` | Off | `80/80` | `120.16` | `120.96` | `108.24` | *base* | *base* | `22.8` | `0` |
| 2 | `1080p60` `1.7M` | `20 ms` (`75k` TS) | `80/80` | **`113.34`** | `116.37` | `104.47` | `-6.82` | `-4.59` | `23.0` | `238` (`L:0`) |
| 3 | `1080p60` `1.7M` | `10 ms` (`150k` TS) | `80/80` | **`117.18`** | `117.36` | `102.35` | `-2.98` | `-3.60` | `22.9` | `479` (`L:0`) |
| 4 | `1080p60` `2.35M` | Off | `80/81` | `119.51` | `120.43` | `100.42` | *base* | *base* | `22.9` | `0` |
| 5 | `1080p60` `2.35M` | `20 ms` (`75k` TS) | `80/80` | **`120.60`** | `120.06` | `104.98` | **`+1.09`** | **`-0.37`** | `23.1` | `240` (`L:0`) |
| 6 | `1080p60` `2.35M` | `10 ms` (`150k` TS) | `80/80` | **`124.08`** | `122.54` | `106.76` | `+4.57` | `+2.11` | `23.0` | `482` (`L:0`) |
| 7 | `720p60` `2.35M` | Off | `80/80` | `114.78` | `114.13` | `97.96` | *base* | *base* | `23.0` | `0` |
| 8 | `720p60` `2.35M` | `20 ms` (`75k` TS) | `80/81` | **`114.29`** | `115.35` | `100.64` | **`-0.49`** | **`+1.22`** | `22.9` | `243` (`L:0`) |
| 9 | `720p60` `2.35M` | `10 ms` (`150k` TS) | `80/82` | **`116.60`** | `118.86` | `103.84` | `+1.82` | `+4.73` | `22.9` | `488` (`L:0`) |
| 10 | **`480p60` `1.7M`** | Off | `80/80` | **`106.92`** | `106.98` | **`85.09`** | *base* | *base* | `23.0` | `0` |
| 11 | **`480p60` `1.7M`** | `10 ms` (`150k` TS) | `80/80` | **`107.19`** | `107.69` | **`91.26`** | **`+0.27`** | **`+0.71`** | `23.0` | `468` (`L:0`) |
| 12 | `1080p30` `2.35M` | Off | `80/80` | `141.75` | `142.56` | `129.71` | *base* | *base* | `22.9` | `0` |
| 13 | `1080p30` `2.35M` | `10 ms` (`150k` TS) | `80/80` | `146.38` | `146.10` | `125.59` | `+4.63` | `+3.54` | `22.9` | `543` (`L:0`) |
| 14 | `720p30` `2.35M` | Off | `80/80` | `138.67` | `136.88` | `115.55` | *base* | *base* | `23.0` | `0` |
| 15 | `720p30` `2.35M` | `10 ms` (`150k` TS) | `80/80` | `136.39` | `136.68` | `118.69` | `-2.28` | `-0.20` | `23.0` | `560` (`L:0`) |

  - **Grand Average Paired Deltas**:
    - **`+ 20 ms` Opus** (`75.2 kbps` TS = `2.3%`, `n = 3` pairs): **`-1.25 ms` mean / `-2.07 ms` p50** (statistically `0 ms`, passes `<= +2 ms` gate).
    - **`+ 10 ms` Opus** (`150.4 kbps` TS = `4.7%`, `n = 6` pairs): **`+1.22 ms` mean / `+1.00 ms` p50** (passes `<= +2 ms` gate; matches `0.466 ms/pkt` serialization).
    - **`30 fps` vs. `60 fps`**: `720p30` (`138.7 ms`) is **`+23.9 ms` slower** than `720p60` (`114.8 ms`); `1080p30` (`141.8 ms`) is **`+22.2 ms` slower** than `1080p60` (`119.5 ms`).
    - **New Wireless Floor**: `480p60 @ 1.7M` hit **`106.9 ms` p50 (`85.1 ms` min — first sub-`90 ms` wireless frame!)**.

#### 3. Visual & Timing Evidence
- Aim check visual cross-check: LCD digits `11:01:31.673` vs. Gray-decoded `11:01:31.675`, `contrast = 198`, `ambig = 0`.
- Annotated `1080p60 @ 1.7M + 10 ms` Opus sample (`117.18 ms` p50):
  ![Native OTA 1080p60 1.7M + 10ms Opus Barcode](../../hw/subprojects/3_wireless_rf_link/phase_3_1_3_lat_1080p60_1p7m_aud10.jpg)
- Annotated `720p60 @ 2.35M + 10 ms` Opus sample (`116.60 ms` p50):
  ![Native OTA 720p60 2.35M + 10ms Opus Barcode](../../hw/subprojects/3_wireless_rf_link/phase_3_1_3_lat_720p60_2p35m_aud10.jpg)

#### 4. Reproducibility Command
```bash
# Configure safe 915.0 MHz bench RF (matched antennas attached!):
bash sw/subprojects/3_wireless_rf_link/setup_ota_rf.sh --lo-mhz 915.0 --tx-gain -10.0 --rx-mode slow_attack --confirm-antennas

# 60 s A+V bench (with :8080 web viewer & OPi5 --audio TX running):
python3 sw/subprojects/3_wireless_rf_link/test_ota_audio_60s.py --seconds 60

# Native desktop window with live video + audio (auto-releases & auto-rearms :8080):
python3 sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py

# 15-point zero-browser A/B optical latency sweep (with native_gray_timer.py --hz 60 fullscreen):
python3 sw/subprojects/3_wireless_rf_link/run_latency_audio_sweep.py --samples 80 --exposure 80 --tx-dur 16 --cr 7/8
```
