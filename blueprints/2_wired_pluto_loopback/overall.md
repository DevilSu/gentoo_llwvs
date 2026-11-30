# <span style="color: #88C0D0;">**Stage 2 Overall Architecture & Plan: Wired PlutoSDR RF Loopback (`2_wired_pluto_loopback`)**</span>

### <span style="color: #81A1C1;">**Filename:** `overall.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `2_wired_pluto_loopback` (Stage 2 of 5) |
| <span style="color: #EBCB8B;">**Hardware Target (TX)**</span> | **Orange Pi 5 + ADALM-Pluto SDR (`usb:1.2.5`)** (Phase 2.1+) / **None (Pure Software for Phase 2.0)** |
| <span style="color: #EBCB8B;">**Hardware Target (RX)**</span> | **Same ADALM-Pluto SDR (`usb:1.2.5`) on OPi5** (Phase 2.1) / **2nd ADALM-Pluto SDR on PC** (Phase 2.2+) / **None (Phase 2.0)** |
| <span style="color: #EBCB8B;">**Host Workstation**</span> | **Linux PC Host Workstation** (`192.168.1.197`, Wi-Fi Control & Live Video Display Sink) |
| <span style="color: #EBCB8B;">**Transport Link**</span> | In-Memory UNIX Pipe (Phase 2.0) / Coaxial SMA Cable with Software TX Attenuation `-40 to -60 dB` or 30–40 dB inline attenuators (Phase 2.1+) |
| <span style="color: #EBCB8B;">**Carrier Frequency**</span> | Baseband IQ (Phase 2.0) / 915 MHz or 2.4 GHz ISM Bands (Phase 2.1+) |
| <span style="color: #EBCB8B;">**Modulation / PHY**</span> | DVB-S2 QPSK with Short-Frame LDPC/BCH FEC (16,200 bits) |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #88C0D0;">**Active Blueprint (Stage 2 Initialized)**</span> |
| <span style="color: #EBCB8B;">**Upstream Prerequisite**</span> | [Stage 1 Sign-Off Report (`blueprints/1_sw_video_pipeline/summary.md`)](../1_sw_video_pipeline/summary.md) |

---

## <span style="color: #88C0D0;">**1. Stage 2 Objective & Architectural Scope**</span>

Stage 2 transitions the ultra-low latency video pipeline from the direct Ethernet transport validated in Stage 1 to **Software Defined Radio (SDR)** transmission using DVB-S2 QPSK modulation and the **ADALM-Pluto SDR**.

To guarantee robust engineering execution and avoid conflating software DSP bugs with physical RF hardware issues:
1. **Phase 2.0** establishes a self-contained **PC-Alone Pure Software Baseband IQ Loopback Test (Zero Hardware)**. The PC captures its webcam, encodes zero-latency H.264, modulates to DVB-S2 Short-Frame complex IQ baseband samples, and pipes them directly through an in-memory UNIX FIFO (`/tmp/iq_pipe`) to the demodulator and display. **No PlutoSDR hardware is connected or required.**
2. **Phase 2.1** ([`phase_2_1.md`](phase_2_1.md)) introduces the single **ADALM-Pluto SDR (`usb:1.2.5`)** attached directly to the **Orange Pi 5 (`192.168.1.200`)** operating in full-duplex mode (simultaneous TX and RX on the same PlutoSDR unit via independent AD9363 signal chains). It calibrates `libiio` USB 2.0 endpoint buffer depths at `2.0 MSps`, verifies near-zero CFO via the shared onboard `40 MHz` TCXO, validates physical TX-to-RX RF loopback using pre-stream software TX `hardwaregain` attenuation (`-50.0 dB`) or 30–40 dB inline attenuation, and forwards the RF-demodulated video stream over Wi-Fi (`ATT65CZfUI`) to the Linux PC host (`192.168.1.197`) for live screen rendering.
3. **Phase 2.2** establishes distributed wired RF streaming across the Orange Pi 5 (TX SDR) and PC host (RX SDR).
4. **Phase 2.3** benchmarks optical glass-to-glass latency and isolates the exact SDR modulation adder over Stage 1.

---

## <span style="color: #88C0D0;">**2. Detailed Phase 2.0: PC-Alone Software Baseband IQ Loopback Test (Zero Hardware)**</span>

### <span style="color: #81A1C1;">**2.1 Phase 2.0 Objective & Decoupling Strategy**</span>
Validate the entire DVB-S2 video modulation, LDPC/BCH error correction, framing, demodulation, and rendering pipeline locally on the Linux PC host without any physical SDR hardware connected. 

In SDR, the physical radio simply acts as an analog mixer and ADC/DAC interface; `leandvbtx` emits raw complex IQ samples (`int16_t I, Q`), and `leandvb` consumes raw complex IQ samples. By connecting transmitter stdout directly to receiver stdin via an in-memory UNIX pipe, Phase 2.0 provides an ideal reference channel (near-infinite SNR) to verify mathematical correctness, frame synchronization, and video stability in isolation.

```text
+-------------------------------------------------------------------------------------------------------+
|                              PHASE 2.0 PURE SOFTWARE IQ LOOPBACK (ZERO HARDWARE)                     |
|                                                                                                       |
|  [ PC Video Capture ]                                                [ DVB-S2 Software Modulation ]   |
|  - Local Webcam (/dev/video0)                                        - leandvbtx (C++ / AVX2)         |
|  - x264enc tune=zerolatency                                          - DVB-S2 QPSK Short Frame (16.2k)|
|  - 2500 kbps, bframes=0                                              - RRC Pulse Shaping (alpha=0.20) |
|        │                                                                           │                  |
|        v Annex-B NAL Stream                                                        v Complex IQ (16b) |
|  +--------------------+                                                    +----------------------+   |
|  | Direct Shell Pipe  |===================================================>| In-Memory UNIX FIFO  |   |
|  | or UDP 127.0.0.1   |                                                    | (/tmp/iq_pipe)       |   |
|  +--------------------+                                                    +----------------------+   |
|                                                                                       │               |
|                                                                                       v Raw IQ Bytes  |
|  [ PC Video Render ]                                                 [ DVB-S2 Software Demodulation ] |
|  - autovideosink sync=false                                          - leandvb (C++ / SIMD)           |
|  - avdec_h264 lowres=0                                               - Gardner Timing & Costas Loop   |
|  - Live display window                                               - LDPC / BCH Parity Decoder      |
|        ^                                                                           ^                  |
|        │                                                                           │                  |
|        └────────────────────── Recovered H.264 Stream ─────────────────────────────┘                  |
+-------------------------------------------------------------------------------------------------------+
```

### <span style="color: #81A1C1;">**2.2 Detailed Implementation Steps for Phase 2.0**</span>

#### <span style="color: #EBCB8B;">**Step 2.0.1: Build & Verify Software DSP Suite on Host PC**</span>
- Clone and compile the DVB-S2 transmitter (`leandvbtx` / `dvb_fpv`) and demodulator (`leandvb`) with host architecture optimizations (`-O3 -march=native`).
- Verify binary execution, CLI help banners, and SIMD instruction set support (AVX2 / SSE4.2). No hardware drivers or SDR libraries are needed.

#### <span style="color: #EBCB8B;">**Step 2.0.2: Local Host Video Ingestion & Zero-Latency H.264 Compression**</span>
- Capture from the local PC webcam (`/dev/video0`) using GStreamer:
  ```bash
  gst-launch-1.0 v4l2src device=/dev/video0 ! \
      video/x-raw,width=1280,height=720,framerate=30/1 ! \
      videoconvert ! \
      x264enc tune=zerolatency speed-preset=ultrafast bframes=0 rc-lookahead=0 bitrate=2500 key-int-max=15 ! \
      video/x-h264,profile=baseline,stream-format=byte-stream ! \
      fdsink
  ```
- Emits Annex-B formatted H.264 NAL units (delimited by `0x00000001`) with zero intra-frame lookahead and 250 ms IDR refresh directly to standard output.

#### <span style="color: #EBCB8B;">**Step 2.0.3: DVB-S2 QPSK Short-Frame Baseband Modulation (TX)**</span>
- Ingest the H.264 Annex-B stream into `leandvbtx`:
  - Packet encapsulation: Encapsulates NAL slices into DVB-S2 Baseband Frames (`BBFRAME`).
  - Forward Error Correction: Applies **Short-Frame LDPC + BCH (16,200 bits)** with code rate R = 3/5.
  - Constellation Mapping: Maps encoded bits into QPSK symbols with Root-Raised Cosine (RRC) filtering (roll-off factor alpha = 0.20).
  - Emits interleaved 16-bit complex IQ samples (`int16_t I, Q`) to standard output.

#### <span style="color: #EBCB8B;">**Step 2.0.4: In-Memory IQ IPC Transport (UNIX FIFO Pipe)**</span>
- Create a high-throughput Linux named pipe:
  ```bash
  mkfifo /tmp/iq_pipe
  ```
- Direct the raw complex IQ stream from `leandvbtx` into `/tmp/iq_pipe` (or chain directly using a shell pipe `|`), transferring baseband samples entirely in kernel memory without disk I/O, network latency, or SDR USB transfers.

#### <span style="color: #EBCB8B;">**Step 2.0.5: DVB-S2 QPSK Software Demodulation & FEC Decoding (RX)**</span>
- Ingest `/tmp/iq_pipe` into `leandvb`:
  - Gardner symbol timing recovery and Costas carrier phase synchronization.
  - SIMD-accelerated LDPC belief propagation parity check decoder.
  - Reconstructs and emits the recovered Annex-B H.264 video bitstream to standard output.

#### <span style="color: #EBCB8B;">**Step 2.0.6: Video Reconstruction & Display Verification**</span>
- Ingest the recovered video stream into the GStreamer display player:
  ```bash
  gst-launch-1.0 fdsrc ! \
      h264parse ! avdec_h264 lowres=0 skip-frame=0 max-threads=2 ! \
      videoconvert ! autovideosink sync=false async=false
  ```
- *Acceptance Criteria*: Uninterrupted video rendering for >= 3 minutes with zero pipeline teardown, zero LDPC uncorrectable block drops, and smooth visual playback.

---

### <span style="color: #81A1C1;">**2.3 Phase 2.1 Architecture: Single PlutoSDR Full-Duplex RF Loopback on Orange Pi 5**</span>

Phase 2.1 ([`phase_2_1.md`](phase_2_1.md)) verifies the physical SDR hardware and ARM64 DSP pipeline by running simultaneous transmission and reception on the **exact same single ADALM-Pluto SDR unit (`usb:1.2.5`)** attached to the **Orange Pi 5 (`192.168.1.200`)**, while forwarding the RF-recovered MPEG-TS stream over Wi-Fi UDP to the Linux PC host (`192.168.1.197`) for live display:

1. **Hardware Transceiver Full-Duplex Capability**:
   - The Analog Devices AD9363 contains completely independent transmit and receive signal chains on a single die: separate 12-bit DAC / ADC, separate FIR filter banks, independent TX/RX SMA ports, and two independent Fractional-N PLL synthesizers.
   - The Linux IIO kernel driver streams concurrently across independent endpoint buffers: `cf-ad9361-dds-core-lpc` (TX DMA) and `cf-ad9361-lpc` (RX DMA).

2. **USB 2.0 High-Speed Throughput Budget**:
   - At 2.0 MSps with 16-bit complex IQ samples (4 bytes per sample):
     - TX stream: 2.0 MSps x 4 bytes = 8 MB/s (64 Mbps)
     - RX stream: 2.0 MSps x 4 bytes = 8 MB/s (64 Mbps)
     - Combined USB 2.0 bus load: 16 MB/s (128 Mbps), comfortably below the Pluto's sustained 20–25 MB/s USB 2.0 throughput ceiling.

3. **Zero Carrier Frequency Offset (CFO) Reference**:
   - Because TX and RX synthesizers reference the exact same onboard 40 MHz temperature-compensated crystal (TCXO), inter-device carrier drift and clock skew are eliminated. This isolates USB kernel ring-buffer tuning and RF frontend linearity before introducing the multi-device clock synchronization challenges of Phase 2.2.

4. **LNA Saturation Protection & Programmable TX Attenuation**:
   - The AD9363 RX LNA saturates around `-10 dBm` input power (physical damage threshold: `+2.5 dBm`), while Pluto's maximum unattenuated TX output at `0 dB` gain is `0 dBm` to `+2 dBm`.
   - **Option A — Software Programmable TX Attenuation (Direct SMA Cable)**: The AD9363 internal TX attenuator (`out_voltage0_hardwaregain` in `ad9361-phy`, adjustable from `0.0 dB` down to `-89.75 dB` in `0.25 dB` steps) is pre-configured to **`-40.0 dB` to `-60.0 dB`** along with manual RX gain (`in_voltage0_gain_control_mode = manual`, `in_voltage0_hardwaregain = 20.0 dB`) **before** enabling the TX DMA buffer (`cf-ad9361-dds-core-lpc`). This drops the SMA output power to `-40 dBm` to `-60 dBm`, preventing RX ADC clipping without requiring an external hardware attenuator.
   - **Option B — Physical Inline Coaxial Attenuator**: Connect a **30–40 dB** SMA inline hardware attenuator between TX and RX ports (or use two stub antennas spaced a few centimeters apart for ~30 dB of natural free-space path loss).

5. **Orange Pi 5 Wi-Fi Out-of-Band Control & RK3588 Kernel `CONFIG_USB_OTG` Fix (Verified 2026-11-29)**:
   - **Out-of-Band Wi-Fi Management**: The Orange Pi 5 is equipped with a Realtek 802.11ac USB Wi-Fi NIC (`0bda:c820`, driver `rtl8821cu`, interface `wlx4401bb08462e`) connected to `ATT65CZfUI` (`192.168.1.200/24`, SSH port `9488`, route metric `50`), completely decoupling SSH management from the wired Ethernet interface (`eth0` disconnected).
   - **RK3588 Kernel 5.10 USB OTG HNP Fix**: Rockchip's vendor kernel (`5.10.110-rockchip-rk3588` compiled with `CONFIG_USB_OTG=y`) aborted USB enumeration (`set a_alt_hnp_support failed: -32`) whenever a dual-role OTG device (`USB_DT_OTG`) such as the ADALM-Pluto SDR was plugged directly into a root hub port (`udev->parent == udev->bus->root_hub`). Patching the single 4-byte branch at `0xffffffc010a3ae9c` in `/boot/Image` (`a00b0037` -> `5d000014`, `b 0xffffffc010a3b010`, original backed up at `/boot/Image.bak_orig`) bypasses `usb_enumerate_device_otg()`, matching `# CONFIG_USB_OTG is not set` on desktop Ubuntu and allowing direct root-port enumeration (`[usb:1.2.5]`).

---

## <span style="color: #88C0D0;">**3. Stage 2 Multi-Phase Roadmap**</span>

- [x] <span style="color: #A3BE8C;">**Phase 2.0: PC-Alone Software Baseband IQ Loopback Test (Zero Hardware)**</span>
  - [x] Compile and verify C++ DVB-S modulation engine (`leandvbtx`) and demodulator (`leandvb`) on PC.
  - [x] Verify local webcam capture, zero-latency H.264 encode, and DVB-S QPSK modulation.
  - [x] Route raw complex IQ samples through in-memory pipe (`/tmp/gentoo_iq_pipe`) to demodulator.
  - [x] Demodulate, decode, and render recovered video stream on local PC display (`autovideosink`).
  - [x] Validate continuous 3-minute video stream stability in pure software before connecting any SDR (180.1s verified, 12.4% avg CPU).

- [x] <span style="color: #A3BE8C;">**Phase 2.1: Single PlutoSDR Full-Duplex Wired RF Loopback on Orange Pi 5 ([`phase_2_1.md`](phase_2_1.md))**</span>
  - [x] **Step 2.1.1**: Verify Orange Pi 5 out-of-band Wi-Fi control link (`wlx4401bb08462e` at `192.168.1.200:9488` with `eth0` disconnected) and fix RK3588 kernel 5.10 `CONFIG_USB_OTG` root-hub enumeration bug for ADALM-Pluto SDR (`[usb:1.2.5]`, `46.5 C` die temp).
  - [x] **Step 2.1.2**: Verify USB UVC webcam (`/dev/video0`, NexiGo HD Webcam on `Bus 07` `xhci`) on Orange Pi 5 and record a `5.0-second` (`150` frames, `720p30` MPP H.264, `800.7 kbps`) reference clip (`opi5_webcam_5s_ref.ts`).
  - [x] **Step 2.1.3**: Compile native ARM64 `leansdr` (`leandvbtx` / `leandvb`, `-O3 -mcpu=cortex-a76`) on Orange Pi 5 and verify `2.0 MSps` RK3588 baseband pipe on the `5 s` clip (`23.59 MSps` TX / `15.89 MSps` RX, `VBER = 0`, `150/150` frames).
  - [x] **Step 2.1.4**: Pre-configure safe `ad9361-phy` RF parameters (`915.0 MHz` LO, `2.10 MSps`, `out_voltage0_hardwaregain = -50.0 dB`, manual RX gain `20.0 dB`, `-64.50 dBm` RSSI) across the direct single-wire SMA jumper and calibrate `2 x 4096` full-duplex IIO DMA (`16.63 MB/s` sustained, `0` clips via `pluto_fullduplex_io.c`).
  - [x] **Step 2.1.5**: Validate recorded `5-second` video playback (`--mode recorded`) across the `915.0 MHz` PlutoSDR single-wire RF loopback (`Mean MER = 22.02 dB`, `VBER = 0.000000`, `0` lock drops, `788` decoded frames) with live `:8080` web viewer and inline animated `.webp` preview.
  - [x] **Step 2.1.6**: Validate real-time live `/dev/video0` camera streaming (`--mode live`, `180.021 s` endurance, `5,353` decoded frames, `Mean MER = 22.01 dB`, `VBER = 0.000000`, `39.5 C` AD9363 die temp) across the `915.0 MHz` PlutoSDR single-wire RF loopback.

- [ ] <span style="color: #EBCB8B;">**Phase 2.2: Distributed Wired RF Video Streaming (Orange Pi 5 TX to PC RX)**</span>
  - [ ] Connect TX Pluto to Orange Pi 5 USB port and RX Pluto to PC host USB port.
  - [ ] Pipe Orange Pi 5 camera feed (Stage 1 MPP H.264) directly into the Orange Pi 5 Pluto TX modulator.
  - [ ] Stream RF across wired coaxial link (with `-40 to -60 dB` software TX attenuation or 30–40 dB inline attenuation) to PC host RX Pluto.
  - [ ] Demodulate and decode in real time on PC host display.

- [ ] <span style="color: #EBCB8B;">**Phase 2.3: End-to-End Wired RF Latency Benchmark & Sign-Off**</span>
  - [ ] Deploy optical stopwatch (`screen_timer.py`) and headless in-memory meter (`measure_latency.py`).
  - [ ] Measure empirical glass-to-glass latency across 50–100 frames over the wired SDR link.
  - [ ] Quantify exact SDR modulation/demodulation latency adder against Stage 1 baseline (48.2 ms).
  - [ ] Author Stage 2 sign-off report in `blueprints/2_wired_pluto_loopback/summary.md`.

---

## <span style="color: #88C0D0;">**4. Verification Checklist & Gate Criteria**</span>

| <span style="color: #EBCB8B;">**Test / Milestone**</span> | <span style="color: #EBCB8B;">**Target Acceptance Threshold**</span> | <span style="color: #EBCB8B;">**Verification Method**</span> | <span style="color: #EBCB8B;">**Hardware Required**</span> | <span style="color: #EBCB8B;">**Status**</span> |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 2.0 Pure Software Loop** | Continuous video decoded and rendered from in-memory IQ pipe | 3 minutes uninterrupted on PC display | **None (Pure PC RAM/Pipes)** | <span style="color: #A3BE8C;">**VERIFIED PASS (180.1s, 12.4% CPU)**</span> |
| **Short-Frame DVB-S2 FEC** | Frame accumulation delay under 7 ms at 2.5 Mbps | Math: 16.2k bits / 2.5 Mbps = 6.48 ms | **None (Pure Software)** | <span style="color: #4C566A;">**Planned**</span> |
| **PlutoSDR USB Enumeration & Wi-Fi (2.1)** | `libiio` detects AD9363 (`usb:1.2.5`) on OPi5 over pure Wi-Fi (`192.168.1.200:9488`, `eth0` unplugged) | `lsusb` + `iio_info -s` + `iio_attr` | OPi5 + Wi-Fi NIC + 1x PlutoSDR | <span style="color: #A3BE8C;">**VERIFIED PASS (46.5 C Die Temp)**</span> |
| **RF Loopback Gain & SNR (2.1)** | Software TX gain (`-50 dB`) / manual RX (`30 dB`) verified; `MER > 20 dB`, `VBER = 0` (`180s` live webcam) | `pluto_fullduplex_io` + `leandvb` (`phase_2_1.md`) | OPi5 + Webcam + 1x PlutoSDR + Coax | <span style="color: #A3BE8C;">**VERIFIED PASS (22.01 dB MER, 5,353 frames)**</span> |
| **Distributed Wired RF Stream (2.2)** | Uninterrupted video streaming from OPi5 to PC over coaxial RF | 3 minutes uninterrupted on PC display | 2x Pluto (or TX/RX) + Coax | <span style="color: #4C566A;">**Planned**</span> |
| **Distributed Wired RF Latency (2.3)**| Total glass-to-glass latency under 80 ms over wired SDR link | Optical latency OCR harness (`measure_latency.py`) | OPi5 + PC + PlutoSDRs | <span style="color: #4C566A;">**Planned**</span> |
