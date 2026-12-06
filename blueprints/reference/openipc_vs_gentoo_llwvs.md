# <span style="color: #88C0D0;">**OpenIPC FPV vs. Gentoo LLWVS: BOM & Hardware Pipeline Comparison**</span>

### <span style="color: #81A1C1;">**Filename:** `openipc_vs_gentoo_llwvs.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Category**</span> | Cross-Stage Reference & Competitive Benchmark (`blueprints/reference/`) |
| <span style="color: #EBCB8B;">**Writing Standard**</span> | ASD-STE100 Simplified Technical English (active voice, concise technical terms) |
| <span style="color: #EBCB8B;">**Baseline Reference**</span> | Gentoo LLWVS Stage 3 ([`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md), `114.8 ms` native `1080p60` p50) vs. OpenIPC FPV (`SSC338Q` + `RTL8812EU/AU` + `Radxa Zero 3W`) |
| <span style="color: #EBCB8B;">**Related Blueprints**</span> | [`2_wired_pluto_loopback/summary.md`](../2_wired_pluto_loopback/summary.md) · [`5_fpv_latency_optimization/overall.md`](../5_fpv_latency_optimization/overall.md) · [`telepresence_scoping.md`](telepresence_scoping.md) |
| <span style="color: #EBCB8B;">**Created**</span> | `2026-12-05` |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #A3BE8C;">**Archived Reference**</span> |

---

> [!NOTE]
> This document uses **ASD-STE100 Simplified Technical English**. All sentences use active voice and short technical terms. It compares a standard **OpenIPC FPV** build (`SSC338Q` + `RTL8812EU/AU` + `Radxa Zero 3W`) against **Gentoo LLWVS Stage 3** (`NexiGo UVC` + `Orange Pi 5` + `2x ADALM-Pluto SDR` + `Linux PC`).

---

## <span style="color: #88C0D0;">**1. End-to-End Hardware & Signal Flow (`Camera -> TX -> RF -> RX -> Display`)**</span>

```mermaid
flowchart LR
  subgraph OPENIPC ["OpenIPC FPV (Commodity IP-Cam + Wi-Fi ASIC)"]
    O_CAM["Sony IMX415 Sensor<br/>(Raw Bayer, 60-120 fps)"] -->|"MIPI-CSI (Raw Pixels)"| O_SOC["SigmaStar SSC338Q SoC<br/>HW ISP + HW H.265 VPU<br/>ARM CPU: wfb_tx RS FEC"]
    O_SOC -->|"USB 2.0 (~8-20 Mbps)<br/>802.11 Packet Bytes"| O_TXRF["Realtek RTL8812EU ASIC<br/>HW OFDM + LDPC + DAC<br/>5.8 GHz PA (~25-30 dBm)"]
    O_TXRF -.->|"5.8 GHz / 2.4 GHz<br/>Raw 802.11 OFDM"| O_RXRF["Realtek RTL8812AU ASIC<br/>HW ADC + FFT + LDPC<br/>Diversity RX"]
    O_RXRF -->|"USB 2.0 (~8-20 Mbps)<br/>802.11 Packet Bytes"| O_RXSBC["Radxa Zero 3W (RK3566)<br/>ARM CPU: wfb_rx RS FEC<br/>HW VPU: H.265 Decode"]
    O_RXSBC -->|"Micro-HDMI (DRM/KMS)"| O_DISP["FPV Goggles / Monitor<br/>(~25-45 ms Total)"]
  end

  subgraph LLWVS ["Gentoo LLWVS Stage 3 (SBC + Full Software-Defined Radio)"]
    G_CAM["NexiGo UVC Webcam<br/>Internal ISP + MJPEG Enc<br/>(1080p60)"] -->|"USB 2.0/3.0<br/>MJPEG Frames"| G_SOC["Orange Pi 5 (RK3588)<br/>HW MPP: MJPEG->H.264 GDR<br/>ARM CPU: leandvbtx_ll IQ"]
    G_SOC -->|"USB 2.0 (128 Mbps)<br/>4.0 MSps 16-bit I/Q"| G_TXRF["ADALM-Pluto SDR #1<br/>Zynq-7010 DMA + AD9363 DAC<br/>915 MHz TX (0 to +7 dBm)"]
    G_TXRF -.->|"915 MHz / 2.4 GHz<br/>DVB-S QPSK (2.4 MHz BW)"| G_RXRF["ADALM-Pluto SDR #2<br/>AD9363 ADC + Zynq-7010 DMA<br/>slow_attack AGC"]
    G_RXRF -->|"USB 2.0 (128 Mbps)<br/>4.0 MSps 16-bit I/Q"| G_RXPC["Linux x86_64 Host PC<br/>CPU: leandvb Costas/Viterbi/RS<br/>CPU: 4-Thread H.264 Decode"]
    G_RXPC -->|"DisplayPort / HDMI"| G_DISP["PC Monitor<br/>(114.8 ms Native)"]
  end
```

---

## <span style="color: #88C0D0;">**2. Bill of Materials (BOM) Comparison**</span>

Prices show typical single-unit retail costs in USD. Existing monitors and host PCs appear separately at the bottom.

| <span style="color: #EBCB8B;">**Pipeline Stage**</span> | <span style="color: #EBCB8B;">**OpenIPC FPV Part**</span> | <span style="color: #EBCB8B;">**OpenIPC Cost**</span> | <span style="color: #EBCB8B;">**Gentoo LLWVS Part (Stage 3)**</span> | <span style="color: #EBCB8B;">**Gentoo LLWVS Cost**</span> | <span style="color: #EBCB8B;">**Hardware Difference**</span> |
| :--- | :--- | :---: | :--- | :---: | :--- |
| **Camera + TX VPU** | `SSC338Q` + `IMX415` IP-Cam PCB | \$30 – \$40 | NexiGo `1080p60` UVC Webcam + Orange Pi 5 (`RK3588`) | \$30 + \$100 = \$130 | OpenIPC puts sensor, ISP, and VPU on one `38x38 mm` board. LLWVS separates webcam and SBC. |
| **TX Radio** | `RTL8812EU` USB Wi-Fi NIC | \$12 – \$18 | ADALM-Pluto SDR #1 (`Zynq-7010` + `AD9363`) | \$230 *(clone: \$120)* | Wi-Fi ASIC vs. wideband `325 MHz–3.8 GHz` *(unlocked: `70 MHz–6 GHz`)* I/Q transceiver + FPGA. |
| **Antennas & Power** | `5.8 GHz` antennas + `5 V` BEC | \$12 – \$18 | `2x` `915 MHz` SMA antennas + USB-C PD bank | \$30 – \$35 | OpenIPC uses `5.8 GHz` (`+25 dBm` PA). Pluto outputs `<= +7 dBm` without external PA. |
| **RX Radio** | `RTL8812AU` USB Wi-Fi NIC (`1x–2x`) | \$15 – \$30 | ADALM-Pluto SDR #2 (`Zynq-7010` + `AD9363`) | \$230 *(clone: \$120)* | Fixed `802.11` OFDM demodulator ASIC vs. raw I/Q ADC sampler. |
| **RX Compute + Decode** | Radxa Zero 3W (`RK3566`, `1–2 GB`) | \$20 – \$30 | Linux `x86_64` Host PC *(or mini-PC)* | \$0 *(existing)* or \$300+ | Dedicated pocket SBC (`RK3566` VPU) vs. desktop `x86_64` workstation CPU. |
| **Core Kit Total (No Display/PC)** | **Complete TX + RX Kit** | **\$89 – \$136** | **TX + Dual SDR Kit (Excl. PC)** | **\$620 – \$625** *(\$400 w/ clones)* | **OpenIPC costs `~5x–6x` less** because mass-produced ASICs replace SDRs. |
| **Display (Visualize)** | HDMI Monitor or FPV Goggles | \$0 – \$250 | Existing PC Monitor | \$0 – \$150 | Both output digital HDMI/DP video. |

---

## <span style="color: #88C0D0;">**3. Process-by-Process Location Matrix (`What Runs Where`)**</span>

This table traces one video frame from light at the lens to pixels on the screen.

| <span style="color: #EBCB8B;">**Step**</span> | <span style="color: #EBCB8B;">**Process**</span> | <span style="color: #EBCB8B;">**OpenIPC FPV: Hardware & Execution Unit**</span> | <span style="color: #EBCB8B;">**Gentoo LLWVS (Stage 3): Hardware & Execution Unit**</span> | <span style="color: #EBCB8B;">**Latency / Architecture Impact**</span> |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Optical Capture & ISP** | **IMX415 -> SSC338Q HW ISP** over direct `MIPI-CSI` lanes. Zero intermediate compression. | **NexiGo Webcam Internal ISP + MJPEG Encoder** over `USB 2.0`. `RK3588` **HW MPP** decodes `MJPEG -> NV12`. | LLWVS pays `~15 ms` for webcam MJPEG encode and USB UVC transfer. |
| **2** | **Video Encoding** | **SSC338Q Hardware VPU** (`majestic`). Encodes `H.265` / `H.264` slices (`60–120 fps`). | **RK3588 Hardware VPU (`VEPU580`)** ([`opi5_mpp_ir_enc.c`](../../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c)). Encodes `1080p60` `H.264` with GDR intra-refresh (`5.9%` CPU). | Both use dedicated hardware VPUs (`< 9 ms`). Neither uses CPU video encoding. |
| **3** | **Stream Mux & Outer FEC** | **SSC338Q ARM CPU** (`wfb_tx`). Wraps RTP NALUs, encrypts (`ChaCha20`), and computes packet **Reed-Solomon `(k, n)` FEC** (`zfec`). | **RK3588 ARM CPU** (`opi5_mpp_ir_enc` -> `leandvbtx_ll`). Muxes `188 B` MPEG-TS, adds `RS(204,188)` and **`I=12` interleaver**. | OpenIPC uses zero-interleaver short packet blocks. LLWVS DVB-S `I=12` interleaver adds `10.2 ms`. |
| **4** | **TX USB Bus Transfer** | **USB 2.0 carries compressed packets** (`~4–20 Mbps` raw `802.11` frames). | **USB 2.0 carries raw `16-bit` I/Q samples** (`4.0 MSps` = **`128 Mbps`** continuous stream). | **Biggest difference.** LLWVS sends `~40x` more USB bits per net TS bit and requires a `26.6 ms` USB TX ring buffer. |
| **5** | **RF Modulation & Inner FEC (TX)** | **RTL8812EU Silicon ASIC.** Hardware performs `802.11` LDPC/BCC coding, OFDM symbol mapping, and IFFT (`< 1 ms`, `0%` host CPU). | **RK3588 ARM CPU (`leandvbtx_ll`, `32.8%` core).** Software computes convolutional code (`CR 7/8`), QPSK symbols, and RRC filter. Pluto **Zynq-7010** only runs DMA. | OpenIPC offloads PHY DSP to Wi-Fi silicon. LLWVS runs PHY DSP in host C code *(FPGA offload planned in [Stage 5](../5_fpv_latency_optimization/overall.md))*. |
| **6** | **RF DAC & Upconversion** | **RTL8812EU Integrated RF Front-End** (`2.4` / `5.8 GHz` + internal PA `~25 dBm`). | **Pluto #1 AD9363 RFIC** (`325 MHz–3.8 GHz` stock / `70 MHz–6 GHz` unlocked DAC + mixer, `<= +7 dBm` max). | OpenIPC has higher native TX power. LLWVS tunes to sub-GHz **`915 MHz`** and arbitrary `2.4 MHz` narrowband channels. |
| **7** | **RF Downconversion & ADC** | **RTL8812AU Integrated RF Front-End** (`2.4` / `5.8 GHz`, dual-antenna diversity). | **Pluto #2 AD9363 RFIC** (`915 MHz` / `2.4 GHz`, `slow_attack` AGC, `12-bit` ADC -> `16-bit` I/Q). | Pluto streams raw baseband I/Q (`128 Mbps`) over USB 2.0 (`4.1 ms` block DMA). |
| **8** | **RF Demodulation & Inner FEC (RX)** | **RTL8812AU Silicon ASIC.** Hardware performs FFT, channel equalization, and `802.11` LDPC/BCC decode, then sends packets over USB. | **Linux PC `x86_64` CPU (`leandvb`).** Software performs RRC filter, blind Costas loop (`+-250 kHz`), Viterbi, `I=12` de-interleave, and `RS(204,188)`. | OpenIPC RX radio outputs clean bytes. LLWVS RX radio outputs raw I/Q waves for CPU demodulation. |
| **9** | **Packet Demux & Outer FEC** | **RK3566 ARM CPU (`wfb_rx`).** Merges diversity antennas, decrypts, repairs lost packets via `zfec`, and emits RTP `H.265`. | **Linux PC `x86_64` CPU** ([`ts_udp_bridge.c`](../../sw/subprojects/2_wired_pluto_loopback/ts_udp_bridge.c)). Extracts exact-PES `H.264` access units from MPEG-TS. | Both run in lightweight C/C++ userspace (`< 1 ms`). |
| **10** | **Video Decode & Display** | **RK3566 Hardware VPU + KMS/DRM** (`fpvue` / `pixelpilot`). Direct plane scanout to HDMI goggles (`0` desktop compositor). | **Linux PC `x86_64` CPU (`avdec_h264`, 4 threads)** (`3.2 ms`) -> X11/Wayland window (`114.8 ms` p50 native) or Chrome MJPEG (`138.5 ms` coax / `141.5 ms` OTA). | OpenIPC bypasses window managers via direct KMS/DRM (`~25–45 ms` end-to-end). |

---

## <span style="color: #88C0D0;">**4. Summary of Engineering Trade-Offs**</span>

| <span style="color: #EBCB8B;">**Metric**</span> | <span style="color: #EBCB8B;">**OpenIPC FPV**</span> | <span style="color: #EBCB8B;">**Gentoo LLWVS (Stage 3 Current -> Stage 5 Target)**</span> |
| :--- | :--- | :--- |
| **Core Hardware Class** | Fixed-function IP-camera SoC + `802.11` Wi-Fi ASIC | General SBC + FPGA/RFIC Software-Defined Radio |
| **Air-Unit Weight & Power** | `~25–40 g`, `~4–6 W` (fits micro drones) | `~220+ g`, `~10–14 W` (bench / rover / large payload) |
| **Frequency Agility** | Locked to `2.4 GHz` / `5.8 GHz` Wi-Fi bands (`10/20/40 MHz` BW) | Continuous **`325 MHz – 3.8 GHz`** stock / **`70 MHz – 6 GHz`** unlocked (e.g., `915 MHz` ISM, `2.4 MHz` narrowband) |
| **Waveform Customization** | Fixed `802.11a/n/ac` OFDM PHY; custom packet FEC only | **100% programmable PHY** (QPSK, custom constellation, custom FPGA DSP) |
| **Glass-to-Glass Latency** | **`25 – 45 ms`** (`720p120` / `1080p60`) | **`114.8 ms`** p50 (`117.1 ms` mean) native `1080p60` *(Stage 5 FPGA + MIPI-CSI target: **`~50–55 ms`**)* |
