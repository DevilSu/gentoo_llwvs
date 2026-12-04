# <span style="color: #88C0D0;">**Stage 5 Overall Architecture & Plan: Sub-80 ms FPV Latency Optimization (`5_fpv_latency_optimization`)**</span>

### <span style="color: #81A1C1;">**Filename:** `overall.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `5_fpv_latency_optimization` (Stage 5 of 5) |
| <span style="color: #EBCB8B;">**Empirical Starting Point**</span> | Stage 2 certified `0`-drop **`1080p60`**: **`138.54 ms`** Chrome optical / **`~110.0 ms`** native display / **`~91.6 ms`** webcam-to-RAM (**`+51.4 ms`** SDR RF adder) |
| <span style="color: #EBCB8B;">**Target**</span> | **`< 80 ms`** true `1080p60` glass-to-glass (`~55 ms` stretch target) |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #EBCB8B;">**Planned (Post-Stage 3/4)**</span> |

---

## <span style="color: #88C0D0;">**1. Why Software-Only Tuning Stopped at `110 ms` Native / `138.5 ms` Chrome**</span>

Phase 2.3 ([`2_wired_pluto_loopback/phase_2_3.md`](../2_wired_pluto_loopback/phase_2_3.md)) already completed two classic Stage 5 software wins ahead of schedule — **native `VEPU580` hardware Rolling Intra-Refresh (GDR)** (`0` periodic IDRs) and **zero-copy V4L2 → MPP MJPEG → H.264 + exact-PES C AU extraction** — cutting latency by **`-184.9 ms` (`-57.2%`)** from `323.4 ms` down to **`138.5 ms` raw (`~110.0 ms` native direct display, `~91.6 ms` received in host RAM)**.

Every remaining millisecond above `< 80 ms` lives in four **physical hardware / waveform boundaries**, verified empirically in Stage 2:

$$
L_{\text{native,1080p60}} = \underbrace{58.6\text{ ms}}_{\text{Stage 1 Eth base (UVC + MPP + dec + LCD)}} + \underbrace{26.6\text{ ms}}_{\text{Pluto TX USB2 ring}} + \underbrace{10.2\text{ ms}}_{\text{DVB-S }I=12\text{ RS}} + \underbrace{14.6\text{ ms}}_{\text{tx\_ll + wire + RX blk}} = 110.0\text{ ms}
$$

---

## <span style="color: #88C0D0;">**2. Engineering Levers to Break `< 80 ms` (Projected `~55 ms`)**</span>

| Priority | Hardware / PHY Upgrade | Eliminated Bottleneck | Expected Saving (`ms`) | Projected Native Glass-to-Glass (`ms`) |
| :---: | :--- | :--- | :---: | :---: |
| **Baseline** | Stage 2 certified `0`-drop `1080p60` (`tx_k=6`, DVB-S) | — | `0` | **`~110.0 ms`** *(Chrome: `138.5 ms`)* |
| **1** | **Zynq-7010 FPGA TX/RX Modulator Offload** *(or USB 3.0 / Gigabit SDR)* | Send `3.2 Mbps` compressed bits over USB instead of `128 Mbps` raw IQ — eliminates `6 x 16,384` `iiiod` TX ring + `64 KB` pipe | **`-22 to -26 ms`** | **`~84 – 88 ms`** |
| **2** | **Interleaver-Free Short-Block FEC & Higher RF BW** *(custom QPSK/OFDM or DVB-S2 short-frame / WFB-ng)* | Eliminates mandatory DVB-S `I=12` RS convolutional interleaver (`10.2 ms`) + shrinks `8.9 ms` frame wire time at `>= 8–10 Mbps` | **`-14 to -18 ms`** | **`~66 – 74 ms`** |
| **3** | **MIPI-CSI Direct Camera (`OV5647` / `IMX415`, `60–120 fps`)** | Bypasses USB UVC webcam internal JPEG encode + USB isochronous buffering (`~15 ms`); `120 fps` cuts readout from `16.7 -> 8.3 ms` | **`-12 to -20 ms`** | **`~48 – 60 ms`** |
| **4** | **Slice-Level Streaming (`intra-refresh` slices) + Linux KMS/DRM Direct Display** | Starts RF transmission on the first macroblock slice (`< 3 ms`) before full frame finishes; bypasses Wayland/Chrome compositor (`-10 to -29 ms`) | **`-6 to -12 ms`** | **`~40 – 54 ms`** |

> [!TIP]
> **Note on Frame Rate (`60 fps` vs `30 fps` vs `120 fps`)**: Stage 2 proved `30 fps` is **`~31 ms` slower** than `60 fps` (`166.6 ms` vs `135.5 ms`) because of slower sensor readout (`33.3 ms` vs `16.7 ms`) and `2x` larger individual frames (`18.8 ms` vs `8.9 ms` wire time). Because the NexiGo webcam hardware caps at `60.0 fps` across all resolutions, moving to **`120 fps`** requires a MIPI-CSI or high-speed global-shutter sensor in Stage 5.

---

## <span style="color: #88C0D0;">**3. Planned Verification Milestones**</span>

- [ ] **Step 5.1**: Native `DISPLAY=:0` / KMS-DRM direct host player (`0`-compositor verification, confirming `~110 ms` baseline without Chrome's `28.8 ms` swap chain).
- [ ] **Step 5.2**: Zynq-7010 PL QPSK/RRC TX prototype inside PlutoSDR (or high-rate packet radio A/B) eliminating host raw-IQ USB 2.0 `iiiod` ring buffering.
- [ ] **Step 5.3**: Interleaver-free short-block FEC (`< 3 ms` FEC latency) + raw NALU/RTP framing (bypassing MPEG-TS overhead).
- [ ] **Step 5.4**: MIPI-CSI sensor integration (`60–120 fps`) + slice-parallel encode/decode sign-off (`< 80 ms` gate, `100`-frame optical verification).
