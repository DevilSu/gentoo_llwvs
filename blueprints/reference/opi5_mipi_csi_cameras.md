# <span style="color: #88C0D0;">**Orange Pi 5 (`RK3588S`) MIPI-CSI Cameras: Slice-Sync Reality, Options, Wiring & Latency**</span>

### <span style="color: #81A1C1;">**Filename:** `opi5_mipi_csi_cameras.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Category**</span> | Cross-Stage Reference & Hardware Audit (`blueprints/reference/`) |
| <span style="color: #EBCB8B;">**Verified Board / Kernel**</span> | **`Orange Pi 5`** (`RK3588S`, `/proc/device-tree/model`) · `5.10.110-rockchip-rk3588` (`aarch64`) |
| <span style="color: #EBCB8B;">**Camera Ports**</span> | `3×` onboard MIPI CSI ports (`CAM1`, `CAM2`, `CAM3` — `30-pin`, `0.4 mm` `OK-10F030-04`) |
| <span style="color: #EBCB8B;">**Built-In Overlays**</span> | `rk3588-ov13850-c1/c2/c3.dtbo`, `rk3588-ov13855-c1/c2/c3.dtbo` |
| <span style="color: #EBCB8B;">**Pre-Compiled Drivers (`=y`)**</span> | `GC8034`, `IMX415`, `IMX464`, `OS04A10`, `OV13850`, `OV13855`, `OV4689`, `OV5695`, `OV7251` |
| <span style="color: #EBCB8B;">**Pre-Installed ISP IQ Files**</span> | `/etc/iqfiles/`: `imx327`, `imx415`, `imx464`, `os04a10`, `os04a10hk`, `ov13850`, `ov13855`, `ov50c40` |
| <span style="color: #EBCB8B;">**Related Blueprints**</span> | [`sub_20ms_latency_scoping.md`](sub_20ms_latency_scoping.md) · [`5_fpv_latency_optimization/overall.md`](../5_fpv_latency_optimization/overall.md) · [`openipc_vs_gentoo_llwvs.md`](openipc_vs_gentoo_llwvs.md) |
| <span style="color: #EBCB8B;">**Created**</span> | `2026-12-05` |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #EBCB8B;">**Live Hardware Audit & Stage 5 Reference**</span> |

---

## <span style="color: #88C0D0;">**1. Important Clarification: What "Slice-Synced" Actually Means**</span>

> [!IMPORTANT]
> **"Slice-synced" is a *SoC (ISP → VPU) feature*, NOT a special camera chip feature.**
> Every raw MIPI CSI-2 rolling-shutter sensor **already streams pixels line-by-line** continuously as each row is exposed (zero frame buffer inside the camera). What you select the sensor for is **high native frame rate (`60–120+ fps`)**, **4-lane MIPI CSI-2 bandwidth**, **low-light sensitivity**, and **Linux kernel driver + ISP IQ calibration support**.

### <span style="color: #81A1C1;">**1.1 What the Orange Pi 5 (`RK3588S`) Actually Supports in Silicon**</span>

Verified directly in local `mpp_src` (`hal_h264e_vepu580.c:1691, 2382`):
- **Supported today (`VEPU580` low-delay slice output):**
  - `MPP_ENC_SPLIT_BY_CTU` + `MPP_ENC_SPLIT_OUT_LOWDELAY` — emits each compressed H.264/H.265 horizontal slice packet immediately instead of holding the full frame.
  - `VICAP → ISP` **Direct / Online Mode** — skips the initial raw-Bayer DDR frame buffer roundtrip for linear modes.
  - Zero-copy **`DMA-BUF`** (`V4L2_MEMORY_DMABUF` → `mpp_buffer_import()`) — zero CPU pixel copies.
- **Honest RK3588 Linux `V4L2` caveat:** Standard Linux `rkisp` V4L2 still normally fires `VIDIOC_DQBUF` once per **completed** ISP frame (unlike dedicated IP-camera SoCs such as SigmaStar `SSC338Q` or Rockchip `RV1106` that expose true hardware sub-frame line-ring wrapping between ISP and VENC). Therefore, on Orange Pi 5, cutting capture latency from `~25–30 ms` down to **`~8–12 ms`** comes primarily from:
  1. **Eliminating USB UVC + internal webcam MJPEG compression** (plus deleting the `3.20 ms` `MPP_VIDEO_CodingMJPEG` decode inside [`opi5_mpp_ir_enc.c`](../../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c)).
  2. **Picking a native `90–120 fps` sensor** (`1/120 s = 8.3 ms` full-frame readout).

---

## <span style="color: #88C0D0;">**2. How MIPI-CSI Connects to the Orange Pi 5 (Critical Hardware Trap)**</span>

> [!WARNING]
> **Do NOT buy a raw Raspberry Pi camera and expect the ribbon to plug directly into the Orange Pi 5.**
> Standard Raspberry Pi boards use `15-pin` (`1.0 mm`) or `22-pin` (`0.5 mm`) flat FPC flip-latch ribbons with **`3.3 V` I²C logic**. The **Orange Pi 5** uses proprietary **`30-pin`, `0.4 mm` pitch board-to-board snap mezzanine sockets (`OK-10F030-04`, mating male `OK-10GM030-04`)** with **`1.8 V` I²C logic**. *(Visually confirm `CAM1/CAM2/CAM3` on the PCB before ordering.)*

```mermaid
flowchart LR
  subgraph DIRECT ["Path A: Direct Official Module (e.g. OV13850 / OV13855)"]
    DCAM["Official OPi5 Camera PCB<br/>(OV13850 / OV13855)"] -->|"30-pin Directional Flex<br/>(TO CAMERA -> TO MB)<br/>OK-10GM030-04 snap"| OPI_A["Orange Pi 5 CAM1/2/3<br/>30-pin 0.4 mm OK-10F030-04<br/>(1.8V I2C, 4-lane D-PHY)"]
  end

  subgraph ADAPT ["Path B: High-FPS Sony/OV Module (e.g. IMX415 / IMX464 / OV9281)"]
    SCAM["Third-Party Camera PCB<br/>(e.g. Arducam IMX415 B0569)<br/>22-pin 0.5 mm RPi FPC"] -->|"22-pin FPC Ribbon"| BRK["30-pin -> 22-pin Adapter PCB<br/>(e.g. Tachyn Labs OPi5 Adapter)<br/>- Pinout remap (4-lane MIPI)<br/>- 1.8V <-> 3.3V I2C shifter<br/>- Power rail conditioning"]
    BRK -->|"OK-10GM030-04 snap"| OPI_B["Orange Pi 5 CAM1<br/>(4-lane D-PHY -> RKISP30)"]
  end
```

### <span style="color: #81A1C1;">**2.1 Physical Connection & Bring-Up Steps**</span>

1. **Power off** the Orange Pi 5 completely (never hot-plug MIPI CSI).
2. **If using an official 30-pin module:** Check the printed labels on the flex cable — snap **`TO MB`** straight down evenly (gentle click; do not bend the `0.4 mm` pins) onto **`CAM1`**, and **`TO CAMERA`** onto the sensor PCB.
3. **If using a 22-pin RPi-ecosystem module (e.g., Arducam `IMX415`):** Snap the **30-pin → 22-pin level-shifting adapter board** onto `CAM1`, then slide the `22-pin` FPC ribbon into the adapter (gold contacts facing the connector pins) and close the black latch.
4. **Enable the device tree overlay** in `/boot/orangepiEnv.txt` (via `sudo orangepi-config` → `System → Hardware` for `ov13850-c1` / `ov13855-c2`, or add the vendor's `.dtbo` for `imx415`).
5. **Start the ISP 3A daemon (`rkaiq_3A_server`)** and verify the new V4L2 node (typically `/dev/video11` `rkisp_mainpath`) via `v4l2-ctl --list-devices` — capture `NV12` directly via `DMA-BUF` straight into `opi5_mpp_ir_enc`.

---

## <span style="color: #88C0D0;">**3. Recommended MIPI-CSI Cameras for Orange Pi 5**</span>

| <span style="color: #EBCB8B;">**Camera Sensor**</span> | <span style="color: #EBCB8B;">**Example Module / Source**</span> | <span style="color: #EBCB8B;">**Native FPS (FPV Modes)**</span> | <span style="color: #EBCB8B;">**Type**</span> | <span style="color: #EBCB8B;">**On This OPi5 Right Now?**</span> | <span style="color: #EBCB8B;">**Connection Needed**</span> | <span style="color: #EBCB8B;">**Approx. Cost**</span> | <span style="color: #EBCB8B;">**Verdict**</span> |
| :--- | :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Sony `IMX415`** *(8.3 MP Starvis)* | **Arducam `IMX415` (`B0569`)**, Waveshare / InnoMaker `IMX415` *(same sensor used in OpenIPC)* | `4K@60–90`, `1080p@60–90` *(cropped/4-lane)* | Color rolling shutter (low-light) | **Driver `=y` + IQ JSON present** *(needs `.dtbo`)* | **Tachyn Labs OPi5 30→22-pin adapter** *(or AliExpress 30-pin RK3588 `IMX415`)* | \$30–\$45 cam + \$25–\$35 adapter | **Best overall FPV color pick** |
| **OmniVision `OV4689`** *(4 MP)* | AliExpress / Rockchip EVB `OV4689` 4-lane MIPI module | **`1080p@90`**, **`720p@120`** | Color rolling shutter | **Driver `=y` present** *(needs IQ JSON + `.dtbo`)* | 30-pin RK3588 cable or adapter | \$15–\$30 | **Fastest cheap color (`120 fps` `720p`)**, more DTBO/IQ DIY |
| **Sony `IMX464` / `IMX462`** *(4 MP / 2 MP Starvis)* | InnoMaker / Arducam / Waveshare Starvis modules | **`1080p@60–90`** (`IMX464`), up to **`120 fps`** (`IMX462`) | Color ultra-low-light | `IMX464`: **Driver `=y` + IQ JSON present** (`IMX462`: custom driver) | 30→22-pin adapter + `.dtbo` | \$35–\$60 cam + adapter | **Best indoor / night color** |
| **Official `OV13850` / `OV13855`** *(13 MP)* | Official Orange Pi 5 13MP Camera (Amazon / AliExpress) | `~15–30 fps` *(driver-limited)* | Color rolling shutter | **100% plug-and-play** (`=y` + IQ + `.dtbo` ready) | **Direct 30-pin flex included** (zero adapter) | \$15–\$25 | **Easiest test camera**, ⚠️ **slower than current USB `60 fps` webcam** |
| **`OV9281` / `OV7251`** *(1 MP / 0.3 MP)* | Arducam `OV9281` / `OV7251` global shutter | **`120–180+ fps`** | **Monochrome** global shutter | `OV7251`: **Driver `=y`** (`OV9281`: custom kernel build) | 30→22-pin adapter + `.dtbo` | \$20–\$40 cam + adapter | Robotics / vision only (black & white) |

> [!TIP]
> **Alternative for *true* hardware sub-frame slice-sync without wrestling RK3588 `rkisp` DTBOs:**
> As noted in [`openipc_vs_gentoo_llwvs.md`](openipc_vs_gentoo_llwvs.md), a complete **OpenIPC `SSC338Q + IMX415` IP-cam board costs \$30–\$40** (less than an `IMX415` + OPi5 adapter) and already runs `IMX415` at `90–120 fps` with native MIPI-CSI low-delay `H.265` slices over Ethernet/USB straight into the TX modem.

---

## <span style="color: #88C0D0;">**4. Projected End-to-End Latency: Camera-Only Swap vs. `+ Stage 5 FPGA PHY`**</span>

Swapping **only the USB webcam for a MIPI-CSI camera** removes internal webcam MJPEG compression, USB 2.0 isochronous transfer, and the `3.2 ms` OPi5 MJPEG decode while **keeping the current `915.0 MHz` PlutoSDR DVB-S link (`~51 ms` adder) and `60 Hz` laptop LCD unchanged**. Relative to the verified Stage 3 direct native baseline (**`114.8 ms` p50 `1080p60`** in [`phase_3_1.md`](../3_wireless_rf_link/phase_3_1.md)):

| <span style="color: #EBCB8B;">**Camera on Orange Pi 5**</span> | <span style="color: #EBCB8B;">**Saving vs. Current USB `60 fps`**</span> | <span style="color: #EBCB8B;">**Native Glass-to-Glass** *(60 Hz LCD)*</span> | <span style="color: #EBCB8B;">**To Host PC RAM** *(Not Displayed)*</span> | <span style="color: #EBCB8B;">**Same Cam + Stage 5 FPGA PHY** *(`~3 ms` RF)*</span> |
| :--- | :---: | :---: | :---: | :---: |
| *Current NexiGo USB (`60 fps`)* | *baseline* | *`114.8 ms` (measured)* | *`~96 ms`* | *`~45 ms`* |
| Official OPi5 `OV13850/55` (`30 fps`) | `+5 to +15 ms` *(slower!)* | `~120 – 130 ms` | `~102 – 112 ms` | `~60 – 70 ms` |
| **MIPI-CSI `60 fps`** (`IMX415` / `IMX464`) | **`-10 to -14 ms`** | **`~101 – 105 ms`** | **`~83 – 87 ms`** | **`~33 – 38 ms`** |
| **MIPI-CSI `90 fps`** (`IMX415` / `OV4689`) | **`-19 to -23 ms`** | **`~92 – 96 ms`** | **`~74 – 78 ms`** | **`~27 – 32 ms`** *(240 Hz OLED: `~20 ms`)* |
| **MIPI-CSI `120 fps`** (`OV4689` `720p` / `IMX462`) | **`-23 to -28 ms`** | **`~87 – 92 ms`** | **`~69 – 74 ms`** | **`~24 – 30 ms`** *(240 Hz OLED: `~16–22 ms`)* |

> [!NOTE]
> **Why the official `30 fps` `OV13850/55` is slower:** Even though it eliminates USB UVC, dropping from `60 fps` → `30 fps` adds `+16.7 ms` of sensor readout period (`33.3 ms` vs `16.7 ms`) and doubles per-frame RF serialization size (matching our Stage 2 empirical result where `1080p30` at `166.6 ms` ran **`~31 ms` slower** than `1080p60` at `135.5 ms`).

**Takeaway:** A **`120 fps` MIPI-CSI** sensor alone pushes the current `915 MHz` DVB-S link below `100 ms` (**`114.8 ms → ~87–92 ms`**, or `~69–74 ms` in host PC RAM), **but the `~51 ms` host-side PlutoSDR USB 2.0 / DVB-S stack still dominates** until the Zynq-7010 FPGA PHY offload in Stage 5 (full Regime A/B/C analysis in [`sub_20ms_latency_scoping.md`](sub_20ms_latency_scoping.md)).

---

## <span style="color: #88C0D0;">**5. Practical Buying Recommendation**</span>

- **Defer MIPI-CSI purchase until Stage 5:** Keep the `60 fps` NexiGo USB webcam through Stage 3 (`Step 3.1.3` Opus audio + `Step 3.1.4` battery walk-around + FEC sweep) and Stage 4 (`systemd` headless TX appliance). Once Zynq-7010 FPGA offload cuts RF latency from `~51 ms → ~3 ms`, add **`IMX415` + Tachyn Labs 30→22-pin adapter** (or **`OV4689` / `IMX464`** at `90–120 fps`).
- **Avoid `OV13850/55` for latency work:** Its driver-limited `30 fps` cap makes glass-to-glass latency *worse* (`~120–130 ms`) than the current `60 fps` NexiGo webcam (`114.8 ms`).
- **Visual socket check before ordering:** Inspect `CAM1` on the Orange Pi 5 PCB to confirm the `30-pin` snap mezzanine socket (`OK-10F030-04`, ~`8 mm` long with no flip latch) and record the exact PCB silkscreen revision (e.g., `Orange Pi 5 v1.2`).
