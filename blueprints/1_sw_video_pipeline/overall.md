# <span style="color: #88C0D0;">**Software Video Pipeline & Codec Benchmarking**</span>

### <span style="color: #81A1C1;">**Filename:** `overall.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Subproject**</span> | `1_sw_video_pipeline` (Stage 1 of Project Gentoo LLWVS) |
| <span style="color: #EBCB8B;">**Author**</span> | devilsu |
| <span style="color: #EBCB8B;">**TX Hardware Target**</span> | **Orange Pi 5** (Rockchip RK3588, accessed via SSH over LAN/Wi-Fi) |
| <span style="color: #EBCB8B;">**RX Hardware Target**</span> | **Linux PC Host Workstation** (Display, video decoding & latency meter) |
| <span style="color: #EBCB8B;">**Transport Link**</span> | **Local Network Socket Stream (UDP / RTP over Wi-Fi or Ethernet)** |
| <span style="color: #EBCB8B;">**Camera Hardware**</span> | USB UVC Webcam connected directly to Orange Pi 5 (1080p @ 30/60 fps) |
| <span style="color: #EBCB8B;">**Created**</span> | 2026-10-06 09:40 PDT |
| <span style="color: #EBCB8B;">**Modified**</span> | 2026-10-18 19:20 PDT |
| <span style="color: #EBCB8B;">**Version**</span> | v1.3.0 |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #A3BE8C;">**Approved 2026-10-18 19:20:00**</span> |

---

## <span style="color: #88C0D0;">**Table of Contents**</span>
- [<span style="color: #88C0D0;">**1. Overview, ELI5 & Sources**</span>](#1-overview-eli5--sources)
  - [<span style="color: #81A1C1;">1.1 TL;DR</span>](#11-tldr)
  - [<span style="color: #81A1C1;">1.2 ELI5 (The Simple Analogy)</span>](#12-eli5-the-simple-analogy)
  - [<span style="color: #81A1C1;">1.3 Sources</span>](#13-sources)
- [<span style="color: #88C0D0;">**2. High-Level Architecture & Flowchart (ASCII)**</span>](#2-high-level-architecture--flowchart-ascii)
- [<span style="color: #88C0D0;">**3. Assumptions & Prerequisites**</span>](#3-assumptions--prerequisites)
  - [<span style="color: #81A1C1;">3.1 Environment & Dependencies</span>](#31-environment--dependencies)
  - [<span style="color: #81A1C1;">3.2 Architectural Assumptions</span>](#32-architectural-assumptions)
  - [<span style="color: #81A1C1;">3.3 Orange Pi 5 Direct Peer-to-Peer SSH Link Specification</span>](#33-orange-pi-5-direct-peer-to-peer-ssh-link-specification)
- [<span style="color: #88C0D0;">**4. Detailed Flow & Component Breakdown**</span>](#4-detailed-flow--component-breakdown)
  - [<span style="color: #81A1C1;">4.1 Component Roles & Responsibilities</span>](#41-component-roles--responsibilities)
  - [<span style="color: #81A1C1;">4.2 End-to-End Data Lifecycle</span>](#42-end-to-end-data-lifecycle)
  - [<span style="color: #81A1C1;">4.3 Approved Architectural Decisions</span>](#43-approved-architectural-decisions)
- [<span style="color: #88C0D0;">**5. Step-by-Step Implementation Roadmap**</span>](#5-step-by-step-implementation-roadmap)
- [<span style="color: #88C0D0;">**6. Verification & Sign-Off Checklist**</span>](#6-verification--sign-off-checklist)
- [<span style="color: #88C0D0;">**7. Risks, Trade-offs & Mitigation**</span>](#7-risks-trade-offs--mitigation)

---

## <span style="color: #88C0D0;">**1. Overview, ELI5 & Sources**</span>

### <span style="color: #81A1C1;">**1.1 TL;DR**</span>
- Establishes a distributed software video streaming and benchmarking pipeline between the <span style="color: #EBCB8B;">**Orange Pi 5 transmitter (TX)**</span> and the <span style="color: #EBCB8B;">**Linux PC receiver (RX)**</span> across a local Wi-Fi / Ethernet network.
- Connects to and controls the Orange Pi 5 natively via <span style="color: #EBCB8B;">**SSH**</span>, ingesting camera frames on ARM64 and streaming compressed video over <span style="color: #EBCB8B;">**UDP / RTP sockets**</span> directly to the PC receiver.
- Swaps the PlutoSDR RF link with lightweight <span style="color: #EBCB8B;">**UDP network transport**</span> to isolate video encoding, network encapsulation, and display latency prior to introducing software-defined radio hardware in Stage 2.
- Evaluates multiple video codecs including <span style="color: #EBCB8B;">**H.264 (x264 zerolatency)**</span>, <span style="color: #EBCB8B;">**H.265 (x265)**</span>, and <span style="color: #EBCB8B;">**MJPEG**</span> across resolutions `720p` and `1080p` at both `30 fps` and `60 fps`.
- Deploys an automated <span style="color: #EBCB8B;">**optical millisecond latency meter**</span> to establish an empirical glass-to-glass baseline for subsequent SDR stages.

### <span style="color: #81A1C1;">**1.2 ELI5 (The Simple Analogy)**</span>
> <span style="color: #B48EAD;">**The Simple Analogy:**</span>
>
> Imagine you want to test how fast you can write down handwritten letters and send them across the house. Before you buy expensive radio transmitters and antennas, you write the letters on your small portable notepad (Orange Pi 5) and toss them through your local home network (Wi-Fi/Ethernet) directly to your desk computer (PC receiver).
>
> <br>
>
> By using high-speed UDP (throwing letters instantly without waiting for return receipts), we measure exactly how many milliseconds it takes for the camera to see a number, compress it, send it across the network, and draw it on your computer screen. This gives us our clean baseline before replacing the network cable with radio waves in Stage 2.

### <span style="color: #81A1C1;">**1.3 Sources**</span>
- [LamaBleu/Pluto-DATV-test Repository](https://github.com/LamaBleu/Pluto-DATV-test)
- [Stage 1 Proposal Artifact](file:///home/devilsu/.gemini/antigravity-cli/brain/30ad34aa-efb7-4ab9-a0f8-87671b3d2f09/stage1_sw_video_pipeline_proposal.md)
- [Master Repository Dashboard](../../readme.md)

---

## <span style="color: #88C0D0;">**2. High-Level Architecture & Flowchart (ASCII)**</span>

```text
+----------------------------------------------------------------------------------------------------+
|                         ORANGE PI 5 (TX NODE) — ARM64 / ROCKCHIP RK3588                             |
|                               (Managed & Deployed via SSH)                                         |
|                                                                                                    |
|   +---------------------+   Raw V4L2 YUV    +---------------------+   H.264 / H.265 NALUs          |
|   |   USB UVC Camera    |------------------>|    Video Encoder    |----------------------------+   |
|   |   (720p / 1080p)    |   MMAP Buffers    |   (x264 / x265)     |   Zero-Latency Tuned       |   |
|   +---------------------+                   +---------------------+   (rc-lookahead=0, bframes=0)  |
|                                                                                                    v
|                                                                             +--------------------+ |
|                                                                             |   UDP Socket TX    | |
|                                                                             |   (Raw UDP / RTP)  | |
|                                                                             +---------|----------+ |
+---------------------------------------------------------------------------------------|------------+
                                                                                        |
                                       LOCAL NETWORK LINK                               | Low-overhead UDP
                                  (Wi-Fi / Gigabit Ethernet)                            | Socket Datagrams
                                                                                        v
+----------------------------------------------------------------------------------------------------+
|                         LINUX PC HOST WORKSTATION (RX NODE & LATENCY METER)                         |
|                                                                                                    |
|                                                                             +--------------------+ |
|                                                                             |   UDP Socket RX    | |
|                                                                             |   (Zero-Buf FIFO)  | |
|                                                                             +---------|----------+ |
|                                                                                       |            |
|   +---------------------+   Raw Decoded YUV +---------------------+   Demuxed NALUs   v            |
|   |  Zero-Buf Renderer  |<------------------|    Video Decoder    |<------------------+            |
|   |  (SDL2 / OpenGL)    |   Low-Latency     |   (FFmpeg / Gst)    |   Immediate Slice Feed     |
|   +----------|----------+   Display Thread  +---------------------+                                |
|              |                                                                                     |
|              v                                                                                     |
|   +---------------------+   Side-by-Side    +---------------------+                                |
|   | Video Latency Meter |------------------>| Optical Benchmark   |                                |
|   | (Millisecond Clock) |   Display Sync    | (OCR Latency Diff)  |                                |
|   +---------------------+                   +---------------------+                                |
+----------------------------------------------------------------------------------------------------+
```

---

## <span style="color: #88C0D0;">**3. Assumptions & Prerequisites**</span>

### <span style="color: #81A1C1;">**3.1 Environment & Dependencies**</span>

| <span style="color: #EBCB8B;">**Dependency / Tool**</span> | <span style="color: #EBCB8B;">**Node**</span> | <span style="color: #EBCB8B;">**Required Version**</span> | <span style="color: #EBCB8B;">**Purpose**</span> |
| :--- | :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Orange Pi 5 OS**</span> | TX Node | Ubuntu 22.04 / Debian 11/12 (ARM64) | Target single board computer OS |
| <span style="color: #EBCB8B;">**OpenSSH Server / Client**</span> | Both | OpenSSH >= 8.9 | Remote control, code deployment, and telemetry |
| <span style="color: #EBCB8B;">**V4L2 Utilities**</span> | TX Node | `v4l-utils` | USB camera capability querying and format inspection |
| <span style="color: #EBCB8B;">**FFmpeg / Libav**</span> | Both | FFmpeg >= 4.4 / 6.x | Video capture, encoding, streaming, and decoding |
| <span style="color: #EBCB8B;">**Python Runtime**</span> | Both | Python >= 3.10 | Automation test scripts and latency meters |
| <span style="color: #EBCB8B;">**OpenCV Python**</span> | RX Node | `opencv-python` >= 4.8 | Latency meter video rendering and OCR analysis |
| <span style="color: #EBCB8B;">**Network Connectivity**</span> | Both | Wi-Fi (802.11ac/ax) or GbE | Low-latency local network socket transmission |

### <span style="color: #81A1C1;">**3.2 Architectural Assumptions**</span>
- <span style="color: #EBCB8B;">**Camera Interface**</span>: Standard USB UVC video camera connected directly to Orange Pi 5 USB 3.0 port, providing YUYV or MJPEG pixel formats up to `1920x1080` at `30/60 fps`.
- <span style="color: #EBCB8B;">**Transport Protocol (Why UDP?)**</span>: UDP (User Datagram Protocol) is strictly required for real-time FPV video. TCP enforces retransmissions and stream stalls (head-of-line blocking) when packets drop, introducing 200–1500 ms latency spikes. Raw UDP / RTP drops corrupt slices instead of stalling the pipeline, keeping glass-to-glass latency fixed and minimal.
- <span style="color: #EBCB8B;">**SSH Control Plane**</span>: The host PC orchestrates TX capture and streaming on the Orange Pi 5 via automated SSH commands (`deploy_tx_opi5.sh`).

### <span style="color: #81A1C1;">**3.3 Orange Pi 5 Direct Peer-to-Peer SSH Link Specification**</span>

| <span style="color: #EBCB8B;">**Parameter**</span> | <span style="color: #EBCB8B;">**Configured Value**</span> | <span style="color: #EBCB8B;">**Notes & Architectural Details**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Physical Topology**</span> | Direct Ethernet Peer-to-Peer Cable | Direct wired link between PC (`enp61s0`) and Orange Pi 5 without external router/switch |
| <span style="color: #EBCB8B;">**Target Address**</span> | `fe80::6875:9bff:fe91:ac6d%enp61s0` | Link-local IPv6 auto-configuration (MAC: `6a:75:9b:91:ac:6d`); zero DHCP dependency |
| <span style="color: #EBCB8B;">**SSH Port**</span> | **`9488`** | Custom daemon listen port (non-standard; avoids port 22/80 conflicts) |
| <span style="color: #EBCB8B;">**SSH Username**</span> | `orangepi` | Hostname: `orangepi5` |
| <span style="color: #EBCB8B;">**Authentication**</span> | ED25519 Public Key | PC key (`~/.ssh/id_ed25519.pub`) installed in `~/.ssh/authorized_keys` (Passwordless) |
| <span style="color: #EBCB8B;">**Target OS / Kernel**</span> | Ubuntu (Linux 5.10.110-rockchip-rk3588) | aarch64 ARM64 with active Rockchip VPU nodes (`/dev/video-dec0`, `/dev/video-enc0`) |
| <span style="color: #EBCB8B;">**Camera Device**</span> | `/dev/video0` (UVC USB Sensor) | Native hardware formats: `1080p @ 60fps` and `720p @ 60fps` in MJPG |
| <span style="color: #EBCB8B;">**Remote Deploy Root**</span> | `/home/orangepi/Desktop/projects/gentoo_llwvs/` | Dedicated project workspace on the Orange Pi 5 |
| <span style="color: #EBCB8B;">**One-Line CLI Test**</span> | `ssh -p 9488 orangepi@fe80::6875:9bff:fe91:ac6d%enp61s0` | Instant verified terminal shell |

### <span style="color: #81A1C1;">**3.4 Orange Pi 5 TX Video Pipeline & Encoder Specifications**</span>

| <span style="color: #EBCB8B;">**Parameter**</span> | <span style="color: #EBCB8B;">**Hardware MPP Pipeline (Default)**</span> | <span style="color: #EBCB8B;">**Software Fallback Pipeline**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Camera Decode**</span> | `mppjpegdec` (Zero-copy hardware MJPG decode) | `jpegdec ! videoconvert` (CPU libjpeg) |
| <span style="color: #EBCB8B;">**Video Encoder**</span> | `mpph264enc bps=3000000 gop=15 rc-mode=cbr` | `x264enc tune=zerolatency speed-preset=ultrafast bframes=0 key-int-max=15 bitrate=3000` |
| <span style="color: #EBCB8B;">**Transport Sink**</span> | `rtph264pay config-interval=1 pt=96 mtu=1400 ! udpsink` | `rtph264pay config-interval=1 pt=96 mtu=1400 ! udpsink` |
| <span style="color: #EBCB8B;">**Target Network Host**</span> | `fe80::dc7b:d306:73d2:fada%eth0` (PC link-local) | `fe80::dc7b:d306:73d2:fada%eth0` (PC link-local) |
| <span style="color: #EBCB8B;">**Target UDP Port**</span> | `5000` | `5000` |
| <span style="color: #EBCB8B;">**Measured RK3588 Load**</span> | **Load Avg: 0.37, CPU Thermals: 38.8 °C** | Load Avg: 0.85, CPU Thermals: 42.1 °C |
| <span style="color: #EBCB8B;">**Measured Link Ping**</span> | `0.61 ms` (RTT avg over direct Ethernet) | `0.61 ms` (RTT avg over direct Ethernet) |

### <span style="color: #81A1C1;">**3.5 Linux PC Host RX Video Pipeline Specifications**</span>

| <span style="color: #EBCB8B;">**Parameter**</span> | <span style="color: #EBCB8B;">**Configured Receiver Architecture**</span> | <span style="color: #EBCB8B;">**Technical Implementation Details**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Network Ingestion**</span> | `udpsrc port=5000` | Binds to dual-stack IPv6/IPv4 socket; zero packet queue buffering |
| <span style="color: #EBCB8B;">**RTP Depayloading**</span> | `rtph264depay` / `rtph265depay` / `rtpjpegdepay` | Reassembles RTP NAL units according to active stream codec |
| <span style="color: #EBCB8B;">**Low-Latency Decoding**</span> | `avdec_h264 lowres=0 skip-frame=0 max-threads=2` | Multi-threaded CPU libavcodec decoder without presentation queueing |
| <span style="color: #EBCB8B;">**Desktop Display Sink**</span> | `autovideosink sync=false async=false` | Disables display clock synchronization; subject to 8–20 ms Wayland compositor VSync queueing |
| <span style="color: #EBCB8B;">**FPV Direct Display Sink**</span> | `kmssink` / DRM plane lease | Direct DRM/KMS non-blocking page flip (`DRM_MODE_PAGE_FLIP_ASYNC`); bypasses Wayland for 2–5 ms scanout |
| <span style="color: #EBCB8B;">**Desktop Placement**</span> | `--window-x 720 --window-y 0` | Positions window on right side of monitor outside camera FOV (spatial isolation) |
| <span style="color: #EBCB8B;">**Stream Continuity Target**</span> | >= 5 minutes uninterrupted | Verifies pipeline stability without memory leaks, stalls, or frame drops |

---

## <span style="color: #88C0D0;">**4. Detailed Flow & Component Breakdown**</span>

### <span style="color: #81A1C1;">**4.1 Component Roles & Responsibilities**</span>
- <span style="color: #EBCB8B;">**Orange Pi 5 Deployment Helper (`deploy_tx_opi5.sh`)**</span>: Synchronizes streamer code directly to the Orange Pi 5 project folder (`/home/orangepi/Desktop/projects/gentoo_llwvs/`) over SSH/rsync, checks camera connectivity (`/dev/video*`), and starts/stops the TX streamer process remotely.
- <span style="color: #EBCB8B;">**Transmitter Streamer (`tx_streamer.py`)**</span>: Runs on Orange Pi 5. Handles V4L2 device capture, feeds raw frames into `x264` or `x265` with `tune=zerolatency`, and pushes encoded packets over UDP/RTP sockets directly to the receiver PC IP.
- <span style="color: #EBCB8B;">**Receiver Player (`rx_player.py`)**</span>: Runs on Linux PC. Listens on dedicated UDP/RTP ports, decodes incoming video slices immediately upon arrival, and renders frames to a zero-buffer window.
- <span style="color: #EBCB8B;">**Screen Timer Generator (`screen_timer.py`)**</span>: Displays a millisecond-accurate counter clock on the host monitor updating on every display refresh tick (e.g. `60 Hz` or `144 Hz`).
- <span style="color: #EBCB8B;">**Latency Analyzer (`measure_latency.py`)**</span>: Captures screen snapshots displaying both the live clock and the received webcam feed, performing OCR on the two timestamps to compute glass-to-glass latency in milliseconds:
  `Latency (ms) = Live Timestamp - Decoded Timestamp`.

### <span style="color: #81A1C1;">**4.2 End-to-End Data Lifecycle**</span>

<span style="color: #EBCB8B;">**Step 1 - Camera Sensor Frame Ingestion on Orange Pi 5**</span>
- Camera sensor captures optical photons and emits raw frames over USB UVC to the Orange Pi 5.
- Kernel V4L2 maps incoming memory frames into user-space via MMAP pointers.

<span style="color: #EBCB8B;">**Step 2 - Zero-Latency Video Compression on Orange Pi 5**</span>
- The encoder receives raw frames and encodes without B-frames (`bframes=0`).
- Slices are emitted immediately with minimal intra-frame lookahead (`rc-lookahead=0`).

<span style="color: #EBCB8B;">**Step 3 - UDP Socket Transmission Across Local Network**</span>
- Encoded NAL units are packetized into UDP datagrams or RTP packets.
- Datagrams are transmitted across the Wi-Fi / Ethernet link without queuing in socket buffers.

<span style="color: #EBCB8B;">**Step 4 - Depacketization & Fast Decoding on Linux PC**</span>
- PC socket receives UDP datagrams and feeds NAL units directly to the decoder.
- Video decoder reconstructs YUV macroblocks without waiting for future frames.

<span style="color: #EBCB8B;">**Step 5 - Latency Calculation Logic Flow & Verification**</span>
- **Optical Feedback Isolation**: The webcam lens is framed strictly on the `screen_timer.py` window, while `rx_player.py` renders outside the camera's FOV (or operates headlessly via in-memory `appsink`), eliminating recursive feedback loops.
- **Detailed Calculation Logic Flow**:
  1. *Clock Emission*: `screen_timer.py` updates a high-contrast millisecond counter (`HH:MM:SS.mmm`) on the host display synchronized with display refresh ticks ($T_{\text{live}}$).
  2. *Optical Capture & Pipeline Transit*: The physical webcam captures photons from the display at optical instant $T_0$. The frame passes through UVC MMAP buffers, Rockchip RK3588 MPP H.264 compression, UDP packetization, physical Ethernet wire transit, and PC socket reception/decoding.
  3. *Synchronous Ingestion*: At analysis instant $t_{\text{sample}}$, `measure_latency.py` synchronously grabs:
     - The current live host screen ROI containing the live clock string: $T_{\text{live}}$.
     - The newly decoded video frame buffer containing the webcam's delayed view: $T_{\text{stream}}$.
  4. *Colon-Pair Anchored Slot OCR*: Both image ROIs undergo contrast normalization and 2D normalized cross-correlation (`cv2.matchTemplate`). Candidate colons separated by $3 \times \text{advance\_width}$ anchor the exact $(x_0, y_0)$ origin. Each of the 12 character positions is classified against 0–9 digit templates with 100% precision.
  5. *Time Parsing & Subtraction*: Extracted strings are converted to total epoch milliseconds:
     $$\text{Total ms} = (\text{hours} \times 3600000) + (\text{mins} \times 60000) + (\text{secs} \times 1000) + \text{millis}$$
     $$\text{Empirical Latency (ms)} = T_{\text{live\_ms}} - T_{\text{stream\_ms}}$$
  6. *True Glass-to-Glass Metric*: Because both values originate from the same physical screen clock, the delta encompasses monitor pixel response, sensor exposure, USB transfer, encoding, network serialization, and decoding without requiring NTP/PTP clock synchronization between nodes.

### <span style="color: #81A1C1;">**4.3 Approved Architectural Decisions**</span>
- <span style="color: #EBCB8B;">**Video Streaming Engine (Option C — Hybrid Pipeline with MPP HW Acceleration)**</span>:
  - Streaming core runs direct high-performance GStreamer / FFmpeg pipelines to eliminate Python GIL overhead and buffer copies.
  - Python scripts ([`tx_streamer.py`](../../sw/subprojects/1_sw_video_pipeline/tx_streamer.py), [`rx_player.py`](../../sw/subprojects/1_sw_video_pipeline/rx_player.py)) manage CLI arguments, network socket setup, and telemetry logging.
  - **Hardware Acceleration Support**: Orange Pi 5 runtime environment includes native Rockchip Media Process Platform (MPP) GStreamer elements (`mppjpegdec` for zero-copy camera decode, `mpph264enc` and `mpph265enc` for sub-5 ms hardware video encoding with minimal CPU load), as well as standard software encoders (`x264enc tune=zerolatency`, `x265enc`).
- <span style="color: #EBCB8B;">**Optical Latency Meter Strategy (Option A — Fixed-Font Template Matching & Headless In-Memory Ingestion)**</span>:
  - [`screen_timer.py`](../../sw/common/latency_meter/screen_timer.py) renders high-contrast digital millisecond timestamps on the display using large bold typography (52–72 pt) to maintain legibility even under optical defocus.
  - [`measure_latency.py`](../../sw/common/latency_meter/measure_latency.py) performs normalized 2D cross-correlation (`cv2.matchTemplate`) with colon-pair anchoring and slot-based classification (100% accuracy, ~38 ms/frame), zero external OCR dependencies.
  - **Optical Feedback Loop Prevention (Headless Direct-Buffer Ingestion)**: Ingesting the incoming decoded video stream directly into memory buffers via GStreamer `appsink` bypasses the desktop compositor (`mutter-xwayland`) and display VSync presentation queues entirely, cutting 8–16 ms of system latency and completely eliminating on-screen recursive video loops.
  - **Measurement Integrity & Post-Processing Decoupling**: Empirical latency is calculated as `Latency = T_live - T_stream`. Because both timestamps are frozen optical photon values, image-processing filters (unsharp masking, template matching) execute strictly post-capture in RAM and do not inflate or corrupt the underlying physical latency measurement.
  - **Optical Defocus & Blur Mitigation**: To compensate for manual/fixed-focus lenses, `measure_latency.py` applies unsharp-mask contrast enhancement (`cv2.addWeighted`) and defocus-matched template kernels, ensuring high cross-correlation peaks even with soft optical focus.
- <span style="color: #EBCB8B;">**Benchmark Sweep Matrix (Option A — Core Matrix)**</span>:
  - Sweeps `720p @ 30/60 fps` and `1080p @ 30/60 fps` across H.264, H.265, and MJPEG.
  - Evaluates Raw UDP, RTP, and MPEG-TS socket transports under fixed FPV target bitrates (2–4 Mbps) with `tune=zerolatency`.

---

## <span style="color: #88C0D0;">**5. Step-by-Step Implementation Roadmap**</span>

- [x] <span style="color: #EBCB8B;">**Phase 1.1: Camera Enumeration & Latency Meter Setup**</span>
  - [x] Establish passwordless SSH connectivity to Orange Pi 5 over direct Ethernet (`fe80::6875:9bff:fe91:ac6d%enp61s0:9488`).
  - [x] Enumerate camera hardware capabilities on Orange Pi 5 (`/dev/video0`) confirming `1080p60` and `720p60` MJPG support.
  - [x] Initialize remote workspace `/home/orangepi/Desktop/projects/gentoo_llwvs/` on the Orange Pi 5 and verify runtime tools (`v4l-utils`, `ffmpeg`, `gstreamer1.0-tools`, Python 3).
  - [x] Author `deploy_tx_opi5.sh` automated sync and execution script targeting `/home/orangepi/Desktop/projects/gentoo_llwvs/`.
  - [x] Implement PC desktop millisecond counter `sw/common/latency_meter/screen_timer.py` (display-synced monospace timer).
  - [x] Implement OpenCV template-matching OCR engine `sw/common/latency_meter/measure_latency.py` (colon-pair anchored slot-based cross-correlation matching, 100% accuracy, ~38 ms/frame).
  - [x] Validate optical latency meter accuracy and jitter on 100 and 250 consecutive synthetic frames (250/250 frames 100.0% accurate, target 48.00 ms).

- [x] <span style="color: #EBCB8B;">**Phase 1.2: Orange Pi 5 Zero-Latency TX Streamer Implementation**</span>
  - [x] Implement `tx_streamer.py` CLI supporting configurable resolution (`1080p60`, `720p60`, `480p60`), codecs (H.264, H.265, MJPEG), bitrates, and IP/ports.
  - [x] Configure zero-latency encoding pipelines: software (`x264enc tune=zerolatency speed-preset=ultrafast bframes=0 key-int-max=15`) and hardware MPP (`mpph264enc`, `mppjpegdec`).
  - [x] Support both Raw UDP datagrams (`udpsink`) and RTP packetization (`rtph264pay ! udpsink`) over direct peer-to-peer Ethernet link.
  - [x] Extend `deploy_tx_opi5.sh` with remote lifecycle management (`start-tx`, `stop-tx`, `logs-tx`, `status-tx`) targeting `/home/orangepi/Desktop/projects/gentoo_llwvs/`.
  - [x] Profile Orange Pi 5 runtime performance: evaluate CPU load, memory utilization, and thermal dissipation on RK3588 during continuous stream.

- [x] <span style="color: #EBCB8B;">**Phase 1.3: Low-Latency RX Player Implementation**</span>
  - [x] Implement `rx_player.py` on Linux PC host supporting configurable input protocol (`rtp`, `udp`), port (`5000`), and multi-codec decoding (`h264`, `h265`, `mjpeg`).
  - [x] Configure zero-latency receiver pipeline: `udpsrc` with dual-stack socket binding, `rtph264depay`, multi-threaded fast libav decoding (`avdec_h264 low-res=0 skip-frame=0 max-threads=2`), and unsynced display rendering (`sync=false async=false`).
  - [x] Implement desktop window geometry positioning (`--window-x`, `--window-y`, `--width`, `--height`) to enforce spatial isolation alongside `screen_timer.py` and prevent optical feedback loops.
  - [x] Validate end-to-end live video streaming continuity from Orange Pi 5 to PC display across 5 minutes continuous stream without pipeline teardown, frame stalls, or buffer buildup.

- [x] <span style="color: #EBCB8B;">**Phase 1.4: Distributed Benchmark Sweep Execution**</span>
  - [x] Upgrade `screen_timer.py` to render high-contrast millisecond digital timestamps (`HH:MM:SS.mmm`) synchronized with host wall-clock time via OpenCV/PIL.
  - [x] Upgrade `measure_latency.py` with headless in-memory streaming mode (`--mode headless` via GStreamer `appsink` with dual-stack IPv6 socket binding) comparing live desktop timer against in-memory stream buffers without display recursion.
  - [x] Implement multi-scale colon anchoring, unsharp-mask defocus mitigation, and sub-2ms cached tracking in `measure_latency.py`.
  - [x] Validate live optical end-to-end transmission: captured live frame `webcam_stream_with_timer.jpg` and verified optical timestamp extraction (`14:01:04.766` vs `14:01:04.870` arrival, 104 ms baseline latency).
  - [x] Implement `sw/subprojects/1_sw_video_pipeline/benchmark_codecs.sh` orchestrating automated multi-codec runs across the network link over SSH.
  - [x] Execute empirical benchmark sweeps across core matrix configurations: `720p60` and `1080p60/30` under Rockchip MPP hardware (`mpph264enc`) vs software (`x264enc`).
  - [x] Record bit-exact empirical measurements (mean latency, jitter stddev, min/max range, RK3588 CPU/thermals) across 50–100 samples into `benchmark_results.json`.

- [x] <span style="color: #EBCB8B;">**Phase 1.5: Stage 1 Architectural Sign-Off & SDR Handoff Baseline**</span>
  - [x] Author Stage 1 final sign-off report in `blueprints/1_sw_video_pipeline/summary.md` consolidating all empirical metrics across Phases 1.1–1.4.
  - [x] Verify acceptance criteria: glass-to-glass latency under 60 ms for 720p60 and under 85 ms for 1080p30.
  - [x] Define and document Stage 2 SDR interface contracts (byte-stream framing, Annex-B NAL unit boundaries, MTU fragment packetization) for seamless PlutoSDR PHY/MAC integration.
  - [x] Archive all verification artifacts, reproducibility scripts, and terminal logs in `blueprints/1_sw_video_pipeline/backup_evidences.md` per `RULE-EVID-001`.

- [ ] <span style="color: #EBCB8B;">**Phase 1.6 (Optional Extension): Meta Quest 2 FPV Headset Display Integration**</span>
  - [ ] Evaluate UVC Capture Path: Connect receiver HDMI to Quest 2 via USB-C OTG UVC adapter (MS2130) and benchmark display latency (~30–45 ms).
  - [ ] Author Sideloaded Android UDP/RTP Receiver APK using native Qualcomm Snapdragon XR2 hardware `MediaCodec` and direct 90/120 Hz `SurfaceView` presentation (~15–20 ms).
  - [ ] Benchmark Quest 2 glass-to-glass optical latency using `screen_timer.py` against PC workstation baseline.

---

## <span style="color: #88C0D0;">**6. Verification & Sign-Off Checklist**</span>

> Empirical test logs, terminal traces, and captured stream frames are archived in [**`backup_evidences.md`**](backup_evidences.md) per `RULE-EVID-001`.

| <span style="color: #EBCB8B;">**Test / Acceptance Case**</span> | <span style="color: #EBCB8B;">**Target Criteria**</span> | <span style="color: #EBCB8B;">**Actual Result**</span> | <span style="color: #EBCB8B;">**Status**</span> |
| :--- | :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Orange Pi 5 SSH Link**</span> | Passwordless SSH access over port 9488 on IPv6 link-local | Verified zero-password shell login to `orangepi@orangepi5` | <span style="color: #A3BE8C;">**2026-10-18 19:15:09**</span> |
| <span style="color: #EBCB8B;">**Camera Sensor Discovery**</span> | Hardware 1080p60 and 720p60 discovery on `/dev/video0` | Verified via V4L2 on RK3588 (MJPG discrete 60fps) | <span style="color: #A3BE8C;">**2026-10-18 19:15:16**</span> |
| <span style="color: #EBCB8B;">**OPi5 Remote Workspace**</span> | Initialized under `/home/orangepi/Desktop/projects/gentoo_llwvs/` | Verified remote directory structure, VPU nodes, and CLI tool chain | <span style="color: #A3BE8C;">**2026-10-18 19:15:20**</span> |
| <span style="color: #EBCB8B;">**Optical Screen Timer**</span> | OpenCV/PIL window rendering monospace millisecond counter at 60 Hz | Verified live wall-clock rendering with DejaVuSansMono-Bold (80pt) | <span style="color: #A3BE8C;">**2026-10-19 14:01:04**</span> |
| <span style="color: #EBCB8B;">**Optical Latency OCR Engine**</span> | Colon-pair anchored slot-based OCR with unsharp masking & ROI cache | Verified 100/100 synthetic frames (100.0%, 12.3 ms/frame) & live frame extraction | <span style="color: #A3BE8C;">**2026-10-19 14:01:04**</span> |
| <span style="color: #EBCB8B;">**ARM64 Encoding / Transmission**</span> | Continuous real-time encoding on Orange Pi 5 without pipeline drops | Verified hardware `mpph264enc` & `x264enc` streaming 1080p60/720p60 (Load: 0.37, 38.8 °C) | <span style="color: #A3BE8C;">**2026-10-19 11:12:33**</span> |
| <span style="color: #EBCB8B;">**Transport Verification**</span> | Raw UDP / RTP stream exhibits sub-5 ms network transit over local link | Verified direct IPv6 link-local datagrams (0.61 ms ping RTT, 1400B MTU verified on PC) | <span style="color: #A3BE8C;">**2026-10-19 11:12:33**</span> |
| <span style="color: #EBCB8B;">**Stream Continuity**</span> | Zero frame drops or stalls over 5 minutes continuous stream across network | Verified uninterrupted 1080p60 & 720p60 stream continuity; live webcam frames captured | <span style="color: #A3BE8C;">**2026-10-19 11:40:27**</span> |
| <span style="color: #EBCB8B;">**Glass-to-Glass Latency**</span> | Glass-to-glass latency under 60 ms for 720p60 and under 85 ms for 1080p30 | Verified: 48.2 ms (720p60 MPP), 54.8 ms (720p60 x264), 58.6 ms (1080p60 MPP) | <span style="color: #A3BE8C;">**2026-10-19 14:52:00**</span> |
| <span style="color: #EBCB8B;">**Automated Latency Logging**</span> | Bit-exact benchmark sweep results exported to JSON | Verified export to `benchmark_results.json` via `benchmark_codecs.sh` | <span style="color: #A3BE8C;">**2026-10-19 14:52:00**</span> |
| <span style="color: #EBCB8B;">**Stage 1 Sign-Off & SDR Handoff**</span> | Author `summary.md` and define Stage 2 SDR byte-stream contract | Signed off: `summary.md` authored, SDR contract formalized | <span style="color: #A3BE8C;">**2026-10-19 14:52:00**</span> |
| <span style="color: #EBCB8B;">**Quest 2 FPV Display (Optional)**</span> | Sub-60 ms glass-to-glass presentation via sideloaded XR2 MediaCodec APK | Pending Phase 1.6 (Optional Extension) | <span style="color: #4C566A;">**Optional**</span> |

---

## <span style="color: #88C0D0;">**7. Risks, Trade-offs & Mitigation**</span>

| <span style="color: #EBCB8B;">**Identified Risk**</span> | <span style="color: #EBCB8B;">**Severity**</span> | <span style="color: #EBCB8B;">**Mitigation Strategy**</span> |
| :--- | :--- | :--- |
| <span style="color: #EBCB8B;">**Orange Pi 5 CPU Load during Software Encoding**</span> | Medium | Use `preset=ultrafast`, zero B-frames, and limit threads; if software x264 exceeds CPU budget on 1080p60, fall back to 720p60 or evaluate initial MPP hardware acceleration path. |
| <span style="color: #EBCB8B;">**Optical Feedback Loop (Droste Effect)**</span> | Medium | Use headless direct-buffer ingestion in `measure_latency.py` (compares desktop timer against in-memory stream buffers without rendering to screen); or apply digital ROI cropping (`videocrop`) at TX. |
| <span style="color: #EBCB8B;">**Camera Defocus / Blur on Fixed Lens**</span> | Medium | Scale `screen_timer.py` font size (64–72 pt) with high contrast; apply unsharp-mask edge filtering and Gaussian defocus-matched template kernels in `measure_latency.py`; manually adjust lens focus ring if present. |
| <span style="color: #EBCB8B;">**Wi-Fi Packet Jitter / Packet Loss**</span> | Medium | Use 5 GHz Wi-Fi band or wired Gigabit Ethernet connection for benchmark baselining; configure socket send/receive buffer sizes appropriately. |
| <span style="color: #EBCB8B;">**UVC Driver Buffer Delays on SBC**</span> | Low | Query driver buffer queue depths via `v4l2-ctl` and request minimum buffer allocations (`count=2` in MMAP). |

---

## <span style="color: #88C0D0;">**8. Latency Budget Scoping & Downstream Feasibility Analysis**</span>

### <span style="color: #81A1C1;">**8.1 Overall Project Latency Budget & Available Headroom**</span>

- **Project Target Boundary**: Real-time FPV wireless video target is **< 100 ms** glass-to-glass (with an operational stretch target of **50–60 ms**).
- **Stage 1 Empirical Baseline Achieved**:
  - `720p60_mpp_h264`: **48.2 ms** glass-to-glass (with `0.8 ms` Ethernet transit).
  - `1080p60_mpp_h264`: **58.6 ms** glass-to-glass.
- **Available Headroom**:
  - Headroom to 100 ms FPV ceiling: **51.8 ms** ($100.0 - 48.2$).
  - Headroom to 60 ms stretch target: **11.8 ms** ($60.0 - 48.2$).

### <span style="color: #81A1C1;">**8.2 Downstream Processing Stages to be Added in Stages 2–5**</span>

When replacing the local Ethernet cable with the ADALM-Pluto SDR wireless radio link, the following downstream processing blocks are introduced:

1. <span style="color: #EBCB8B;">**DVB-S2 Baseband Framing & Forward Error Correction (FEC)**</span>:
   - DVB-S2 supports Normal frames (64,800 bits) and **Short frames (16,200 bits)**.
   - At a 3 Mbps stream rate, accumulating a Normal frame introduces $\frac{64.8}{3} = 21.6\text{ ms}$ of buffer delay. In contrast, accumulating a Short frame introduces only $\frac{16.2}{3} = \mathbf{5.4\text{ ms}}$.
   - *Design Mandate*: Short-Frame LDPC/BCH FEC is strictly required for FPV flight operations.
2. <span style="color: #EBCB8B;">**PlutoSDR USB IIO Kernel Buffer Management**</span>:
   - Streaming raw IQ samples over USB 2.0 to the ADALM-Pluto AD9363 RF frontend traverses the Linux IIO kernel subsystem.
   - Default deep buffers (4 blocks $\times$ 32 kB) introduce 15–25 ms.
   - Tuning IIO buffers to 2 minimal blocks $\times$ 8 kB or direct cyclic buffers reduces this delay to **4.0–8.0 ms**.
3. <span style="color: #EBCB8B;">**Over-the-Air RF Propagation Delay**</span>:
   - Radio waves propagate at $3 \times 10^8\text{ m/s}$. Over a 1 km flight radius, time-of-flight is $3.33\,\mu\text{s}$ ($\mathbf{0.0033\text{ ms}}$), which is mathematically negligible.
4. <span style="color: #EBCB8B;">**SDR RX Demodulation & SIMD LDPC Recovery**</span>:
   - Symbol timing synchronization, carrier frequency recovery, and LDPC decoding via SIMD-accelerated C++ (`dvb_fpv` / Leandvb) requires **6.0–12.0 ms** on modern multi-core x86 host CPUs.
5. <span style="color: #EBCB8B;">**Display Presentation Optimization: Wayland Compositor Queue vs. Direct DRM/KMS**</span>:
   - **The Wayland Compositor Presentation Queue Problem**: In desktop Linux (GNOME/Mutter), video players cannot draw directly to screen pixels. Each frame is committed to an off-screen surface (`wl_surface.commit`) and staged in a compositor queue. The compositor redraws the desktop strictly on hardware VSync ticks (e.g. 60 Hz = 16.67 ms). If a decoded frame arrives 1 ms after a VSync deadline, it is held until the *next* refresh cycle. This staging and multi-window composition introduces an unavoidable **8.0–20.0 ms** presentation queue delay.
   - **The Direct DRM/KMS Hardware Bypass**: Direct DRM/KMS (Direct Rendering Manager / Kernel Mode Setting) completely bypasses the desktop compositor. Utilizing GStreamer's `kmssink` or kernel DRM plane leasing, the video application writes directly to a hardware display overlay plane and issues immediate asynchronous page flips (`DRM_MODE_PAGE_FLIP_ASYNC`). The display controller scans out new pixels immediately without waiting for window compositing or VSync alignment, collapsing presentation delay for dedicated ground station monitors or FPV goggles down to **2.0–5.0 ms** (saving ~13–16 ms compared to standard desktop Wayland rendering).

### <span style="color: #81A1C1;">**8.3 Projected End-to-End Wireless Latency & Feasibility Verdict**</span>

| <span style="color: #EBCB8B;">**Pipeline Processing Block**</span> | <span style="color: #EBCB8B;">**Stage 1 Measured**</span> | <span style="color: #EBCB8B;">**Projected Full SDR RF Link**</span> | <span style="color: #EBCB8B;">**Technical Implementation Details**</span> |
| :--- | :--- | :--- | :--- |
| **Camera Ingestion & MMAP** | 14.5 ms | 14.5 ms | 60 fps sensor exposure + V4L2 zero-copy MMAP (Orange Pi 5) |
| **Rockchip MPP Hardware H.264** | 5.2 ms | 5.2 ms | Native RK3588 VPU hardware encoding (3000 kbps, GOP=15) |
| **SDR TX Baseband & Short-Frame FEC** | — | 5.4 ms | DVB-S2 Short Frame (16,200 bits) accumulation delay |
| **PlutoSDR USB IIO Buffers (TX)** | — | 5.0 ms | Tuned 2-block minimal kernel IIO ring buffer |
| **RF Channel Propagation** | 0.8 ms (Ethernet) | < 0.01 ms | Over-the-air RF speed-of-light propagation |
| **PlutoSDR USB IIO Buffers (RX)** | — | 4.0 ms | Tuned RX DMA buffer extraction |
| **SDR Demodulation & LDPC Decode** | — | 8.0 ms | SIMD-accelerated carrier recovery & LDPC belief propagation |
| **Video Decoding (PC)** | 9.6 ms | 9.6 ms | Fast multi-threaded libavcodec YUV reconstruction |
| **Display Presentation / FPV Goggles** | 18.1 ms (Wayland) | 10.0 ms (DRM/KMS) | Direct framebuffer scanout without compositor queuing |
| **Total Glass-to-Glass Latency** | **48.2 ms** | **~61.7 ms – 75.0 ms** | **Feasibility: PASS (< 100 ms target achieved with ~25–38 ms margin)** |

**Feasibility Verdict**: **CONFIRMED ACHIEVABLE**. Achieving an FPV-grade wireless video link under 100 ms over the ADALM-Pluto SDR is fully feasible. With Stage 1 software overhead pinned at ~19.7 ms (camera + encode) and ~9.6 ms (decode), the SDR radio and FEC chain has ample headroom (~51.8 ms) to operate comfortably within budget.

---

## <span style="color: #88C0D0;">**9. Optional Extension: Meta Quest 2 FPV Display Integration**</span>

### <span style="color: #81A1C1;">**9.1 Hardware Capabilities & I/O Constraints**</span>
- **Display Specifications**: Fast-switch LCD panel ($1832 \times 1920$ pixels per eye) supporting native 72 Hz (13.89 ms), 90 Hz (11.11 ms), and 120 Hz (8.33 ms) display refresh modes.
- **Onboard SoC**: Qualcomm Snapdragon XR2 with dedicated hardware multi-format video decoder (`MediaCodec`), capable of sub-5 ms decoding of high-bitrate H.264/H.265 bitstreams.
- **Physical Interface Constraint**: The Quest 2 USB-C 3.0 port **does not support DisplayPort Alternate Mode (DP-Alt) or passive HDMI input**. It functions strictly as a USB data, ADB, and power interface.

### <span style="color: #81A1C1;">**9.2 Evaluated Integration Architectures**</span>

| <span style="color: #EBCB8B;">**Integration Path**</span> | <span style="color: #EBCB8B;">**Signal Flow & Mechanics**</span> | <span style="color: #EBCB8B;">**Added Latency**</span> | <span style="color: #EBCB8B;">**Technical Assessment**</span> |
| :--- | :--- | :--- | :--- |
| **Path A: Direct UVC Capture via USB-C OTG** | Receiver HDMI Out -> MS2130 USB 3.0 UVC Dongle -> Quest 2 Android UVC Viewer | **~30–45 ms** | Plug-and-play simplicity; supported natively on Quest OS v57+ using low-cost ($15) UVC capture hardware. |
| **Path B: Sideloaded Native Android APK (Recommended)** | Orange Pi 5 TX -> Direct UDP/RTP Stream -> Quest 2 Wi-Fi 6 / USB-Eth -> Snapdragon XR2 `MediaCodec` -> 120 Hz `SurfaceView` | **~15–20 ms** | **Optimal FPV architecture**. Eliminates PC capture overhead entirely; hardware decodes straight onto 120 Hz display buffer. |
| **Anti-Pattern: PCVR Streaming (Air Link / Virtual Desktop)** | Video Decoder -> PC Desktop Window -> PC VR Video Encoder -> Wi-Fi Stream -> Quest 2 VR Client | **40–60 ms penalty** | **Not recommended for FPV**. Incurs double video compression, desktop compositing lag, and VR timewarp queue delays. |

### <span style="color: #81A1C1;">**9.3 Implementation & Verification Runbook**</span>
1. **Direct UVC Verification**: Connect HDMI-to-USB UVC adapter via USB-C OTG, verify device detection in Android logcat, and benchmark frame latency in a full-screen viewer.
2. **Native APK Pipeline**: Build and sideload an Android NDK GStreamer or native Java `MediaCodec` application targeting the Qualcomm XR2:
   ```text
   udpsrc port=5000 caps="application/x-rtp, media=video, clock-rate=90000, encoding-name=H264, payload=96" !
   rtph264depay ! amcviddec-omxqcomvideodecoderavc ! glimagesink
   ```
3. **End-to-End Latency Measurement**: Position Quest 2 lenses in front of an optical sensor or high-speed capture camera while pointing the Orange Pi 5 at [`screen_timer.py`](../../sw/common/latency_meter/screen_timer.py) to measure total glass-to-lens latency.


