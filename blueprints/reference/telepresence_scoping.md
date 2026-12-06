# <span style="color: #88C0D0;">**Scoping Study: Wireless Audio, Meta Quest 2 Display & Head-Tracked Gimbal Telepresence**</span>

### <span style="color: #81A1C1;">**Filename:** `telepresence_scoping.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Category**</span> | Cross-Stage Reference & Scoping Study (`blueprints/reference/`) |
| <span style="color: #EBCB8B;">**Baseline Reference**</span> | Verified Stage 3 `915.0 MHz` OTA (`18a87c5`, [`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md)): `4.00 MSps` / `2.00 MSym/s` DVB-S QPSK `CR 7/8` (`3.225 Mbps` net TS), `114.8 ms` native `1080p60` / `117.8 ms` `720p60` (`MER = 24.2–25.7 dB`, `VBER = 0.0`) |
| <span style="color: #EBCB8B;">**Related Blueprints**</span> | [`3_wireless_rf_link/overall.md`](../3_wireless_rf_link/overall.md) · [`5_fpv_latency_optimization/overall.md`](../5_fpv_latency_optimization/overall.md) · [`openipc_vs_gentoo_llwvs.md`](openipc_vs_gentoo_llwvs.md) |
| <span style="color: #EBCB8B;">**Created**</span> | `2026-12-05` |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #EBCB8B;">**Scoping & Architecture Alignment (Active Reference)**</span> |

---

> [!TIP]
> **Short Verdict: Yes to all three.**
> 1. **Webcam Mic Audio:** **Very easy** (`~24–48 kbps` Opus on MPEG-TS **`PID 0x0042`** — `~2.3–4.7%` of our `3.225 Mbps` pipe, **`< 0.5 ms`** added to video latency). Your NexiGo mic is *already* detected on OPi5 as **`hw:3,0` (`NexiGo HD Webcam USB Audio`)**.
> 2. **Meta Quest 2 Display:** **Very doable** via **WebRTC / WebCodecs (`H.264` passthrough, zero PC re-encode)** into the Quest Browser over `5 GHz` Wi-Fi or wired **`adb reverse` USB-C** (`< 0.5 ms` wire lag, zero jitter, continuous charging), or a native OpenXR APK.
> 3. **Head-Tracked Gimbal Return Link:** **Very doable** (`~5–10 kbps` yaw/pitch/roll from Quest **WebXR** or OpenXR). **Strongly recommend an off-the-shelf `2.4 GHz` ExpressLRS (ELRS) link (`~3–5 ms`, \$30–\$50) over using PlutoSDR's reverse chain** because Pluto #1 is already at `82%` of its USB 2.0 `iiiod` ceiling (`16.0 / 19.5 MB/s`) on video TX alone.

---

## <span style="color: #88C0D0;">**1. Target Telepresence System Architecture (Recommended Hybrid)**</span>

```mermaid
graph LR
  subgraph MOBILE ["Mobile Rig (Orange Pi 5 + Battery)"]
    CAM["NexiGo Webcam<br/>Video: /dev/video0 (MJPG)<br/>Mic: ALSA hw:3,0"] -->|"V4L2 + ALSA"| MUX["opi5_mpp_ir_enc<br/>Video PID 0x41 (H.264 GDR)<br/>Audio PID 0x42 (Opus 32k)"]
    MUX -->|"MPEG-TS (3.225M)"| MOD["leandvbtx_ll -> Pluto #1 TX<br/>915.0 MHz (16.0 MB/s USB2)"]
    ELRS_RX["2.4 GHz ELRS RX<br/>(CRSF UART, 250-500 Hz)"] -->|"GPIO UART"| GIM["2-Axis / 3-Axis Gimbal<br/>(Servos or STorM32/SimpleBGC)"]
    GIM -.->|"Physically tilts"| CAM
  end

  MOD -.->|"915 MHz Video + Audio<br/>(Unidirectional RF)"| P2["Pluto #2 RX (Host PC)<br/>leandvb -> ts_udp_bridge"]

  subgraph BASE ["Base Station (Linux PC Host)"]
    P2 -->|"H.264 AU + Opus pkt"| SRV["Zero-Reencode Bridge<br/>(MediaMTX / WebRTC + WS)"]
    SRV -->|"Yaw/Pitch/Roll (60-90 Hz)"| ELRS_TX["2.4 GHz ELRS TX Module<br/>(USB-Serial CRSF)"]
  end

  ELRS_TX -.->|"2.4 GHz Head-Track Cmds<br/>(Cross-Band, Zero Jamming)"| ELRS_RX
  SRV -->|"5 GHz Wi-Fi or USB-C adb reverse<br/>WebRTC H.264+Opus"| Q2["Meta Quest 2 Headset<br/>(WebXR Browser or OpenXR APK)"]
  Q2 -->|"WebSocket Quaternion<br/>(12 B @ 72 Hz = 7 kbps)"| SRV
```

---

## <span style="color: #88C0D0;">**2. Webcam Mic Audio Along with Video**</span>

### <span style="color: #81A1C1;">**2.1 Verified Hardware on Orange Pi 5**</span>
Live `arecord -l` on the Orange Pi 5 confirmed the NexiGo microphone is already enumerated on the same USB cable:
- **`card 3: Webcam [NexiGo HD Webcam], device 0: USB Audio`** (`plughw:3,0`).

### <span style="color: #81A1C1;">**2.2 Recommended Architecture: Multiplex Opus on MPEG-TS `PID 0x0042`**</span>
Our custom zero-holdback MPEG-TS muxer in [`opi5_mpp_ir_enc.c`](../../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c) currently emits `PAT (0x0000)`, `PMT (0x0020)`, and `H.264 Video (0x0041)` — with `~0.5–1.4 Mbps` of idle `PID 0x1FFF` null packets between frames. Adding audio requires **no second radio and no waveform changes**:

- **Codec:** **Opus** (`mono`, `16 kHz` or `48 kHz`, **`24–48 kbps`**, **`10 ms` or `5 ms` frames**). Every `10 ms` audio frame at `32 kbps` is only **`40 bytes`** — it fits cleanly inside a **single `188-byte` MPEG-TS packet** (`1` PES packet per audio frame, zero fragmentation).
- **Bandwidth impact:**

$$
\frac{R_{\text{audio,TS}}}{R_{\text{TS,CR7/8}}} = \frac{100\text{ pkt/s} \times 188\text{ B} \times 8}{3.225\text{ Mbps}} = \frac{150.4\text{ kbps}}{3225\text{ kbps}} = 4.66\% \quad (\text{or } 2.33\%\text{ at }20\text{ ms frames})
$$

  *(Packing two `10 ms` Opus frames per TS packet drops wire overhead to **`~75 kbps` = `2.3%`** of the channel, leaving **`> 2.5 Mbps`** for video.)*
- **Latency impact on video:** **`< 0.5 ms`** (`1` extra `188 B` TS packet = `0.47 ms` at `3.225 Mbps`).
- **Audio latency itself:** Same `~51 ms` RF transit + `5–20 ms` Opus frame + `~10–20 ms` ALSA/PulseAudio jitter buffer = **`~75–95 ms`** (slightly faster than video's `~115 ms`, keeping audio and motion tightly synchronized).
- **Fade resilience:** Unlike AAC, Opus frames are **100% independent** with built-in Packet Loss Concealment (PLC) — if an RF fade drops packets, audio recovers on the **very next `10 ms` packet**.
- **Implementation effort:** Small (`~1–2` evenings). Add a lightweight ALSA capture thread + `libopus` (local build if `libopus-dev` is absent, mirroring `mpp_local`) feeding `PID 0x0042` inside `opi5_mpp_ir_enc.c`, and split `PID 0x0042` to a second `AF_UNIX` socket inside [`ts_udp_bridge.c`](../../sw/subprojects/2_wired_pluto_loopback/ts_udp_bridge.c) → `opusdec ! autoaudiosink`.

---

## <span style="color: #88C0D0;">**3. Displaying on a Meta Quest 2 Headset**</span>

Quest 2 supports `72 / 90 / 120 Hz` refresh and has a fast **Qualcomm Snapdragon XR2 hardware H.264 decoder (`MediaCodec`)**. The key latency rule is **never re-encode the video on the PC** — forward our existing `H.264` Annex-B Access Units straight from `ts_udp_bridge` into Quest 2's hardware decoder.

### <span style="color: #81A1C1;">**3.1 Wireless & Standalone Display Options**</span>

| <span style="color: #EBCB8B;">**Approach**</span> | <span style="color: #EBCB8B;">**Setup Effort**</span> | <span style="color: #EBCB8B;">**Extra Latency vs Native PC**</span> | <span style="color: #EBCB8B;">**Video Quality**</span> | <span style="color: #EBCB8B;">**Head-Pose Return?**</span> | <span style="color: #EBCB8B;">**Notes**</span> |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **A. PCVR Mirror** (`Virtual Desktop` / `ALVR` viewing [`run_ota_rx_window.py`](../../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py)) | **5 min** *(zero code)* | **`+25 to +45 ms`** *(PC re-encodes)* | Good | Yes *(SteamVR / OpenTrack)* | Easiest Day-1 demo; total `~140–160 ms`. |
| **B. WebRTC + WebXR in Quest Browser** *(Recommended first build)* | **Medium** *(1–2 days, zero APK)* | **`+18 to +35 ms`** *(zero PC video re-encode)* | **Full native `720p60`/`1080p60`** | **Yes** (`navigator.xr` over WebSocket) | Host PC runs **MediaMTX** (or GStreamer `webrtcbin`) forwarding raw `H.264` + `Opus` directly over `5 GHz` Wi-Fi or USB `adb reverse`. |
| **C. Native Quest 2 APK** *(Godot / Unity / C++ OpenXR + `MediaCodec` + UDP RTP)* | **High** *(1–2 weeks)* | **`+8 to +18 ms`** *(lowest possible)* | **Full native + direct swapchain** | **Yes** (`72/90 Hz` OpenXR quaternion) | Best final quality; enables asynchronous head-motion timewarp. |
| **D. Direct Android Pluto on Quest USB-C** *(no PC)* | **Very High** | Same as native | Full native | Yes | Requires NDK-compiled Android `libiio` + ARM64 `leandvb`; drains Quest battery quickly. |

### <span style="color: #81A1C1;">**3.2 Wired USB-C Connection to the Ubuntu Host PC (Eliminating Wi-Fi Jitter)**</span>

> [!NOTE]
> **Hardware reality check:** Meta Quest 2 USB-C does **not** support DisplayPort Alt-Mode (no raw HDMI/DP bypass), so wired mode still delivers compressed packets into Snapdragon `MediaCodec`. Compared to clean `5 GHz` Wi-Fi (`3–10 ms`), USB-C cuts **`~3–10 ms` of average latency** — most remaining headset lag is jitter buffering, decode, and `72/90 Hz` XR compositing. The bigger wins are **zero Wi-Fi spikes/stutter**, **continuous charging**, and **zero `2.4/5 GHz` RF congestion** next to your receiver.

Because Meta's official Quest Link client is **Windows-only**, three wired paths work cleanly on **Ubuntu Linux**:

| <span style="color: #EBCB8B;">**Wired USB-C Path (Linux Host)**</span> | <span style="color: #EBCB8B;">**PC Re-Encode?**</span> | <span style="color: #EBCB8B;">**Added Latency**</span> | <span style="color: #EBCB8B;">**Head-Pose Return?**</span> | <span style="color: #EBCB8B;">**Trade-Offs**</span> |
| :--- | :---: | :---: | :---: | :--- |
| **`adb reverse` USB-C + Browser (WebRTC-TCP / WebCodecs)** *(Recommended wired)* | **No** *(raw `H.264` + `Opus`)* | **`~+12 to +25 ms`** *(APK: `~+8 to +15 ms`)* | **Yes** (`72 Hz` WebXR over same cable) | `< 0.5 ms` USB transport (`adb reverse` forwards TCP); single cable for video + audio + head tracking + power; works over USB 2.0 or 3.0 (`~2.6 Mbps`). |
| **Wired `ALVR` over USB-C (`adb forward`)** | Yes *(NVENC on GTX 1070 Max-Q)* | **`~+18 to +28 ms`** | **Yes** *(SteamVR / OpenXR)* | Zero custom viewer code (mirrors `run_ota_rx_window.py`); saves `~5–12 ms` and stutter vs wireless ALVR. |
| **Meta Quest HDMI Link + \$15 USB-C UVC Capture Card** | Yes *(HDMI → UVC)* | **`~+25 to +35 ms`** | **No** *(video/audio only)* | Plug-and-play into laptop HDMI with zero Linux VR setup, but cannot return Quest head-pose. |

*(For **UDP** low-overhead transport over cable in a native APK, a USB-C-to-Ethernet adapter or Android USB RNDIS tethering also gives `< 0.5 ms` wire latency without TCP head-of-line blocking.)*

### <span style="color: #81A1C1;">**3.3 Critical VR Nuances: GDR (`no-IDR`) & Motion Sickness**</span>
1. **Hardware GDR compatibility with Quest `MediaCodec` / WebRTC:** Our stream emits `SPS/PPS` + `recovery_point` SEI with `0` periodic IDRs. Verify whether Quest Browser's Chromium accepts `recovery_point` SEI directly; if `MediaCodec` demands one initial IDR on session start, trigger a single on-demand IDR upon WebRTC join.
2. **Preventing Motion Sickness at `~130–150 ms` Latency:**
   - **Never** lock a `130 ms`-delayed monocular camera 1:1 across your full VR eyeball FOV (`> 20–30 ms` rotational lag causes nausea).
   - **Floating Curved Virtual Screen (FPV Goggle Style):** Render the `1080p60`/`720p60` feed on a large curved cinema screen (`~60°–80°` FOV) inside a stationary reference cockpit while Quest handles local `90 Hz` head rotation (`< 10 ms`) and the physical gimbal smoothly catches up behind your gaze.
   - **Bonus upgrade (Native OpenXR APK):** Embed the gimbal's actual encoder yaw/pitch angle (`4 bytes` inside an H.264 SEI NAL unit!) in every video frame and orient the virtual screen to match the camera's exact capture pose — asynchronous spatial reprojection.

---

## <span style="color: #88C0D0;">**4. Head-Tracking Gimbal Return Link: PlutoSDR vs. Off-the-Shelf RC**</span>

Head orientation consumes negligible bandwidth — 3 `int16` / float angles (yaw, pitch, roll + sequence + CRC = **`12 bytes/packet`**):

$$
R_{\text{ctrl}} = 100\text{ Hz} \times 12\text{ B} \times 8 = 9.6\text{ kbps} \quad (336\times\text{ smaller than our video link})
$$

### <span style="color: #81A1C1;">**4.1 Side-by-Side Comparison**</span>

| <span style="color: #EBCB8B;">**Dimension**</span> | <span style="color: #EBCB8B;">**Option 1: Same Pair of PlutoSDRs (Full-Duplex FDD)**</span> | <span style="color: #EBCB8B;">**Option 2: Off-the-Shelf `2.4 GHz` ExpressLRS (ELRS)**</span> | <span style="color: #EBCB8B;">**Option 3: `433 MHz` / `2.4 GHz` SiK / LoRa Telemetry**</span> |
| :--- | :--- | :--- | :--- |
| **Extra Hardware Cost** | **\$0** *(unused TX/RX ports)* — plus \$40–\$80 if adding SAW bandpass filters | **\$30 – \$50** *(USB/TTL ELRS TX + EP1/EP2 RX)* | **\$25 – \$60** *(two LoRa / SiK serial radios)* |
| **USB 2.0 Impact on Video** | **SEVERE BLOCKER.** Pluto #1 video TX uses **`16.0 MB/s`** of its **`19.5 MB/s`** USB 2.0 `iiiod` ceiling. Enabling RX at `4.0 MSps` requires **`32.0 MB/s`** — forcing half video rate (`2.0 MSps`) *or* a **Zynq FPGA demodulator** inside Pluto PL. | **ZERO.** Independent hardware UART path (`100%` of Pluto stays dedicated to video). | **ZERO.** Independent hardware UART path. |
| **RF Self-Interference (Desense)** | **Hard.** Same AD9363 die (`~40–50 dB` isolation). Same-band (`915` + `965 MHz`) needs bulky cavity duplexers; **cross-band (`915 MHz` down + `2.45 GHz` up)** + external bandpass filter is mandatory. | **Minimal when cross-band.** Pair **`915 MHz` Pluto video** with **`2.4 GHz` ELRS control** (`1.5 GHz` separation — zero interference). | Easy on **`433 MHz`** or **`2.4 GHz`** (avoid `915 MHz` to stay off Pluto's video band). |
| **Control Latency** | `~20 – 50 ms` *(IIO rings + software FSK/QPSK modem)* | **`~3 – 5 ms`** *(up to `500 Hz` / `1000 Hz` packet rate)* | `~15 – 40 ms` *(typical `50–100 Hz`)* |
| **Range & Link Robustness** | Limited to unamplified `~0–7 dBm` (`~10–50 m` indoors) + custom sync/FEC code | **Multi-kilometer** (`100–250 mW`, FHSS hopping, outranges video link easily) | **1–10+ km** (transparent bidirectional MAVLink serial bridge) |
| **Failsafe & Ecosystem** | Custom framing, CRC, re-lock, and watchdog required | **Battle-tested** (`CRSF` protocol, auto-center failsafe, open-source firmware) | Simple serial; easy bidirectional gimbal encoder telemetry |
| **Engineering Time** | **2–4 weeks** *(cross-band filter + custom modem + FPGA demod)* | **~1 afternoon** *(4 pins to OPi5 GPIO + `60`-line Python `CRSF` parser)* | **~1 afternoon** *(transparent UART bytes both ways)* |
| **Learning / Research Value** | **Very high** for custom full-duplex SDR/FPGA RF engineering | Medium *(industry-standard split used by OpenHD / classic FPV)* | Medium *(ideal for MAVLink telemetry + IMU pose return)* |

> [!WARNING]
> **Pluto #1 Full-Duplex USB 2.0 Bottleneck (Measured in Stage 2):**
>
> $$
> B_{\text{remaining}} = 19.5\text{ MB/s} - 16.0\text{ MB/s} = 3.5\text{ MB/s} \quad (< 16.0\text{ MB/s needed for }4.0\text{ MSps RX})
> $$
>
> Asymmetric AD9363 decimation (`4.0 MSps` TX + `0.5 MSps` RX = `18.0 MB/s`) still crowds USB 2.0 EHCI jitter margins and suffers same-die TX→RX leakage unless the return-link modem runs on Pluto's **Zynq-7010 FPGA** ([`5_fpv_latency_optimization/overall.md`](../5_fpv_latency_optimization/overall.md)).

### <span style="color: #81A1C1;">**4.2 Gimbal Hardware Options for Orange Pi 5**</span>
- **Desk / Indoor Prototype (\$15 – \$40):** **2-axis pan/tilt bracket** driven by digital metal-gear PWM servos (`PCA9685` I²C or OPi5 PWM) or **Feetech `STS3215` serial bus servos** (smooth motion + built-in angle readback).
- **Walking / Rover / Drone (\$80 – \$160):** **2-axis or 3-axis brushless gimbal (`STorM32` / `SimpleBGC`)** over UART/MAVLink with onboard IMU stabilization.

---

## <span style="color: #88C0D0;">**5. Recommended Phased Path**</span>

1. **Add Webcam Mic Audio FIRST ([`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md) Step 3.1.3 — Approved Order):** Low effort, \$0 hardware (`hw:3,0` already present), `32 kbps` Opus on `PID 0x0042`, `< 0.5 ms` video impact, verified on benchtop `915.0 MHz` OTA with `run_ota_rx_window.py`.
2. **Untethered Battery Walk-Around & FEC Sweep ([`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md) Steps 3.1.4–3.1.5):** Validate mobile video **+ audio** range and `CR 3/4 / 2/3 / 1/2` fade margin on `915.0 MHz` using a USB-C PD power bank.
3. **Quest 2 Viewing (Day-1 Test → Zero-Reencode Build):**
   - Quick test: mirror `run_ota_rx_window.py` via wired `ALVR` / Virtual Desktop.
   - Clean build: PC **MediaMTX WebRTC + WebXR page** (or WebCodecs over WebSocket) in Quest 2 Browser (`H.264` + `Opus` passthrough + `72 Hz` head-pose WebSocket) — use **`adb reverse` USB-C** for `< 0.5 ms` jitter-free transport + charging, or unplug for `5 GHz` Wi-Fi.
4. **Head-Tracked Gimbal Control:**
   - Prototype indoors (\$0 extra radio) over existing **Wi-Fi UDP** to validate tracking comfort.
   - Upgrade to Wi-Fi-less **`2.4 GHz` ExpressLRS (`CRSF`, \$30–\$50)** paired with `915 MHz` Pluto video. *(Revisit single-Pluto FDD return link only in Stage 5 if building a Zynq-7010 FPGA modem.)*

---

## <span style="color: #88C0D0;">**6. Open Questions for Alignment**</span>

1. Prioritize **practical telepresence performance** (hybrid `915 MHz` Pluto video/audio + `2.4 GHz` ELRS gimbal control) or a **pure single-radio PlutoSDR research demo** (Stage 5 Zynq FPGA work)?
2. Add **webcam audio (`PID 0x0042`)** before or after the Stage 3 walk-around test?
3. Target **stationary/handheld pan-tilt (\$20 servo rig)** or a **moving vehicle/rover/drone (brushless stabilized gimbal)**?
