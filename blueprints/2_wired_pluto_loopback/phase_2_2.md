# <span style="color: #88C0D0;">**Stage 2 Phase 2.2: Distributed Dual-Pluto 1080p30 Wired RF Video Streaming (Orange Pi 5 TX to Linux PC RX)**</span>

### <span style="color: #81A1C1;">**Filename:** `phase_2_2.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Author**</span> | devilsu |
| <span style="color: #EBCB8B;">**Created**</span> | 2026-11-29 20:06 PST |
| <span style="color: #EBCB8B;">**Modified**</span> | 2026-12-01 19:26 PST |
| <span style="color: #EBCB8B;">**Version**</span> | v1.3.0 |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #A3BE8C;">**Completed 2026-12-01 19:26:37**</span> |

---

## <span style="color: #88C0D0;">**Table of Contents**</span>
- [<span style="color: #88C0D0;">**1. Overview & ELI5**</span>](#1-overview--eli5)
  - [<span style="color: #81A1C1;">1.1 TL;DR</span>](#11-tldr)
  - [<span style="color: #81A1C1;">1.2 ELI5 (The Simple Analogy)</span>](#12-eli5-the-simple-analogy)
  - [<span style="color: #81A1C1;">1.3 Sources</span>](#13-sources)
- [<span style="color: #88C0D0;">**2. High-Level Architecture & Flowchart**</span>](#2-high-level-architecture--flowchart)
- [<span style="color: #88C0D0;">**3. Assumptions & Prerequisites**</span>](#3-assumptions--prerequisites)
  - [<span style="color: #81A1C1;">3.1 Environment & Dependencies</span>](#31-environment--dependencies)
  - [<span style="color: #81A1C1;">3.2 Architectural Assumptions</span>](#32-architectural-assumptions)
- [<span style="color: #88C0D0;">**4. Detailed Flow & Component Breakdown**</span>](#4-detailed-flow--component-breakdown)
  - [<span style="color: #81A1C1;">4.1 Component Roles & Responsibilities</span>](#41-component-roles--responsibilities)
  - [<span style="color: #81A1C1;">4.2 End-to-End Data Lifecycle</span>](#42-end-to-end-data-lifecycle)
- [<span style="color: #88C0D0;">**5. Implementation Roadmap & Verification Specifications**</span>](#5-implementation-roadmap--verification-specifications)
  - [<span style="color: #81A1C1;">5.1 Step 2.2.1: Dual-Pluto 4.00 MSps Safe RF Configuration & Half-Duplex IIO DMA Calibration</span>](#51-step-221-dual-pluto-400-msps-safe-rf-configuration--half-duplex-iio-dma-calibration)
  - [<span style="color: #81A1C1;">5.2 Step 2.2.2: Zero-Calibration Blind Carrier Lock Verification Across Two Independent 40 MHz Crystals</span>](#52-step-222-zero-calibration-blind-carrier-lock-verification-across-two-independent-40-mhz-crystals)
  - [<span style="color: #81A1C1;">5.3 Step 2.2.3: Distributed Recorded 5-Second 1080p30 Video Playback over 915 MHz Coaxial Link</span>](#53-step-223-distributed-recorded-5-second-1080p30-video-playback-over-915-mhz-coaxial-link)
  - [<span style="color: #81A1C1;">5.4 Step 2.2.4: Distributed Real-Time Live 1080p30 Webcam Feed (180s Endurance) over 915 MHz Coaxial Link</span>](#54-step-224-distributed-real-time-live-1080p30-webcam-feed-180s-endurance-over-915-mhz-coaxial-link)
  - [<span style="color: #81A1C1;">5.5 Step 2.2.5: Low-Jitter Frame Pacing, Smooth MJPEG Streaming & Optical Timer Integration</span>](#55-step-225-low-jitter-frame-pacing-smooth-mjpeg-streaming--optical-timer-integration)
- [<span style="color: #88C0D0;">**6. Verification & Sign-Off Checklist (1-to-1 Mapping to Section 5)**</span>](#6-verification--sign-off-checklist-1-to-1-mapping-to-section-5)
- [<span style="color: #88C0D0;">**7. Risks, Trade-offs & Mitigation**</span>](#7-risks-trade-offs--mitigation)
- [<span style="color: #88C0D0;">**8. Post-Execution Retrospective & Delta Analysis**</span>](#8-post-execution-retrospective--delta-analysis)

---

## <span style="color: #88C0D0;">**1. Overview & ELI5**</span>

### <span style="color: #81A1C1;">**1.1 TL;DR**</span>
- <span style="color: #EBCB8B;">**Full HD `1080p30` Unlocked by Dual Half-Duplex PlutoSDRs (Zero Wi-Fi Video)**</span>: Splitting TX onto <span style="color: #EBCB8B;">**PlutoSDR #1 (`usb:1.3.5`)**</span> on the <span style="color: #EBCB8B;">**Orange Pi 5**</span> and RX onto <span style="color: #EBCB8B;">**PlutoSDR #2 (`usb:1.12.5` / `192.168.3.1`)**</span> on the <span style="color: #EBCB8B;">**Linux PC Host**</span> frees each USB 2.0 bus from full-duplex traffic—unlocking `4.00 MSps` (`16.00 MB/s` per radio, `2.00 MSym/s` DVB-S QPSK `CR 3/4` = `2.765 Mbps` net MPEG-TS capacity) to carry native <span style="color: #EBCB8B;">**`1920x1080 @ 30 fps`**</span> (`2.20 Mbps` MPP H.264) directly over `915.0 MHz` coax with zero Wi-Fi video traffic.

- <span style="color: #EBCB8B;">**Zero-Calibration Blind Carrier Lock (`+-250 kHz`) & `12.29 ms` Half-Duplex IIO Rings**</span>: Two independent `40 MHz` TCXOs (`+-25 ppm`) introduce `~5–45 kHz` of inter-device <span style="color: #EBCB8B;">**Carrier Frequency Offset (CFO)**</span> plus slow thermal drift at `915.0 MHz`.
  - At `2.00 MSym/s` (`4.00 MSps`), native x86_64 `leandvb` (`-f 4000000 --sr 2000000 --cr 3/4 --anf 0 --sampler rrc --buf-factor 2`) provides an automatic <span style="color: #EBCB8B;">**`+-250.0 kHz` blind Costas pull-in window**</span> (`+-R_sym / 8`)—acquiring sub-second lock completely plug-and-play with <span style="color: #EBCB8B;">**zero pre-calibration or manual frequency tuning**</span>, matching the final wireless setup.
  - Pure half-duplex USB 2.0 DMA (`3 x 16,384` samples = `244` URBs/s, `12.29 ms` ring—`2.5x` lower latency than Phase 2.1's `31.2 ms` ring) sustains `3.999 MSps` (`16.00 MB/s`) cleanly on both hosts.

- <span style="color: #EBCB8B;">**Low-Latency Pipe Clamping & Smooth `:8080` Remote Web Preview**</span>: Clamping MPEG-TS Linux pipes via `F_SETPIPE_SZ = 4096`, setting `tsdemux latency=0`, decoding full `1920x1080` BGR frames in RAM (`appsink`), and serving a downscaled `960x540` (`q=70`, `~4.0 Mbps`, with `?hires=1` toggle for `1080p`) MJPEG stream on `:8080/stream.mjpg` eliminates multi-second queueing lag and remote Wi-Fi/Tailscale browser choppiness.

### <span style="color: #81A1C1;">**1.2 ELI5 (The Simple Analogy)**</span>
> <span style="color: #B48EAD;">**The Simple Analogy:**</span>
>
> In Phase 2.1, a single walkie-talkie on the Orange Pi 5 had to transmit and listen over the same narrow USB cord at the same time, limiting us to `720p` video and forcing the recovered video to ride across home Wi-Fi to reach your PC. Now that the Orange Pi 5 has a dedicated transmitter (`Pluto #1`) and your Linux PC has a dedicated receiver (`Pluto #2`), each USB cord becomes a one-way express lane—nearly tripling our radio data capacity to stream crisp Full HD `1080p30` video straight through the `915 MHz` coaxial wire with zero Wi-Fi detours.
>
> <br>
>
> Even though two separate radios have slightly different quartz wristwatches (`~5–45 kHz` pitch difference), widening our broadcast symbol rate to `2.00 MSym/s` gives the PC receiver an automatic `+-250 kHz` capture net—so it locks onto the Orange Pi's `1080p30` signal completely blind in under a second with zero manual tuning, while tiny `4 KB` internal pipes and a lightweight `:8080` preview stream keep remote browser viewing smooth and responsive.

### <span style="color: #81A1C1;">**1.3 Sources**</span>
- [Stage 2 Master Blueprint (`overall.md`)](overall.md)

- [Stage 2 Phase 2.1 Completed Blueprint (`phase_2_1.md`)](phase_2_1.md)

- [Stage 2 Empirical Evidence Log (`backup_evidences.md`)](backup_evidences.md)

- [Stage 1 Sign-Off Report (`../1_sw_video_pipeline/summary.md`)](../1_sw_video_pipeline/summary.md)

- [LamaBleu Pluto-DATV-test Reference](https://github.com/LamaBleu/Pluto-DATV-test)

- [PABR LeanDVB / LeanTRX Documentation](http://www.pabr.org/radio/leantrx/leantrx.en.html)

---

## <span style="color: #88C0D0;">**2. High-Level Architecture & Flowchart**</span>

```text
+---------------------------------------------------------------------------------------------------+
|               ORANGE PI 5 TX NODE (192.168.1.200:9488, eth0 UNPLUGGED, ZERO WI-FI VIDEO)          |
|                                                                                                   |
|  +----------------------------------+  MPEG-TS  +----------------------------------------------+  |
|  | Two-Stage 1080p30 Video Source   |---------->| Whitened CBR Pacer + leandvbtx (ARM64 -O3)   |  |
|  | Stage A: Recorded 5s 1080p30 .ts | 4 KB Pipe | - 2.765 Mbps CBR (2.20 Mbps H.264 + 0x1FFF)  |  |
|  | Stage B: Live /dev/video0 1080p30|           | - DVB-S QPSK CR 3/4, 2.00 MSym/s, 4.00 MSps  |  |
|  +----------------------------------+           +----------------------+-----------------------+  |
|                                                                        | s16 IQ (16.0 MB/s)       |
|                                                                        v                          |
|                                                 +----------------------------------------------+  |
|                                                 | pluto_fullduplex_io --mode tx (-u usb:1.3.5) |  |
|                                                 | - Half-duplex TX DMA (3 x 16384 = 12.29 ms)  |  |
|                                                 +----------------------+-----------------------+  |
+------------------------------------------------------------------------|--------------------------+
                                                                         | USB 2.0 High-Speed (TX)
                                                                         v
+---------------------------------------------------------------------------------------------------+
|                           PHYSICAL 915.0 MHz COAXIAL RF TRANSPORT LAYER                           |
|                                                                                                   |
|  +-----------------------------------------+         +-----------------------------------------+  |
|  | PLUTO #1 TX (usb:1.3.5, TCXO #1 40 MHz) |         | PLUTO #2 RX (usb:1.12.5, TCXO #2 40 MHz)|  |
|  | - LO: 915.0 MHz | Rate: 4.00 MSps       |  Coax   | - LO: 915.0 MHz | Rate: 4.00 MSps       |  |
|  | - RF BW: 4.00 MHz | TX Gain: -50.0 dB   |========>| - RF BW: 4.00 MHz | RX Gain: 25.0 dB    |  |
|  | - RX Chain Parked @ 865 MHz             | Direct  | - TX Chain Muted (-89.75 dB @ 965 MHz)  |  |
|  +-----------------------------------------+   SMA   +--------------------+--------------------+  |
+---------------------------------------------------------------------------|-----------------------+
                                                                            | USB 2.0 High-Speed (RX)
                                                                            v
+---------------------------------------------------------------------------------------------------+
|                           LINUX PC HOST RX NODE (x86_64 WORKSTATION)                              |
|                                                                                                   |
|  +----------------------------------------------+  s16 IQ   +----------------------------------+  |
|  | pluto_fullduplex_io --mode rx (-u usb:1.12.5)|---------->| leandvb (x86_64 -O3 -march=native|  |
|  | - Half-duplex RX DMA (3 x 16384 = 12.29 ms)  | 64KB Pipe | - -f 4e6 --sr 2e6 --cr 3/4       |  |
|  +----------------------------------------------+           | - Blind +-250 kHz Pull-In (Zero  |  |
|                                                             |   Calibration) --anf 0 --rrc     |  |
|                                                             +-----------------+----------------+  |
|                                                                               | MPEG-TS (4 KB)    |
|                                                                               v                   |
|  +---------------------------------------------------------------------------------------------+  |
|  | rx_phase_2_2_web_viewer.py (Direct Local Pipe -> tsdemux latency=0 -> avdec_h264 -> appsink)|  |
|  | - Full-Res 1920x1080 BGR Ring Buffer in RAM + Native 1080p .jpg & Inline .webp Exporter     |  |
|  | - Smooth 960x540 (q=70, ~4.0 Mbps, ?hires=1 for 1080p) Live HTTP MJPEG & RF UI (:8080)      |  |
|  +---------------------------------------------------------------------------------------------+  |
+---------------------------------------------------------------------------------------------------+
```

---

## <span style="color: #88C0D0;">**3. Assumptions & Prerequisites**</span>

### <span style="color: #81A1C1;">**3.1 Environment & Dependencies**</span>

| <span style="color: #EBCB8B;">**Dependency / Hardware**</span> | <span style="color: #EBCB8B;">**Verified Endpoint / Version**</span> | <span style="color: #EBCB8B;">**Role in Phase 2.2**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**TX Radio (PlutoSDR #1 on OPi5)**</span> | `[usb:1.3.5]` (auto-discovered by `0456:b673` / `Serial ...b5e37f7045`) | Half-duplex `915.0 MHz`, `4.00 MSps` RF transmitter (`cf-ad9361-dds-core-lpc`) |
| <span style="color: #EBCB8B;">**RX Radio (PlutoSDR #2 on Linux PC)**</span> | `[usb:1.12.5]` / `192.168.3.1` (`Serial ...fafa99f54d`, host `192.168.3.10/24`) | Half-duplex `915.0 MHz`, `4.00 MSps` RF receiver (`cf-ad9361-lpc`, zero `192.168.2.x` collision) |
| <span style="color: #EBCB8B;">**1080p30 UVC Camera & VPU (OPi5)**</span> | `/dev/video0` (`MJPG 1920x1080 @ 30/60 fps`, `Bus 007`) + `mpph264enc` | Native `1080p30` optical capture and `2.20 Mbps` Constrained Baseline H.264 encode |
| <span style="color: #EBCB8B;">**Host `libiio` & DSP Suite (Linux PC)**</span> | `libiio` (`-liio`) + `leansdr` (`-O3 -march=native`) | `16.00 MB/s` USB RX DMA, blind `+-250 kHz` `2.00 MSym/s` `CR 3/4` QPSK demodulation |
| <span style="color: #EBCB8B;">**Out-of-Band Control Plane**</span> | `wlx4401bb08462e` (`192.168.1.200:9488` SSH) | Remote TX startup, telemetry check, and teardown (<span style="color: #EBCB8B;">**zero video bytes over Wi-Fi**</span>) |

### <span style="color: #81A1C1;">**3.2 Architectural Assumptions**</span>
- <span style="color: #EBCB8B;">**`1080p30` Half-Duplex Link & USB 2.0 Budget**</span>: At `R_sym = 2,000,000 Sym/s` (`4,000,000 Sps` complex IQ = `16.00 MB/s` per half-duplex USB 2.0 bus—`0.80 MB/s` lighter than Phase 2.1's `16.80 MB/s` combined bus load), DVB-S QPSK `CR 3/4` with `RS(204, 188)` delivers `2 * 2,000,000 * (3/4) * (188/204) = 2,764,706 bps` (`2.765 Mbps`) net MPEG-TS payload. Encoding `1920x1080 @ 30 fps` at `bps=2100000 bps-max=2250000` leaves `~515 kbps` (`18.6%`) clean mux and `PID 0x1FFF` CBR null-packet margin, while matching Stage 1's `1080p` (`58.6 ms`) hardware encoder baseline.

- <span style="color: #EBCB8B;">**`12.29 ms` Half-Duplex IIO Ring-Buffer Geometry**</span>: Because `usb:1.3.5` (OPi5) executes <span style="color: #EBCB8B;">**only**</span> `iio_buffer_push()` and `usb:1.12.5` (Linux PC) executes <span style="color: #EBCB8B;">**only**</span> `iio_buffer_refill()`, `3` kernel buffers of `16,384` samples (`244` `iiiod` URBs/s, `4.096 ms` per block, `12.288 ms` max ring) avoid Zynq-7010 small-URB command overhead while cutting Phase 2.1's `31.2 ms` ring latency by `2.5x`.

- <span style="color: #EBCB8B;">**Dual-Device Pre-Stream RF Safety & LO Isolation**</span>: Prior to opening TX DMA on `usb:1.3.5`, `configure_dual_pluto_rf.sh` sets Pluto #1 TX gain to `-50.0 dB` (`4.00 MHz` RF BW), parks Pluto #2's unused `TX_LO` `50 MHz` away (`965.0 MHz`) at `-89.75 dB` gain so zero internal LO leakage enters Pluto #2's `915.0 MHz` RX mixer, and locks Pluto #2 RX gain to `manual` `25.0 dB`.

- <span style="color: #EBCB8B;">**Plug-and-Play Blind Carrier Recovery & Queueing Elimination**</span>: At `2.00 MSym/s`, `leandvb`'s native Costas loop automatically pulls in any carrier offset within `+-250.0 kHz` (`+-R_sym / 8`), comfortably absorbing two unsynchronized `40 MHz` TCXOs (`~5–45 kHz` at `915 MHz` and `~15–120 kHz` at `2.4 GHz`) with <span style="color: #EBCB8B;">**zero pre-calibration**</span>. Clamping MPEG-TS Linux pipes to `4,096 B` (`F_SETPIPE_SZ`), setting `tsdemux latency=0`, and downscaling `:8080/stream.mjpg` to `960x540 @ q=70` (`~4.0 Mbps`) eliminates multi-second pipe buffering and remote Wi-Fi/Tailscale browser stutter.

---

## <span style="color: #88C0D0;">**4. Detailed Flow & Component Breakdown**</span>

### <span style="color: #81A1C1;">**4.1 Component Roles & Responsibilities**</span>
- <span style="color: #EBCB8B;">**1080p30 Reference Clip Recorder (`record_opi5_5s_clip.sh` parameterized for `1080p30`)**</span>: Extends `record_opi5_5s_clip.sh` (`WIDTH=1920 HEIGHT=1080 FPS=30 BPS=2100000 BPS_MAX=2250000`) on the Orange Pi 5 to capture `150` live optical `1920x1080 @ 30 fps` frames from `/dev/video0` into `samples/opi5_webcam_1080p30_5s_ref.ts` (`GOP=15`, Constrained Baseline H.264) for deterministic Stage A RF validation before live camera endurance.

- <span style="color: #EBCB8B;">**Half-Duplex C `libiio` Streamer (`pluto_fullduplex_io.c` extended with `--mode tx|rx|fullduplex`)**</span>: Extends our proven C `libiio` bridge (`RULE-HYGIENE-001`, zero duplicate C files) with half-duplex `--mode tx` / `--mode rx` and `--pipe-bytes` (`fcntl(F_SETPIPE_SZ)`), sustaining `3.999 MSps` (`16.00 MB/s`) with `3 x 16,384` (`12.29 ms`) DMA rings on both OPi5 (`usb:1.3.5`) and Linux PC (`usb:1.12.5`).

- <span style="color: #EBCB8B;">**Dual-Pluto `4.00 MSps` RF Safety & DMA Verifier (`configure_dual_pluto_rf.sh`)**</span>: Configures both radios (`915.0 MHz` carrier, `4.00 MSps` sample rate, `4.00 MHz` RF bandwidth, `-50.0 dB` TX on OPi5, `25.0 dB` manual RX + muted `965.0 MHz` `-89.75 dB` TX on PC), verifies every `iio_attr` readback, and runs a `10.0 s` (`40,000,000` sample) distributed half-duplex DMA & ADC linearity check.

- <span style="color: #EBCB8B;">**Zero-Calibration Blind Lock Verifier (`verify_dual_pluto_blind_lock.py`)**</span>: Transmits a `2.00 MSym/s` (`4.00 MSps`) whitened `PID 0x1FFF` QPSK `CR 3/4` carrier from OPi5 `usb:1.3.5` to PC `usb:1.12.5` and runs native x86_64 `leandvb` (`-f 4000000 --sr 2000000 --cr 3/4 --anf 0 --sampler rrc --buf-factor 2`) with <span style="color: #EBCB8B;">**zero manual frequency offset hints**</span>, verifying `< 1.0 s` automatic blind carrier lock inside the `+-250 kHz` pull-in window while logging actual inter-crystal `CFO` (`Hz` & `ppm`), `MER`, and `VBER = 0`.

- <span style="color: #EBCB8B;">**Distributed `1080p30` TX Launcher (`run_phase_2_2_tx_opi5.sh`) & Low-Latency PC Web Receiver (`rx_phase_2_2_web_viewer.py` + `benchmark_phase_2_2.py`)**</span>: Drives `1080p30` recorded or live camera MPEG-TS into `leandvbtx -f 2 --cr 3/4 --s16 --agc --power -6` -> `usb:1.3.5` on OPi5 while Linux PC directly runs `usb:1.12.5` -> blind-locking `leandvb` -> `tsdemux latency=0` -> `avdec_h264` -> `appsink` (`1920x1080` native BGR in RAM, smooth `960x540` `:8080/stream.mjpg` preview, native `1920x1080` `.jpg` + `.webp` artifact export).

### <span style="color: #81A1C1;">**4.2 End-to-End Data Lifecycle**</span>
<span style="color: #EBCB8B;">**Step 1 - Pre-Stream Dual-Radio `4.00 MSps` Gain Guard & Half-Duplex DMA Check**</span>

- Configure Linux PC Pluto #2 (`usb:1.12.5`) first (`RX LO = 915.0 MHz`, `4.00 MSps`, `4.00 MHz` BW, `manual` `RX Gain = 25.0 dB`, unused `TX LO = 965.0 MHz` muted at `-89.75 dB`).
- Configure Orange Pi 5 Pluto #1 (`usb:1.3.5`) second (`TX LO = 915.0 MHz`, `4.00 MSps`, `4.00 MHz` BW, `TX Gain = -50.0 dB`) and verify `10.0 s` (`40,000,000` samples = `160 MB` each side) half-duplex DMA with `0` TX underruns and `0` RX ADC clips.

<span style="color: #EBCB8B;">**Step 2 - Plug-and-Play Blind Carrier Lock Across Independent `40 MHz` Crystals**</span>

- Transmit a `2.00 MSym/s` whitened QPSK `CR 3/4` stream across the `915.0 MHz` coaxial cable and feed PC `usb:1.12.5` RX IQ straight into native x86_64 `leandvb` (`-f 4000000 --sr 2000000 --cr 3/4 --anf 0 --sampler rrc --buf-factor 2`) with zero pre-tuning.
- Confirm automatic blind Costas lock (`LOCK = 1` in `< 1.0 s`), log the natural hardware `CFO` (`Hz` & `ppm`) between the two PlutoSDR crystals, and verify `MER > 20 dB` and `VBER = 0`.

<span style="color: #EBCB8B;">**Step 3 - Stage A Distributed Validation (Recorded 5-Second `1080p30` Clip over Coax)**</span>

- Record `opi5_webcam_1080p30_5s_ref.ts` (`150` frames, `1920x1080 @ 30 fps`, `~2.20 Mbps` H.264) on OPi5 and stream it (`--mode recorded`) across `usb:1.3.5` -> `915.0 MHz` coax -> PC `usb:1.12.5` for `30.0 s` (`0` Wi-Fi video bytes).
- Verify `1920x1080` decoded frame dimensions in PC RAM, `VBER = 0`, smooth `:8080` playback, and inline `.webp` artifact generation (`rf_dual_pluto_1080p30_recorded_5s.webp`).

<span style="color: #EBCB8B;">**Step 4 - Stage B Distributed Validation (180-Second Live `1080p30` Webcam Endurance over Coax)**</span>

- Switch OPi5 to `--mode live` (`/dev/video0` `1920x1080 @ 30 fps` MJPG -> `mppjpegdec` -> `mpph264enc bps=2100000 bps-max=2250000 gop=15` -> whitened `2.765 Mbps` `cbr_ts_pacer.py` -> `leandvbtx --cr 3/4` -> `usb:1.3.5`) and run `180.0 s` continuous blind-locked RF reception on PC `usb:1.12.5`.
- Record continuous CFO thermal drift trajectory, `MER`, `VBER`, `1920x1080` decoded frame count (`~5,400` frames), OPi5 Wi-Fi idle byte rate, and dual AD9363/RK3588 temperatures into `phase_2_2_benchmark.json`.

---

## <span style="color: #88C0D0;">**5. Implementation Roadmap & Verification Specifications**</span>

### <span style="color: #81A1C1;">**5.1 Step 2.2.1: Dual-Pluto `4.00 MSps` Safe RF Configuration & Half-Duplex IIO DMA Calibration**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Extend `sw/subprojects/2_wired_pluto_loopback/pluto_fullduplex_io.c` with `--mode tx|rx|fullduplex` and `F_SETPIPE_SZ` (`--pipe-bytes 4096`) clamping, compiling native `x86_64` on the Linux PC and `aarch64` on the Orange Pi 5.
- Create `sw/subprojects/2_wired_pluto_loopback/configure_dual_pluto_rf.sh` to lock safe `915.0 MHz`, `4.00 MSps`, `4.00 MHz` BW attributes across OPi5 Pluto #1 (`usb:1.3.5`, `-50.0 dB` TX) and Linux PC Pluto #2 (`usb:1.12.5`, `25.0 dB` manual RX, muted `-89.75 dB` TX at `965.0 MHz`) and execute a `10.0 s` (`40,000,000` sample, `16.00 MB/s`) distributed half-duplex DMA test (`-b 16384 -k 3`).

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Distributed `4.00 MSps` AD9363 RF control & USB 2.0 half-duplex DMA link (`OPi5 usb:1.3.5 TX` -> `915.0 MHz SMA Coax` -> `Linux PC usb:1.12.5 RX`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `sw/subprojects/2_wired_pluto_loopback/configure_dual_pluto_rf.sh --verify-dma`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: Coordinated `iio_attr` configuration followed by `10.0 s` of continuous `4.00 MSps` (`16.00 MB/s`) half-duplex IQ streaming (`3 x 16,384` = `12.29 ms` kernel buffers).
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Readback LO (`915000000` Hz), `sampling_frequency` (`4000000` Sps), `rf_bandwidth` (`4000000` Hz), TX/RX gains, Pluto #2 `rssi` (`dBm`), sustained TX & RX throughput (`4.00 MSps` / `16.00 MB/s`), and Pluto #2 12-bit RX ADC peak amplitude (`Peak < 2048`, `clipped == 0`).
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Confirm all `ad9361-phy` readback attributes match `4.00 MSps` target parameters on both `usb:1.3.5` and `usb:1.12.5` before TX DMA activation.
  2. Confirm `10.0 s` sustained `16.00 MB/s` half-duplex DMA with `+-1%` rate accuracy, `0` TX underruns, and `0` RX ADC clips.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #A3BE8C;">**PASSED (2026-11-30 19:52:49)**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Exact `4.00 MSps` / `915.0 MHz` readbacks verified (`OPi5 usb:1.3.5` `-50.0 dB` TX @ `43.0 C`; `PC usb:1.12.5` `25.0 dB` manual RX, muted `965.0 MHz` `-89.75 dB` TX @ `41.2 C`, `-64.75 dBm` coax RSSI); `3.999 MSps` (`16.00 MB/s`) OPi5 TX and `3.998 MSps` (`15.99 MB/s`, `40,000,000` samples in `10.004 s`) PC RX; `Peak = 119 / 2047` (`5.8%` FS, `0` clips).
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Migrated Pluto #2 permanently to `192.168.3.1` (`192.168.3.10/24` host) via `config.txt` + `eject` to eliminate the `192.168.2.0/24` subnet collision with `enp61s0`. At `4.00 MSps`, `2 x 4,096` (`976` URBs/s) hit Pluto's Zynq-7010 `iiiod` per-buffer command turnaround limit at `3.28 MSps`; calibrating to `3 x 16,384` (`244` URBs/s, `12.29 ms` ring—`2.5x` lower than Phase 2.1's `31.2 ms`) achieved `3.999 MSps` (`99.98%` bit-exact).
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-221-dual-pluto-400-msps-safe-rf-configuration--half-duplex-iio-dma-calibration`](backup_evidences.md#step-221-dual-pluto-400-msps-safe-rf-configuration--half-duplex-iio-dma-calibration)

<br>

### <span style="color: #81A1C1;">**5.2 Step 2.2.2: Zero-Calibration Blind Carrier Lock Verification Across Two Independent 40 MHz Crystals**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Create `sw/subprojects/2_wired_pluto_loopback/verify_dual_pluto_blind_lock.py` to transmit a `2.00 MSym/s` (`4.00 MSps`) whitened `PID 0x1FFF` QPSK `CR 3/4` carrier from OPi5 Pluto #1 (`usb:1.3.5`) across the `915.0 MHz` SMA coax into PC Pluto #2 (`usb:1.12.5`) and pipe RX IQ directly into native `x86_64` `leandvb` (`--s16 -f 4000000 --sr 2000000 --cr 3/4 --anf 0 --sampler rrc --buf-factor 2`) with <span style="color: #EBCB8B;">**zero manual frequency offset arguments**</span>.
- Validate `< 1.0 s` automatic blind carrier pull-in inside `leandvb`'s native `+-250.0 kHz` Costas window over a `15.0 s` test run, recording the natural inter-device crystal `CFO` (`Hz` & `ppm`), `MER` (`dB`), `VBER`, and valid `0x47` TS packet throughput.

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Unsynchronized dual `40 MHz` TCXO RF link (`OPi5 usb:1.3.5 TX` -> `915.0 MHz Coax` -> `PC usb:1.12.5 RX`) + plug-and-play blind-locking `x86_64` `leandvb` (`2.00 MSym/s` `CR 3/4`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `python3 sw/subprojects/2_wired_pluto_loopback/verify_dual_pluto_blind_lock.py --duration 15`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: Continuous `915.0 MHz`, `2.00 MSym/s` QPSK `CR 3/4` whitened `PID 0x1FFF` stream (`2.765 Mbps` TS) transmitted from OPi5 `usb:1.3.5` over SMA coax to PC `usb:1.12.5` for `15.0 s` with zero pre-calibration.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Blind `LOCK` acquisition latency (`ms`), `leandvb`-tracked inter-crystal `CFO` (`Hz` & `ppm` relative to `915.0 MHz`), `MER` (`dB`), `VBER`, and recovered `0x47` TS packet rate (`~1,838 pkt/s`).
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Confirm plug-and-play blind Costas acquisition (`LOCK = 1` in `< 1.0 s`) without any `--tune` hint and verify natural inter-crystal `|CFO|` sits cleanly inside `+-250.0 kHz`.
  2. Confirm `Mean MER > 20.0 dB`, `VBER == 0.000000`, and `0` lock drops at `CR 3/4` over `15.0 s`.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #A3BE8C;">**PASSED (2026-11-30 20:49:38)**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Blind lock acquired in **`46.0 ms`** (`LOCK` timeline `[(0.029, 0), (0.046, 1)]`, `0` drops over `15.005 s`); natural dual-TCXO `CFO = +1,607.2 Hz` (`+1.76 ppm @ 915 MHz`, `0.6%` of `+-250 kHz` pull-in window); `Mean MER = 22.51 dB` (`Max 23.1 dB`); `VBER = 0.000000`; `27,536` `0x47` TS packets recovered (`2.761 Mbps`, `25,809` sequence-checked, `0` gaps).
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Compiled `/tmp/leandvb` with strict IEEE-754 `-O3 -march=native -funroll-loops` (`33.31 MSps` at `--sampler rrc --rrc-rej 15` vs. `2.06 MSps` scalar `--viterbi`), widened AD9363 analog BBF to `5.00 MHz` (`-30.0 dB` TX / `28.0 dB` manual RX -> `-46.5 dBm` RSSI), pinned the OPi5 TX chain to Cortex-A76 cores (`taskset -c 4-7`, `gc.disable()`), and sized OPi5 TX DMA to `4 x 32,768` (`32.8 ms` cushion, matching Phase 2.1's `31.2 ms` immunity to Wi-Fi/USB scheduler jitter) while keeping PC RX at `3 x 16,384` (`12.3 ms`).
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-222-zero-calibration-blind-carrier-lock-verification-across-two-independent-40-mhz-crystals`](backup_evidences.md#step-222-zero-calibration-blind-carrier-lock-verification-across-two-independent-40-mhz-crystals)

<br>

### <span style="color: #81A1C1;">**5.3 Step 2.2.3: Distributed Recorded 5-Second `1080p30` Video Playback over 915 MHz Coaxial Link**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Parameterize `record_opi5_5s_clip.sh` to record a `5.0-second` (`150`-frame) `1920x1080 @ 30 fps` (`~2.20 Mbps` H.264) reference clip (`samples/opi5_webcam_1080p30_5s_ref.ts`), and implement `run_phase_2_2_tx_opi5.sh` (`--mode recorded`) + `rx_phase_2_2_web_viewer.py` + `benchmark_phase_2_2.py` (`usb:1.12.5` -> blind-locking `leandvb --cr 3/4 --anf 0 --sampler rrc --buf-factor 2` -> `4 KB` pipe -> `tsdemux latency=0` -> `avdec_h264` -> `appsink`).
- Stream `opi5_webcam_1080p30_5s_ref.ts` in seamless CBR loop (`2.765 Mbps`) across the `915.0 MHz` dual-Pluto coaxial cable for `30.0 s` with <span style="color: #EBCB8B;">**zero Wi-Fi video packets**</span>, saving `phase_2_2_recorded_benchmark.json`, native `1920x1080` `rf_dual_pluto_1080p30_recorded_5s.jpg`, and inline looping `.webp` (`rf_dual_pluto_1080p30_recorded_5s.webp`).

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: End-to-end distributed `1080p30` recorded-video RF pipeline (`OPi5 1080p30 5s Clip -> usb:1.3.5 TX -> 915 MHz Coax -> PC usb:1.12.5 RX -> Low-Latency :8080 Viewer`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode recorded --duration 30`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: Seamless `30.0 s` CBR-paced (`2.765 Mbps`) loop of `opi5_webcam_1080p30_5s_ref.ts` (`1920x1080 @ 30 fps`) modulated at `2.00 MSym/s` QPSK `CR 3/4` across `915.0 MHz` coax while `wlx4401bb08462e` carries `0` video packets.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Blind `LOCK` (`1`), `MER` (`dB`), tracked `CFO` (`Hz`), `VBER`, decoded resolution (`1920x1080`) & frame count on PC, OPi5 Wi-Fi TX byte rate (`< 15 kbps`), `:8080` MJPEG responsiveness, and native `1080p` `.jpg` + `.webp` outputs.
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Confirm `150/150` `1920x1080` reference recording (`<= 2.30 Mbps`), `0` lock drops, `Mean MER > 20.0 dB`, and `VBER == 0.000000` over `30.0 s` across the dual-Pluto coax link.
  2. Confirm OPi5 `wlx4401bb08462e` TX rate stays `< 15 kbps` (proving `100%` RF video transport) while PC decodes native `1920x1080` frames and serves smooth `:8080` preview.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #A3BE8C;">**PASSED (2026-12-01 18:18:11)**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: `opi5_webcam_1080p30_5s_ref.ts` verified (`150/150` frames, `1920x1080 @ 30 fps`, `2.100 Mbps`); blind lock in **`144.2 ms`** (`0` drops over `30 s`), `Mean MER = 22.44 dB` (`Max 23.1 dB`), `Mean CFO = +1,700.8 Hz`, `VBER = 0.000000`, **`807` native `1920x1080` frames decoded (`30.67 fps`, `54,103` TS pkts)**, OPi5 Wi-Fi TX = **`2.15 kbps`** (`8,953 B` in `33.34 s` = `0` Wi-Fi video bytes).
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Replaced `iio_info -s` (`5.0 s` mDNS scan) at stream startup with `3 ms` `lsusb` `0456:b673` URI discovery (`144.2 ms` blind lock), configured `tsdemux ignore-pcr=true latency=0` (eliminating `700 ms` default PCR delay), and offloaded animated `.webp` encoding to an isolated child process so Python's GIL never stalls the `4.00 MSps` RX stream.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-223-distributed-recorded-5-second-1080p30-video-playback-over-915-mhz-coaxial-link`](backup_evidences.md#step-223-distributed-recorded-5-second-1080p30-video-playback-over-915-mhz-coaxial-link)

<br>

### <span style="color: #81A1C1;">**5.4 Step 2.2.4: Distributed Real-Time Live `1080p30` Webcam Feed (180s Endurance) over 915 MHz Coaxial Link**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Switch `run_phase_2_2_tx_opi5.sh` to `--mode live`, capturing real-time `1920x1080 @ 30 fps` MJPG optical frames from `/dev/video0` on the Orange Pi 5 (`v4l2src` -> `mppjpegdec` -> `mpph264enc bps=2100000 bps-max=2250000 gop=15` -> `mpegtsmux alignment=7` -> whitened `2.765 Mbps` `cbr_ts_pacer.py` -> `leandvbtx --cr 3/4` -> `usb:1.3.5`) and receiving directly on the Linux PC (`usb:1.12.5` -> blind-locking `leandvb --cr 3/4` -> `rx_phase_2_2_web_viewer.py` `:8080`).
- Execute the `180.0-second` (`3-minute`) continuous Full HD `1080p30` endurance benchmark (`benchmark_phase_2_2.py --mode live --duration 180`), keeping `:8080` live for smooth remote browser viewing while exporting `phase_2_2_benchmark.json`, native `1920x1080` `rf_dual_pluto_1080p30_live_webcam.jpg`, and inline looping `.webp` (`rf_dual_pluto_1080p30_live_webcam.webp`).

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Full distributed real-time `1080p30` camera-to-SDR-to-PC pipeline (`OPi5 /dev/video0 1080p30 -> MPP H.264 -> Pluto #1 TX -> 915 MHz Coax -> Pluto #2 RX -> PC 1080p Decode & :8080 Viewer`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode live --duration 180`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: `180.0` continuous seconds (`720,000,000` complex IQ samples at `4.00 MSps`) of live `1920x1080 @ 30 fps` `/dev/video0` camera capture on the Orange Pi 5 streamed over the `915.0 MHz` dual-Pluto SMA coaxial link to the Linux PC host.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Uninterrupted runtime (`>= 180.0 s`), continuous blind-tracked `CFO` thermal drift curve (`Hz`), `Mean/Min MER` (`dB`), steady-state `VBER`, total `1920x1080` decoded frames (`~5,350+` frames), OPi5 Wi-Fi byte rate (`< 15 kbps`), RK3588 CPU/thermals, and dual AD9363 die temperatures (`usb:1.3.5` & `usb:1.12.5`).
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Sustain `180.0 s` of uninterrupted `1920x1080 @ 30 fps` live RF video across two independent PlutoSDR crystals with `0` demodulator lock drops and steady-state `VBER < 1e-5` (`target 0`).
  2. Verify smooth low-latency `:8080` browser streaming (`960x540` default preview + native `1920x1080` RAM decode) and bounded SoC/transceiver temperatures (`< 65 C`).

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #A3BE8C;">**PASSED (2026-12-01 19:26:37)**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: `180.0 s` uninterrupted `1920x1080 @ 30 fps` live RF (`720,000,000` IQ samples at `4.00 MSps`), blind lock in **`571.9 ms`** (`0` lock drops over `180 s`), `Mean MER = 22.58 dB` (`Max 23.5 dB`), `Mean CFO = +1,547.7 Hz` (`[+1,183, +1,987] Hz`), `VBER = 0.000000`, **`5,384` live `1080p` frames decoded (`31.02 fps`)**, OPi5 Wi-Fi TX = **`2.19 kbps`** (`0` Wi-Fi video), RK3588 `41.6 C` (`load 1.31`), both AD9363 dies `44.7 C`.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Authored a zero-GIL native C `MSG_DONTWAIT` pipe-to-UDP forwarder (`ts_udp_bridge.c`) so serving `30 fps` `960x540` MJPEG over Tailscale (`http://100.122.199.31:8080`) never stalls `leandvb`, and sized OPi5 TX kernel buffers to `6 x 32,768` (`49.1 ms`) to absorb `130-second` `rtl8821cu` background Wi-Fi scan IRQ spikes while `/dev/video0` streams live `1080p30` MJPG concurrently.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-224-distributed-real-time-live-1080p30-webcam-feed-180s-endurance-over-915-mhz-coaxial-link`](backup_evidences.md#step-224-distributed-real-time-live-1080p30-webcam-feed-180s-endurance-over-915-mhz-coaxial-link)

<br>

### <span style="color: #81A1C1;">**5.5 Step 2.2.5: Low-Jitter Frame Pacing, Smooth MJPEG Streaming & Optical Timer Integration**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Eliminate multi-frame decoder batching, `mpegtsmux` tail-packet holdback, and `tsdemux` PES oscillation by setting `avdec_h264 thread-type=slice max-threads=1`, widening FEC code rate to `CR 7/8` (`3.225 Mbps` net TS capacity at `2.00 MSym/s`) with `gop=45` (`qp-init=32 qp-min=30 qp-max=48`, `bps=1850000 bps-max=2000000`), switching to `mpegtsmux alignment=1`, upgrading `ts_udp_bridge.c` into a zero-latency C PES-to-H.264 Access Unit extractor (`AF_UNIX` `SOCK_DGRAM` -> `appsrc alignment=au`), and halving IIO block steps (`-b 16384 -k 10` TX / `-b 16384 -k 8` RX, `--buf-factor 2`).
- Enable `TCP_NODELAY = 1`, single-`sendall()` atomic MJPEG writes, a `2`-frame per-client pacing FIFO, inter-frame `dt_ms` jitter metrics (`mean_dt_ms`, `std_dt_ms`, `p95_dt_ms`), and a `60 fps` `/timer` (`HH:MM:SS.mmm`) optical stopwatch + `GET /api/latest_frame.npy` OCR endpoint inside `rx_phase_2_2_web_viewer.py`.

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Low-jitter `1080p30` `CR 7/8` live RF pipeline + zero-latency C H.264 AU bridge + `TCP_NODELAY` `:8080` MJPEG viewer & `/timer` optical stopwatch.
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode live --duration 30 --cr 7/8`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: `30.0 s` live `1920x1080 @ 30 fps` `/dev/video0` feed (`gop=45`, `mpegtsmux alignment=1`, `1.85 Mbps` H.264) over `915.0 MHz` `2.00 MSym/s` QPSK `CR 7/8` (`3.225 Mbps` TS) into `rx_phase_2_2_web_viewer.py`.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Inter-frame interval distribution (`mean_dt_ms ~ 33.3 ms`, `std_dt_ms`, `p95_dt_ms`), `LOCK` (`0` drops), `MER` (`>= 20 dB`), `VBER` (`< 1e-4`), and live `:8080` / `:8080/timer` endpoint availability.
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Confirm `p95_dt_ms < 48.0 ms` (`mean_dt_ms` within `33.3 +- 1.5 ms`), eliminating `> 100 ms` `avdec_h264` / `alignment=7` / `tsdemux` frame clumping.
  2. Confirm `0` lock drops, `MER > 20 dB`, and live `:8080` (`localhost` & Tailscale) + `/timer` optical stopwatch readiness.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #A3BE8C;">**PASSED (2026-12-02 07:54:14)**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: `mean_dt_ms = 33.35 ms` (`300` live samples, ideal `33.33 ms`), **`p95_dt_ms = 40.68 ms`** (slashed from `> 100 ms` in Step 2.2.4 and `66.64 ms` before `alignment=1` + C AU bridge), `864` live `1920x1080` frames (`30.34 fps`), `0` lock drops, `Mean MER = 22.57 dB` (`Max 23.1 dB`), `Steady-State VBER = 0.000000`, `Mean CFO = +1,159.0 Hz`, OPi5 Wi-Fi TX = `2.15 kbps` (`0` Wi-Fi video), RK3588 `38.8 C` (`load 1.05`), Plutos `42.1 C` TX / `38.6 C` RX.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Discovered that RK3588 `mpph264enc` stops emitting periodic IDRs at `gop=60` (switched to verified `gop=45` `1.5 s` interval with `qp-min=30`), discovered `mpegtsmux alignment=7` held trailing `1–6` TS packets of every non-multiple-of-7 frame for `33.3 ms` (switched to `alignment=1`), and upgraded `ts_udp_bridge.c` into a zero-latency C MPEG-TS PES-to-H.264 AU extractor over `AF_UNIX` `SOCK_DGRAM` -> `appsrc alignment=au` to eliminate `tsdemux` holdback oscillation completely.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-225-low-jitter-frame-pacing-smooth-mjpeg-streaming--optical-timer-integration`](backup_evidences.md#step-225-low-jitter-frame-pacing-smooth-mjpeg-streaming--optical-timer-integration)

<br>

### <span style="color: #81A1C1;">**5.6 Step 2.2.6: Native `1080p30` RK3588 Hardware Rolling Intra-Refresh (Zero Periodic IDR Hitch)**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Replace periodic `~50–75 KB` `1080p` IDR keyframes (`gop=45`, which physically take `125–186 ms` across `3.225 Mbps` `CR 7/8` -> visible `~0.19 s` pause every `1.5 s` even on a native host display) with a dedicated native C Rockchip MPP hardware encoder (`sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c`) targeting RK3588 `vepu580` (`librockchip_mpp`).
- Keep full native **`1920x1080 @ 30 fps`** resolution while eliminating periodic IDR spikes via continuous hardware **macroblock-row Rolling Intra-Refresh** (`MppEncROIRegion.intra = 1` sliding `2–4` MB rows per frame with `h264:const_intra = 1`, `rc:gop = 0`, `~34`-frame / `1.13 s` full refresh sweep), injecting periodic `SPS/PPS` + ISO/IEC 14496-10 Annex D.1.7 `recovery_point` SEI (`~48 B` every `15` frames) and exact-`PES_packet_length` MPEG-TS `PID 0x41` packetization so late-joining RF receivers recover a complete, artifact-free `1080p` image within `<= 1.5 s` without ever waiting for an IDR.
- Trim default remote `/stream.mjpg` preview in `rx_phase_2_2_web_viewer.py` from `960x540 @ q=70` (`~11.3 Mbps`) to `800x450 @ q=58` (`~4.0 Mbps`) for stutter-free Tailscale viewing while keeping native `1920x1080` frames in RAM (`?hires=1` & `/api/latest_frame.npy`).

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Full `1920x1080 @ 30 fps` RK3588 hardware Intra-Refresh RF pipeline (`OPi5 /dev/video0 -> mppjpegdec -> opi5_mpp_ir_enc -> cbr_ts_pacer -> leandvbtx CR 7/8 -> Pluto #1 -> 915 MHz Coax -> Pluto #2 -> leandvb -> C H264 AU bridge -> avdec_h264`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: Late-join recovery test (`no-IDR` mid-stream join) + `python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode live --duration 30 --cr 7/8`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: `30.0 s` live `1920x1080 @ 30 fps` `/dev/video0` feed capturing the `60 fps` bouncing motion ball & `HH:MM:SS.mmm` optical stopwatch on the MSI host PC screen over `915.0 MHz` `CR 7/8` (`3.225 Mbps` TS).
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Per-frame steady-state byte size (`target <= 13.4 KB` / frame), late-join visual recovery (`no IDR` required), `mean_dt_ms ~ 33.3 ms`, `std_dt_ms`, `p95_dt_ms`, **`max_dt_ms`** (eliminating the `150–190 ms` IDR pause!), `LOCK` (`0` drops), `MER >= 20 dB`, `VBER == 0`, and Tailscale MJPEG bitrate (`< 6 Mbps`).
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Confirm a late-joining `avdec_h264` receiver tuning in mid-stream (zero IDR frames sent) recovers a sharp, full `1920x1080` picture within `<= 2.0 s` via the hardware Intra-Refresh sweep.
  2. Confirm `30.0 s` live `1080p30` RF streaming achieves `max_dt_ms < 65 ms` (down from `166–190 ms`), `std_dt_ms < 8 ms` (down from `20.9 ms`), `p95_dt_ms < 45 ms`, `0` lock drops, and `VBER = 0.000000`.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #A3BE8C;">**PASSED (2026-12-03 20:58:22)**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Native **`1920x1080 @ 30.01 fps`** (`872` frames, `0` lock drops, `Mean MER = 22.38 dB`, `VBER = 0.000000`, `2.27 kbps` OPi5 Wi-Fi TX, RK3588 `load 0.76` @ `43.5 C`). Per-frame steady size: `avg = 7.41 KB`, **`max = 9.95 KB`** (`25.3 ms < 33.3 ms` wire time, `0` periodic IDRs!). Live RF inter-frame pacing (`300` samples): `mean_dt_ms = 33.34 ms`, **`std_dt_ms = 7.16 ms`** (down `70%` from `20.9–23.6 ms`), **`p95_dt_ms = 44.99 ms`**, `min_dt_ms = 15.61 ms`, **`max_dt_ms = 55.07 ms`** (down `71%` from `166.1–189.7 ms`!). Mid-stream NO-IDR late-join recovery verified visually (`ir_gdr35_mid_sweep.jpg` -> `ir_gdr35_full_recovered.jpg`).
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Compiled official `rockchip-linux/mpp` (`9b56348`) into subproject-local `mpp_local/` on OPi5 (fixing `mpp_runtime.c` `access("/dev/dma_heap/system", R_OK | W_OK)` so non-root `video` group cleanly uses `/dev/dri/card0` DRM buffers) to unlock native `VEPU580` `rc:refresh_en=1` / `rc:refresh_mode=0` / `rc:refresh_num=2`; discovered `rc:gop` sets the GDR sweep period (`gop=35` triggers continuous rolling waves replacing IDRs); matched `mppjpegdec`'s `1920x1088` (`3,133,440 B`) NV12 stride via `fdsink fd=3` (isolating `librga` banners); switched `rx_phase_2_2_web_viewer.py` to `output-corrupt=true discard-corrupted-frames=false`, `800x450 @ q=58` (`7.77 Mbps` vs `11.27 Mbps`), and `boot_id` automatic browser reload + `/api/scene` control.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-226-native-1080p30-rk3588-hardware-rolling-intra-refresh-zero-periodic-idr-hitch`](backup_evidences.md#step-226-native-1080p30-rk3588-hardware-rolling-intra-refresh-zero-periodic-idr-hitch)

---

## <span style="color: #88C0D0;">**6. Verification & Sign-Off Checklist (1-to-1 Mapping to Section 5)**</span>

| <span style="color: #EBCB8B;">**Step #**</span> | <span style="color: #EBCB8B;">**Subsystem / Task**</span> | <span style="color: #EBCB8B;">**Implementation Scope**</span> | <span style="color: #EBCB8B;">**Primary Verification SUT & Runner**</span> | <span style="color: #EBCB8B;">**Key Pass Criteria**</span> | <span style="color: #EBCB8B;">**Status**</span> |
| :---: | :--- | :--- | :--- | :--- | :---: |
| <span style="color: #EBCB8B;">**Step 2.2.1**</span> | Dual-Pluto `4.00 MSps` RF & Half-Duplex DMA | Add `--mode tx\|rx` + `4 KB` pipe clamp to `pluto_fullduplex_io.c`; test `4.00 MSps` DMA (`usb:1.3.5` -> `usb:1.12.5`). | <span style="color: #EBCB8B;">**SUT**</span>: Dual-Pluto `4.00 MSps` Half-Duplex DMA<br><span style="color: #EBCB8B;">**Runner**</span>: `configure_dual_pluto_rf.sh --verify-dma` | Exact `4.00 MSps` readbacks, `16.0 MB/s` sustained (`0` underruns, `0` clips) | <span style="color: #A3BE8C;">**2026-11-30 19:52:49**</span><br>[Evidence](backup_evidences.md#step-221-dual-pluto-400-msps-safe-rf-configuration--half-duplex-iio-dma-calibration) |
| <span style="color: #EBCB8B;">**Step 2.2.2**</span> | Zero-Calibration Blind Lock (`+-250 kHz`) | Verify plug-and-play blind `leandvb --cr 3/4` lock across two `40 MHz` crystals with zero pre-tuning. | <span style="color: #EBCB8B;">**SUT**</span>: Dual-TCXO RF Link & Blind `leandvb`<br><span style="color: #EBCB8B;">**Runner**</span>: `verify_dual_pluto_blind_lock.py --duration 15` | Blind lock `46.0 ms`, `CFO +1.61 kHz`, `MER 22.51 dB`, `VBER = 0` (`0` gaps) | <span style="color: #A3BE8C;">**2026-11-30 20:49:38**</span><br>[Evidence](backup_evidences.md#step-222-zero-calibration-blind-carrier-lock-verification-across-two-independent-40-mhz-crystals) |
| <span style="color: #EBCB8B;">**Step 2.2.3**</span> | Distributed Recorded `5s` `1080p30` Clip over Coax | Record `5s` `1080p30` clip (`2.10 Mbps`) and stream (`--mode recorded`) from OPi5 TX to PC RX (`0` Wi-Fi video). | <span style="color: #EBCB8B;">**SUT**</span>: `1080p30` `5s` Clip -> Dual-Pluto Coax -> PC<br><span style="color: #EBCB8B;">**Runner**</span>: `benchmark_phase_2_2.py --mode recorded` | `807` `1920x1080` frames, `0` drops, `VBER = 0`, `2.15 kbps` Wi-Fi, `.webp` verified | <span style="color: #A3BE8C;">**2026-12-01 18:18:11**</span><br>[Evidence](backup_evidences.md#step-223-distributed-recorded-5-second-1080p30-video-playback-over-915-mhz-coaxial-link) |
| <span style="color: #EBCB8B;">**Step 2.2.4**</span> | Distributed Live `1080p30` Webcam (`180s`) over Coax | Stream live `1920x1080 @ 30 fps` `/dev/video0` (`--mode live`) from OPi5 TX to PC RX for `180 s` with `:8080` UI. | <span style="color: #EBCB8B;">**SUT**</span>: Live `1080p30` `/dev/video0` -> Coax -> PC<br><span style="color: #EBCB8B;">**Runner**</span>: `benchmark_phase_2_2.py --mode live` | `5,384` `1080p` frames, `0` drops, `MER 22.58 dB`, `VBER = 0`, `44.7 C` dies | <span style="color: #A3BE8C;">**2026-12-01 19:26:37**</span><br>[Evidence](backup_evidences.md#step-224-distributed-real-time-live-1080p30-webcam-feed-180s-endurance-over-915-mhz-coaxial-link) |
| <span style="color: #EBCB8B;">**Step 2.2.5**</span> | Low-Jitter Frame Pacing & `:8080/timer` Stopwatch | `avdec_h264` slice-mode (`max-threads=1`), `CR 7/8` (`3.23 Mbps`) + `gop=45`, `alignment=1`, C PES->H264 AU bridge, `TCP_NODELAY=1`. | <span style="color: #EBCB8B;">**SUT**</span>: Low-Jitter `1080p30` `CR 7/8` & `:8080`<br><span style="color: #EBCB8B;">**Runner**</span>: `benchmark_phase_2_2.py --mode live --duration 30 --cr 7/8` | `mean_dt = 33.35 ms`, `p95_dt = 40.68 ms`, `0` drops, `VBER = 0`, `/timer` live | <span style="color: #A3BE8C;">**2026-12-02 07:54:14**</span><br>[Evidence](backup_evidences.md#step-225-low-jitter-frame-pacing-smooth-mjpeg-streaming--optical-timer-integration) |
| <span style="color: #EBCB8B;">**Step 2.2.6**</span> | Native `1080p30` HW Rolling Intra-Refresh | Custom RK3588 `vepu580` MPP C encoder (`opi5_mpp_ir_enc.c`) with native `rc:refresh_en=1` (`gop=35`, `ir_rows=2`) + `recovery_point` SEI + High/CABAC. | <span style="color: #EBCB8B;">**SUT**</span>: Live `1080p30` Intra-Refresh RF Link<br><span style="color: #EBCB8B;">**Runner**</span>: `benchmark_phase_2_2.py --mode live --duration 30 --cr 7/8` | `max_dt = 55.07 ms`, `std_dt = 7.16 ms`, `p95_dt = 44.99 ms`, `0` IDRs, `VBER = 0` | <span style="color: #A3BE8C;">**2026-12-03 20:58:22**</span><br>[Evidence](backup_evidences.md#step-226-native-1080p30-rk3588-hardware-rolling-intra-refresh-zero-periodic-idr-hitch) |

---

## <span style="color: #88C0D0;">**7. Risks, Trade-offs & Mitigation**</span>

| <span style="color: #EBCB8B;">**Identified Risk**</span> | <span style="color: #EBCB8B;">**Severity**</span> | <span style="color: #EBCB8B;">**Mitigation Strategy**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**`mpph264enc` `1080p30` Keyframe Bursts Exceeding `2.765 Mbps` RF Link**</span> | High | Enforce strict CBR bounds (`bps=2100000 bps-max=2250000 qp-init=30 qp-min=20 qp-max=46 gop=15 profile=baseline`) in `record_opi5_5s_clip.sh` and `run_phase_2_2_tx_opi5.sh`, keeping `~515 kbps` (`18.6%`) headroom inside the `2.765 Mbps` `CR 3/4` TS pipe. |
| <span style="color: #EBCB8B;">**Startup Spectral Harmonic False-Lock During Camera Warmup**</span> | Medium | Keep `cbr_ts_pacer.py`'s `256`-packet `os.urandom(184)` whitened `PID 0x1FFF` null-packet pool active so `leandvb`'s `+-250 kHz` blind Costas loop locks strictly onto the true carrier rather than `I=12` interleaver spurs. |
| <span style="color: #EBCB8B;">**Pluto #2 Internal TX-to-RX LO Leakage Degrading `CR 3/4` SNR**</span> | Medium | Mute Pluto #2's unused TX attenuator (`out_voltage0_hardwaregain = -89.75 dB`) and park Pluto #2's unused `TX_LO` `50 MHz` away (`965.0 MHz`) in `configure_dual_pluto_rf.sh` so zero local oscillator leakage enters the `915.0 MHz` RX mixer (`CR 3/4` requires `~5.5 dB` Eb/N0 vs `> 22 dB` available coax MER). |
| <span style="color: #EBCB8B;">**Linux Pipe & `tsdemux` Queueing Delay in Remote `:8080` Viewer**</span> | Medium | Clamp MPEG-TS pipe capacities to `4,096 B` (`F_SETPIPE_SZ`), set `tsdemux latency=0` and `appsink max-buffers=1 drop=true`, and downscale `:8080/stream.mjpg` to `960x540 @ q=70` (`?hires=1` for native `1080p`) while retaining native `1920x1080` frames in RAM. |

---

## <span style="color: #88C0D0;">**8. Post-Execution Retrospective & Delta Analysis**</span>

### <span style="color: #81A1C1;">**8.1 Missing Elements in Original Plan**</span>
- <span style="color: #EBCB8B;">**Host `192.168.2.0/24` Subnet Collision with Physical Ethernet (`enp61s0`)**</span>: Plugging PlutoSDR #2 into the Linux PC host brought up its USB RNDIS interface (`enx00e022701fdc`) at `192.168.2.10/24` (`metric 101`), colliding directly with `enp61s0` (`192.168.2.1/24` `PYNQ-Direct`, `metric 102`) until we updated Pluto #2's `config.txt` + `eject` + power-cycle to permanently assign `192.168.3.1` (`192.168.3.10/24` host).

- <span style="color: #EBCB8B;">**Zynq-7010 `iiiod` Small-URB Overhead & Scalar `--viterbi` Bottleneck at `4.00 MSps`**</span>: At `4.00 MSps`, `2 x 4,096` (`976` `iiiod` round-trips/s) capped USB throughput at `3.21 MSps`, while `leansdr`'s unvectorized scalar `--viterbi` capped CPU throughput at `2.06 MSps` (and `-Ofast` broke IEEE-754 phase-modulo rounding). Strict `-O3 -march=native` with `--sampler rrc --rrc-rej 15` (`33.31 MSps`) and `3 x 16,384` RX / `6 x 32,768` TX buffers resolved all USB and DSP stalls.

- <span style="color: #EBCB8B;">**Python GIL Coupling, `mpegtsmux alignment=7` Tail Holdback & RK3588 `gop=60` IDR Suppression**</span>: Serving `30 fps` MJPEG over Tailscale inside Python stalled `leandvb` stdout reads until isolated into C; `mpegtsmux alignment=7` held the last `1–6` trailing TS packets of non-multiple-of-7 frames for an entire `33.3 ms` frame period; and Rockchip `mpph264enc gop=60` emitted only a single initial IDR frame (`gop=45` verified clean).

### <span style="color: #81A1C1;">**8.2 Additions & Enhancements Implemented**</span>
- <span style="color: #EBCB8B;">**Plug-and-Play Zero-Calibration Blind Carrier Recovery (`CR 7/8`, `3.225 Mbps`)**</span>: Verified `leandvb`'s native `+-250.0 kHz` automatic blind pull-in at `2.00 MSym/s`, locking onto the `+1.16–1.61 kHz` dual-TCXO offset with zero `--tune` pre-calibration files and `VBER = 0.000000` at both `CR 3/4` and `CR 7/8`.

- <span style="color: #EBCB8B;">**Zero-Latency C PES-to-H.264 AU Demuxer (`ts_udp_bridge.c`) & Low-Jitter `:8080` Viewer**</span>: Replaced GStreamer `tsdemux` with a zero-GIL C MPEG-TS `PID 0x41` PES-length demuxer flushing complete H.264 Access Units over `AF_UNIX` `SOCK_DGRAM` (`MSG_DONTWAIT`) into `appsrc alignment=au ! avdec_h264 thread-type=slice max-threads=1`, paired with `mpegtsmux alignment=1`, `TCP_NODELAY = 1` atomic MJPEG, a `2`-frame pacing FIFO, and an integrated `60 fps` `:8080/timer` optical stopwatch (`p95_dt_ms = 40.68 ms`, `mean_dt_ms = 33.35 ms`).

- <span style="color: #EBCB8B;">**Quantitative Zero-Wi-Fi-Video Telemetry Proof**</span>: Instrumented `/sys/class/net/wlx4401bb08462e/statistics/tx_bytes` on the Orange Pi 5, proving only `2.15–2.19 kbps` (SSH shell keepalive) crossed Wi-Fi during `1080p30` RF transmission.

### <span style="color: #81A1C1;">**8.3 Key Takeaways & Impact on Next Phases**</span>
- <span style="color: #EBCB8B;">**Ready for Phase 2.3 Optical Glass-to-Glass SDR Latency Benchmark**</span>: Eliminating `mpegtsmux alignment=7` tail holdback, `tsdemux` PES buffering, `h264parse` 1-frame lookahead, and `FF_THREAD_FRAME` 4-frame batching not only cut `p95_dt_ms` to `40.68 ms` for buttery-smooth live viewing, it also removed `~100–160 ms` of hidden video pipeline latency right before measuring Phase 2.3 optical glass-to-glass latency via `:8080/timer` and `GET /api/latest_frame.npy`.
