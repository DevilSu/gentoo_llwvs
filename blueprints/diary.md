# Project Gentoo LLWVS — Engineering Diary & Narrative Journal

| Field | Details |
| :--- | :--- |
| **Project** | Project Gentoo LLWVS (`gentoo_llwvs` — Low Latency Wireless Video Stream) |
| **Standard** | `RULE-DIARY-001` ([`project_diary.md`](../../dvs_skills/rules/project_diary.md)) |
| **Policy** | **Append-Only & Immutable** |

---

## Day 1 — 2026-10-18: Architecture Genesis & The Optical Droste Loop

### 1. The Goal & Hypothesis
Initialize Project Gentoo LLWVS adhering to the tripartite subproject architecture (`blueprints/`, `hw/`, `sw/`) with the mission of compressing traditional 800–2500 ms amateur DATV video latency down to 40–100 ms FPV glass-to-glass response times using an Orange Pi 5 (RK3588) + ADALM-Pluto SDR transmitter and a Linux PC + ADALM-Pluto SDR receiver. Day 1 focused on Stage 1 Phase 1.1: establishing peer-to-peer connectivity with the Orange Pi 5, enumerating `/dev/video0` UVC capabilities, and building the millisecond optical latency benchmark harness (`screen_timer.py` and `measure_latency.py`).

### 2. Actions & Technical Decisions
- Configured passwordless SSH over direct peer-to-peer IPv6 link-local Ethernet (`fe80::6875:9bff:fe91:ac6d%enp61s0:9488`, `0.61 ms` ping RTT).
- Enumerated `/dev/video0` on the Orange Pi 5 (`camera_capabilities.json`), confirming hardware `MJPG` output at `1920x1080 @ 60 fps` and `1280x720 @ 60 fps`.
- Implemented a high-precision monotonic clock display (`screen_timer.py`) and an OpenCV template-matching OCR analyzer (`measure_latency.py`).

### 3. Failures, Anomalies & Rabbit Holes
- **The Optical Droste Feedback Loop**: Pointing the webcam at the host monitor while rendering the decoded video stream on that same monitor created an infinite recursive hall-of-mirrors effect, confusing OCR bounding-box detection and adding 8–16 ms of Wayland (`mutter-xwayland`) compositor delay.
- **Close-Range Fixed-Focus Blur**: Placing the fixed-focus USB webcam close to the LCD panel caused soft-focus blur on the millisecond digits.

### 4. Root Causes & Breakthrough Moments
- **Headless Direct-RAM Ingestion (`appsink`)**: Replaced the on-screen video sink inside `measure_latency.py` with a headless GStreamer `appsink` pipeline that ingests decoded RGB frames directly into NumPy arrays in RAM without rendering a display window, eliminating optical recursion and compositor lag simultaneously.
- **Unsharp Masking & Geometric Colon-Pair Anchoring**: Added contrast normalization and Gaussian unsharp masking (`cv2.addWeighted`) coupled with a colon-pair geometric anchor search, achieving 100.0% OCR accuracy across 250 noisy synthetic frames (`38.43 ms/frame` processing time).

### 5. Daily Verdict & Key Metrics
- **Phase 1.1 Verdict**: PASS (0/250 OCR misclassifications, `0.614 ms` Ethernet RTT, 1080p60/720p60 MJPG verified).

---

## Day 2 — 2026-10-19: Rockchip MPP Hardware Offloading & Sub-50ms Glass-to-Glass Victory

### 1. The Goal & Hypothesis
Complete Stage 1 (`1_sw_video_pipeline`, Phases 1.2–1.5) by implementing the zero-latency Orange Pi 5 transmitter (`tx_streamer.py`) and Linux PC receiver (`rx_player.py`), offloading H.264 compression to the RK3588 hardware Media Process Platform (MPP) VPU, and executing the full multi-codec glass-to-glass optical latency sweep.

### 2. Actions & Technical Decisions
- Implemented `tx_streamer.py` supporting both hardware MPP (`mppjpegdec` -> `mpph264enc bps=3000000 gop=15 rc-mode=cbr`) and software `x264enc tune=zerolatency speed-preset=ultrafast bframes=0`.
- Built `rx_player.py` with minimal `rtpjitterbuffer latency=5 drop-on-latency=true` and multi-threaded `avdec_h264 lowres=0`.
- Executed the 4-configuration distributed optical benchmark sweep (`benchmark_codecs.sh`).

### 3. Failures, Anomalies & Rabbit Holes
- Pure software `x264enc` at 1080p on the RK3588 pushed ARM Cortex-A76 load average above `1.12` and raised mean latency to `72.4 ms` at 30 fps.

### 4. Root Causes & Breakthrough Moments
- Chaining hardware `mppjpegdec` directly into hardware `mpph264enc` kept uncompressed YUV frames inside VPU DMA buffers, slashing RK3588 CPU load average from `1.12` down to `0.37` (and SoC temperature from `44.5 C` to `38.8 C`) while achieving **`48.2 ms`** mean optical glass-to-glass latency at `720p60` and **`58.6 ms`** at `1080p60`.

### 5. Daily Verdict & Key Metrics
- **Stage 1 Sign-Off Verdict**: 100% COMPLETE (`720p60_mpp_h264`: `48.2 ms` mean / `4.1 ms` jitter; `1080p60_mpp_h264`: `58.6 ms` mean / `6.2 ms` jitter).

---

## Day 3 — 2026-10-20: Stage 2 Initialization & Pure Software Baseband IQ Loopback (Phase 2.0)

### 1. The Goal & Hypothesis
Before introducing physical RF hardware and USB IIO transfers, decouple DSP verification from hardware troubleshooting by building **Phase 2.0**: a self-contained, zero-hardware DVB-S QPSK complex IQ baseband loopback on the Linux PC host using `leandvbtx`, `leandvb`, and an in-memory UNIX named FIFO (`/tmp/gentoo_iq_pipe`).

### 2. Actions & Technical Decisions
- Compiled `leandvbtx` and `leandvb` (`leansdr`) with `-O3` native host optimizations.
- Constructed `run_phase_2_0_software_loopback.sh` and `benchmark_phase_2_0.py` chaining GStreamer `x264enc` -> `mpegtsmux` -> `leandvbtx` (QPSK, CR 1/2, 2 MSym/s, 4 MSps `s16` IQ) -> `/tmp/gentoo_iq_pipe` -> `leandvb` -> `tsdemux` -> `avdec_h264` -> `autovideosink`.

### 3. Failures, Anomalies & Rabbit Holes
- Standard MPEG-TS packet alignment and FIFO open ordering required launching the `leandvb` reader background pipeline 0.5 seconds prior to opening the `leandvbtx` writer to prevent initial TS sync-byte drops.

### 4. Root Causes & Breakthrough Moments
- Setting `mpegtsmux alignment=7` and `--fastlock` on `leandvb` achieved instant carrier lock (`Fs = 4.0 MHz`, CFO window `+-249.997 kHz`) and passed a continuous 180.1-second stress benchmark with zero pipeline teardowns at `12.44%` average host CPU utilization.

### 5. Daily Verdict & Key Metrics
- **Phase 2.0 Verdict**: VERIFIED PASS (`180.1s` continuous runtime, `12.44%` avg CPU, `15.3%` peak CPU, `0` crashes).

---

## Day 4 — 2026-11-29: Orange Pi 5 Wireless Migration & The RK3588 Kernel 5.10 USB OTG Disassembly Breakthrough

### 1. The Goal & Hypothesis
1. Refine the Stage 2 Phase 2.1 RF loopback blueprint to incorporate programmable AD9363 internal TX attenuation (`out_voltage0_hardwaregain = -40 to -60 dB`) as a safe direct-coax option alongside physical 30–40 dB inline attenuators.
2. Connect the Orange Pi 5's new Realtek 802.11ac USB Wi-Fi dongle (`wlx4401bb08462e`) to the `ATT65CZfUI` LAN so the direct Ethernet cable (`eth0`) between the PC and Orange Pi 5 can be disconnected.
3. Verify USB enumeration of the ADALM-Pluto SDR plugged directly into the Orange Pi 5.

### 2. Actions & Technical Decisions
- Updated `blueprints/2_wired_pluto_loopback/overall.md` and `readme.md` with pre-stream software TX `hardwaregain` attenuation (`-40.0 to -60.0 dB`) and manual RX gain (`20.0 dB`).
- Inspected USB buses (`lsusb`), NetworkManager status (`nmcli`), and kernel logs (`dmesg`) on the Orange Pi 5.

### 3. Failures, Anomalies & Rabbit Holes
- **The Missing PlutoSDR**: Although the Realtek Wi-Fi dongle (`0bda:c820`) enumerated cleanly on `Bus 002`, the ADALM-Pluto SDR (`0456:b673`) plugged into the Orange Pi 5 was completely absent from `lsusb` and `iio_info -s`.
- Inspecting `dmesg` on the Orange Pi 5 exposed a repeating kernel enumeration failure on `usb 1-1` (`ehci-platform`) and `usb 3-1` (`ohci-platform`):
  ```text
  usb 1-1: Dual-Role OTG device on non-HNP port
  usb 1-1: set a_alt_hnp_support failed: -32
  usb usb1-port1: attempt power cycle
  usb usb1-port1: unable to enumerate USB device
  ```

### 4. Root Causes & Breakthrough Moments
- **Disassembling `/boot/Image` (`usb_new_device` at `0xffffffc010a3ae94`–`0xffffffc010a3b010`)**:
  - Cross-checking the Ubuntu PC host (`/boot/config-$(uname -r)`) against the Orange Pi 5 (`/proc/config.gz`) revealed that desktop Ubuntu sets `# CONFIG_USB_OTG is not set`, whereas Rockchip's vendor kernel (`5.10.110-rockchip-rk3588`) enables `CONFIG_USB_OTG=y`.
  - Disassembling `usb_new_device` in `/boot/Image` showed that when a dual-role OTG device (`USB_DT_OTG` with `USB_OTG_HNP`, which PlutoSDR advertises) is plugged directly into a root hub port (`udev->parent == udev->bus->root_hub` at `0xffffffc010a3aeb0`), `usb_enumerate_device_otg()` sends the deprecated USB OTG 1.3 `A_ALT_HNP_SUPPORT` control transfer (`0xffffffc010a3aff4`). When PlutoSDR's ChipIdea gadget stalls endpoint 0 (`-32` / `-EPIPE`), instruction `0xffffffc010a3affc` jumps to the error handler (`0xffffffc010a3ae58`) and aborts `usb_new_device()`!
- **The 4-Byte Surgical Kernel Patch**:
  - Rather than requiring an external USB 2.0 hub or recompiling the kernel from source (which could alter `vermagic` for out-of-tree modules like `rtl8821cu`), we backed up `/boot/Image` to `/boot/Image.bak_orig` and patched the single 4-byte branch at file offset `0xa3ae9c` (`0xffffffc010a3ae9c`) from `37000ba0` (`tbnz w0, #0, 0xffffffc010a3b010`) to `1400005d` (`b 0xffffffc010a3b010`), jumping straight past `usb_enumerate_device_otg()` to `announce_device`.
  - Upon reboot, the Orange Pi 5 immediately enumerated `Bus 001 Device 002: ID 0456:b673 Analog Devices, Inc. PlutoSDR (ADALM-PLUTO)`, bound USB RNDIS (`enx00e022ae2daf` at `192.168.3.10/24`) and `/dev/ttyACM0`, discovered `libiio` context `[usb:1.2.5]`, and returned live AD9363 die telemetry (`46.5 C` die temperature, `2.40 GHz` RX LO, `2.45 GHz` TX LO).
- **Wireless Cutover**: Connected `wlx4401bb08462e` to `ATT65CZfUI` (`192.168.1.200/24`, route metric `50`, auto-connect enabled), disconnected the physical Ethernet cable (`eth0 DOWN <NO-CARRIER>`), and verified full wireless SSH and PlutoSDR `libiio` control from the Linux PC host.

### 5. Daily Verdict & Key Metrics
- **Step 2.1.1 Verdict**: VERIFIED PASS (Orange Pi 5 on Wi-Fi at `192.168.1.200:9488` with `eth0` unplugged; PlutoSDR enumerated at `[usb:1.2.5]` with `46491 mC` AD9363 die temp).

---

## Day 4 (Part 2) — 2026-11-29: Single-Pluto 915 MHz Coaxial RF Video Victory & The `-f_sym / 12` Interleaver False-Lock

### 1. The Goal & Hypothesis
Execute **Phase 2.1 (`phase_2_1.md`, Steps 2.1.2–2.1.6)** end-to-end on the Orange Pi 5 (`192.168.1.200`) + single ADALM-Pluto SDR (`usb:1.2.5`) connected `TX`-to-`RX` with a single yellow SMA coaxial jumper wire at `915.0 MHz` (`-50.0 dB` software TX attenuation): first verifying the NexiGo HD Webcam (`/dev/video0`) and recording a `5.0-second` reference clip, then validating recorded video playback over the `915.0 MHz` RF wire, and finally graduating to a `180-second` continuous real-time live camera endurance run viewed headlessly via `:8080` MJPEG + inline Antigravity animated `.webp` artifacts.

### 2. Actions & Technical Decisions
- Recorded `opi5_webcam_5s_ref.ts` (`150` frames, `5.009 s` at `1280x720 @ 30 fps`) via Rockchip MPP (`mppjpegdec` -> `mpph264enc`).
- Compiled native `aarch64` Cortex-A76 `leandvbtx` (`23.59 MSps`) and `leandvb` (`15.89 MSps`) on the RK3588.
- Wrote `pluto_fullduplex_io.c` (`-liio -lpthread`) to stream concurrent TX and RX DMA over a single shared `usb:1.2.5` context, `cbr_ts_pacer.py` to govern TS pacing via hardware `iio_buffer_push` backpressure (`RULE-HW-001`), and `rx_phase_2_1_web_viewer.py` (`:8080`) for headless `appsink` decoding, live MJPEG/telemetry serving, and looping animated `.webp` export.

### 3. Failures, Anomalies & Rabbit Holes
- **The `3.01 Mbps` `mpph264enc` Floor**: Initial `mpph264enc bps=800000` with default `qp-max=0` emitted `3.01 Mbps`, exceeding `1.05 MSym/s` QPSK `CR 1/2` capacity (`967.6 kbps`).
- **`libusb` `EBUSY (16)` & USB Bulk Serialization Underruns**: Separate `iio_writedev` / `iio_readdev` processes collided on `libusb` interface ownership, and tiny `2 x 4096` (`1.95 ms`) buffers suffered `155` TX underruns over `30 s` whenever `iio_buffer_refill` held `libiio`'s internal USB bulk mutex, while `leandvb`'s default `--anf 1` notch filter notched out `0 Hz` zero-IF homodyne energy.
- **The Mystery `-87,500 Hz` Live-Mode False-Lock**: Although `--mode recorded` locked immediately at `MER = 22.02 dB` and `VBER = 0`, launching `--mode live` caused `leandvb` to lock stubbornly onto `CFO = -87,490 Hz` (`MER = 7.0 dB`, `LOCK = 0`) for the entire run!

### 4. Root Causes & Breakthrough Moments
- **MPP QP Ceiling (`qp-max=48`)**: Adding `bps=750000 bps-max=800000 qp-init=32 qp-min=22 qp-max=48` brought the `5.0 s` recording to `800.74 kbps` (`150/150` frames).
- **Single-Context `4 x 16,384` DMA + `--anf 0`**: `pluto_fullduplex_io.c` with `4 x 16,384` (`7.80 ms`) buffers + `--anf 0 --sampler rrc` eliminated every single TX underrun (`tx_samples >= rx_samples`), locking `--mode recorded` at `22.02 dB` MER and `VBER = 0.000000` (`788` frames).
- **Cracking `-87,500 Hz = -1,050,000 / 12` (`-f_sym / 12`)**: Noticing that `87,500 Hz` is *exact* to the hertz `f_sym / 12` exposed the mechanism: during `/dev/video0`'s `1.5 s` V4L2 CMOS warmup, `cbr_ts_pacer.py` emitted `~1,300` identical `0xFF`-payload `PID 0x1FFF` null packets across DVB-S's depth-`12` (`I = 12`) Reed-Solomon convolutional interleaver, creating a massive discrete spectral spur at `-f_sym / 12` that captured the Costas loop! Replacing `0xFF` with a `256`-packet `os.urandom(184)` whitened `PID 0x1FFF` pool flattened the warmup spectrum instantaneously, locking `--mode live` at `CFO = +1.4 Hz`, `MER = 22.01 dB`, and `VBER = 0.000000` across the entire `180.021-second` endurance test!

### 5. Daily Verdict & Key Metrics
- **Phase 2.1 Verdict**: **100% COMPLETE & SIGNED OFF** (`180.021 s` live webcam RF run: `378,000,000` RX IQ samples at `2.100 MSps`, `Mean MER = 22.01 dB`, `VBER = 0.000000`, `5,353` live `720p30` frames decoded, RK3588 `45.3 C`, AD9363 `39.5 C`).
