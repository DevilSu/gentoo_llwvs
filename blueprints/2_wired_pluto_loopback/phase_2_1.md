# <span style="color: #88C0D0;">**Stage 2 Phase 2.1: Single PlutoSDR Full-Duplex Wired RF Loopback on Orange Pi 5**</span>

### <span style="color: #81A1C1;">**Filename:** `phase_2_1.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Author**</span> | devilsu |
| <span style="color: #EBCB8B;">**Created**</span> | 2026-11-29 16:04 PST |
| <span style="color: #EBCB8B;">**Modified**</span> | 2026-11-29 16:27 PST |
| <span style="color: #EBCB8B;">**Version**</span> | v1.2.0 |
| <span style="color: #EBCB8B;">**Status**</span> | Approved 2026-11-29 16:32:10 |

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
  - [<span style="color: #81A1C1;">5.1 Step 2.1.1: Orange Pi 5 Wireless Cutover & RK3588 Kernel USB OTG PlutoSDR Enumeration</span>](#51-step-211-orange-pi-5-wireless-cutover--rk3588-kernel-usb-otg-plutosdr-enumeration)
  - [<span style="color: #81A1C1;">5.2 Step 2.1.2: USB Webcam Verification & 5-Second Reference Video Recording on Orange Pi 5</span>](#52-step-212-usb-webcam-verification--5-second-reference-video-recording-on-orange-pi-5)
  - [<span style="color: #81A1C1;">5.3 Step 2.1.3: Native ARM64 leansdr Compilation & RK3588 Baseband Pipe Verification</span>](#53-step-213-native-arm64-leansdr-compilation--rk3588-baseband-pipe-verification)
  - [<span style="color: #81A1C1;">5.4 Step 2.1.4: Pre-Stream Safe AD9363 RF Gain Configuration & IIO Ring-Buffer Calibration</span>](#54-step-214-pre-stream-safe-ad9363-rf-gain-configuration--iio-ring-buffer-calibration)
  - [<span style="color: #81A1C1;">5.5 Step 2.1.5: Recorded 5-Second Video Playback over 915 MHz PlutoSDR Coaxial Loopback</span>](#55-step-215-recorded-5-second-video-playback-over-915-mhz-plutosdr-coaxial-loopback)
  - [<span style="color: #81A1C1;">5.6 Step 2.1.6: Real-Time Live Webcam Feed (180s Endurance) over 915 MHz PlutoSDR Coaxial Loopback</span>](#56-step-216-real-time-live-webcam-feed-180s-endurance-over-915-mhz-plutosdr-coaxial-loopback)
- [<span style="color: #88C0D0;">**6. Verification & Sign-Off Checklist (1-to-1 Mapping to Section 5)**</span>](#6-verification--sign-off-checklist-1-to-1-mapping-to-section-5)
- [<span style="color: #88C0D0;">**7. Risks, Trade-offs & Mitigation**</span>](#7-risks-trade-offs--mitigation)
- [<span style="color: #88C0D0;">**8. Post-Execution Retrospective & Delta Analysis**</span>](#8-post-execution-retrospective--delta-analysis)

---

## <span style="color: #88C0D0;">**1. Overview & ELI5**</span>

### <span style="color: #81A1C1;">**1.1 TL;DR**</span>
- <span style="color: #EBCB8B;">**Single-Pluto Full-Duplex RF Validation on Orange Pi 5**</span>: Phase 2.1 transitions the DVB-S QPSK pipeline onto the physical <span style="color: #EBCB8B;">**ADALM-Pluto SDR**</span> (`usb:1.2.5`) attached directly to the <span style="color: #EBCB8B;">**Orange Pi 5**</span> (`192.168.1.200:9488`), running simultaneous transmit and receive over a single SMA coaxial wire (`TX` -> `RX`) at `915.0 MHz` (`1.0 MSym/s`, `2.0 MSps`) with `0 ppm` CFO via the shared `40 MHz` TCXO.

- <span style="color: #EBCB8B;">**Two-Stage Progressive Video Validation (Recorded Clip First, Live Camera Second)**</span>: After verifying the physical USB UVC webcam (`/dev/video0`) on the Orange Pi 5 and recording a `5.0-second` hardware-encoded reference clip (`opi5_webcam_5s_ref.ts`), we first validate the `915.0 MHz` PlutoSDR RF loopback using <span style="color: #EBCB8B;">**recorded video playback**</span> to isolate RF/DSP behavior from live V4L2 camera timing, and then graduate to the <span style="color: #EBCB8B;">**real-time live camera feed**</span> (`180 s` endurance).
  - Pre-stream `ad9361-phy` configuration locks `out_voltage0_hardwaregain = -50.0 dB` and manual RX gain (`20.0 dB`) prior to TX DMA startup so the direct single-wire SMA connection never clips the RX ADC.
  - Full-duplex `16-bit` complex IQ streaming at `2.0 MSps` (`-b 4096` samples = `2.048 ms` per block) consumes `16.0 MB/s` combined USB 2.0 bandwidth, safely below the `ehci-platform` ceiling (`~24 MB/s`).

- <span style="color: #EBCB8B;">**Out-of-Band Wi-Fi Control & Live PC Video Display**</span>: Native ARM64 `leandvb` on the Orange Pi 5 demodulates the `915.0 MHz` RX IQ stream (`MER > 20 dB`, `VBER = 0`) and forwards the RF-recovered MPEG-TS video over `ATT65CZfUI` Wi-Fi to the <span style="color: #EBCB8B;">**Linux PC Host**</span> (`192.168.1.197:5004`) for live zero-buffer screen rendering.

### <span style="color: #81A1C1;">**1.2 ELI5 (The Simple Analogy)**</span>
> <span style="color: #B48EAD;">**The Simple Analogy:**</span>
>
> Imagine testing a brand-new walkie-talkie radio circuit before walking across town with two separate units. First, you record a clean five-second voice memo into your microphone to make sure the microphone itself works, then play that exact five-second recording through a short wire connecting the radio's transmitter jack back into its own receiver jack at whisper-quiet volume (`-50 dBm`) so you know with certainty that the radio link is crystal clear.
>
> <br>
>
> Once the recorded five-second video clip plays cleanly across the `915 MHz` coaxial wire on the PlutoSDR and appears on your PC screen over Wi-Fi, we switch the input over to the live USB webcam feed for a continuous three-minute endurance test—proving the entire camera-to-radio-to-screen chain works in real time.

### <span style="color: #81A1C1;">**1.3 Sources**</span>
- [Stage 2 Master Blueprint (`overall.md`)](overall.md)

- [Stage 2 Empirical Evidence Log (`backup_evidences.md`)](backup_evidences.md)

- [Stage 1 Sign-Off Report (`../1_sw_video_pipeline/summary.md`)](../1_sw_video_pipeline/summary.md)

- [LamaBleu Pluto-DATV-test Reference](https://github.com/LamaBleu/Pluto-DATV-test)

- [PABR LeanDVB / LeanTRX Documentation](http://www.pabr.org/radio/leantrx/leantrx.en.html)

---

## <span style="color: #88C0D0;">**2. High-Level Architecture & Flowchart**</span>

```text
+---------------------------------------------------------------------------------------------------+
|                     ORANGE PI 5 (RK3588 @ 192.168.1.200, eth0 DISCONNECTED)                       |
|                                                                                                   |
|  +----------------------------------+  MPEG-TS  +----------------------------------------------+  |
|  | Two-Stage Video Source           |---------->| leandvbtx (ARM64 Native -O3)                 |  |
|  | Stage A: Recorded 5s Webcam Clip | (800 kbps)| - DVB-S QPSK, Code Rate 1/2                  |  |
|  | Stage B: Live /dev/video0 (MPP)  |           | - 1.0 MSym/s, 2.0 MSps s16 Complex IQ        |  |
|  +----------------------------------+           +----------------------+-----------------------+  |
|                                                                        | s16 IQ (8.0 MB/s)        |
|                                                                        v                          |
|  +----------------------------------+           +----------------------------------------------+  |
|  | Wi-Fi UDP Forwarder              |           | iio_writedev (-u usb:1.2.5 -b 4096)          |  |
|  | - Forwards RF-recovered MPEG-TS  |           | - Pushes TX DMA blocks (2.05 ms / block)     |  |
|  | - udpsink 192.168.1.197:5004     |           +----------------------+-----------------------+  |
|  +----------------+-----------------+                                  | USB 2.0 High-Speed       |
|                   ^                                                    | (Bus 001 Dev 002)        |
|                   | Recovered MPEG-TS                                  v                          |
|  +----------------+-----------------+           +----------------------------------------------+  |
|  | leandvb (ARM64 Native -O3)       |           | iio_readdev (-u usb:1.2.5 -b 4096)           |  |
|  | - Gardner Timing & Costas Loop   |<----------| - Pulls RX DMA blocks (2.05 ms / block)      |  |
|  | - Viterbi FEC, MER/VBER Logs     | s16 IQ    +----------------------+-----------------------+  |
|  +----------------------------------+ (8.0 MB/s)                       ^                          |
+-------------------|----------------------------------------------------|--------------------------+
                    | Wi-Fi (ATT65CZfUI)                                 | USB 2.0 Full-Duplex
                    | wlx4401bb08462e                                    | (16.0 MB/s Combined)
                    v                                                    v
+--------------------------------------+          +-------------------------------------------------+
| LINUX PC HOST (192.168.1.197)        |          | SINGLE ADALM-PLUTO SDR (AD9363, Shared 40 MHz)  |
|                                      |          |                                                 |
| +----------------------------------+ |          |  [ TX Chain (cf-ad9361-dds-core-lpc) ]          |
| | Live RX Player (GStreamer)       | |          |  - LO: 915.0 MHz | Rate: 2.0 MSps               |
| | - udpsrc port=5004 -> tsdemux    | |          |  - Pre-Stream TX Gain: -50.0 dB (~-50 dBm)      |
| | - h264parse -> avdec_h264        | |          |                      |                          |
| | - autovideosink sync=false       | |          |                      v  Direct Single-Wire SMA  |
| +----------------------------------+ |          |  [ RX Chain (cf-ad9361-lpc) ]                   |
+--------------------------------------+          |  - LO: 915.0 MHz | Rate: 2.0 MSps               |
                                                  |  - Manual RX Gain: 20.0 dB (Linear, No Clip)    |
                                                  +-------------------------------------------------+
```

---

## <span style="color: #88C0D0;">**3. Assumptions & Prerequisites**</span>

### <span style="color: #81A1C1;">**3.1 Environment & Dependencies**</span>

| <span style="color: #EBCB8B;">**Dependency / Tool**</span> | <span style="color: #EBCB8B;">**Required Version**</span> | <span style="color: #EBCB8B;">**Purpose**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Orange Pi 5 Kernel**</span> | `5.10.110-rockchip-rk3588` (OTG-patched `/boot/Image`) | Direct root-hub USB enumeration of ADALM-Pluto SDR (`usb:1.2.5`) and USB UVC webcam |
| <span style="color: #EBCB8B;">**USB UVC Webcam**</span> | `/dev/video0` (`1280x720 @ 30/60 fps` MJPG) | Physical optical video source on Orange Pi 5 (verified in Step 2.1.2; zero synthetic `videotestsrc`) |
| <span style="color: #EBCB8B;">**Industrial I/O (`libiio`)**</span> | `v0.24` (`iio_info`, `iio_attr`, `iio_writedev`, `iio_readdev`) | Transceiver register configuration and low-latency IQ DMA streaming |
| <span style="color: #EBCB8B;">**C++ Toolchain on OPi5**</span> | `g++` / `make` (`aarch64-linux-gnu`) | Native ARMv8 compilation of `leandvbtx` and `leandvb` (`-O3 -mcpu=cortex-a76`) |
| <span style="color: #EBCB8B;">**GStreamer & Rockchip MPP**</span> | `GStreamer 1.20+` (`/dev/video-enc0`, `mppjpegdec`, `mpph264enc`) | Hardware MJPG decode and H.264 compression on OPi5; live display on Linux PC |
| <span style="color: #EBCB8B;">**Wireless Control & Display Link**</span> | `rtl8821cu` (`wlx4401bb08462e` on `ATT65CZfUI`) | Out-of-band SSH (`192.168.1.200:9488`) and recovered video forwarding to PC (`192.168.1.197`) |

### <span style="color: #81A1C1;">**3.2 Architectural Assumptions**</span>
- <span style="color: #EBCB8B;">**USB 2.0 Bandwidth Envelope**</span>: Operating at `1.0 MSym/s` with `2` samples/symbol yields a `2.0 MSps` complex baseband rate (`2,000,000 * 4 B = 8.0 MB/s` per direction, or `16.0 MB/s` full-duplex), staying safely below the PlutoSDR's `20–25 MB/s` USB 2.0 sustained limit while supporting `~920 kbps` clean MPEG-TS payload at QPSK `CR 1/2`.

- <span style="color: #EBCB8B;">**Safe Pre-Stream Gain Ordering**</span>: The Phase 2.1 RF guard script strictly applies `out_voltage0_hardwaregain = -50.0` dB and `in_voltage0_gain_control_mode = manual` (`in_voltage0_hardwaregain = 20.0` dB) via `iio_attr` before launching `iio_writedev`, guaranteeing the RX LNA (`-10 dBm` compression threshold) never experiences an unattenuated `0 dBm` carrier burst across the direct single-wire SMA jumper.

- <span style="color: #EBCB8B;">**Progressive Real-Video Stimulus (Recorded Playback -> Live Feed)**</span>: Synthetic test patterns (`videotestsrc`) are not used. Instead, Step 2.1.2 first verifies that the physical USB UVC webcam (`/dev/video0`) is plugged into the Orange Pi 5 and records a `5.0-second` hardware-encoded `720p30` MPEG-TS clip (`opi5_webcam_5s_ref.ts`). Step 2.1.5 validates the `915.0 MHz` PlutoSDR RF loopback using paced playback of that recorded `5.0-second` clip, and Step 2.1.6 then validates the live `/dev/video0` real-time camera stream.

---

## <span style="color: #88C0D0;">**4. Detailed Flow & Component Breakdown**</span>

### <span style="color: #81A1C1;">**4.1 Component Roles & Responsibilities**</span>
- <span style="color: #EBCB8B;">**Webcam Verifier & 5s Clip Recorder (`record_opi5_5s_clip.sh`)**</span>: Enumerates `/dev/video0` on the Orange Pi 5 (`v4l2-ctl --list-devices` and `--list-formats-ext`), captures `150` frames (`5.0 s` at `1280x720 @ 30 fps`) through `mppjpegdec` -> `mpph264enc bps=800000 gop=15 rc-mode=cbr` -> `mpegtsmux alignment=7`, saves `opi5_webcam_5s_ref.ts`, and extracts a verification `.jpg` frame to confirm optical image integrity.

- <span style="color: #EBCB8B;">**RF Configuration Guard (`configure_pluto_rf.sh`)**</span>: Auto-detects the PlutoSDR USB URI on the Orange Pi 5, programs `915.0 MHz` TX/RX LO, `2.0 MSps` baseband sampling, `2.0 MHz` RF bandwidth, `-50.0 dB` TX attenuation, and `20.0 dB` manual RX gain, and verifies every readback attribute before enabling DMA.

- <span style="color: #EBCB8B;">**Full-Duplex SDR Loopback Engine (`run_phase_2_1_pluto_loopback.sh`)**</span>: Supports two explicit `--mode` flags on the Orange Pi 5:
  - `--mode recorded`: Streams the recorded `5.0-second` webcam clip (`opi5_webcam_5s_ref.ts`, single-pass or seamless loop paced at real-time CBR via GStreamer `filesrc` -> `tsdemux` -> `h264parse` -> `mpegtsmux` / `clocksync`) into `leandvbtx` -> `iio_writedev`, while concurrently running `iio_readdev` -> `leandvb` -> UDP `192.168.1.197:5004`.
  - `--mode live`: Streams live `/dev/video0` camera frames (`v4l2src` -> `mppjpegdec` -> `mpph264enc` -> `mpegtsmux`) directly through the exact same `915.0 MHz` PlutoSDR full-duplex RF pipeline.

- <span style="color: #EBCB8B;">**PC Host Live Display & Stability Monitor (`rx_phase_2_1_viewer.sh` & `benchmark_phase_2_1.py`)**</span>: Receives the RF-demodulated MPEG-TS stream on the Linux PC (`udpsrc port=5004`), renders the live video window via `avdec_h264` -> `autovideosink sync=false`, and logs `MER`, `VBER`, `CFO`, frame counts, and SoC/AD9363 thermals into `hw/subprojects/2_wired_pluto_loopback/phase_2_1_benchmark.json`.

- <span style="color: #EBCB8B;">**Physical RF & Carrier Configuration (Confirmed)**</span>: Direct single-wire SMA coaxial jumper connecting Pluto `TX` to `RX` (`out_voltage0_hardwaregain = -50.0 dB`, manual RX gain `20.0 dB`) operating at `915.0 MHz` (`915000000` Hz) US ISM band (`> 1.5 GHz` clear of `2457 MHz` Wi-Fi).

### <span style="color: #81A1C1;">**4.2 End-to-End Data Lifecycle**</span>
<span style="color: #EBCB8B;">**Step 1 - Webcam Enumeration & Deterministic 5-Second Reference Capture**</span>

- Verify the USB UVC webcam is plugged into the Orange Pi 5 (`/dev/video0`) and responds to `v4l2-ctl`.
- Record `5.0` seconds (`150` frames at `1280x720 @ 30 fps`) using Rockchip MPP hardware H.264 encoding (`800 kbps`, `GOP=15`) into `opi5_webcam_5s_ref.ts` and validate the recorded file with `ffprobe`.

<span style="color: #EBCB8B;">**Step 2 - Safe RF Transceiver Initialization & DMA Calibration**</span>

- `configure_pluto_rf.sh` locks `altvoltage0` (RX LO) and `altvoltage1` (TX LO) to `915000000` Hz on `ad9361-phy`.
- It sets `sampling_frequency = 2000000` (`2.0 MSps`), `rf_bandwidth = 2000000` (`2.0 MHz`), `out_voltage0_hardwaregain = -50.0` dB, and `in_voltage0_hardwaregain = 20.0` dB (`manual` AGC mode) prior to opening any DMA buffer.

<span style="color: #EBCB8B;">**Step 3 - Stage A RF Loopback Validation (Recorded 5-Second Video Playback)**</span>

- Feed the recorded `5.0-second` webcam clip (`--mode recorded`) at real-time pace into native ARM64 `leandvbtx` (`-f 2 --cr 1/2 --s16`) -> `iio_writedev -b 4096 cf-ad9361-dds-core-lpc`.
- Capture RX IQ via `iio_readdev -b 4096 cf-ad9361-lpc` -> native ARM64 `leandvb`, verify `LOCK = 1`, `MER > 20 dB`, and `VBER = 0`, and watch the RF-recovered `5-second` video clip render on the Linux PC display (`192.168.1.197:5004`).

<span style="color: #EBCB8B;">**Step 4 - Stage B RF Loopback Validation (Real-Time Live Webcam Feed)**</span>

- Switch `run_phase_2_1_pluto_loopback.sh` to `--mode live`, ingesting live `/dev/video0` camera frames on the Orange Pi 5 into Rockchip MPP `mpph264enc` (`800 kbps`, `GOP=15`) and transmitting across the `915.0 MHz` single-wire PlutoSDR loopback.
- Sustain continuous real-time RF transmission and live PC display rendering for `180.0` seconds with zero demodulator lock drops.

---

## <span style="color: #88C0D0;">**5. Implementation Roadmap & Verification Specifications**</span>

### <span style="color: #81A1C1;">**5.1 Step 2.1.1: Orange Pi 5 Wireless Cutover & RK3588 Kernel USB OTG PlutoSDR Enumeration**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Configure NetworkManager (`wlx4401bb08462e`, Realtek `rtl8821cu`) on the Orange Pi 5 to connect to `ATT65CZfUI` (`192.168.1.200/24`, route metric `50`, auto-connect enabled) and update `sw/subprojects/1_sw_video_pipeline/deploy_tx_opi5.sh` to default `OPI5_HOST` to `192.168.1.200`.
- Patch `/boot/Image` offset `0xa3ae9c` (`37000ba0` -> `1400005d`, backup at `/boot/Image.bak_orig`) on the Orange Pi 5 to bypass `usb_enumerate_device_otg()` so root-hub USB ports cleanly enumerate dual-role OTG devices (`0456:b673`).

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Orange Pi 5 wireless interface (`wlx4401bb08462e`) and RK3588 USB 2.0 host controller (`ehci-platform`) + ADALM-Pluto SDR (`usb:1.2.5`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `sw/subprojects/1_sw_video_pipeline/deploy_tx_opi5.sh run "lsusb && iio_info -s && iio_attr -u usb:1.2.5 -c ad9361-phy temp0 input"`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: Unplug physical `eth0` Ethernet cable, reboot Orange Pi 5 with PlutoSDR plugged directly into the built-in USB 2.0 port, and issue remote `libiio` queries over Wi-Fi SSH (`192.168.1.200:9488`).
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: `eth0` link carrier state (`NO-CARRIER`), `wlx4401bb08462e` IPv4 lease, `lsusb` VID:PID (`0456:b673`), `iio_info -s` context URI, and live AD9363 `temp0` readback.
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Verify direct Wi-Fi SSH connectivity (`0%` ping loss) with `eth0` physically disconnected.
  2. Verify all `4` PlutoSDR IIO devices (`ad9361-phy`, `xadc`, `cf-ad9361-dds-core-lpc`, `cf-ad9361-lpc`) enumerate without `set a_alt_hnp_support failed: -32` errors.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #A3BE8C;">**PASSED (2026-11-29 15:52:49)**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Wi-Fi IP `192.168.1.200/24` active with `eth0` `DOWN`; PlutoSDR enumerated at `[usb:1.2.5]` with `4` IIO devices and `46491 mC` (`46.5 C`) AD9363 die temperature.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Replaced the single conditional branch at `0xffffffc010a3ae9c` in `/boot/Image` to bypass `usb_enumerate_device_otg()`, eliminating the Linux 5.10 root-hub OTG HNP `-32` abort while preserving `vermagic` for `rtl8821cu`.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-211-orange-pi-5-out-of-band-wi-fi-migration--rk3588-kernel-config_usb_otg-plutosdr-enumeration-fix`](backup_evidences.md#step-211-orange-pi-5-out-of-band-wi-fi-migration--rk3588-kernel-config_usb_otg-plutosdr-enumeration-fix)

<br>

### <span style="color: #81A1C1;">**5.2 Step 2.1.2: USB Webcam Verification & 5-Second Reference Video Recording on Orange Pi 5**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Create `sw/subprojects/2_wired_pluto_loopback/record_opi5_5s_clip.sh` to verify that the physical USB UVC webcam (`/dev/video0`) is connected and enumerated alongside the Wi-Fi dongle and PlutoSDR on the Orange Pi 5.
- Record a deterministic `5.0-second` (`150` frames at `1280x720 @ 30 fps`) hardware-encoded H.264 MPEG-TS clip (`opi5_webcam_5s_ref.ts`, `800 kbps`, `GOP=15`, `alignment=7`) on the Orange Pi 5 using `v4l2src` -> `mppjpegdec` -> `mpph264enc`, sync a copy + extracted verification frame (`hw/subprojects/2_wired_pluto_loopback/opi5_webcam_5s_frame.jpg`) back to the Linux PC host, and inspect stream metadata via `ffprobe`.

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Physical USB UVC webcam (`/dev/video0`) and Rockchip MPP hardware encoder (`mppjpegdec` + `mpph264enc`) on the Orange Pi 5 (`192.168.1.200`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `sw/subprojects/2_wired_pluto_loopback/record_opi5_5s_clip.sh`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: `150` live optical `1280x720 @ 30 fps` MJPG frames (`num-buffers=150`) captured from `/dev/video0` on the Orange Pi 5 while PlutoSDR and Wi-Fi NIC remain active on USB.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: `lsusb` & `/dev/video0` presence, `v4l2-ctl` format listing, `ffprobe` codec/resolution/duration/frame-count report (`1280x720`, `h264`, `~5.0 s`, `150` frames, `~800 kbps`), and extracted `.jpg` visual frame check.
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Confirm simultaneous USB bus coexistence on Orange Pi 5: UVC Webcam (`/dev/video0`), ADALM-Pluto SDR (`0456:b673`), and Realtek Wi-Fi NIC (`0bda:c820`).
  2. Confirm `opi5_webcam_5s_ref.ts` records cleanly for `5.0 s` (`150` frames, zero dropped buffers) and decodes cleanly on the Linux PC host.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #4C566A;">**PENDING**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Target `/dev/video0` verified, `150` frames (`5.00 s` at `30 fps`), `800 kbps` H.264 MPEG-TS, verified `.jpg` keyframe.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Pending execution.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-212-usb-webcam-verification--5-second-reference-video-recording-on-orange-pi-5`](backup_evidences.md)

<br>

### <span style="color: #81A1C1;">**5.3 Step 2.1.3: Native ARM64 `leansdr` Compilation & RK3588 Baseband Pipe Verification**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Sync `leansdr` sources to the Orange Pi 5 and compile `leandvbtx` and `leandvb` natively on `aarch64` with Cortex-A76 optimizations (`CXXFLAGS="-O3 -mcpu=cortex-a76"`, headless CLI mode).
- Create `sw/subprojects/2_wired_pluto_loopback/test_opi5_arm64_dsp.sh` to pass the recorded `5.0-second` webcam clip (`opi5_webcam_5s_ref.ts`) through `leandvbtx` -> RAM pipe -> `leandvb` at `2.0 MSps` (`1.0 MSym/s` QPSK `CR 1/2`) on the RK3588 before engaging RF hardware.

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: ARM64 `leandvbtx` and `leandvb` DSP binaries executing on the Orange Pi 5 RK3588 CPU.
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `sw/subprojects/2_wired_pluto_loopback/test_opi5_arm64_dsp.sh`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: The recorded `5.0-second` webcam MPEG-TS file (`opi5_webcam_5s_ref.ts`) modulated to `2.0 MSps` `s16` IQ and piped into `leandvb` on the Orange Pi 5.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Compilation exit code, achieved IQ processing rate (`> 2.0 MSps` real-time requirement), `VBER` (`0`), and valid `0x47` MPEG-TS packet and H.264 frame recovery count.
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Clean native `aarch64` build of `leandvbtx` and `leandvb` on Orange Pi 5.
  2. Bit-exact DVB-S QPSK software modulation/demodulation of `opi5_webcam_5s_ref.ts` at `>= 2.0 MSps` with `VBER = 0`.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #4C566A;">**PENDING**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Target `>= 2.0 MSps` real-time rate on RK3588, `VBER = 0`, full `5.0 s` TS clip recovered.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Pending execution.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-213-native-arm64-leansdr-compilation--rk3588-baseband-pipe-verification`](backup_evidences.md)

<br>

### <span style="color: #81A1C1;">**5.4 Step 2.1.4: Pre-Stream Safe AD9363 RF Gain Configuration & IIO Ring-Buffer Calibration**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Create `sw/subprojects/2_wired_pluto_loopback/configure_pluto_rf.sh` to deterministically program `ad9361-phy` attributes on the PlutoSDR (`915.0 MHz` TX/RX LO, `2.0 MSps` sample rate, `2.0 MHz` RF bandwidth, `-50.0 dB` TX `hardwaregain`, `manual` `20.0 dB` RX `hardwaregain`).
- Validate sustained full-duplex USB 2.0 DMA streaming (`iio_writedev -b 4096` concurrent with `iio_readdev -b 4096`) over `10` seconds (`20,000,000` complex samples each way) across the direct single-wire SMA connection to verify zero USB stalls and zero RX ADC clipping.

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: ADALM-Pluto `ad9361-phy` control plane and `cf-ad9361-dds-core-lpc` / `cf-ad9361-lpc` USB 2.0 DMA endpoints on Orange Pi 5 (`usb:1.2.5`).
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `sw/subprojects/2_wired_pluto_loopback/configure_pluto_rf.sh --verify-dma`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: Register write sequence via `iio_attr` followed by a `10 s` full-duplex `2.0 MSps` (`8.0 MB/s` TX + `8.0 MB/s` RX) DMA transfer test at `-b 4096`.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Exact `iio_attr` readback values (`915000000` Hz, `2000000` Sps, `-50.000000 dB` TX, `20.000000 dB` RX, `rssi`), sustained byte rate (`MB/s`), and RX peak sample amplitude (`max |I|, |Q| < 2048` 12-bit full scale).
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Confirm all `ad9361-phy` readback attributes match target values prior to TX stream activation.
  2. Confirm full-duplex `iio_writedev` + `iio_readdev` sustains `8.0 MB/s` (`+-2%`) per direction over `10 s` with peak RX ADC amplitude inside linear bounds (`< 80%` full scale).

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #4C566A;">**PENDING**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Target `2.00 MSps` sustained full-duplex (`16.0 MB/s` total), `0` USB timeouts, peak RX ADC amplitude `< 1650` / `2048`.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Pending execution.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-214-pre-stream-safe-ad9363-rf-gain-configuration--iio-ring-buffer-calibration`](backup_evidences.md)

<br>

### <span style="color: #81A1C1;">**5.5 Step 2.1.5: Recorded 5-Second Video Playback over 915 MHz PlutoSDR Coaxial Loopback**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Implement `sw/subprojects/2_wired_pluto_loopback/run_phase_2_1_pluto_loopback.sh --mode recorded` (on Orange Pi 5) and `sw/subprojects/2_wired_pluto_loopback/rx_phase_2_1_viewer.sh` (on Linux PC host).
- Transmit the recorded `5.0-second` webcam clip (`opi5_webcam_5s_ref.ts`, paced in seamless loop for `30 s`) over `leandvbtx` -> `iio_writedev` -> Pluto `915.0 MHz` single-wire SMA loopback -> `iio_readdev` -> `leandvb --info` -> Wi-Fi UDP (`192.168.1.197:5004`), verifying RF constellation lock (`MER`, `CFO`, `VBER`) and rendering the RF-recovered recorded video on the Linux PC display.

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: Full-duplex `915.0 MHz` PlutoSDR coaxial RF loopback driven by recorded `5-second` webcam video playback (`--mode recorded`) with PC Wi-Fi UDP display.
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_1.py --mode recorded --duration 30`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: Real-time paced playback of `opi5_webcam_5s_ref.ts` (`720p30`, `800 kbps` H.264) modulated to `1.0 MSym/s` QPSK (`CR 1/2`, `2.0 MSps` IQ) across the `915.0 MHz` coaxial wire for `30 s` (`6` consecutive `5 s` loops).
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: `leandvb` `LOCK` state (`1`), `MER` (dB), `CFO` (Hz), `VBER`, decoded video frame count on Linux PC host, live PC display playback (`autovideosink sync=false`), and saved RF-recovered verification frame (`hw/subprojects/2_wired_pluto_loopback/rf_recovered_recorded_5s.jpg`).
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Fast carrier acquisition (`LOCK = 1` in `< 1.5 s`) with `MER > 20.0 dB`, `|CFO| < 500 Hz`, and `VBER == 0`.
  2. Clean visual playback and decoded `.jpg` snapshot of the recorded `5-second` webcam clip on the Linux PC host after physical `915.0 MHz` RF transit.

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #4C566A;">**PENDING**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Target `LOCK = 1`, `MER > 20 dB`, `|CFO| < 500 Hz`, `VBER = 0`, clean PC playback of recorded `5 s` clip.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Pending execution.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-215-recorded-5-second-video-playback-over-915-mhz-plutosdr-coaxial-loopback`](backup_evidences.md)

<br>

### <span style="color: #81A1C1;">**5.6 Step 2.1.6: Real-Time Live Webcam Feed (180s Endurance) over 915 MHz PlutoSDR Coaxial Loopback**</span>

#### <span style="color: #8FBCBB;">**1. Implementation Scope:**</span>
- Switch `run_phase_2_1_pluto_loopback.sh` to `--mode live`, ingesting live optical frames directly from `/dev/video0` on the Orange Pi 5 (`v4l2src` -> `mppjpegdec` -> `mpph264enc bps=800000 gop=15` -> `mpegtsmux alignment=7`) into the `915.0 MHz` PlutoSDR single-wire RF loopback and forwarding the RF-recovered stream over Wi-Fi (`192.168.1.197:5004`) to the Linux PC display.
- Execute the `180-second` continuous real-time camera endurance run (`benchmark_phase_2_1.py --mode live --duration 180`) and export telemetry to `hw/subprojects/2_wired_pluto_loopback/phase_2_1_benchmark.json`.

#### <span style="color: #8FBCBB;">**2. Verification Specification:**</span>
- <span style="color: #EBCB8B;">**SUT**</span>: End-to-end real-time `/dev/video0` webcam -> Orange Pi 5 MPP H.264 -> PlutoSDR `915.0 MHz` full-duplex RF loopback -> Wi-Fi UDP -> Linux PC live display pipeline.
- <span style="color: #EBCB8B;">**Testbench & Runner**</span>: `python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_1.py --mode live --duration 180`.
- <span style="color: #EBCB8B;">**Input Stimulus**</span>: Continuous `180.0 s` live `1280x720 @ 30 fps` webcam feed captured from `/dev/video0` on the Orange Pi 5 while USB bus shares UVC webcam + PlutoSDR + Wi-Fi NIC.
- <span style="color: #EBCB8B;">**Monitored Outputs**</span>: Uninterrupted runtime (`>= 180.0 s`), sustained `MER` (dB) and `VBER`, decoded live frame count on PC, saved live RF-recovered `.jpg` frame (`hw/subprojects/2_wired_pluto_loopback/rf_recovered_live_webcam.jpg`), RK3588 CPU load & thermals, AD9363 die temperature, and `phase_2_1_benchmark.json`.
- <span style="color: #EBCB8B;">**Test Scenarios**</span>:
  1. Smooth live camera rendering on the Linux PC display (`autovideosink sync=false`) with zero USB bandwidth contention across `/dev/video0`, `usb:1.2.5`, and `wlx4401bb08462e`.
  2. Continuous `180.0 s` endurance run with `0` pipeline crashes, `0` demodulator lock drops, and bounded RK3588/AD9363 thermals (`< 65 C`).

#### <span style="color: #8FBCBB;">**3. Execution Results & Evolution:**</span>
- <span style="color: #EBCB8B;">**Verdict**</span>: <span style="color: #4C566A;">**PENDING**</span>
- <span style="color: #EBCB8B;">**Key Metrics**</span>: Target `>= 180.0 s` uninterrupted live camera RF streaming, `MER > 20 dB`, `0` lock drops, verified live `.jpg` capture.
- <span style="color: #EBCB8B;">**Changes Made to Pass**</span>: Pending execution.
- <span style="color: #EBCB8B;">**Evidence Anchor**</span>: [`backup_evidences.md#step-216-real-time-live-webcam-feed-180s-endurance-over-915-mhz-plutosdr-coaxial-loopback`](backup_evidences.md)

---

## <span style="color: #88C0D0;">**6. Verification & Sign-Off Checklist (1-to-1 Mapping to Section 5)**</span>

| <span style="color: #EBCB8B;">**Step #**</span> | <span style="color: #EBCB8B;">**Subsystem / Task**</span> | <span style="color: #EBCB8B;">**Implementation Scope**</span> | <span style="color: #EBCB8B;">**Primary Verification SUT & Runner**</span> | <span style="color: #EBCB8B;">**Key Pass Criteria**</span> | <span style="color: #EBCB8B;">**Status**</span> |
| :---: | :--- | :--- | :--- | :--- | :---: |
| <span style="color: #EBCB8B;">**Step 2.1.1**</span> | OPi5 Wi-Fi Cutover & Kernel USB OTG Pluto Fix | Connect `wlx4401bb08462e` (`192.168.1.200`) and patch `/boot/Image` (`0xa3ae9c`) to enumerate PlutoSDR on root USB port. | <span style="color: #EBCB8B;">**SUT**</span>: OPi5 Wi-Fi + USB OTG + Pluto (`usb:1.2.5`)<br><span style="color: #EBCB8B;">**Runner**</span>: `deploy_tx_opi5.sh` | `eth0` unplugged, `0456:b673` & `4` IIO devices online (`46.5 C` die temp) | <span style="color: #A3BE8C;">**2026-11-29 15:52:49**</span><br>[Evidence](backup_evidences.md#step-211-orange-pi-5-out-of-band-wi-fi-migration--rk3588-kernel-config_usb_otg-plutosdr-enumeration-fix) |
| <span style="color: #EBCB8B;">**Step 2.1.2**</span> | USB Webcam Check & `5s` Reference Recording | Verify `/dev/video0` is plugged in & functional on OPi5 and record `5.0 s` (`150` frames) `720p30` MPP H.264 clip. | <span style="color: #EBCB8B;">**SUT**</span>: OPi5 `/dev/video0` UVC + MPP H.264<br><span style="color: #EBCB8B;">**Runner**</span>: `record_opi5_5s_clip.sh` | `/dev/video0` active alongside Pluto + Wi-Fi; `5.0 s` (`150` frames) `.ts` & `.jpg` verified | <span style="color: #4C566A;">**Planned (Pending Step 2.1.2)**</span> |
| <span style="color: #EBCB8B;">**Step 2.1.3**</span> | Native ARM64 `leansdr` Build & DSP Benchmark | Compile `leandvbtx` / `leandvb` (`-O3 -mcpu=cortex-a76`) on OPi5 and test `2.0 MSps` RAM pipe on `5s` clip. | <span style="color: #EBCB8B;">**SUT**</span>: ARM64 `leandvbtx` & `leandvb` on RK3588<br><span style="color: #EBCB8B;">**Runner**</span>: `test_opi5_arm64_dsp.sh` | Clean `aarch64` build, `>= 2.0 MSps` real-time rate, `VBER = 0` on `5s` clip | <span style="color: #4C566A;">**Planned (Pending Step 2.1.3)**</span> |
| <span style="color: #EBCB8B;">**Step 2.1.4**</span> | Safe AD9363 RF Gain & IIO Buffer Calibration | Program `915 MHz`, `2.0 MSps`, `-50.0 dB` TX / `20.0 dB` RX gain and benchmark `-b 4096` full-duplex DMA. | <span style="color: #EBCB8B;">**SUT**</span>: Pluto `ad9361-phy` & TX/RX DMA (`usb:1.2.5`)<br><span style="color: #EBCB8B;">**Runner**</span>: `configure_pluto_rf.sh --verify-dma` | Exact attribute readback, `8.0 MB/s` TX & RX sustained, zero RX clipping | <span style="color: #4C566A;">**Planned (Pending Step 2.1.4)**</span> |
| <span style="color: #EBCB8B;">**Step 2.1.5**</span> | Recorded `5s` Video Playback over `915 MHz` RF | Stream recorded `5.0 s` webcam clip (`--mode recorded`) across Pluto single-wire RF loopback to PC display. | <span style="color: #EBCB8B;">**SUT**</span>: Recorded `5s` Clip -> `915 MHz` Pluto RF -> PC<br><span style="color: #EBCB8B;">**Runner**</span>: `benchmark_phase_2_1.py --mode recorded` | `LOCK = 1` (`< 1.5 s`), `MER > 20 dB`, `VBER = 0`, clean PC playback of `5s` clip | <span style="color: #4C566A;">**Planned (Pending Step 2.1.5)**</span> |
| <span style="color: #EBCB8B;">**Step 2.1.6**</span> | Real-Time Live Webcam (`180s`) over `915 MHz` RF | Stream live `/dev/video0` feed (`--mode live`) across Pluto single-wire RF loopback to PC display for `180 s`. | <span style="color: #EBCB8B;">**SUT**</span>: Live `/dev/video0` -> `915 MHz` Pluto RF -> PC<br><span style="color: #EBCB8B;">**Runner**</span>: `benchmark_phase_2_1.py --mode live` | `>= 180.0 s` uninterrupted live camera video, `0` lock drops, verified `.jpg` | <span style="color: #4C566A;">**Planned (Pending Step 2.1.6)**</span> |

---

## <span style="color: #88C0D0;">**7. Risks, Trade-offs & Mitigation**</span>

| <span style="color: #EBCB8B;">**Identified Risk**</span> | <span style="color: #EBCB8B;">**Severity**</span> | <span style="color: #EBCB8B;">**Mitigation Strategy**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Multi-Device USB 2.0 Host Controller Contention**</span> | High | Distribute devices across the Orange Pi 5's independent root hubs (`Bus 001` `ehci`, `Bus 002` `ehci`, and `Bus 005/007` `xhci` blue USB 3.0 ports) so `/dev/video0` MJPG, PlutoSDR `16.0 MB/s` IQ, and `rtl8821cu` Wi-Fi do not share a single EHCI root port. |
| <span style="color: #EBCB8B;">**Recorded TS File Burst Overflowing Modulator Pipe**</span> | Medium | Pace `--mode recorded` playback at real-time CBR (`clocksync` / PCR rate-limiting) rather than raw disk read speed so `leandvbtx` and `iio_writedev` receive a smooth `800 kbps` stream without FIFO burst stalls. |
| <span style="color: #EBCB8B;">**AD9363 RX LNA Saturation Across Direct Single Wire**</span> | High | Enforce `-50.0 dB` TX `hardwaregain` and `20.0 dB` manual RX gain in `configure_pluto_rf.sh` prior to launching `iio_writedev`, and verify peak 12-bit IQ amplitude `< 2048` in Step 2.1.4. |
| <span style="color: #EBCB8B;">**Missing X11 Headers on Headless Orange Pi 5**</span> | Low | Compile `leandvbtx` and `leandvb` on the Orange Pi 5 in headless CLI mode (omitting `-DGUI -lX11`), parsing constellation metrics via `--info` stderr while rendering video on the Linux PC host. |

---

## <span style="color: #88C0D0;">**8. Post-Execution Retrospective & Delta Analysis**</span>

### <span style="color: #81A1C1;">**8.1 Missing Elements in Original Plan**</span>
- Pending Phase 2.1 execution sign-off.

### <span style="color: #81A1C1;">**8.2 Additions & Enhancements Implemented**</span>
- Pending Phase 2.1 execution sign-off.

### <span style="color: #81A1C1;">**8.3 Key Takeaways & Impact on Next Phases**</span>
- Pending Phase 2.1 execution sign-off.
