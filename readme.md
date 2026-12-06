# gentoo_llwvs

**Project Gentoo LLWVS** (Low Latency Wireless Video Stream) is an open-source hardware/software co-design platform engineered for ultra-low latency 1080p video streaming over SDR (Software Defined Radio) RF channels.

Targeting an **Orange Pi 5** (Rockchip RK3588 SoC with hardware VPU) paired with an **ADALM-Pluto SDR** for **transmission (TX)**, and a **Linux PC host workstation** paired with a dedicated **ADALM-Pluto SDR** for **reception (RX)**, Gentoo LLWVS systematically compresses the traditional broadcast DATV latency envelope (typically 800 ms to 2500 ms) down to real-time FPV response times (targeting 40 ms to 100 ms glass-to-glass).

---

## 1. Repository Structure

In accordance with `RULE-REPO-001`, the repository enforces a modular, decoupled **Subproject-Driven Tripartite Architecture** separating specifications, hardware definitions, and software test suites across mirrored milestone subprojects:

```text
gentoo_llwvs/
├── readme.md                                       # Master repository guide, roadmap & status dashboard
├── .gitignore                                      # Build, log, and capture recording ignore rules
│
├── blueprints/                                     # Architectural blueprints & engineering specifications
│   ├── diary.md                                    # Append-only immutable daily engineering journal
│   ├── reference/                                  # Cross-stage architecture studies & scoping docs
│   │   ├── openipc_vs_gentoo_llwvs.md              # OpenIPC FPV vs. Gentoo LLWVS BOM & pipeline comparison
│   │   ├── opi5_mipi_csi_cameras.md                # OPi5 OK-10F030-04 CSI options, slice-sync & latency table
│   │   ├── sub_20ms_latency_scoping.md             # Regime A/B/C sub-20 ms glass-to-glass feasibility study
│   │   └── telepresence_scoping.md                 # Audio (Opus), Meta Quest 2 (Wi-Fi/USB-C) & gimbal scoping
│   ├── 1_sw_video_pipeline/                        # Stage 1: Software capture, encode & latency harness
│   │   ├── overall.md                              # Master cross-phase architecture blueprint
│   │   ├── phase_1.md                              # Detailed execution blueprint for Stage 1
│   │   └── summary.md                              # Post-execution verified benchmark report
│   ├── 2_wired_pluto_loopback/                     # Stage 2: Dual PlutoSDR wired loopback baseline
│   ├── 3_wireless_rf_link/                         # Stage 3: Wireless over-the-air link & FEC tuning
│   ├── 4_orangepi5_mpp_tx/                         # Stage 4: Orange Pi 5 RK3588 hardware VPU migration
│   └── 5_fpv_latency_optimization/                 # Stage 5: Aggressive FPV latency optimization
│
├── hw/                                             # Hardware definitions, carrier pinouts, RF configs
│   ├── common/                                     # Shared board profiles & RF parameters
│   │   ├── board_files/                            # Orange Pi 5 & PlutoSDR power/pinout specs
│   │   └── rf_configs/                             # Attenuators, antenna charts & channel allocations
│   └── subprojects/                                # Subproject hardware modules
│       ├── 1_sw_video_pipeline/                    # Sensor timing & UVC bandwidth requirements
│       ├── 2_wired_pluto_loopback/                 # GNU Radio flowgraphs (dvbs_tx.grc, dvbs_rx.grc)
│       ├── 3_wireless_rf_link/                     # Antenna gain models & RF band limits
│       ├── 4_orangepi5_mpp_tx/                     # OPi5 carrier thermal profiles & heatsink specs
│       └── 5_fpv_latency_optimization/             # MIPI-CSI daughterboard pinouts & schematics
│
└── sw/                                             # Embedded software, drivers, tests & benchmarks
    ├── common/                                     # Shared testing utilities & protocol wrappers
    │   ├── latency_meter/                          # Millisecond optical/OCR latency harness
    │   │   ├── screen_timer.py                     # High-precision millisecond video counter generator
    │   │   └── measure_latency.py                  # Automated OCR / delta-frame latency analyzer
    │   └── stream_utils/                           # Shared networking helpers
    │       ├── rtp_packetizer.py                   # Lightweight RTP transport wrapper
    │       └── nalu_parser.py                      # H.264/H.265 NAL unit boundary extractor
    └── subprojects/                                # Subproject software packages
        ├── 1_sw_video_pipeline/                    # Stage 1 software pipeline & benchmark scripts
        ├── 2_wired_pluto_loopback/                 # Stage 2 dual Pluto wired loopback test suites
        ├── 3_wireless_rf_link/                     # Stage 3 wireless link monitor & FEC switcher
        ├── 4_orangepi5_mpp_tx/                     # Stage 4 Rockchip MPP hardware encoder & deployer
        └── 5_fpv_latency_optimization/             # Stage 5 intra-refresh slicing & KMS/DRM display
```

---

## 2. Multi-Stage Project Roadmap

```mermaid
graph LR
    classDef done fill:#4C566A,stroke:#A3BE8C,stroke-width:2px,color:#ECEFF4;
    classDef next fill:#88C0D0,stroke:#81A1C1,stroke-width:2px,color:#2E3440;
    classDef future fill:#3B4252,stroke:#D8DEE9,stroke-width:1px,color:#D8DEE9;

    S1["<b>Stage 1: SW Pipeline</b><br/>1_sw_video_pipeline<br/>Verified: 48.2 ms"]:::done -->
    S2["<b>Stage 2: Wired SDR</b><br/>2_wired_pluto_loopback<br/>1080p60: 138.5 ms raw"]:::done -->
    S3["<b>Stage 3: Wireless RF</b><br/>3_wireless_rf_link<br/>OTA Transmission & FEC"]:::next -->
    S4["<b>Stage 4: Orange Pi 5</b><br/>4_orangepi5_mpp_tx<br/>RK3588 Hardware VPU"]:::future -->
    S5["<b>Stage 5: Latency Opt</b><br/>5_fpv_latency_optimization<br/>Sub-100ms FPV Tuning"]:::future
```

### Subproject Breakdown & Current Status

| Stage | Subproject | Description | Status | Primary Blueprint | Verified Benchmark |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **Stage 1** | **`1_sw_video_pipeline`** | Software video capture, zero-latency encoding (H.264/H.265/MJPEG), UDP/RTP transport, zero-buffer playback, and automated millisecond optical latency benchmark harness. | <span style="color: #A3BE8C;">**Complete & Signed Off**</span> | [Plan](blueprints/1_sw_video_pipeline/overall.md) / [Summary](blueprints/1_sw_video_pipeline/summary.md) | **48.2 ms** (720p60 MPP)<br>**58.6 ms** (1080p60 MPP) |
| **Stage 2** | **`2_wired_pluto_loopback`** | Distributed dual-PlutoSDR `915.0 MHz` coaxial RF loopback (`Orange Pi 5 TX -> Linux PC RX`, `0` Wi-Fi video). Zero-copy `V4L2 -> MPP MJPEG -> VEPU580` hardware Rolling Intra-Refresh (GDR) + zero-buffer `leandvbtx_ll` (`CR 7/8`, `3.225 Mbps` TS). | <span style="color: #A3BE8C;">**Complete**</span> *(RF stable; `< 80 ms` gate gap logged)* | [Plan](blueprints/2_wired_pluto_loopback/overall.md) / [Summary](blueprints/2_wired_pluto_loopback/summary.md) | **`138.5 ms`** Chrome / **`~110 ms`** native / **`~91.6 ms`** to RAM<br>(`1080p60`, `0` drops, `VBER=0`, `22.43 dB` MER) |
| **Stage 3** | **`3_wireless_rf_link`** | Wireless over-the-air link transition using tuned `915 MHz` / `2.45 GHz` SMA antennas, `slow_attack` RX AGC, native zero-JPEG window player, live Opus mic audio (`PID 0x42`, native + `:8080`), battery-powered walk-around testing, and FEC sweep (`CR 7/8`, `3/4`, `2/3`, `1/2`). | <span style="color: #88C0D0;">**In Progress (Walk-Around 3.1.4 Next)**</span> | [Plan](blueprints/3_wireless_rf_link/overall.md) / [Phase 3.1](blueprints/3_wireless_rf_link/phase_3_1.md) | **`22.8–25.7 dB`** MER, `VBER=0`<br>**`106.9 ms`** `480p60` (`85.1` min) / **`114.8 ms`** `720p60`/`1080p60`<br>Live `32k` Opus audio: **`+1.0 ms`** p50 delta |
| **Stage 4** | **`4_orangepi5_mpp_tx`** | Autonomous Orange Pi 5 field TX appliance (`systemd` zero-Wi-Fi boot, battery/thermal profiling, `H.265` GDR). *Core zero-copy RK3588 MPP TX already delivered early in Stage 2 (`5.9%` CPU).* | <span style="color: #EBCB8B;">**Planned**</span> *(MPP TX done)* | [Link](blueprints/4_orangepi5_mpp_tx/overall.md) | `5.9%` CPU, `8.21 ms` dec+enc *(Stage 2)* |
| **Stage 5** | **`5_fpv_latency_optimization`** | Breaking the `< 80 ms` physical floor (`~42–48 ms` FPGA w/ current UVC+LCD; `~11–18 ms` stretch): Zynq-7010 FPGA TX/RX offload (`~2–4 ms` RF), interleaver-free short-block FEC, MIPI-CSI `60–120+ fps` ingest, and KMS/DRM display. *HW GDR & zero-browser viewer already done.* | <span style="color: #EBCB8B;">**Planned**</span> | [Link](blueprints/5_fpv_latency_optimization/overall.md) | Pending Stage 5 |

### Cross-Stage Reference & Scoping Studies (`blueprints/reference/`)

| Document | Topic | Scope | Link |
| :--- | :--- | :--- | :--- |
| **`telepresence_scoping.md`** | Webcam Mic Audio (`PID 0x42`), Meta Quest 2 (Wi-Fi & wired USB-C Linux), Head-Tracked Gimbal (`2.4 GHz` ELRS vs. Pluto FDD) | Stage 3–6 scoping | [Link](blueprints/reference/telepresence_scoping.md) |
| **`openipc_vs_gentoo_llwvs.md`** | OpenIPC FPV (`SSC338Q` + `RTL8812EU/AU`) vs. Gentoo LLWVS BOM, hardware pipeline & latency comparison (ASD-STE100) | Stage 3 vs. Stage 5 benchmark | [Link](blueprints/reference/openipc_vs_gentoo_llwvs.md) |
| **`sub_20ms_latency_scoping.md`** | Regime A (SW-only `~72–88 ms`), Regime B (Zynq-7010 FPGA `~42–48 ms`, `~2–4 ms` RF), and Regime C (`10–20 ms` MIPI-CSI + `240 Hz` OLED) | Stage 5 latency ceiling | [Link](blueprints/reference/sub_20ms_latency_scoping.md) |
| **`opi5_mipi_csi_cameras.md`** | Live Orange Pi 5 (`RK3588S`) CSI audit: `OK-10F030-04` `30-pin` wiring trap, slice-sync reality, `IMX415`/`OV4689`/`IMX464` options & latency table | Stage 5 camera selection | [Link](blueprints/reference/opi5_mipi_csi_cameras.md) |

---

## 3. End-to-End Latency Target Budget

```text
+-------------------------------------------------------------------------------------------------------+
|                                  END-TO-END VIDEO LATENCY BUDGET                                      |
|                                                                                                       |
|  [ Camera Sensor ]    [ Video Encoder ]    [ Transport / Mux ]    [ SDR TX Buffers ]                  |
|    1080p @ 60fps        H.264/H.265          RTP/UDP vs TS          Dual Pluto IIO                    |
|    ~16.6 ms             ~5 - 15 ms           ~1 - 5 ms              ~10 - 25 ms                       |
|         │                    │                    │                      │                            |
|         └────────────────────┴──────────┬─────────┴──────────────────────┘                            |
|                                         │                                                             |
|                                         v                                                             |
|                                   [ RF Channel ]                                                      |
|                                 (DVB-S / QPSK PHY)                                                    |
|                                         │                                                             |
|         ┌────────────────────┬──────────┴─────────┬──────────────────────┐                            |
|         │                    │                    │                      │                            |
|  [ SDR RX Buffers ]   [ Demod / FEC ]      [ Video Decoder ]      [ Display Render ]                  |
|    Dedicated Pluto      Symbol Recovery      VAAPI / MPP / NVDEC    DRM/KMS / OpenGL                  |
|    ~5 - 15 ms           ~10 - 20 ms          ~5 - 10 ms             ~5 - 16 ms                        |
|                                                                                                       |
|  Total Target Glass-to-Glass: ~50 ms - 100 ms (FPV Real-Time Feasibility Boundary)                   |
+-------------------------------------------------------------------------------------------------------+
```

---

## 4. Hardware Reference & Lab Configuration

- **Transmitter (TX) SDR**: ADALM-Pluto SDR (Zynq-7010 + AD9363), firmware v0.31+, tuned strictly to carrier frequencies `915 MHz` and `2.4 GHz` (license-free ISM bands in the US).
- **Receiver (RX) SDR**: Dedicated ADALM-Pluto SDR (Zynq-7010 + AD9363) operated in receive mode matching TX carrier frequencies (`915 MHz` / `2.4 GHz`).
- **Transmitter Compute**: Orange Pi 5 (Rockchip RK3588, 8-core CPU, ARM Mali-G610 GPU, 6 TOPS NPU, VPU with hardware H.264/H.265 multi-stream encoding).
- **Receiver Compute**: Linux x86_64 host workstation running Ubuntu 22.04 / 24.04 LTS.
- **Camera Sensors**:
  - Stages 1–4: Standard USB UVC webcam (1080p @ 30/60 fps).
  - Stage 5: Direct MIPI-CSI camera module (`IMX415` / `OV4689` / `IMX464` via `OK-10F030-04` `30-pin` CSI).
- **RF Cabling & Gain Control**: SMA coaxial cable for wired loopback testing, using either pre-stream software TX attenuation (`out_voltage0_hardwaregain = -40 to -60 dB` in `ad9361-phy` before enabling TX DMA) or 30–40 dB physical inline attenuators to prevent RX LNA saturation (`-10 dBm`).

---

## 5. Primary References

- **Reference Architecture**: [LamaBleu/Pluto-DATV-test](https://github.com/LamaBleu/Pluto-DATV-test)
- **Modulation Engine**: [LeanDVB / LeanTRX (PABR Team / F4DAV)](http://www.pabr.org/radio/leantrx/leantrx.en.html)
- **Repository Architecture Standard**: [`dvs_skills/rules/repo_structure.md`](../dvs_skills/rules/repo_structure.md)
