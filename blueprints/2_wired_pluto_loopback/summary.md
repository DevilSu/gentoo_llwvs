# <span style="color: #88C0D0;">**Stage 2 Sign-Off Report: Wired PlutoSDR RF Loopback (`2_wired_pluto_loopback`)**</span>

### <span style="color: #81A1C1;">**Filename:** `summary.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `2_wired_pluto_loopback` (Stage 2 of 5) |
| <span style="color: #EBCB8B;">**TX Node**</span> | **Orange Pi 5** (RK3588, `192.168.1.200:9488`, Wi-Fi ctrl only) + **PlutoSDR #1** (`usb:1.3.5`, Serial `1044739a470b00080e001d00b5e37f7045`) + **NexiGo HD Webcam** (`1920x1080 @ 60 fps` MJPG) |
| <span style="color: #EBCB8B;">**RX Node**</span> | **Linux PC Host** (`192.168.1.197` LAN / `100.122.199.31` Tailscale) + **PlutoSDR #2** (`usb:1.2.5`, Serial `10447376de0b0002f8ff0900fafa99f54d`, `192.168.3.1`) |
| <span style="color: #EBCB8B;">**RF Link**</span> | Direct SMA coaxial jumper, **`915.0 MHz`**, `4.00 MSps` / `2.00 MSym/s` **DVB-S QPSK `CR 7/8`** (`3.225 Mbps` net MPEG-TS), `5.00 MHz` BBF, `-30.0 dB` TX atten, `28.0 dB` manual RX gain |
| <span style="color: #EBCB8B;">**Completed**</span> | `2026-12-03` |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #A3BE8C;">**RF & STABILITY COMPLETE**</span> / <span style="color: #EBCB8B;">**`< 80 ms` LATENCY GATE: GAP DOCUMENTED (`138.54 ms` raw / `110.0 ms` direct-display equiv.)**</span> |
| <span style="color: #EBCB8B;">**Master Evidence Log**</span> | [`backup_evidences.md`](backup_evidences.md) (per `RULE-EVID-001`) |

---

## <span style="color: #88C0D0;">**1. Executive Summary**</span>

Stage 2 replaced the direct Ethernet link of Stage 1 (`58.6 ms` `1080p60` MPP) with a real, distributed **`915.0 MHz` dual-PlutoSDR coaxial RF video link** (`Orange Pi 5 TX -> Linux PC RX`) carrying **zero Wi-Fi video bytes** (`2.15–3.05 kbps` SSH/telemetry idle only). Across Phases 2.0 through 2.3, the pipeline evolved from a `720p30` single-Pluto loopback into a **3-binary, zero-GStreamer, zero-Python, zero-copy `1920x1080 @ 60 fps` hardware intra-refresh (GDR) RF transmitter** paired with a zero-calibration blind Costas demodulator (`+-250 kHz` pull-in across independent `40 MHz` TCXOs).

- **Phase 2.3 Optical Latency Reduction**: Single-clock `12-bit` `60 Hz` Gray-code barcode measurements cut raw glass-to-memory latency by **`-184.88 ms` (`-57.2%`)**, from **`323.42 ms`** (`1080p30` Phase 2.2 baseline) down to **`138.54 ms` mean / `138.83 ms` median** (`100/100` valid, `0` outliers, `0` lock drops, `VBER = 0.000000` over `3,600/3,600` frames in `60 s`) — while **doubling framerate to `60.0 fps`** (the NexiGo webcam's hardware ceiling across all 13 `MJPG` modes) and cutting inter-frame jitter (`std_dt`) to **`3.71 ms`** (`worst max_dt = 37.35 ms`). Note `30 fps` (`166.63 ms`) is **`31.1 ms` slower** than `60 fps` (`135.53 ms` on identical `k=4` pipe) due to slower `1/30 s` capture readout (`~17 ms`) and `2x` larger frames (`18.8` vs `8.9 ms` wire time). An aggressive `tx_k=4` configuration reached **`123.16 ms` clean mean (`113.10 ms` min)**, and `4.50 MSps` reached **`107.81–109.08 ms` min**, though with rare EHCI relock drops.
- **Display vs. Non-Display Latency Summary & Honest Gate Verdict**: A same-browser no-SDR zero-copy RTP control measured **`89.86 ms` median (`87.4 ms` net of `2.5 ms` Wi-Fi)** — exposing **`+28.8 ms`** of Chromium `requestAnimationFrame` Wayland swap-chain lag relative to Stage 1's `cv2.imshow` window (`58.6 ms`, `18.1 ms` LCD scanout). Thus our certified `0`-drop `1080p60` link yields:
  - **Glass-to-glass (webcam → 2 Plutos → host PC displayed):** **`138.5 ms`** directly measured via local Chrome display pipeline (**`~110.0 ms`** native direct-window equivalent, `+51.4 ms` exact SDR RF adder over `58.6 ms`).
  - **Webcam → 2 Plutos → host PC RAM (NOT displayed):** **`~91.6 ms`** decoded BGR frame in RAM (**`~88.4 ms`** raw H.264 before `3.2 ms` decode, stripping the `46.9 ms` Chrome + LCD test-clock scanout).
  - Against Stage 2's strict **`< 80 ms`** target ([`overall.md`](overall.md)), the **gate is NOT MET (`+58.54 ms` raw Chrome gap / `+30.0 ms` native direct-display gap)** due to irreducible PlutoSDR USB 2.0 `iiiod` TX ring buffering (`~26.6 ms`) and mandatory DVB-S `I=12` RS interleaving (`10.2 ms`).

---

## <span style="color: #88C0D0;">**2. Final Production Architecture (`1920x1080 @ 60 fps`, `915.0 MHz`)**</span>

```mermaid
graph LR
  subgraph TX_OPI5 ["Orange Pi 5 TX (RK3588 — 3 C Binaries, Zero GStreamer/Python)"]
    CAM["NexiGo UVC Webcam<br/>/dev/video0 (Bus 07 xhci)<br/>1080p60 MJPG, 8 ms shutter"] -->|"V4L2 MMAP (2 bufs)"| ENC["opi5_mpp_ir_enc (Core 5, 5.9% CPU)<br/>Zero-Copy MPP MJPEG -> NV12 DRM<br/>VEPU580 GDR (gop=35, 2 MB rows)<br/>Exact-PES MPEG-TS PID 0x41"]
    ENC -->|"1.7 Mbps H.264 TS"| MOD["leandvbtx_ll (Core 6, 32.8% CPU)<br/>Clamped pipebufs (~8 ms)<br/>Inline whitened PID 0x1FFF --fill"]
    MOD -->|"64 KB atomic pipe<br/>4.00 MSps s16 IQ"| TXIO["pluto_fullduplex_io (Core 7, 11.5% CPU)<br/>-m tx -b 16384 -k 6 (24.6 ms)"]
  end

  TXIO -->|"USB 2.0 (Bus 01 ehci)"| P1["PlutoSDR #1 TX (usb:1.3.5)<br/>915.0 MHz, -30.0 dB atten"]
  P1 -->|"SMA Coax Jumper<br/>2.00 MSym/s QPSK CR 7/8"| P2["PlutoSDR #2 RX (usb:1.2.5)<br/>28.0 dB manual gain, TX muted"]

  subgraph RX_PC ["Linux PC Host RX (Zero Wi-Fi Video)"]
    P2 -->|"USB 3.0 xhci"| RXIO["pluto_fullduplex_io<br/>-m rx -b 16384 -k 12 (empty reserve)"]
    RXIO -->|"128 KB pipe"| DEM["leandvb --buf-factor 2<br/>Blind Costas (+-250 kHz), RRC"]
    DEM -->|"3.225 Mbps TS"| BR["ts_udp_bridge (C)<br/>Exact-PES H.264 AU Demuxer"]
    BR -->|"AF_UNIX SOCK_DGRAM"| DEC["avdec_h264 (4t slice, 0 held)<br/>3.16 ms to BGR RAM -> :8080"]
  end
```

---

## <span style="color: #88C0D0;">**3. Multi-Phase Progression Summary (Phases 2.0 – 2.3)**</span>

| Phase | Configuration | Duration / Frames | Link Quality (`MER` / `VBER` / Drops) | Inter-Frame Jitter | Optical Latency (Mean / `p50`) | Verdict |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Phase 2.0** | PC pure software baseband IQ FIFO (`720p30`) | `180.1 s` | Ideal pipe (`0` drops) | — | — | <span style="color: #A3BE8C;">**PASS**</span> |
| **Phase 2.1** | Single PlutoSDR full-duplex (`2.1 MSps`, `720p30`, OPi5) | `180.0 s` / `5,353` | `22.01 dB` / `0.0` / `0` | — | — | <span style="color: #A3BE8C;">**PASS**</span> |
| **Phase 2.2 (2.2.4)** | Dual Pluto `1080p30` `CR 3/4` (`4.0 MSps`, `tsdemux`) | `180.0 s` / `5,384` | `22.58 dB` / `0.0` / `0` | `std > 35 ms`, `max > 200 ms` | — | <span style="color: #A3BE8C;">**PASS**</span> |
| **Phase 2.2 (2.2.5)** | Dual Pluto `1080p30` `CR 7/8`, C AU bridge, slice dec | `30.0 s` / `864` | `22.57 dB` / `0.0` / `0` | `std 20.9 ms`, `p95 40.7 ms`, `max 189.7 ms` | — | <span style="color: #A3BE8C;">**PASS**</span> |
| **Phase 2.2 (2.2.6)** | Native `VEPU580` HW GDR (`0` periodic IDRs, `max 9.95 KB`) | `30.0 s` / `872` | `22.38 dB` / `0.0` / `0` | `std 7.16 ms`, `p95 44.99 ms`, `max 55.07 ms` | `323.42 / 325.06 ms` *(Run A)* | <span style="color: #A3BE8C;">**PASS**</span> |
| **Phase 2.3 (Run B)** | `1080p30` + `leandvbtx_ll` (`--fill`, no Python pacer), `k=4` | `100` valid | `22.7 dB` / `0.0` / `0` | `std 7.15 ms`, `max 55.62 ms` | `166.63 / 164.25 ms` | <span style="color: #A3BE8C;">**Measured**</span> |
| **Phase 2.3 (Run C)** | `1080p60` (`8 ms` shutter) + GSt pipe + `leandvbtx_ll`, `k=4` | `100` valid | `21.4 dB` / `0.0` / `0` *(1 spike)* | `std 4.66 ms`, `max 42.45 ms` | `135.53 / 136.00 ms` *(clean)* | <span style="color: #A3BE8C;">**Measured**</span> |
| **Phase 2.3 (Run D)** | `1080p60` + **zero-copy V4L2/MPP** + `leandvbtx_ll`, `k=4` | `100` valid | `22.9 dB` / `0.0` / `0` *(2 spikes)* | `std 2.13–3.54 ms`, `max 27.7 ms` | `123.16 / 121.14 ms` *(clean)* | <span style="color: #A3BE8C;">**Measured**</span> |
| **Phase 2.3 (Run E)** | `1080p60` zero-copy @ **`4.50 MSps`** (`3.628 Mbps`), `k=4` | `100` valid | `22.6 dB` / `0.0` / drops `2/20s` | `std 3.6–4.0 ms` | `124.39 / 125.14 ms` *(min `109.1`)* | <span style="color: #EBCB8B;">**Unstable**</span> |
| **Phase 2.3 (Run G — Final)** | **`1080p60` zero-copy + `leandvbtx_ll`, `tx_k=6, p=64K, rx_b=16K, rx_k=12`** | **`60.0 s` / `3,600` + `100/100`** | **`22.43 dB` / `0.0` / `0`** | **`std 3.71 ms`, `p95 22.6 ms`, `max 37.35 ms`** | **`138.54 / 138.83 ms`** *(`110.0 ms` equiv.)* | <span style="color: #EBCB8B;">**RF PASS / Gate GAP**</span> |

---

## <span style="color: #88C0D0;">**4. Key Latency Physics & Why the `< 80 ms` Gate Remains Open**</span>

Comparing the certified `0`-drop `1080p60` RF stream (`138.83 ms` p50) to the identical-target no-SDR zero-copy RTP control (`87.4 ms` net of `2.5 ms` Wi-Fi) yields the exact SDR PHY/transport latency adder:

$$
\Delta_{\text{SDR}} = 138.83\text{ ms} - 87.4\text{ ms} = +51.4\text{ ms}
$$

And the equivalent latency under Stage 1's direct `cv2.imshow` single-buffered display (`58.6 ms` Ethernet baseline) is:

$$
L_{\text{equiv,direct}} = 58.6\text{ ms} + 51.4\text{ ms} = 110.0\text{ ms} \quad (\text{vs } 80.0\text{ ms gate} \Rightarrow +30.0\text{ ms gap})
$$

That **`+51.4 ms`** SDR adder sits right on the closed-form physical floor of host-side DVB-S over USB 2.0 `libiio` (`iiiod`):
1. **PlutoSDR #1 TX USB 2.0 EHCI Ring (`6 x 16,384` @ `4.00 MSps` + `64 KB` atomic pipe)**: **`24.6 + ~2.0 = 26.6 ms`**. Shrinking `-b 8192` hits `iiiod`'s `3.62 MSps` URB cap; shrinking `k <= 5` causes occasional underrun relocks on unprivileged Linux EHCI.
2. **`leandvbtx_ll` DSP Minimum `pipebuf`s** (`p_rspackets = 13` mandatory for `I=12` interleaver, plus minimal packet/symbol queues): **`~8.2–10.2 ms`**.
3. **DVB-S `I=12` Reed-Solomon Convolutional Interleaver** (`17 x 11 x 12 = 2,244 B` TX + RX at `3.50 Mbps` RS rate): **`10.2 ms`** (`5.1 ms` per end).
4. **Per-Frame `1080p60` Wire Serialization** (`~3.5 KB` @ `3.225 Mbps` = `8.9 ms`, overlapped partially with TX buffering).
5. **PlutoSDR #2 RX First-Block DMA (`1 x 16,384` @ `4.00 MSps`)**: **`4.1 ms`** (`rx_k = 12` adds `0.00 ms` latency because `leandvb` drains eagerly at `6x` real-time).

![Phase 2.3 Optical Latency Comparison & Stage Budget Breakdown](../../hw/subprojects/2_wired_pluto_loopback/phase_2_3_latency_comparison.png)

---

## <span style="color: #88C0D0;">**5. Key Engineering Artifacts Built in Stage 2**</span>

| Artifact | Path | Purpose |
| :--- | :--- | :--- |
| **Zero-Copy V4L2 + MPP GDR Encoder** | [`opi5_mpp_ir_enc.c`](../../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c) | Direct `V4L2 (2 bufs) -> MPP MJPEG DEC -> native NV12 DRM -> VEPU580` hardware Rolling Intra-Refresh (`gop=35`, `2` MB rows, `0` periodic IDRs, `5.9%` CPU, `8.21 ms` dec+enc) + exact-PES MPEG-TS muxer. |
| **Zero-Buffer DVB-S TX Patcher** | [`leandvbtx_ll.patch.py`](../../sw/subprojects/2_wired_pluto_loopback/leandvbtx_ll.patch.py) | Clamps `leandvbtx` internal `pipebuf`s (`127.3 -> ~8 ms`), removes identity `decimator`, adds inline `O_NONBLOCK` `xorshift32`-whitened `PID 0x1FFF` `--fill` (replaces `cbr_ts_pacer.py`, saving `137+ ms`). |
| **IIO Half/Full-Duplex IQ Utility** | [`pluto_fullduplex_io.c`](../../sw/subprojects/2_wired_pluto_loopback/pluto_fullduplex_io.c) | Custom low-overhead `libiio` USB streamer with `F_SETPIPE_SZ` control and exact MSps throughput telemetry. |
| **Zero-Latency H.264 AU Bridge** | [`ts_udp_bridge.c`](../../sw/subprojects/2_wired_pluto_loopback/ts_udp_bridge.c) | Zero-GIL C exact-`PES_packet_length` MPEG-TS demuxer flushing H.264 AUs over `AF_UNIX` `SOCK_DGRAM` the instant the final RF TS packet arrives. |
| **Live RX Viewer & Optical Target** | [`rx_phase_2_2_web_viewer.py`](../../sw/subprojects/2_wired_pluto_loopback/rx_phase_2_2_web_viewer.py) | Blind RX controller, `4`-thread slice `avdec_h264`, atomic `/stream.mjpg` preview, `boot_id` auto-reload, remote `/api/scene` switcher, `60 fps` motion ball + `HH:MM:SS.mmm` + `12-bit` Gray barcode. |
| **Single-Clock Optical Meter** | [`measure_phase_2_3_latency.py`](../../sw/subprojects/2_wired_pluto_loopback/measure_phase_2_3_latency.py) | Automated Green/Magenta fiducial finder, `12-bit` Gray-code decoder with fractional shutter interpolation, strict adjacency filter, and annotated visual verification frames. |
| **OPi5 TX Runner** | [`run_phase_2_2_tx_opi5.sh`](../../sw/subprojects/2_wired_pluto_loopback/run_phase_2_2_tx_opi5.sh) | Launches the certified `1080p60` 3-binary TX pipeline pinned to Cortex-A76 cores `5/6/7` (`tx_k=6, tx_pipe=65536, exposure=80` default). |

---

## <span style="color: #88C0D0;">**6. Stage 3 Wireless Handoff & Stage 5 Path to `< 80 ms`**</span>

1. **Stage 3 (`3_wireless_rf_link` — Over-the-Air Antennas)**: Carry the exact certified Stage 2 pipeline (`1080p60` hardware GDR, zero periodic IDRs — recovers automatically from transient RF fades in **`0.57 s`** at `60 fps` with `gop=35`!) straight onto tuned `915 MHz` or `2.4 GHz` antennas, sweeping `CR 1/2`, `2/3`, `3/4`, and `7/8` across distance and multipath while logging `MER`, `VBER`, and lock recovery times.
2. **Stage 5 (`5_fpv_latency_optimization` — Breaking `< 80 ms` at `1080p60`)**:
   - **Zynq-7010 FPGA TX/RX Modulator Offload** (`-26.6 ms`): Move QPSK modulation & RRC filtering inside PlutoSDR's Zynq PL (feeding `3.2 Mbps` compressed bits instead of `128 Mbps` raw IQ over USB 2.0 eliminates the `6 x 16,384` `iiiod` TX ring!).
   - **Interleaver-Free Short-Block FEC** (`-10.2 ms` to `-14 ms`): Replace DVB-S `I=12` RS convolutional interleaving with short-block LDPC / FEC packets (or OpenIPC WFB-ng style framing).
   - **MIPI-CSI Direct Camera Ingest** (`-15 ms`): Bypass USB UVC MJPEG compression/exposure queuing (`~43 ms` video base + `~12 ms` FPGA RF = **`~55 ms` glass-to-glass**!).
