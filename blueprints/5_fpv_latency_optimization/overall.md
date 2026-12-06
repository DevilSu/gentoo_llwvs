# <span style="color: #88C0D0;">**Stage 5 Overall Architecture & Plan: Sub-80 ms FPV Latency Optimization (`5_fpv_latency_optimization`)**</span>

### <span style="color: #81A1C1;">**Filename:** `overall.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `5_fpv_latency_optimization` (Stage 5 of 5) |
| <span style="color: #EBCB8B;">**Empirical Starting Point**</span> | **Stage 3 verified `915.0 MHz` OTA native (`18a87c5`, [`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md)):** **`114.8 ms` p50** (`117.1 ms` mean) `1080p60 @ 1.7M` / **`117.8 ms` p50** (`99.2 ms` min) `720p60 @ 2.6M` (`0` drops, `VBER=0`, **`+51.4 ms`** SDR RF adder; prior Stage 2 coax Chrome: `138.54 ms`) |
| <span style="color: #EBCB8B;">**Target**</span> | **`< 80 ms`** true `1080p60` glass-to-glass (`~42–48 ms` FPGA w/ current UVC + `60 Hz` LCD; **`~11–18 ms`** stretch w/ `120–240 fps` MIPI-CSI + `120–240 Hz` OLED) |
| <span style="color: #EBCB8B;">**Reference Studies**</span> | [`sub_20ms_latency_scoping.md`](../reference/sub_20ms_latency_scoping.md) · [`opi5_mipi_csi_cameras.md`](../reference/opi5_mipi_csi_cameras.md) · [`openipc_vs_gentoo_llwvs.md`](../reference/openipc_vs_gentoo_llwvs.md) |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #EBCB8B;">**Planned (Post-Stage 3/4)**</span> |

---

## <span style="color: #88C0D0;">**1. Why Software-Only Tuning Stopped at `114.8 ms` Native / `138.5 ms` Chrome**</span>

Phase 2.3 ([`2_wired_pluto_loopback/phase_2_3.md`](../2_wired_pluto_loopback/phase_2_3.md)) already completed two classic Stage 5 software wins ahead of schedule — **native `VEPU580` hardware Rolling Intra-Refresh (GDR)** (`0` periodic IDRs) and **zero-copy V4L2 → MPP MJPEG → H.264 + exact-PES C AU extraction** — cutting coax latency by **`-184.9 ms` (`-57.2%`)** from `323.4 ms` down to **`138.5 ms` Chrome**. Stage 3 Step 3.1.2b ([`3_wireless_rf_link/phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md)) then delivered a standalone zero-browser/zero-JPEG GStreamer player ([`run_ota_rx_window.py`](../../sw/subprojects/3_wireless_rf_link/run_ota_rx_window.py)), empirically verifying **`114.8 ms` p50 `1080p60 @ 1.7M`** (`-26.3 ms` vs Chrome's `141.1 ms` OTA) and **`117.8 ms` p50 `720p60 @ 2.6M`** (**`99.2 ms` min**, `~96 ms` to host PC RAM) over `915.0 MHz` stock antennas.

Every remaining millisecond above `< 80 ms` lives in four **physical hardware / waveform boundaries**, verified empirically across Stages 1–3:

$$
L_{\text{native,1080p60}} = \underbrace{58.6\text{ ms}}_{\text{Stage 1 Eth base (UVC + MPP + dec + LCD)}} + \underbrace{26.6\text{ ms}}_{\text{Pluto TX USB2 ring}} + \underbrace{10.2\text{ ms}}_{\text{DVB-S }I=12\text{ RS}} + \underbrace{14.6\text{ ms}}_{\text{tx\_ll + wire + RX blk}} \approx 110.0\text{ ms} \quad (\text{OTA measured: }114.8\text{ ms p50})
$$

---

## <span style="color: #88C0D0;">**2. Three Latency Regimes & Engineering Levers**</span>

### <span style="color: #81A1C1;">**2.1 Regime A / B / C Ceiling Summary**</span>

Full mathematical breakdown and industry comparison (HDZero, OpenIPC, DJI O3) live in [`sub_20ms_latency_scoping.md`](../reference/sub_20ms_latency_scoping.md):

| <span style="color: #EBCB8B;">**Regime**</span> | <span style="color: #EBCB8B;">**Hardware Changes**</span> | <span style="color: #EBCB8B;">**Key PHY / Codec Architecture**</span> | <span style="color: #EBCB8B;">**RF-Only Latency**</span> | <span style="color: #EBCB8B;">**Projected Glass-to-Glass**</span> |
| :---: | :--- | :--- | :---: | :---: |
| **Current Stage 3** | None *(NexiGo `60 fps` UVC + `60 Hz` LCD)* | CPU `leandvb` + USB 2.0 raw IQ + DVB-S `I=12` RS | `~51 ms` | **`114.8 ms`** *(p50 native measured)* |
| **Regime A** *(SW-Only)* | None (\$0) | Custom interleaver-free `16QAM` + `SCHED_FIFO` `tx_k=2..3` + slices + KMS/DRM | `~22–28 ms` | **`~72 – 88 ms`** *(`~58–70 ms` to RAM)* |
| **Regime B** *(FPGA PHY)* | None (\$0 — reprogram onboard Zynq-7010) | Pluto **Zynq-7010 PL** `10–20 MHz` `16QAM`/OFDM; compressed packets over USB 2.0 | **`~2 – 4 ms`** | **`~42 – 48 ms`** *(`~7–9 ms` core)* |
| **Regime C** *(Sub-20 ms FPV)* | `120–240 fps` MIPI-CSI + `120–240 Hz` OLED | Regime B FPGA PHY + slice-pipelined codec *(or line-based DPCM/DCT)* | **`~2 – 4 ms`** | **`~11 – 18 ms`** *(HDZero / analog class)* |

### <span style="color: #81A1C1;">**2.2 Prioritized Engineering Levers**</span>

| <span style="color: #EBCB8B;">**Priority**</span> | <span style="color: #EBCB8B;">**Hardware / PHY Upgrade**</span> | <span style="color: #EBCB8B;">**Eliminated Bottleneck**</span> | <span style="color: #EBCB8B;">**Expected Saving (`ms`)**</span> | <span style="color: #EBCB8B;">**Projected Native Glass-to-Glass (`ms`)**</span> |
| :---: | :--- | :--- | :---: | :---: |
| **Baseline** | Stage 3 verified `0`-drop `915 MHz` OTA `1080p60` (`tx_k=6`, DVB-S) | — | `0` | **`114.8 ms` p50** *(720p60: `117.8 ms`, min `99.2 ms`)* |
| **1** | **Zynq-7010 FPGA TX/RX Modulator Offload** *(or USB 3.0 / Gigabit SDR)* | Send `3–20 Mbps` compressed bits over USB instead of `128 Mbps` raw IQ — eliminates `6 × 16,384` `iiiod` TX ring + `64 KB` pipe | **`-22 to -26 ms`** | **`~88 – 93 ms`** |
| **2** | **Interleaver-Free Short-Block FEC & Wider RF BW** *(`10–20 MHz` `16QAM`/OFDM on Zynq PL)* | Eliminates mandatory DVB-S `I=12` RS convolutional interleaver (`10.2 ms`) + shrinks `5 KB` wire time to `1.33 ms` @ `30 Mbps` | **`-20 to -24 ms`** *(cumulative RF `~2–4 ms`)* | **`~42 – 48 ms`** *(w/ KMS/DRM, same UVC + `60 Hz` LCD)* |
| **3** | **MIPI-CSI Direct Camera (`IMX415` / `OV4689` / `IMX464`, `60–120 fps`)** | Bypasses USB UVC internal MJPEG encode + USB 2.0 transfer + `3.2 ms` OPi5 MJPEG decode; `90–120 fps` cuts readout (`16.7 → 8.3–11.1 ms`) | **`-10 to -28 ms`** *(solo swap: `~87–105 ms`)* | **`~24 – 38 ms`** *(w/ `60 Hz` LCD + FPGA)* |
| **4** | **`VEPU580` Low-Delay Slices + `120–240 Hz` OLED via KMS/DRM** | `MPP_ENC_SPLIT_BY_CTU` + `MPP_ENC_SPLIT_OUT_LOWDELAY` emits slices immediately; bypasses X11/Wayland compositor and `60 Hz` LCD scanout | **`-8 to -16 ms`** | **`~11 – 22 ms`** |

> [!WARNING]
> **Orange Pi 5 (`RK3588S`) MIPI-CSI Hardware & Driver Notes** *(live audit in [`opi5_mipi_csi_cameras.md`](../reference/opi5_mipi_csi_cameras.md))*:
> - **Connector trap:** `CAM1/CAM2/CAM3` use proprietary **`30-pin`, `0.4 mm` pitch snap mezzanine sockets (`OK-10F030-04`, `1.8 V` I²C)** — *not* Raspberry Pi `15/22-pin` FPC (`3.3 V`). High-FPS modules (`Arducam IMX415 B0569`, `IMX464`, `OV9281`) require a `30→22-pin` level-shifting adapter (e.g., **Tachyn Labs OPi5 Camera Adapter**, ~\$25–\$35).
> - **Built-in kernel drivers (`=y`):** `IMX415`, `IMX464`, and `OV4689` are already compiled into kernel `5.10.110-rockchip-rk3588` (`IMX415` & `IMX464` also have `/etc/iqfiles/` JSONs; only `.dtbo` is needed). **Avoid official `OV13850/OV13855` for latency work** — driver-limited to `30 fps` (`~120–130 ms`, *slower* than the current `60 fps` USB webcam!).
> - **RK3588 slice caveat:** `VEPU580` supports low-delay slice output, but standard Linux `rkisp` V4L2 still fires `VIDIOC_DQBUF` per full ISP frame (unlike `SSC338Q`/`RV1106` true hardware line-ring wrapping).

See Section 4 of [`opi5_mipi_csi_cameras.md`](../reference/opi5_mipi_csi_cameras.md) for the full camera-only vs. `+ Stage 5 FPGA` latency table across `30 / 60 / 90 / 120 fps`.

> [!TIP]
> **Note on Frame Rate (`60 fps` vs `30 fps` vs `120 fps`):** Stage 2 proved `30 fps` is **`~31 ms` slower** than `60 fps` (`166.6 ms` vs `135.5 ms`) because of slower sensor readout (`33.3 ms` vs `16.7 ms`) and `2×` larger individual frames (`18.8 ms` vs `8.9 ms` wire time). Because the NexiGo webcam caps at `60.0 fps` across all 13 `MJPG` modes, moving to **`90–120+ fps`** requires a MIPI-CSI sensor (or an external OpenIPC `SSC338Q + IMX415` camera board).

---

## <span style="color: #88C0D0;">**3. Planned Verification Milestones**</span>

- [ ] **Step 5.1**: Direct Linux **KMS/DRM (`kmssink`)** `0`-compositor host player — *(standalone X11/Wayland zero-browser player `run_ota_rx_window.py` already verified **`114.8 ms` p50** early in Stage 3 Step 3.1.2b; Step 5.1 cuts the remaining `~6–10 ms` desktop compositor latch)*.
- [ ] **Step 5.2**: Zynq-7010 PL QPSK/`16QAM`/RRC TX+RX prototype inside both PlutoSDRs, replacing `128 Mbps` host raw-IQ USB 2.0 `iiiod` streams with compressed packet bursts (`~2–4 ms` RF link).
- [ ] **Step 5.3**: Interleaver-free short-block FEC (`< 3 ms` FEC latency) + raw NALU/RTP framing (bypassing MPEG-TS & DVB-S `I=12` RS interleaver overhead).
- [ ] **Step 5.4**: MIPI-CSI sensor integration (`IMX415` / `OV4689` / `IMX464` at `60–120 fps` via `OK-10F030-04` adapter) + `VEPU580` slice-parallel encode/decode + optional `120–240 Hz` OLED sign-off (`100`-frame optical verification).
