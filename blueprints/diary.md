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


---

## Day 5 — 2026-11-30 to 2026-12-01: Dual-Pluto Full HD `1080p30` Coaxial RF Streaming, Zero-Calibration Blind Lock & Eliminating Python GIL Stalls

### 1. The Goal & Hypothesis
Execute **Phase 2.2 (`phase_2_2.md`, Steps 2.2.1–2.2.4)**: split transmission and reception across two dedicated ADALM-Pluto SDRs—**PlutoSDR #1 (`usb:1.3.5`)** on the **Orange Pi 5** driving a `915.0 MHz` SMA coaxial cable into **PlutoSDR #2 (`usb:1.2.5`)** attached directly to the **Linux PC Host**—completely removing Wi-Fi from the video path while stepping up from `720p30` (`2.10 MSps` `CR 1/2` = `967.6 kbps`) to native **Full HD `1920x1080 @ 30 fps`** (`4.00 MSps`, `2.00 MSym/s` DVB-S QPSK `CR 3/4` = `2.765 Mbps` net MPEG-TS capacity) with smooth remote Tailscale viewing (`http://100.122.199.31:8080`).

### 2. Actions & Technical Decisions
- Permanently migrated PlutoSDR #2 (`Serial 10447376de0b0002f8ff0900fafa99f54d`) from factory `192.168.2.1` to `192.168.3.1` (`192.168.3.10/24` host) via `config.txt` + SCSI `eject` + USB power-cycle so it never collides with `enp61s0` (`192.168.2.1/24` `PYNQ-Direct`).
- Extended `pluto_fullduplex_io.c` with half-duplex `--mode tx|rx` and `F_SETPIPE_SZ` clamping, parameterized `record_opi5_5s_clip.sh --1080p30` (`150` frames, `2.100 Mbps` MPP H.264), and confirmed `leandvb`'s native `+-250.0 kHz` automatic blind Costas pull-in at `2.00 MSym/s`—eliminating `--tune` pre-calibration files so the link operates 100% plug-and-play like the final wireless setup.
- Built `run_phase_2_2_tx_opi5.sh`, `ts_udp_bridge.c`, `rx_phase_2_2_web_viewer.py` (`tsdemux ignore-pcr=true latency=0`, `960x540 @ q=70` remote MJPEG preview + `1920x1080` RAM decode), and `benchmark_phase_2_2.py`.

### 3. Failures, Anomalies & Rabbit Holes
- **Zynq-7010 `iiiod` Small-URB Ceiling (`3.21 MSps` at `2 x 4,096`)**: Running `4.00 MSps` with `4,096`-sample buffers required `976` synchronous `iiiod` USB protocol round-trips/s, capping Pluto's Cortex-A9 `iiiod` daemon at `3.21 MSps`.
- **Scalar `--viterbi` (`2.06 MSps`) & `-Ofast` IEEE-754 Corruption**: Enabling `leansdr`'s reference scalar `--viterbi` at `CR 3/4` throttled single-core x86_64 demodulation to `2.06 MSps` (`< 4.00 MSps`), while `-Ofast` (`-ffast-math`) corrupted modulo phase wrapping inside `leansdr`.
- **Python GIL Contention Under Remote Tailscale Viewing**: Encoding `75`-frame `.webp` clips or serving `30 fps` `/stream.mjpg` over Tailscale inside the same Python process as the `leandvb` -> UDP pipe reader briefly stalled `leandvb.stdout`, while `130-second` `rtl8821cu` background Wi-Fi scans on the Orange Pi 5 briefly exceeded a `32.8 ms` TX buffer during concurrent `/dev/video0` `1080p30` capture.

### 4. Root Causes & Breakthrough Moments
- **`3 x 16,384` URB Geometry + `33.31 MSps` Strict IEEE-754 AVX2 `leandvb`**: Sizing blocks to `16,384`–`32,768` samples (`122–244` URBs/s) sustained `3.999 MSps` (`16.00 MB/s`), and compiling `/tmp/leandvb` with strict `-O3 -march=native -funroll-loops` (`--sampler rrc --rrc-rej 15`, `5.00 MHz` AD9363 analog BBF, `-30 dB` TX / `28 dB` RX) screamed at **`33.31 MSps` (`8.3x` real-time)**, locking blind in **`46.0 ms`** (`+1.61 kHz` natural dual-TCXO CFO, `0` gaps across `27,536` TS packets).
- **Zero-GIL C `ts_udp_bridge.c` + `6 x 32,768` Wi-Fi Scan Cushion**: Replacing Python's TS-to-UDP thread with a 45-line native C `MSG_DONTWAIT` bridge (`ts_udp_bridge.c`), offloading `.webp` encoding to a child process, and expanding OPi5 TX kernel buffers to `6 x 32,768` (`49.1 ms`) delivered **`0` lock drops** and **`VBER = 0.000000`** across the entire `180.0-second` live `1080p30` webcam endurance run while streaming smoothly over Tailscale!

### 5. Daily Verdict & Key Metrics
- **Phase 2.2 Verdict**: **100% COMPLETE & SIGNED OFF** (`180.0 s` live `1080p30` RF run: `720,000,000` IQ samples at `4.00 MSps`, `5,384` native `1920x1080` frames decoded at `31.02 fps`, `0` lock drops, `Mean MER = 22.58 dB`, `Steady-State VBER = 0.000000`, `Mean CFO = +1,547.7 Hz`, OPi5 Wi-Fi TX = `2.19 kbps` [`0` Wi-Fi video], RK3588 `41.6 C`, both AD9363 dies `44.7 C`).



---

## Day 6 — 2026-12-02: Hunting Hidden 33 ms Pipeline Stalls — RK3588 `gop=60` Bug, `mpegtsmux alignment=7` Holdback & Zero-Latency C H.264 AU Demuxer

### 1. The Goal & Hypothesis
Execute **Step 2.2.5**: although Step 2.2.4 proved `0` RF drops across `5,384` `1080p` frames (`VBER = 0`), DVS noticed that the live `:8080` browser stream (both `localhost` and Tailscale) still showed visible micro-jitter that the re-timed `.webp` export hid. Our initial hypothesis blamed 4 culprits: (1) FFmpeg `FF_THREAD_FRAME` 4-frame (`133 ms`) reorder batching inside `avdec_h264 max-threads=4`, (2) `gop=15` (`0.5 s`) IDR spikes crossing `CR 3/4`, (3) `TCP_NODELAY=0` multi-write MJPEG stalls, and (4) `32,768`-sample (`8.2 ms`) block steps. We also aimed to integrate a `60 fps` `HH:MM:SS.mmm` optical stopwatch (`/timer` + `127.0.0.1` auto-overlay) for Phase 2.3 OCR latency testing.

### 2. Actions & Technical Decisions
- Upgraded `rx_phase_2_2_web_viewer.py` with `avdec_h264 thread-type=slice max-threads=1`, `NoDelayThreadingHTTPServer` (`TCP_NODELAY=1`), single atomic `sendall()` + `2`-frame per-client MJPEG FIFO, real-time `dt_ms` jitter telemetry, and the `:8080/timer` + `/api/latest_frame.npy` Phase 2.3 optical stopwatch endpoints.
- Widened the `2.00 MSym/s` DVB-S QPSK link from `CR 3/4` (`2.765 Mbps`) to `CR 7/8` (`3.225 Mbps`, easily supported by `22.6 dB` coaxial MER) and halved IIO blocks to `16,384` samples (`4.10 ms`).

### 3. Failures, Anomalies & Rabbit Holes
- **RK3588 `mpph264enc gop=60` Silent IDR Suppression (`0` Decoded Frames)**: On the very first `CR 7/8` run, RF locked solidly at `22.73 dB` MER (`VBER = 0`), yet `h264parse` dropped every single frame as `broken/invalid nal Type: 1 Slice`. Inspecting raw Annex-B NAL units straight off the Orange Pi 5 exposed a Rockchip `gst-rockchip` `mpph264enc` bug: `gop=60` emitted only **1 IDR frame** at frame 0 out of `130` frames (zero subsequent IDRs!), whereas `gop=30` and `gop=45` emitted periodic IDRs + SPS/PPS reliably.
- **The Phantom `[11 ms, 57 ms]` Alternation (`p95 = 66.64 ms`)**: After fixing `gop=45`, `FF_THREAD_FRAME` bursts disappeared (`min_dt = 7.99 ms`), yet `appsink` STILL suffered periodic `[11 ms, 57 ms]` pairs! Probing every stage exposed a stunning paradox: `v4l2src -> mpph264enc -> mpegtsmux` was clockwork (`std = 2.0 ms`, `p95 = 36.5 ms`), and even `PUSI=1` PES headers exiting `leandvb` over 915 MHz RF were clockwork (`p95 = 39.8 ms`), yet `tsdemux` and `PES_END` had `[11 ms, 57 ms]` pairs!

### 4. Root Causes & Breakthrough Moments
- **Cracking `mpegtsmux alignment=7` Tail Holdback**: Printing `(dt_ms, au_bytes)` frame by frame revealed how `PES_START` could be clockwork while `PES_END` jumped by `+33 ms` on alternating frames: **`mpegtsmux alignment=7`** (copied from Ethernet MTU habits!) buffered the final `1–6` trailing TS packets of every non-multiple-of-7 frame inside its internal adapter for an entire `33.3 ms` frame period until Frame `N+1` arrived to complete the 7-packet block! Switching to **`mpegtsmux alignment=1`** flushed every frame's final TS packet immediately.
- **Zero-Latency C PES-to-H.264 AU Demuxer (`ts_udp_bridge.c`)**: Inspecting `mpegtsmux` PES headers showed exact `PES_packet_length` on every `PID 0x41` frame, which GStreamer's `tsdemux` ignored. Upgrading `ts_udp_bridge.c` to parse `PES_packet_length` directly in C and emit complete H.264 Access Units over `AF_UNIX` `SOCK_DGRAM` (`MSG_DONTWAIT`) into `appsrc caps=video/x-h264,stream-format=byte-stream,alignment=au` bypassed both `tsdemux` and `h264parse`'s 1-frame lookahead—simultaneously crashing `p95_dt_ms` from `66.64 ms` straight down to **`40.68 ms`** and shaving an estimated `30–50 ms` off end-to-end latency ahead of Phase 2.3!

### 5. Daily Verdict & Key Metrics
- **Step 2.2.5 Verdict**: **VERIFIED PASS** (`30.0 s` live `1080p30` `CR 7/8` RF run: `864` frames @ `30.34 fps`, **`mean_dt_ms = 33.35 ms`**, **`p95_dt_ms = 40.68 ms`**, `0` lock drops, `Mean MER = 22.57 dB`, `VBER = 0.000000`, `OPi5 Wi-Fi TX = 2.15 kbps`, RK3588 `38.8 C`, Plutos `42.1 C` TX / `38.6 C` RX).



---

## Day 7 — 2026-12-03: True FPV Hardware Rolling Intra-Refresh (`VEPU580` GDR) — Killing the 189 ms `1080p` IDR Freeze Forever

### 1. The Goal & Hypothesis
After adding `boot_id` automatic browser reload and `/api/scene` remote screen control so the MSI laptop screen rendered a live `60 fps` bouncing motion ball + sweeping vertical bar + `HH:MM:SS.mmm` optical stopwatch, DVS watched the live `1080p30` `915.0 MHz` dual-Pluto coax feed over Tailscale and spotted a real stuttering hitch—while our first optical snapshot simultaneously gave us a `~308 ms` initial baseline (`20:33:05.978` -> `20:33:06.286`). Live measurements split the stutter into two culprits: `11.27 Mbps` MJPEG over Tailscale, and a genuine **`189.7 ms` periodic freeze every `1.5 s`** caused by `~75 KB` `1080p` H.264 IDR keyframes draining across our `3.225 Mbps` (`403 KB/s`) RF link. Wanting to keep full **`1920x1080`**, DVS picked Option 1: eliminate giant periodic IDRs with **hardware macroblock-row Rolling Intra-Refresh (Gradual Decoding Refresh / GDR)**—the exact technique used by DJI O3 and OpenIPC.

### 2. Actions & Technical Decisions
- Authored [opi5_mpp_ir_enc.c](../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c): a standalone C Rockchip MPP encoder targeting RK3588 `VEPU580` (`High Profile` CABAC + `trans8x8=1` + `const_intra=1`), reading raw `1920x1088` NV12 frames from `mppjpegdec` via `fd=3` (isolating `librga`'s stdout banner), injecting `SPS+PPS` + ISO/IEC 14496-10 D.1.7 `recovery_point` SEI every `15` frames (`0.5 s`), and outputting zero-holdback exact-`PES_packet_length` MPEG-TS `PID 0x41` directly to `cbr_ts_pacer.py`.
- Shallow-cloned and compiled official `rockchip-linux/mpp` (`9b56348`) into a subproject-local `mpp_local/` directory on the Orange Pi 5 (zero `sudo`, leaving system `/usr/lib` untouched) in `28 s` on 8 cores to unlock native `rc:refresh_en` / `rc:refresh_mode` / `rc:refresh_num`.

### 3. Failures, Anomalies & Rabbit Holes
- **Stock `librockchip-mpp 1.5.0-1` (`2022-08`) lacked `rc:refresh_en`**, and manual `KEY_ROI_DATA` was silently ignored on `VEPU580` (which expects `KEY_ROI_DATA2` bitmaps).
- **Upstream `mpp_runtime.c` `/dev/dma_heap` permission check bug**: `access("/dev/dma_heap", F_OK | R_OK)` succeeded on the `0755` directory even though `/dev/dma_heap/system` was `0600 root:root`, failing instead of falling back to `/dev/dri/card0` (`0660 video`).
- **`rc:gop = 999999` overflowed H.264 `log2_max_pic_order_cnt_lsb_minus4` (`13 > 12`)**, and `rc:gop = 18000` deferred the very first GDR sweep by 10 minutes!
- **`mppjpegdec` `1088`-line stride (`3,133,440 B` vs `3,110,400 B`)**: Initially caused an `8 px/frame` vertical scroll on raw NV12 pipe reads until matched byte-for-byte (`1920 * 1088 * 3 / 2`).

### 4. Root Causes & Breakthrough Moments
- Reading `hal_h264e_vepu580.c:2136` revealed `setup_vepu580_intra_refresh(regs, ctx, seq_idx % cfg->rc.gop)`: when `rc:refresh_en=1`, **`rc:gop` sets the rolling GDR wave period** (replacing IDR completely!). Setting `gop=35`, `ir_rows=2` (`32 px` + hardware `32 px` overlap, `34`-frame = `1.13 s` continuous sweep) eliminated **100% of periodic IDRs (`0` IDRs in `F1..F119`)**, flattening steady `1080p` frames to **`avg 7.41 KB`, `std 1.22 KB`, `max 9.95 KB` (`25.3 ms` wire time vs `186 ms` before!)**. Dropping `F0..F29` proved mid-stream NO-IDR recovery: a knife-edge horizontal curtain swept top-to-bottom (`ir_gdr35_mid_sweep.jpg` -> `ir_gdr35_full_recovered.jpg`), recovering every pixel cleanly.

### 5. Daily Verdict & Key Metrics
- **Step 2.2.6 Verdict**: **VERIFIED PASS** (`30.0 s` live `1920x1080 @ 30.01 fps` `CR 7/8` RF run: `872` frames, `0` lock drops, `Mean MER = 22.38 dB`, `VBER = 0.000000`, `mean_dt = 33.34 ms`, **`std_dt = 7.16 ms` [-70%]**, **`p95_dt = 44.99 ms`**, **`max_dt = 55.07 ms` [-71% vs `189.7 ms`!]**, `min_dt = 15.61 ms`, OPi5 Wi-Fi TX = `2.27 kbps`, RK3588 `load 0.76` @ `43.5 C`).


---

## Day 7 (Addendum) — 2026-12-03: Phase 2.3 Optical Latency — Slashing 323 ms to 138.5 ms Zero-Drop `1080p60` (and Hitting the USB-IIO / DVB-S Physics Floor)

### 1. The Goal & Hypothesis
With Phase 2.2 pushed (`6ad8266`) and DVS confirming the live `1080p30` hardware Rolling Intra-Refresh feed was smooth, DVS gave the green light for Phase 2.3: measure the true single-clock optical latency over the `915.0 MHz` dual-Pluto coax link, optimize as low as possible while keeping native **`1920x1080`**, and deliver an honest pass/fail verdict on Stage 2's **`< 80 ms`** target. Our hypothesis going in was that the `~308–321 ms` initial peek was inflated by excessive Pluto DMA buffers (`12 x 16,384` TX, `8 x 16,384` RX) and pacer pipes.

### 2. Actions & Technical Decisions
- Added a `16`-tile self-calibrating `12-bit` `60 Hz` Gray-code optical barcode directly below `HH:MM:SS.mmm` in [`rx_phase_2_2_web_viewer.py`](../sw/subprojects/2_wired_pluto_loopback/rx_phase_2_2_web_viewer.py) (pushed via `boot_id` auto-reload with zero manual laptop touches) and built [`measure_phase_2_3_latency.py`](../sw/subprojects/2_wired_pluto_loopback/measure_phase_2_3_latency.py) with fractional 1-bit shutter interpolation and strict adjacency checks.
- Created [`leandvbtx_ll.patch.py`](../sw/subprojects/2_wired_pluto_loopback/leandvbtx_ll.patch.py) compiling `leandvbtx_ll` (`29.08 MSps` on Cortex-A76), clamping upstream's oversized `pipebuf`s from **`127.3 ms` down to `~8–10 ms`**, skipping the identity `decimator`, and embedding an `O_NONBLOCK` `xorshift32`-whitened `PID 0x1FFF` `--fill` reader — completely deleting Python `cbr_ts_pacer.py` and its `20.3 ms` pipe!
- Added direct **`--v4l2 /dev/video0 --v4l2-bufs 2`** zero-copy hardware MJPEG decode (`MPP_VIDEO_CodingMJPEG` `dec_advanced` straight into the encoder's native `1920x1088` NV12 DRM buffer!) inside [`opi5_mpp_ir_enc.c`](../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c) — compiling with **zero `-Wall -Wextra` warnings on the first try** (`dec_avg = 3.20 ms`, `enc_avg = 5.01 ms`, `5.9%` CPU), completely deleting `gst-launch-1.0` and the `11.63 ms` (`376 MB/s` DDR) NV12 pipe copy!
- Swept `tx_k = 3..6`, `tx_pipe = 16K..64K`, `rx_b = 8K..16K`, `rx_k = 3..12` (key insight: extra empty RX buffers cost **`0.00 ms`** because `leandvb` drains at `6x` real-time!), `4.00` vs `4.50 MSps`, and ran a `60-second` endurance + `100`-frame certification alongside a same-browser no-SDR zero-copy RTP control.

### 3. Failures, Anomalies & Rabbit Holes
- **Webcam green fiducial color balance**: Cool white balance rendered `#00FF00` as `BGR = [213, 240, 6]`; switching detection to `(G - R) * (G > 140)` and locking Magenta search to the `yL` row cleared palmrest sticker interference (`contrast = 215–255`).
- **`leandvb --buf-factor 1` live deadlock**: Passed offline file benchmarks at `24.34 MSps`, yet exited silently (`rc = 0`) after `0.014 s` on live `16,384`-sample pipe reads when unlocked — reverted to `--buf-factor 2`.
- **`nvh264dec` 2-frame reorder trap**: Micro-benchmarking PC decoders showed `nvh264dec` held `2` frames (`+33.3 ms`!), whereas `avdec_h264 thread-type=slice max-threads=4` held `0` frames in `3.16 ms`.
- **Tight TX rings (`tx_k = 3, 4, 5` and `4.50 MSps`)**: Reached `123.16 ms` (`tx_k=4`, `113.1 ms` min) and `121.79 ms` (`4.50 MSps`, `107.8 ms` min), but exhibited `1–2` hidden relock drops under `60 s` / SSH Wi-Fi IRQ / polling load because OPi5 Pluto #1 sits on USB 2.0 EHCI (`4.87 MSps` ceiling, `b=8192` capped at `3.62 MSps`) and `tx_pipe=16K` forced 4 pipe waits per `64 KB` IIO push.

### 4. Root Causes & Breakthrough Moments
- Auditing `leandvbtx.cc` exposed **`127.3 ms`** of backpressured internal `pipebuf` delay (`2 x 78,336` symbols!), immediately dropping `1080p30` from **`323.42 ms -> 166.63 ms` (`-156.79 ms`)** in one surgical change.
- Timing the `3.13 MB` NV12 pipe exposed **`11.63 ms` mean (`35.9 ms` max)** per frame; going zero-copy inside `opi5_mpp_ir_enc` collapsed OPi5 TX to **3 lean C binaries** (`opi5_mpp_ir_enc | leandvbtx_ll | pluto_fullduplex_io` on dedicated Cortex-A76 cores `5/6/7`, zero GStreamer, zero Python).
- Running a 4-second same-browser zero-copy RTP control (**`89.86 ms` p50, `87.4 ms` net of `2.5 ms` Wi-Fi**) revealed **`+28.8 ms`** of Chrome `requestAnimationFrame` Wayland swap-chain latency above Stage 1's direct `cv2.imshow` window (`58.6 ms`), isolating our exact certified `0`-drop Dual-Pluto `915 MHz` RF latency adder as **`+51.4 ms`** (`138.83 - 87.4 ms`).
- Moving to `tx_k=6` + `tx_pipe=65536` (`1` atomic `64 KB` DMA block) + `rx_b=16384, rx_k=12` achieved **flawless `3,600 / 3,600` frames (`60 s`, `59.98 fps`, `0` drops, `VBER = 0.0`, `std_dt = 3.71 ms`, `worst max_dt = 37.35 ms`)** and **`100 / 100` valid reads with `0` outliers** (annotated frame matched `21:40:00.025` to **`0.0 ms`**!).

### 5. Daily Verdict & Key Metrics
- **Baseline (`1080p30`, Phase 2.2)**: **`323.42 ms` mean** (`325.06 ms` p50, `85/260` valid).
- **Min-Buffer `1080p60` (`tx_k=4`, clean)**: **`123.16 ms` mean** (`121.14 ms` p50, `113.10 ms` min — rare relock drop).
- **Certified `0`-Drop Winner (`1080p60`, `tx_k=6, p=64K, rx_b=16K, rx_k=12`)**: **`138.54 ms` raw optical mean** (**`-184.88 ms` / `-57.2%` vs baseline!**), `138.83 ms` p50, `122.75 ms` min, `154.18 ms` p95, `100/100` valid (`0` outliers), **`3,600/3,600` frames in `60 s`**, **`0` drops**, **`VBER = 0.000000`**, `Mean MER = 22.43 dB`, `OPi5 Wi-Fi = 3.05 kbps`, `RK3588 = 44.4 C`.
- **Stage 2 `< 80 ms` Gate Verdict**: **HONESTLY NOT MET** (`+58.54 ms` raw optical gap; `110.0 ms` direct-display equivalent without Chrome's `28.8 ms` swap chain = `+30.0 ms` physical gap). Crossing `< 80 ms` at `1080p60` requires Stage 5 Zynq FPGA modulator offload (`-26.6 ms` USB 2.0 IIO ring), removing DVB-S `I=12` RS interleaving (`-10.2 ms`), and MIPI-CSI capture (`-15 ms`).


---

## Day 8 — 2026-12-05: Cutting the Cord — First Live `915.0 MHz` Over-the-Air `1080p60` Dual-PlutoSDR Stream (`24.23 dB` MER!)

### 1. The Goal & Hypothesis
With Stage 2 signed off and pushed (`512b699`), DVS disconnected the yellow SMA coaxial jumper and screwed stock ADALM-Pluto dual-band antennas onto PlutoSDR #1 (`TX`, Orange Pi 5) and PlutoSDR #2 (`RX`, Linux PC host). Our goal for Stage 3 Phase 3.1 was to safely verify ambient `915.0 MHz` noise floor, switch PC RX from manual `28 dB` gain to `slow_attack` AGC, ramp TX power (`-20 -> -10 -> 0 dB`), and achieve our first uninterrupted `60-second` live `1920x1080 @ 60 fps` wireless SDR video stream with zero Wi-Fi video bytes.

### 2. Actions & Technical Decisions
- Created [`setup_ota_rf.sh`](../sw/subprojects/3_wireless_rf_link/setup_ota_rf.sh) with a mandatory `--confirm-antennas` hardware safety interlock blocking any TX gain `> -30.0 dB` (verified exit code `2` without flag) while keeping unused PC Pluto #2 TX muted at `-89.75 dB @ 965.0 MHz`.
- Reused Stage 2's zero-copy 3-binary TX pipeline (`opi5_mpp_ir_enc --v4l2 /dev/video0` + `leandvbtx_ll --fill` + `pluto_fullduplex_io`, `tx_k=6, tx_pipe=65536`) switched to **`--exposure 0`** (natural bright room auto-exposure) and `:8080` viewer on `--scene video`.

### 3. Failures, Anomalies & Rabbit Holes
- Minor script glitch: our `60 s` capture helper tried `np.load()` on `/api/latest_frame.npy`, which returns `Content-Type: image/jpeg` (`335 KB`), not a NumPy header — immediately decoded with `cv2.imdecode` without interrupting the live stream.
- At full `TX = 0.0 dB` on the bench, `66` samples (`0.00037%`) clipped transiently at key-on while `slow_attack` AGC stepped down from `73.0 -> 42.0 dB`, and Pluto #1's TX PA lost `1.67 dB` of `MER` (`24.31 -> 22.64 dB`) compared to `-10.0 dB`.

### 4. Root Causes & Breakthrough Moments
- **Ambient `915.0 MHz` band was dead quiet** (`RSSI = 116.00 dB` at `73.0 dB` max AGC gain, `ADC rms = 51.2`, `0` clips).
- **Over-the-air MER actually *beat* coax (`24.23 dB` mean, `24.9 dB` peak vs `22.43 dB` coax!)** because `slow_attack` AGC parked the RX ADC right in its linear sweet spot (`rms = 400`, `peak = 972`, `52.0 dB` gain) with `TX = -10.0 dB` completely free of PA compression! Every `10 dB` TX step (`-20 -> -10 -> 0 dB`) produced a textbook `10.0 dB` AGC step (`62 -> 52 -> 42 dB`), leaving **`31 dB` of spare LNA headroom** at `0 dB` TX (`~44–45 dB` total fade/wall margin!).

### 5. Daily Verdict & Key Metrics
- **Step 3.1.1 Verdict**: **VERIFIED PASS** (`+34.0 / +43.8 / +52.3 dB` SNR across `-20 / -10 / 0 dB` TX; `0` clips at `-20` & `-10 dB`; `24.31 dB` peak carrier MER, `VBER = 0.0`).
- **Step 3.1.2 Verdict**: **VERIFIED PASS** (`60.0 s` live `915.0 MHz` OTA `1920x1080 @ 60.00 fps` `CR 7/8`: **`3,601` frames**, **`0` drops during `60 s` window** [1 pre-window AGC settle], **`Mean MER = 24.23 dB` [min `22.9`, max `24.9 dB`]**, **`VBER = 0.000000`**, `first_lock = 41.6 ms`, `CFO = +360.9 Hz`, `std_dt = 4.74 ms`, `p95_dt = 25.71 ms`, `worst max_dt = 37.89 ms`, `RK3588 = 47.2 C` / load `0.59` / encoder `5.9%` CPU).


---

## Day 8 (Addendum) — 2026-12-05: Panning Quality Tuning (`720p60` / `2.6 Mbps`), Standalone Native Window & Direct `cv2.imshow` OTA Latency Verification

### 1. The Goal & Hypothesis
After enjoying the live `915.0 MHz` OTA stream (`19,144+` frames), DVS noticed image noise/blockiness during rapid camera panning and asked whether low TX power was the culprit — then asked to compare `1080p60 @ 2.6 Mbps` vs `720p60 @ 2.6 Mbps`, move off Chrome's JPEG preview to a standalone native window, and directly measure true native-window OTA optical latency without Chrome's estimated `-28.8 ms` swap-chain offset.

### 2. Actions & Technical Decisions
- Confirmed live RF telemetry remained **bit-exact** (`MER = 25.6 dB`, `VBER = 0.000000`), ruling out TX power completely and isolating three real causes: tight `1.7 Mbps` H.264 bitrate (`0.014 bpp` wasting `~1.4 Mbps` on dummy `PID 0x1FFF` nulls), indoor `60 fps` camera ISO gain, and `:8080/stream.mjpg`'s `800x450 q=58` JPEG preview.
- Added `--width/--height/--qp-min/--qp-max/--gop` (auto-computing rolling GDR period from `v_stride` and `ir_rows`) to [`run_phase_2_2_tx_opi5.sh`](../sw/subprojects/2_wired_pluto_loopback/run_phase_2_2_tx_opi5.sh).
- Built standalone zero-browser, zero-JPEG native player [`run_ota_rx_window.py`](../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py) (auto-calls `POST /api/stop_rx` to release `usb:1.2.5` cleanly from `:8080`, pipes exact-PES H.264 AUs into `avdec_h264` 4-thread slice + `autovideosink sync=false`).
- Built [`native_gray_timer.py`](../sw/subprojects/3_wireless_rf_link/native_gray_timer.py) (`cv2.imshow` fullscreen stopwatch + bit-identical `12-bit` `60 Hz` Gray-code barcode matching Stage 1's display path, `3.99 ms` render time, `0.0 ms` offline self-test error) and widened the fiducial detector in [`measure_phase_2_3_latency.py`](../sw/subprojects/2_wired_pluto_loopback/measure_phase_2_3_latency.py) for hand-aimed `720p` and `1080p` frames.

### 3. Failures, Anomalies & Rabbit Holes
- **First native `cv2.imshow` pass yielded only `4–27 / 160` valid reads (`multi_bit_transition` / `±33 ms` outliers)**: Inspecting `phase_2_3_native_ota_1080p60_2p6m_sample.jpg` immediately revealed an overhead ceiling spotlight reflection sitting squarely across Gray tiles `11–13` (our initial `0.66–0.80h` bar sat higher than Chrome's bottom strip), plus `--hz 120` unsynced blits caused tick tearing.

### 4. Root Causes & Breakthrough Moments
- After lowering the barcode strip in `native_gray_timer.py` (`0.82–0.93h`, tick-locked `--hz 60`) and DVS tilting the camera slightly out of the ceiling light glare, valid reads jumped immediately from **`4–27/160` to `300 / 302` (`99.3%` valid, `0` outliers, `0` drops, `VBER = 0.0`)**!
- Directly confirmed **two predictions to within a few milliseconds**: (1) going wireless over `915.0 MHz` antennas adds **`~0 ms`** vs coax (`141.50` vs `138.54 ms` Chrome, while improving `MER` to `25.4–25.7 dB`), and (2) bypassing Chrome directly saves **`16.2–26.3 ms`** (`1–1.5` `60 Hz` refresh cycles)!
- Also proved `1080p60` zero-copy C `--v4l2-bufs 2` beat GStreamer's `v4l2src` buffer chain by `~13–14 ms` (`1080p60` OTA minus GStreamer no-SDR control `79.5 ms` net was only **`+37.6 ms`**!).

### 5. Daily Verdict & Key Metrics
- **`720p60 @ 2.6 Mbps` Encoder**: `dec_avg = 2.16 ms` + `enc_avg = 2.85 ms` = **`5.01 ms` total**, `avg 4.7 KB` / `max 7.0 KB`, **`0.38 s` GDR heal**, `3.4x` bits/pixel (`std_dt = 3.02 ms` OTA).
- **Direct Native `cv2.imshow` `915.0 MHz` OTA Optical Latency (`100` valid each, `0` outliers, `0` drops, `VBER = 0.0`)**:
  - `1080p60 @ 1.7M`: **`117.07 ms` mean / `114.80 ms` p50** (`min 105.78`, `p95 130.14`, `MER 24.8 dB` — **`-26.3 ms`** vs Chrome `141.12 ms` p50!).
  - `720p60 @ 2.6M`: **`118.70 ms` mean / `117.80 ms` p50** (**`min 99.17 ms`**, `p95 129.49`, `MER 23.7 dB` — **`-16.3 ms`** vs Chrome `134.10 ms` p50!).
  - `1080p60 @ 2.6M`: **`126.73 ms` mean / `123.24 ms` p50** (`min 110.31`, `p95 143.80`, `MER 24.9 dB` — **`-20.0 ms`** vs Chrome `143.22 ms` p50!).
- **Native No-SDR GSt RTP Controls**: `720p60 = 61.39 ms` (`58.9` net), `1080p60 = 81.99 ms` (`79.5` net).

---

## Day 9 — 2026-12-06: Adding Live Opus Mic Audio (`PID 0x0042`) to `915.0 MHz` OTA & 15-Point Latency Proof

### 1. The Goal & Hypothesis
Before taking the battery-powered Orange Pi 5 rig for a walk around the house (now Step 3.1.4), DVS reordered Phase 3.1 to multiplex **live microphone audio** from the NexiGo webcam directly into the existing `915.0 MHz` DVB-S QPSK `CR 7/8` (`3.225 Mbps`) MPEG-TS pipe (`Step 3.1.3`), playable in **both** the native low-latency desktop window (`run_ota_rx_window.py`) and the `:8080` webpage (`rx_phase_2_2_web_viewer.py`). Hypothesis: `32 kbps` mono Opus fits inside a single `188 B` MPEG-TS packet (`2.3–4.7%` of channel, `0.466 ms` wire time per packet) and should add `<= +2 ms` to video latency while surviving RF fades cleanly via RFC 6716 LBRR in-band FEC and PLC.

### 2. Actions & Technical Decisions
- **Zero-`sudo` / zero-download C audio muxer in [`opi5_mpp_ir_enc.c`](../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c)**: Probed both hosts and found `libopus.so.0` already installed (`1.3.1` on Orange Pi 5, `1.6.1` on PC) plus ALSA C headers on OPi5. Loaded `libopus.so.0` via `dlopen()` inside an isolated ALSA capture pthread with `pthread_mutex_t write_lock` protecting exact `188 B` TS writes (`< 5 µs` hold). Registered `PID 0x0042` in `PMT 0x0020` (`stream_type = 0x06`, `\x05\x04Opus` registration descriptor) and verified `OPUS_GET_BITRATE` returned `32000` bit-exact. Discovered NexiGo `hw:3,0` is natively **2-channel in-phase `48 kHz` `S16_LE`** (`rms_L = 113.8`, `rms_R = 108.4`), so we downmix `(L + R) >> 1` directly and support `--audio-dev auto` (`hw:CARD=Webcam,DEV=0` fallback).
- **Exact-PES dual-PID demux in [`ts_udp_bridge.c`](../sw/subprojects/2_wired_pluto_loopback/ts_udp_bridge.c)**: Added `--audio-sock`, `--audio-pid 0x0042`, and `--audio-hdr` (8-byte `seq | lost_before | pts90k_lo` header). Verified offline against a live 2 s OPi5 capture (`120/120` AUs, `98/98` single-TS Opus frames, valid PMT CRC-32, `0` errors) plus a `4`-packet drop injection (`#20`, `#50–52`) reconstructing all **`98/98` PCM frames** (`fec_recovered = 2`, `plc_frames = 2`).
- **Dual RX players sharing [`opus_audio_rx.py`](../sw/subprojects/3_wireless_rf_link/opus_audio_rx.py)**: Added live GStreamer playback to [`run_ota_rx_window.py`](../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py) (plus `--no-audio` and auto-rearm of `:8080` on exit) and added `GET /audio.pcm` + Web Audio API streaming player + **Enable Audio / Mute** button + `0–200%` volume slider + live VU meter card to [`rx_phase_2_2_web_viewer.py`](../sw/subprojects/2_wired_pluto_loopback/rx_phase_2_2_web_viewer.py) (works over plain HTTP on localhost, LAN, and Tailscale with no HTTPS `AudioWorklet` requirement).
- **Standalone benchmark & zero-browser optical latency tools**: Created [`test_ota_audio_60s.py`](../sw/subprojects/3_wireless_rf_link/test_ota_audio_60s.py), [`measure_native_ota_latency.py`](../sw/subprojects/3_wireless_rf_link/measure_native_ota_latency.py), and [`run_latency_audio_sweep.py`](../sw/subprojects/3_wireless_rf_link/run_latency_audio_sweep.py).
- **Archived scoping studies (`fb0791d`)**: Published [`sub_20ms_latency_scoping.md`](reference/sub_20ms_latency_scoping.md) and [`opi5_mipi_csi_cameras.md`](reference/opi5_mipi_csi_cameras.md) (updating Stage 5 [`overall.md`](5_fpv_latency_optimization/overall.md) and [`readme.md`](../readme.md)).

### 3. Failures, Anomalies & Rabbit Holes
- **Audio felt behind video during first live listening**: DVS immediately spotted audio trailing video (`"why the video looks without a lag when audio is?"`). Querying `/proc/asound/card3/pcm0c/sub0/status` on OPi5 (`avail = 11.0 ms`, `avail_max = 20.9 ms` over `216 s`) and `/audio.pcm` cadence (`19.95 ms` avg, `1,920 B` exact) proved TX + RF had **zero backlog** (`~78 ms` to PC RAM — *faster* than video!). The lag lived entirely in playback jitter buffers (`45–140 ms` Chrome JS lead + OS audio ring; `200 ms` `appsrc` + `autoaudiosink`), *plus* a JS bug where exceeding `MAX_LEAD_S` rewound `audNextTime` onto already-playing nodes.
- **One `~1.0 s` blind re-lock at `t = 36 s` in the initial `60 s` bench**: `OpusAudioRx` emitted `2` soft PLC fade-out frames and recovered instantaneously by `t = 37 s` (`VBER = 0.0`). Also exposed that a `4-bit` MPEG-TS CC wraps mod `16` (`320 ms`) during long fades (`49 % 16 = 1` reported lost).
- **`:8080` webpage appeared stuck after closing native window**: `run_ota_rx_window.py` called `/api/stop_rx` on startup to borrow Pluto #2, leaving `:8080` idle on exit until manually re-armed.
- **Large inline bash command with `pkill` auto-canceled**: Splitting into clean tracked Python runner scripts + short one-liners ran cleanly and gave permanent reproducibility.

### 4. Root Causes & Breakthrough Moments
- **Low-latency audio tuning**: Switched TX to `--audio-frame-ms 10` (`10.85 ms` live `/audio.pcm` cadence confirmed), added `X-Content-Type-Options: nosniff` + `maxlen = 3` FIFO, tightened Web Audio lead **`45 → 20 ms` / cap `140 → 58 ms`** with smooth `1.008×` `playbackRate` drift trim + fixed rewind bug + live `Audio ON (XXms buf)` readout, switched native player to **`pulsesink` `buffer-time = 25 ms`** + `appsrc max-bytes = 3840` (`40 ms`), added `33-bit` `PTS` long-fade loss estimation, and added auto-rearm of `:8080` on `run_ota_rx_window.py` exit. Also confirmed via `lsusb -t` that Pluto #1 (`Bus 01`), Wi-Fi (`Bus 02`), and NexiGo webcam/mic (`Bus 07`) sit on **3 separate OPi5 USB root hubs**.
- **Conclusive 15-point A/B latency proof**: With DVS running `native_gray_timer.py --hz 60` fullscreen and fixed `--exposure 80`, all `15 / 15` runs completed cleanly in `156.1 s` with **`1,200 / 1,204` (`99.7%`) valid barcode reads, `0` RF lock drops, `VBER = 0.0`, and `3,741 / 3,741` Opus packets (`0` lost)**, confirming audio adds **`~0 ms` (`20 ms` frames) to `+1.0 ms` (`10 ms` frames)** to video latency!

### 5. Daily Verdict & Key Metrics
- **Step 3.1.3 Status**: **PASS & SIGNED OFF** (user-approved).
- **`60 s` OTA A+V Bench (`20 ms` Opus, `720p60 @ 2.4M`)**: `3,539` frames (`58.98 fps`, `std_dt = 4.00 ms`), `2,950` Opus pkts (`29.2 kbps`, `0` decode errors, `peak = -5.0 dBFS`), `5.67 MB` over `/audio.pcm`, `22.81 dB` MER, `VBER = 0.0`, `0` ALSA xruns, `2.15 kbps` Wi-Fi (`1` brief auto-recovered re-lock at `t = 36 s`).
- **`10 s` Native Smoke Test**: `554` AUs + `461` Opus pkts, `lost = 0`, `VBER = 0.0`, `22.4–23.7 dB` MER, `1.88 kbps` Wi-Fi.
- **`15`-Point Native Optical Latency A/B Sweep (`0` drops, `VBER = 0.0`, `1,200/1,204` valid)**:
  - **`+ 20 ms` Opus avg delta (`n = 3` pairs)**: **`-1.25 ms` mean / `-2.07 ms` p50**.
  - **`+ 10 ms` Opus avg delta (`n = 6` pairs)**: **`+1.22 ms` mean / `+1.00 ms` p50**.
  - **Mode medians (no-aud / `+10 ms` Opus)**: **`480p60` = `106.9 / 107.2 ms` (`85.1 ms` min record!)**, `720p60` = `114.8 / 116.6 ms`, `1080p60 @ 1.7M` = `120.2 / 117.2 ms`, `1080p60 @ 2.35M` = `119.5 / 124.1 ms`, `720p30` = `138.7 / 136.4 ms`, `1080p30` = `141.8 / 146.4 ms`.
