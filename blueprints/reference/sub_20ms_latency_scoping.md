# <span style="color: #88C0D0;">**Scoping Study: Can Gentoo LLWVS Hit `10–20 ms` Latency on the Current Hardware?**</span>

### <span style="color: #81A1C1;">**Filename:** `sub_20ms_latency_scoping.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Category**</span> | Cross-Stage Reference & Scoping Study (`blueprints/reference/`) |
| <span style="color: #EBCB8B;">**Starting Baseline**</span> | Verified Stage 3 `915.0 MHz` OTA (`18a87c5`, [`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md)): **`114.8 ms` p50** (`117.1 ms` mean) native `1080p60` / **`117.8 ms` p50** (`99.2 ms` min) `720p60` |
| <span style="color: #EBCB8B;">**Related Blueprints**</span> | [`5_fpv_latency_optimization/overall.md`](../5_fpv_latency_optimization/overall.md) · [`3_wireless_rf_link/phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md) · [`openipc_vs_gentoo_llwvs.md`](openipc_vs_gentoo_llwvs.md) · [`opi5_mipi_csi_cameras.md`](opi5_mipi_csi_cameras.md) |
| <span style="color: #EBCB8B;">**Created**</span> | `2026-12-05` |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #EBCB8B;">**Scoping & Architecture Reference (Linked from Stage 5)**</span> |

---

> [!CAUTION]
> **Short, Honest Answer — Separate Two Definitions of Latency:**
> - **True Glass-to-Glass (`light at lens → photons on laptop LCD`) on the *exact* current hardware:** **NO — physically impossible (`~36–48 ms` hard hardware wall).** Even if both PlutoSDRs were replaced with an **instant `0.0 ms` teleportation wire**, the `60 fps` USB UVC webcam (`~24–30 ms`) + `60 Hz` laptop LCD (`~12–18 ms`) **already burn `~36–48 ms` by themselves** — matching Stage 1's direct `0.61 ms` Ethernet run (`48.2 ms` `720p60` / `58.6 ms` `1080p60`).
> - **RF + Encode + Decode Core *only* (`first video byte leaving OPi5 → decoded pixels in PC RAM`):** **YES — achievable in `~6–12 ms` (`~2–4 ms` RF alone) using the *exact same* Orange Pi 5 + 2× ADALM-PlutoSDRs**, by moving the PHY modem onto the PlutoSDRs' onboard **Zynq-7010 FPGAs** (eliminating raw I/Q over USB 2.0).
> - **To hit true `10–20 ms` glass-to-glass:** Keep the Orange Pi 5 + 2× PlutoSDRs (with Zynq FPGA firmware) and swap **only the camera (`120–240 fps` MIPI-CSI, see [`opi5_mipi_csi_cameras.md`](opi5_mipi_csi_cameras.md))** and **display (`120–240 Hz` OLED via KMS/DRM)**.

---

## <span style="color: #88C0D0;">**1. Why the Exact Current Hardware Hits a `~36–48 ms` Glass-to-Glass Wall**</span>

Even **OpenIPC FPV** (`SSC338Q` + `RTL8812EU/AU` Wi-Fi ASIC, see [`openipc_vs_gentoo_llwvs.md`](openipc_vs_gentoo_llwvs.md)) typically lands at **`25–45 ms`** — *not* `10–20 ms` — because full-frame `60 fps` video sensors and displays have mandatory `16.67 ms` period quantization:

$$
T_{\text{60Hz}} = \frac{1000\text{ ms}}{60\text{ fps}} = 16.67\text{ ms per frame}
$$

On the current rig, **two components outside the SDR link** exceed `20 ms` combined:

| <span style="color: #EBCB8B;">**Component (Unchanged)**</span> | <span style="color: #EBCB8B;">**Irreducible Delay (`ms`)**</span> | <span style="color: #EBCB8B;">**Physical Reason (Verified Empirically)**</span> |
| :--- | :---: | :--- |
| **NexiGo `60 fps` USB 2.0 UVC Webcam** | **`~24 – 30 ms`** | Hardware caps at **`60.0 fps`** across all 13 `MJPG` modes (live `v4l2-ctl`). Sensor exposes and rolls out 1 full frame (`16.7 ms`), internal black-box ASIC compresses full-frame MJPEG, then transfers `~120 KB` over a USB 2.0 isochronous endpoint *before* V4L2 fires EOF. *(Raw `YUYV` caps at `5 fps` @ `1080p`, `10 fps` @ `720p`, `30 fps` @ `480p`.)* |
| **Host Laptop `60 Hz` LCD Panel** | **`~12 – 18 ms`** | Rolling top-to-bottom scanout takes `16.7 ms` (`8.3 ms` average to screen center) + `3–6 ms` liquid-crystal GtG pixel response + compositor latch (`18.1 ms` measured in Stage 1). |
| **Combined `0.0 ms` Teleporter Floor** | **`~36 – 48 ms`** | Verified directly by Stage 1 over `0.61 ms` Ethernet: **`48.2 ms` (`720p60`) / `58.6 ms` (`1080p60`)**. |

---

## <span style="color: #88C0D0;">**2. Three Tuning Regimes: Exact Tweaks & Millisecond Ceilings**</span>

```mermaid
flowchart LR
  NOW["Current Stage 3 OTA<br/>114.8 ms native<br/>(915 MHz DVB-S, USB2 IQ)"] -->|"Regime A: SW-Only Tweaks<br/>(-27 to -43 ms net, USD 0 HW)"| REGA["Software-Only Floor<br/>~72 - 88 ms native<br/>(~58 - 70 ms to RAM)"]
  REGA -->|"Regime B: Zynq-7010 FPGA PHY<br/>(-30 to -40 ms, USD 0 HW)"| REGB["FPGA Pluto + Same Cam/LCD<br/>~42 - 48 ms native<br/>(RF-only: 2 - 4 ms)"]
  REGB -->|"Regime C: MIPI-CSI 120-240fps<br/>+ 240Hz OLED (~USD 175-410)"| REGC["True FPV Sub-20 ms<br/>~11 - 18 ms glass-to-glass<br/>(HDZero / Analog class)"]
```

### <span style="color: #81A1C1;">**2.1 Regime A — Zero New Hardware, Software-Only Tweaks (No FPGA)**</span>

Keeping host-CPU SDR modulation over USB 2.0 `libiio` on the exact current hardware:

| <span style="color: #EBCB8B;">**Tweak**</span> | <span style="color: #EBCB8B;">**Saving (`ms`)**</span> | <span style="color: #EBCB8B;">**Difficulty**</span> | <span style="color: #EBCB8B;">**Side Effects / Risks**</span> |
| :--- | :---: | :---: | :--- |
| **1. Replace DVB-S with custom interleaver-free packet QPSK/16QAM** | **`-14 to -17 ms`** | High *(custom C++ modem)* | Removes DVB-S `I=12` RS convolutional interleaver (`10.2 ms`) + shrinks `leandvbtx_ll` `p_rspackets=13` (`~6 ms`). Less burst-noise immunity unless short-block LDPC/RS is added. |
| **2. Higher-order modulation (`8PSK` or `16QAM`)** | **`-4 to -7 ms`** | Medium *(with custom modem)* | At indoor `25 dB` MER, `16QAM` doubles spectral efficiency (`3.2 → ~6.5 Mbps` @ `2 MSym/s`), halving `5 KB` frame wire time from `~12 ms → ~5 ms`. Needs `> 15–17 dB` MER (shorter range through walls). |
| **3. `PREEMPT_RT` / `SCHED_FIFO` + shrink `tx_k=6 → 2..3` + `rx_b=8192`** | **`-12 to -16 ms`** | Medium *(needs `sudo` / RT prio)* | Eliminates `tx_k=4/5` EHCI preemption underruns seen in Phase 2.3; trims Pluto #1 TX USB ring from `24.6 ms` → `8.2–12.3 ms`. |
| **4. H.264 multi-slice streaming (`VEPU580` `split:mode = slice`)** | **`-2 to -4 ms`** | Medium | Emits `4–8` slices per frame so slice #0 enters RF before slice #7 finishes encoding. *(Capped because NexiGo UVC still delivers full frames only.)* |
| **5. Direct Linux KMS/DRM display (bypass X11/Wayland)** | **`-6 to -10 ms`** | Low–Medium | Writes decoded plane straight to GPU scanout (`kmssink`), matching OpenIPC's `pixelpilot`. |
| **Net Software-Only Result (`720p60` / `1080p60`)** | **`~-27 to -43 ms` net** *(raw sum `-38 to -54 ms` before overlap)* | **Months of DSP** | **Lands at `~72 – 88 ms` glass-to-glass** (`~58 – 70 ms` to RAM). **Still ~4× above `10–20 ms`.** |

---

### <span style="color: #81A1C1;">**2.2 Regime B — Zero New Hardware, Custom Zynq-7010 FPGA Firmware Inside Both Plutos**</span>

> [!TIP]
> **Hidden capability of ADALM-PlutoSDR:** Inside each PlutoSDR sits an **AD9363 connected directly to a Xilinx Zynq-7010 FPGA over a parallel bus running up to `56–61.44 MSps` (`20 MHz` RF BW stock / `56 MHz` unlocked)**. Currently that FPGA only copies raw I/Q samples to USB 2.0 (`4.0 MSps` = `128 Mbps`).

Moving the modem **into the Zynq-7010 PL** mirrors Realtek's Wi-Fi ASIC role in OpenIPC:
- **USB 2.0 switches from `128 Mbps` raw I/Q → `3–20 Mbps` compressed H.264 packets** (`~40×` less USB traffic — completely deleting the `26.6 ms` TX ring buffer and `4.1 ms` RX block).
- **Widen RF channel to `10–20 MHz` (`16QAM` / OFDM = `25–50 Mbps` net PHY)** (e.g., inside the `2.4 GHz` or `5.8 GHz` unlocked band; `915 MHz` ISM spans `26 MHz` total: `902–928 MHz`).
- A **`5 KB` video frame** crosses a **`30 Mbps` FPGA RF link** in:

$$
t_{\text{wire}} = \frac{5{,}000\text{ B} \times 8}{30 \times 10^6\text{ bit/s}} = 1.33\text{ ms} \quad (\text{or } 0.17\text{ ms per }1/8\text{ slice})
$$

- **RF link latency alone (`OPi5 USB out → PC USB in`):** **`~2 – 4 ms`** *(well inside `10–20 ms`)*.
- **Plus encode (`3 ms`) + decode (`2 ms`):** **`~7 – 9 ms` core pipeline latency**.
- **Total glass-to-glass with *current* NexiGo webcam + `60 Hz` LCD:**

$$
L_{\text{Regime B}} = \underbrace{25\text{ ms}}_{\text{NexiGo UVC}} + \underbrace{3\text{ ms}}_{\text{MPP enc}} + \underbrace{3\text{ ms}}_{\text{Zynq FPGA RF}} + \underbrace{2\text{ ms}}_{\text{PC dec}} + \underbrace{12\text{ ms}}_{\text{60 Hz KMS LCD}} \approx \mathbf{45\text{ ms}}
$$

---

### <span style="color: #81A1C1;">**2.3 Regime C — Minimal Hardware Upgrades for True `10 – 20 ms` Glass-to-Glass**</span>

Keep the **Orange Pi 5** + **2× ADALM-PlutoSDRs (Regime B Zynq FPGA)**, and replace the only two remaining `> 10 ms` components:

1. **Camera (\$25 – \$60, plus adapter if using `22-pin` RPi FPC): Direct MIPI-CSI `120–240 fps` sensor** (e.g., `OV4689`, `IMX462`, `IMX415`, or monochrome `OV9281` plugged into Orange Pi 5's MIPI-CSI connector — **zero USB, zero MJPEG**; see [`opi5_mipi_csi_cameras.md`](opi5_mipi_csi_cameras.md) for the `OK-10F030-04` `30-pin` socket caveat and `rkisp` V4L2 slice limits).
2. **Display (\$150 – \$350): `120–240 Hz` low-persistence OLED / gaming monitor** driven via direct **KMS/DRM** with tear-enabled / beam-raced slice scanout (`240 Hz` = `4.17 ms` frame → `2.1 ms` avg + `0.2 ms` OLED pixel response).
3. **Slice-pipelined Codec (or HDZero-style Line-Based DPCM/DCT inside FPGA):**

$$
L_{\text{Regime C}} = \underbrace{2.5\text{ ms}}_{\text{MIPI-CSI 240fps slice}} + \underbrace{1.5\text{ ms}}_{\text{RK3588 slice enc}} + \underbrace{2.5\text{ ms}}_{\text{Zynq 20MHz FPGA RF}} + \underbrace{1.5\text{ ms}}_{\text{slice dec}} + \underbrace{3.5\text{ ms}}_{\text{240Hz OLED scanout}} \approx \mathbf{11.5\text{ ms}}
$$

*(Alternative radical SDR path: bypass H.264 completely and implement a **line-by-line analog FM or fixed-rate digital DCT/DPCM PHY** inside the Zynq-7010 FPGA — the architecture behind **HDZero** — eliminating frame buffers at both ends for **`~4–12 ms`** end-to-end, at the cost of wider `18–27 MHz` RF bandwidth and graceful sparklies on fade.)*

---

## <span style="color: #88C0D0;">**3. Industry Latency Benchmark Context**</span>

| <span style="color: #EBCB8B;">**System**</span> | <span style="color: #EBCB8B;">**Camera + Display**</span> | <span style="color: #EBCB8B;">**PHY Hardware**</span> | <span style="color: #EBCB8B;">**Coding Strategy**</span> | <span style="color: #EBCB8B;">**Real-World Glass-to-Glass**</span> |
| :--- | :--- | :--- | :--- | :---: |
| **HDZero FPV** *(digital)* | `90–100 fps` MIPI-CSI + `90–100 Hz` OLED | Custom FPGA/ASIC (`27 MHz` BW) | Fixed-rate **line-by-line** (no frame buffer) | **`3 – 14 ms`** *(race champion)* |
| **Analog CVBS FPV** | `60 fps` interlaced + `60–100 Hz` OLED | Analog FM (`~18 MHz` BW) | Raw continuous scanline (zero codec) | **`12 – 22 ms`** |
| **OpenIPC FPV** *(wfb-ng)* | `120 fps` MIPI-CSI + `60–120 Hz` HDMI | `RTL8812EU/AU` Wi-Fi ASIC | Full/slice `H.265` + packet RS FEC | **`25 – 45 ms`** |
| **DJI O3 Air Unit** | `100–120 fps` MIPI-CSI + `100 Hz` OLED | Custom DJI ASIC (`40 MHz` BW) | Low-latency `H.265` + hybrid ARQ/FEC | **`28 – 40 ms`** |
| **Gentoo LLWVS (Current Stage 3)** | `60 fps` **USB UVC** + `60 Hz` LCD | CPU `leandvb` + USB2 raw IQ | `H.264` GDR + DVB-S `I=12` RS | **`114.8 ms`** *(p50 native)* |
| **Gentoo LLWVS (Regime A: SW-only)** | Same `60 fps` UVC + `60 Hz` LCD | CPU custom modem + RT prio | No-interleaver `16QAM` + KMS/DRM | **`~72 – 88 ms`** |
| **Gentoo LLWVS (Regime B: FPGA PHY)** | Same `60 fps` UVC + `60 Hz` LCD | **Pluto Zynq-7010 FPGA** | `20 MHz` `16QAM`/OFDM (`~3 ms` RF) | **`~42 – 48 ms`** *(`~7–9 ms` core)* |
| **Gentoo LLWVS (Regime C: FPGA + CSI + OLED)** | **`240 fps` MIPI-CSI + `240 Hz` OLED** | **Pluto Zynq-7010 FPGA** | **Slice-pipelined** or line-based DPCM | **`~11 – 18 ms`** |

---

## <span style="color: #88C0D0;">**4. Recommended Decision Takeaway**</span>

- **If the target is `10–20 ms` *RF + codec pipeline* (`OPi5 → PC RAM`):** The **current** Orange Pi 5 + 2× PlutoSDRs **can achieve `~7–9 ms`** via custom **Zynq-7010 FPGA modem firmware** (Stage 5).
- **If the target is `10–20 ms` *true glass-to-glass* (`photons → photons`):** Do not spend weeks trying to pull `20 ms` out of a `60 fps` USB UVC webcam and a `60 Hz` laptop LCD — physics enforces a `~36–48 ms` hard floor. Upgrade the camera (`120–240 fps` MIPI-CSI) and display (`120–240 Hz` OLED) *together* with the Zynq FPGA PHY (or `HDZero`-style line streaming).
- **Near-term Stage 3 priority:** Deliver **live Opus webcam mic audio (`Step 3.1.3`)** and validate the **battery walk-around range test (`Step 3.1.4`)** in [`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md) — `~115 ms` native is already responsive for rover/gimbal telepresence — then tackle **Zynq-7010 FPGA TX offload** in [`5_fpv_latency_optimization/overall.md`](../5_fpv_latency_optimization/overall.md) to drop from `114.8 ms → ~45 ms` (and down to `~11–18 ms` with high-FPS MIPI-CSI + high-Hz OLED).
