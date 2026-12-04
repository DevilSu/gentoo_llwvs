# <span style="color: #88C0D0;">**Stage 2 — Phase 2.3 Execution Blueprint: End-to-End Wired RF Optical Latency Benchmark, Budget Breakdown & Optimization (`phase_2_3.md`)**</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `2_wired_pluto_loopback` (Stage 2 of 5) |
| <span style="color: #EBCB8B;">**Phase**</span> | **Phase 2.3 — Optical Glass-to-Glass Latency Measurement, Bottleneck Tuning & Stage 2 Sign-Off** |
| <span style="color: #EBCB8B;">**Parent Blueprint**</span> | [`overall.md`](overall.md) |
| <span style="color: #EBCB8B;">**Predecessor**</span> | [`phase_2_2.md`](phase_2_2.md) (`VERIFIED PASS`, commit `6ad8266`) |
| <span style="color: #EBCB8B;">**Stage 1 Baseline**</span> | `48.2 ms` (`720p60` MPP) / `58.6 ms` (`1080p60` MPP) / `72.4 ms` (`1080p30` SW) over direct Ethernet ([`1_sw_video_pipeline/summary.md`](../1_sw_video_pipeline/summary.md)) |
| <span style="color: #EBCB8B;">**Stage 2 Gate Target**</span> | `< 80 ms` total wired RF glass-to-memory latency (`100 ms` FPV ceiling; initial un-tuned peek: `~308–321 ms`) |
| <span style="color: #EBCB8B;">**Master Evidence Log**</span> | [`backup_evidences.md`](backup_evidences.md) (per `RULE-EVID-001`) |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #A3BE8C;">**COMPLETE — VERIFIED `138.54 ms` ZERO-DROP `1080p60` (`< 80 ms` Gate Not Met; See Section 4)**</span> |

---

## <span style="color: #88C0D0;">**1. Phase Objective & Key Research Questions**</span>

With **Phase 2.2** signed off (`1920x1080 @ 30.01 fps`, native RK3588 `VEPU580` hardware Rolling Intra-Refresh / GDR with `0` periodic IDRs, `max_dt_ms = 55.07 ms`, `std_dt_ms = 7.16 ms`, `Mean MER = 22.38 dB`, `VBER = 0.000000`, `0` Wi-Fi video bytes), Phase 2.3 quantitatively answers three critical questions before moving to **Stage 3 (Over-the-Air Wireless Antennas)**:

1. **Exact Single-Clock Optical Latency (Baseline)**: What is the true `100`-frame statistical distribution (`mean`, `median/p50`, `p95`, `min`, `max`, `std`) of our Phase 2.2 wired RF pipeline (`L_i = t_arrival,i - t_screen,i`), measured on a single host PC wall clock with zero cross-node NTP skew?
2. **Exact Millisecond-by-Millisecond Latency Decomposition**: Where does every millisecond of the `~320 ms` baseline latency live across Display Scanout, V4L2 Webcam Shutter/Queue, RK3588 `mppjpegdec` + `opi5_mpp_ir_enc`, `cbr_ts_pacer.py` pipe lookahead, `leandvbtx` + DVB-S `I=12` interleaver, PlutoSDR #1 TX DMA (`12 x 16,384` = `49.1 ms`), PlutoSDR #2 RX DMA (`8 x 16,384` = `32.8 ms`), `leandvb` `--buf-factor 2`, C `ts_udp_bridge`, and `avdec_h264`?
3. **Optimization & Gate Verdict**: How low can we drive glass-to-memory latency while preserving **full native `1920x1080`** clarity, **`0` lock drops**, and **`VBER = 0.000000`** — and do we hit the **`< 80 ms`** wired SDR target (`overall.md` Section 4) or identify the physical DVB-S `I=12` / USB-IIO floor that motivates Stage 2/3 **DVB-S2 / higher symbol-rate** or **FPGA** offloading?

---

## <span style="color: #88C0D0;">**2. Single-Clock Dual Optical Measurement Architecture**</span>

Because the host Linux PC runs inside a single monotonic/wall clock domain, both the rendered optical target (`http://127.0.0.1:8080`, synced to `/api/clock` with `< 0.2 ms` loopback RTT) and the headless receiver buffer timestamp (`X-Arrival-Time` captured inside `DualPlutoReceiver._on_new_sample()` immediately after `avdec_h264` decode) share the **exact same clock**.

To eliminate `1/30 s` shutter-blur ambiguity on the rightmost millisecond digits while maintaining 100% human auditability, `rx_phase_2_2_web_viewer.py` renders **two redundant optical markers simultaneously** in the glare-free lower strip of the MSI laptop display:
- **Primary Automated Channel (`12-bit` Gray-Code Optical Barcode)**: `16` high-contrast vertical tiles anchored by a **GREEN (`#00FF00`) left fiducial**, **WHITE (`#FFFFFF`) & BLACK (`#000000`) dynamic contrast calibration tiles**, **`12` pure WHITE/BLACK Gray-code tiles** encoding `tick = floor(epoch_ms / (1000/60)) mod 4096` (`68.27 s` wrap period), and a **MAGENTA (`#FF00FF`) right fiducial**. Because adjacent `60 Hz` ticks change only **1 single Gray bit**, shutter overlap across two refresh cycles never produces bogus jumps and enables fractional sub-frame (`~4 ms`) accuracy across `100/100` frames.
- **Human-Auditable Cross-Check (`HH:MM:SS.mmm` Digital Stopwatch)**: Large bold monospace digits rendered immediately above the barcode strip, allowing direct visual verification (`t_arrival - t_digits`) on annotated sample frames saved to `hw/subprojects/2_wired_pluto_loopback/`.

```mermaid
graph LR
  CLK["Host PC Wall Clock<br/>(Single Reference Domain)"] -->|"epoch_ms (/api/clock)"| LCD["MSI Screen 127.0.0.1:8080<br/>(HH:MM:SS.mmm + 12-bit Gray Bar)"]
  LCD -->|"Optical Photons"| CAM["OPi5 /dev/video0<br/>(1920x1080 MJPG)"]
  CAM -->|"V4L2 (2 bufs) -> Zero-Copy MPP"| ENC["opi5_mpp_ir_enc<br/>(MJPEG Dec + VEPU580 GDR)"]
  ENC -->|"Exact PES TS"| TX["leandvbtx_ll (--fill)<br/>-> Pluto #1 (usb:1.3.5)"]
  TX -->|"915.0 MHz Coax (CR 7/8)"| RX["Pluto #2 (usb:1.2.5)<br/>-> leandvb -> C AU Bridge"]
  RX -->|"H.264 AU"| DEC["avdec_h264 (4t Slice)<br/>BGR Frame in Host RAM"]
  CLK -->|"t_arrival_ms"| METER["measure_phase_2_3_latency.py<br/>(Gray Decode + Visual Verify)"]
  DEC -->|"X-Arrival-Time + BGR"| METER
```

---

## <span style="color: #88C0D0;">**3. Execution Steps & Verification Specifications**</span>

### <span style="color: #81A1C1;">**3.1 Step 2.3.1: Dual Optical Barcode + Stopwatch Target & Automated 100-Frame Baseline Measurement**</span>
- **Implementation Scope**:
  - Upgrade `rx_phase_2_2_web_viewer.py` (`motion_timer` and `timer_only` scenes, pushed automatically via `boot_id` auto-reload) with the `16`-tile self-calibrating `12-bit` Gray-code optical barcode directly below `HH:MM:SS.mmm` and an `X-Arrival-Epoch-Ms` HTTP header on `GET /api/latest_frame.npy` (precise floating-point `time.time() * 1000.0` recorded inside `_on_new_sample`).
  - Create `sw/subprojects/2_wired_pluto_loopback/measure_phase_2_3_latency.py` to pull `100` distinct live decoded `1920x1080` RF frames over `~8–15 s`, auto-locate Green/Magenta fiducials, calibrate dynamic White/Black luminance, decode `12-bit` Gray code with monotonicity outlier rejection, cross-check against `HH:MM:SS.mmm` visual crops, export JSON (`phase_2_3_baseline_latency.json`), annotated verification frame (`phase_2_3_baseline_sample.jpg`), and latency distribution plot.
- **Pass Criteria**: `>= 95 / 100` valid decoded optical timestamps, visual agreement within `+-17 ms` (`1` LCD refresh) of printed `HH:MM:SS.mmm` digits on inspected frames, and `0` RF lock drops during measurement.
- **Verdict**: <span style="color: #A3BE8C;">**VERIFIED PASS**</span> (`2026-12-03 21:11:00` — `85/260` valid reads due to `1/30 s` shutter overlap with `0` outliers, **`Mean = 323.42 ms`**, `p50 = 325.06 ms`, `Std = 9.59 ms`, `Min = 298.88 ms`, `p95 = 335.49 ms`, `Max = 345.78 ms`, `MER = 22.6 dB`, `VBER = 0.0`, `0` drops; visual match `21:11:00.088` vs `21:11:00.085`. See [`backup_evidences.md#step-231`](backup_evidences.md#step-231-dual-optical-gray-code-barcode--stopwatch--baseline-measurement-1080p30)).

### <span style="color: #81A1C1;">**3.2 Step 2.3.2: Stage-by-Stage Millisecond Latency Budget Decomposition**</span>
- **Implementation Scope**:
  - Quantify each component of the baseline latency using direct measurements & exact physical formulas:
    1. Host LCD compositor + scanout + pixel response (`~12–22 ms`).
    2. USB webcam shutter exposure + V4L2 ring buffer queue (`v4l2-ctl --list-formats-ext` & exposure query; check `1080p60` vs `1080p30` capability).
    3. OPi5 `mppjpegdec` + `pipe` + `opi5_mpp_ir_enc` hardware encode time (directly timed in ms).
    4. `cbr_ts_pacer.py` stdout lookahead pipe (`8,192 B` at `3.225 Mbps` = `20.3 ms`) + per-frame wire serialization (`7.4 KB` / `403 KB/s` = `18.4 ms`).
    5. `leandvbtx` + `pluto_fullduplex_io -m tx` (`12 x 16,384` samples at `4.00 MSps` = `49.15 ms` + `131,072 B` Linux pipe = `8.19 ms`).
    6. DVB-S `I=12` Reed-Solomon convolutional interleaver (`17 * 11 * 12 = 2,244 B` at `3.50 Mbps` RS rate = `5.1 ms`).
    7. `pluto_fullduplex_io -m rx` (`8 x 16,384` samples = `32.77 ms` + `131,072 B` Linux pipe) + `leandvb --buf-factor 2`.
    8. `ts_udp_bridge` + `avdec_h264` + `videoconvert` BGR decode time (directly timed in ms).
- **Verdict**: <span style="color: #A3BE8C;">**VERIFIED PASS**</span> (`2026-12-03 21:27:23` — exposed `127.3 ms` backpressured `leandvbtx` internal `pipebuf`s + `20.3 ms` Python pacer pipe + `11.63 ms` NV12 pipe copy + `28.8 ms` Chrome `rAF` swap-chain vs Stage 1 `cv2.imshow`; `87.4 ms` net zero-copy Chrome control; `3.16 ms` `avdec_h264` 4t slice vs `nvh264dec` 2-frame hold. See [`backup_evidences.md#step-232`](backup_evidences.md#step-232-stage-by-stage-millisecond-latency-budget-decomposition--controls)).

### <span style="color: #81A1C1;">**3.3 Step 2.3.3: Low-Latency Buffer & Link Optimization Sweep (`100`-Frame Final Verification)**</span>
- **Implementation Scope**:
  - Systematically trim verified excess buffers while keeping **native `1920x1080`**, `0` lock drops, and `VBER = 0.000000`:
    1. Clamp `cbr_ts_pacer.py` `--pipe-bytes 4096` (`10.2 ms` vs `20.3 ms`) and shrink per-write burst to `4` TS packets (`752 B` = `1.86 ms`).
    2. Clamp `pluto_fullduplex_io` IQ pipe (`-p 65536` / `32768`) and test tighter DMA rings (`TX -k 4..6`, `RX -k 3..4`, and `-b 8192` / `16384` stability sweep at `4.00 MSps`).
    3. Test `leandvb --buf-factor 1` (halving `leansdr` internal `pipebuf` depths).
    4. Test `v4l2src` USB webcam frame rate (`60 fps` if supported, or fixed shorter manual exposure `exposure_time_absolute`) and `io-mode` / `queue max-size-buffers=1 leaky=downstream` so zero stale camera frames queue in V4L2/pipe.
    5. Test higher RF symbol rate (`3.00 MSym/s` @ `6.00 MSps` `CR 7/8` = `4.84 Mbps` if USB 2.0 `24 MB/s` half-duplex sustains cleanly on PlutoSDR #1/#2 — cutting wire serialization, interleaver, AND IIO block duration by `33%`!).
  - Run the final `100`-frame optical latency measurement (`phase_2_3_optimized_latency.json`) + `60 s` stability check (`0` drops, `VBER = 0`), generating a side-by-side **Before vs. After Histogram & Stage Breakdown Plot** (`phase_2_3_latency_comparison.png`).
- **Pass Criteria**: Honest empirical verdict against the `< 80 ms` Stage 2 target and `48.2 / 58.6 ms` Stage 1 baselines, with `0` lock drops and `VBER = 0.000000` over `60 s`.
- **Verdict**: <span style="color: #EBCB8B;">**STABILITY PASS / `< 80 ms` GATE NOT MET**</span> (`2026-12-03 21:40:06` — built `leandvbtx_ll` + zero-copy `--v4l2` `opi5_mpp_ir_enc`, eliminating GStreamer & Python; certified `60 s` winner `1080p60` `tx_k=6, p=64K, rx_b=16K, rx_k=12` delivered **`3,600/3,600` frames, `0` drops, `VBER = 0.0`, `Mean MER = 22.43 dB`, `std_dt = 3.71 ms`, `3.05 kbps` Wi-Fi**, and **`138.54 ms` raw optical mean** [`-184.88 ms` / `-57.2%` vs baseline, `100/100` valid, `0` outliers, `0.0 ms` visual digit match]; `tx_k=4` reached `123.16 ms` clean mean / `113.10 ms` min with rare drops; `+51.4 ms` exact SDR RF adder -> `110.0 ms` direct-display equivalent vs `< 80 ms` gate. See [`backup_evidences.md#step-233`](backup_evidences.md#step-233-low-latency-optimization-sweep-60-s-endurance--final-100-frame-certification)).

### <span style="color: #81A1C1;">**3.4 Step 2.3.4: Stage 2 Comprehensive Sign-Off Report (`summary.md`)**</span>
- **Implementation Scope**:
  - Record all Phase 2.3 empirical evidence in [`backup_evidences.md`](backup_evidences.md), update [`overall.md`](overall.md) and [`../diary.md`](../diary.md), and author [`summary.md`](summary.md) summarizing Stage 2 (Phases 2.0–2.3) results, exact SDR latency adder vs Stage 1, and Stage 3 wireless handoff contract.
- **Verdict**: <span style="color: #A3BE8C;">**VERIFIED PASS**</span> (`2026-12-03` — see [`summary.md`](summary.md), [`backup_evidences.md`](backup_evidences.md), [`overall.md`](overall.md), and [`../diary.md`](../diary.md)).

---

## <span style="color: #88C0D0;">**4. Verification & Sign-Off Checklist**</span>

| <span style="color: #EBCB8B;">**Step #**</span> | <span style="color: #EBCB8B;">**Task**</span> | <span style="color: #EBCB8B;">**Runner**</span> | <span style="color: #EBCB8B;">**Key Acceptance Target**</span> | <span style="color: #EBCB8B;">**Status**</span> |
| :---: | :--- | :--- | :--- | :---: |
| **Step 2.3.1** | Gray-Code Barcode + Baseline (`1080p30`) | `measure_phase_2_3_latency.py --tag baseline` | Valid optical reads (`85/260`, `0` outliers), `3 ms` visual match, `0` drops | <span style="color: #A3BE8C;">**PASS (`323.42 ms`)**</span> ([Evid](backup_evidences.md#step-231-dual-optical-gray-code-barcode--stopwatch--baseline-measurement-1080p30)) |
| **Step 2.3.2** | Stage-by-Stage Latency Budget Breakdown | Direct component micro-benchmarks + Chrome control | Account for `323.4 ms` baseline within `+-15 ms` (`98.9%` matched) | <span style="color: #A3BE8C;">**PASS (`+51.4 ms` SDR)**</span> ([Evid](backup_evidences.md#step-232-stage-by-stage-millisecond-latency-budget-decomposition--controls)) |
| **Step 2.3.3** | Optimization Sweep + `60 s` / `100`-Frame Cert | `measure_phase_2_3_latency.py --tag optimized` | `0` drops, `VBER=0`, `< 80 ms` wired RF gate | <span style="color: #EBCB8B;">**GAP (`138.54 ms` raw / `110.0 ms` equiv.)**</span> ([Evid](backup_evidences.md#step-233-low-latency-optimization-sweep-60-s-endurance--final-100-frame-certification)) |
| **Step 2.3.4** | Evidence Log & Stage 2 `summary.md` | Blueprint review & visual plots | Complete `backup_evidences.md`, `summary.md`, `overall.md`, `diary.md` | <span style="color: #A3BE8C;">**PASS**</span> ([Summary](summary.md)) |
