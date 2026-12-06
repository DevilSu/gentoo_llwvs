# <span style="color: #88C0D0;">**Stage 3 Overall Architecture & Plan: Over-the-Air Wireless RF Link (`3_wireless_rf_link`)**</span>

### <span style="color: #81A1C1;">**Filename:** `overall.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `3_wireless_rf_link` (Stage 3 of 5) |
| <span style="color: #EBCB8B;">**Upstream Baseline**</span> | [Stage 2 Sign-Off Report (`2_wired_pluto_loopback/summary.md`)](../2_wired_pluto_loopback/summary.md) — `1920x1080 @ 60 fps`, `138.54 ms` raw Chrome / `~110 ms` native display / `~91.6 ms` to RAM, `0` drops, `VBER = 0.0` |
| <span style="color: #EBCB8B;">**TX Node (Mobile)**</span> | **Orange Pi 5** (RK3588, `5 V / 3–4 A` USB-C PD battery) + **PlutoSDR #1** (`usb:1.3.5`) + **NexiGo HD Webcam** (`1080p60` MJPG) + `915 MHz` / `2.4 GHz` SMA antenna |
| <span style="color: #EBCB8B;">**RX Node (Stationary)**</span> | **Linux PC Host** (`192.168.1.197` LAN / `100.122.199.31` Tailscale) + **PlutoSDR #2** (`usb:1.2.5`, `192.168.3.1`) + matched SMA antenna |
| <span style="color: #EBCB8B;">**Carrier Band**</span> | **US ISM `915.0 MHz`** (`902–928 MHz` band, primary) or **`2.45 GHz`** (`2400–2483.5 MHz`, secondary comparison) |
| <span style="color: #EBCB8B;">**Waveform / FEC**</span> | DVB-S QPSK (`4.00 MSps` / `2.00 MSym/s`, `~2.4 MHz` occupied BW, `RRC alpha = 0.20`), sweep `CR 7/8`, `3/4`, `2/3`, `1/2` |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #88C0D0;">**IN PROGRESS — Benchtop `915 MHz` OTA + Live Opus Audio (`PID 0x42`) Verified (`+1.0 ms` p50 delta); Next: Battery Walk-Around (3.1.4)**</span> |

---

## <span style="color: #88C0D0;">**1. Stage 3 Objective & Architectural Handoff**</span>

Stage 3 unplugs the yellow SMA coaxial jumper validated in Stage 2 and transitions **Project Gentoo LLWVS** to true **untethered over-the-air (OTA) wireless `1080p60` video transmission**. Because Stage 2 already delivered the zero-copy RK3588 hardware pipeline (`opi5_mpp_ir_enc --v4l2 /dev/video0` + `leandvbtx_ll --fill` + `pluto_fullduplex_io`, `5.9%` encoder CPU, `0` Wi-Fi video bytes) with **hardware Rolling Intra-Refresh (`VEPU580` GDR, `gop=35`, `0.57 s` full-frame recovery with `0` periodic IDRs)** and **zero-calibration blind Costas carrier lock (`+-250 kHz`)**, the software stack requires only RF gain/AGC, FEC code-rate, exposure, and autonomous launch tuning.

```mermaid
graph LR
  subgraph MOBILE_TX ["Untethered Mobile TX (Battery Powered — Zero Ethernet/Wi-Fi Required)"]
    PWR["USB-C PD Power Bank<br/>(5V / 3-4A)"] -.->|"Power"| OPI["Orange Pi 5 (RK3588)<br/>3 C Binaries (nohup)"]
    CAM["NexiGo HD Webcam<br/>Video: 1080p60/720p60 MJPG<br/>Mic: ALSA hw:CARD=Webcam,DEV=0"] -->|"V4L2 + Opus PID 0x42"| OPI
    OPI -->|"4.00 MSps s16 IQ<br/>tx_k=6, p=64KB"| P1["PlutoSDR #1 TX<br/>915 MHz (-10 to 0 dB)"]
    P1 --> ANT1["TX SMA Antenna<br/>(Vertical Pol)"]
  end

  ANT1 -.->|"Over-the-Air RF<br/>FSPL: 32 dB @ 1m, 52 dB @ 10m<br/>Multipath & Wall Attenuation"| ANT2["RX SMA Antenna<br/>(Vertical Pol)"]

  subgraph BASE_RX ["Stationary Base Station RX (Linux PC Host)"]
    ANT2 --> P2["PlutoSDR #2 RX<br/>slow_attack AGC (TX muted)"]
    P2 -->|"b=16384, k=12"| DEM["leandvb --buf-factor 2<br/>Blind Costas + Viterbi/RS"]
    DEM -->|"PID 0x41 H.264 + PID 0x42 Opus"| DEC["avdec_h264 (4t slice) + libopus FEC/PLC<br/>GDR Recovery: 0.38-0.57 s"]
    DEC --> UI["Native Window / Speakers / :8080<br/>Live MER, VBER, CFO, FPS"]
  end
```

---

## <span style="color: #88C0D0;">**2. Link Budget & US ISM RF Parameters (`915.0 MHz`)**</span>

Free-space path loss (FSPL) scales with distance $d$ (in meters) and carrier frequency $f$ (in MHz):

$$
\text{FSPL}_{\text{dB}} = 20\log_{10}(d) + 20\log_{10}(f) - 27.55
$$

At `915.0 MHz` (unamplified PlutoSDR max output $\approx +2\text{ to }+7\text{ dBm}$, `0 dBi` stubby antennas, receiver noise floor $\approx -104\text{ dBm}$ in `2.4 MHz` BW with `~6 dB` NF):

| Scenario / Distance | Est. Path Loss (`dB`) | Rec. TX `hardwaregain` | Expected RX Power (`dBm`) | Expected `MER` (`dB`) | Target Code Rate (`CR`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Benchtop `1 m` LOS** | `~31.7 dB` | **`-20.0` to `-10.0 dB`** | `-45` to `-35 dBm` | `20–23 dB` | `7/8` (`3.225 Mbps`) |
| **Same Room `5 m` LOS** | `~45.7 dB` | **`-5.0` to `0.0 dB`** | `-45` to `-38 dBm` | `18–22 dB` | `7/8` or `3/4` |
| **Across Hall / `1` Wall (`10 m`)** | `~52 + 8–12 dB` | **`0.0 dB`** | `-62` to `-55 dBm` | `13–18 dB` | `3/4` (`2.765 Mbps`) |
| **Multi-Room / `2` Walls (`15–25 m`)** | `~60 + 18–25 dB` | **`0.0 dB`** | `-80` to `-72 dBm` | `7–13 dB` | `2/3` or `1/2` |

> [!WARNING]
> **Hardware Safety Rules Before Switching On TX:**
> 1. **Never power TX at `-10` to `0 dB` with the direct SMA coax still attached** — always verify physical antennas are fitted first (or keep `-30 dB` or lower when on coax) to avoid saturating/damaging Pluto #2's AD9363 RX LNA (`+2.5 dBm` damage ceiling).
> 2. **Never transmit continuously into an open/unterminated SMA port** — always attach a matched antenna or `50 ohm` load to Pluto #1 TX before launching TX.
> 3. **Switch RX to `slow_attack` AGC** when walking around so approaching close to the receiver never clips the ADC (`1 m` vs `20 m` spans `> 30 dB` dynamic range).

---

## <span style="color: #88C0D0;">**3. FEC Code-Rate Trade-Off Matrix (`2.00 MSym/s` QPSK)**</span>

Net MPEG-TS capacity at `2.00 MSym/s` QPSK with DVB-S `(204, 188)` Reed-Solomon outer code is:

$$
R_{\text{TS}} = R_s \cdot 2 \cdot \text{CR} \cdot \frac{188}{204}
$$

| Code Rate (`CR`) | Net MPEG-TS (`Mbps`) | Max Recommended `1080p` Video Bitrate (`Mbps`) | Approx. Min `MER` Lock (`dB`) | Relative Range Advantage vs `7/8` | Recommended Use |
| :---: | :---: | :---: | :---: | :---: | :--- |
| **`7/8`** | **`3.225`** | `1.70 – 2.20` (`1080p60`) | `~9.0 – 10.0 dB` | `0 dB` *(baseline)* | Coax & clear indoor LOS |
| **`3/4`** | **`2.765`** | `1.50 – 1.85` (`1080p60`) | `~7.2 – 8.0 dB` | **`+2.0 dB` (`~1.26x` dist)** | Default indoor walk-around |
| **`2/3`** | **`2.457`** | `1.30 – 1.65` (`1080p60`) | `~6.0 – 6.8 dB` | **`+3.2 dB` (`~1.45x` dist)** | Multi-room / drywall multipath |
| **`1/2`** | **`1.843`** | `1.00 – 1.25` (`1080p60` / `720p60`) | `~4.0 – 4.8 dB` | **`+5.2 dB` (`~1.82x` dist)** | Maximum unamplified range |

---

## <span style="color: #88C0D0;">**4. Stage 3 Multi-Phase Roadmap**</span>

- [ ] **Phase 3.1 — First Indoor OTA Antenna, Audio & Walk-Around Test ([`phase_3_1.md`](phase_3_1.md))**
  - [x] Verify matched antennas, ramp TX gain safely (`-20 -> -10 -> 0 dB`), enable `slow_attack` RX AGC, validate `60 s` benchtop OTA lock (`24.23 dB` MER, `VBER = 0`), native zero-JPEG window player, and direct `cv2.imshow` optical latency (`114.8 ms` `1080p60` / `117.8 ms` `720p60` p50).
  - [x] **Step 3.1.3 (PASS `2026-12-06`):** Multiplexed live NexiGo mic **Opus audio (`PID 0x0042`, `32 kbps`, `10/20 ms`, LBRR FEC/PLC)** in both native window (`run_ota_rx_window.py`) and `:8080` webpage (`/audio.pcm` Web Audio). Verified via `60 s` OTA bench (`22.8 dB` MER, `VBER=0`, `2.15 kbps` Wi-Fi) and `15`-point zero-drop A/B latency sweep (`~0 ms` @ `20 ms`, `+1.0 ms` p50 @ `10 ms`, `480p60` `85.1 ms` min).
  - [ ] **Steps 3.1.4–3.1.5 (Next):** Perform untethered battery-powered walk-around test (video + audio, `TX = 0 dB`, `CR 3/4`) and boundary-room `CR 2/3` / `1/2` fade check.
- [ ] **Phase 3.2 — Multi-Room FEC Code-Rate & Fade-Recovery Sweep**
  - Log `RSSI`, `MER`, `VBER`, `lock_drops`, and GDR visual recovery time (`0.57 s` @ `60 fps`) across `CR 7/8`, `3/4`, `2/3`, and `1/2` through walls and deliberate hand-blocking/shadowing events.
- [ ] **Phase 3.3 — `915 MHz` vs `2.45 GHz` Comparison & Optional External LNA / PA Evaluation**
  - Compare `915 MHz` wall penetration vs `2.45 GHz` interference floor (Wi-Fi overlap), evaluate `1080p60` optical latency over OTA, and document Stage 3 `summary.md` & `backup_evidences.md`.
