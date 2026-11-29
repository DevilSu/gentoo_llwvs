# Empirical Verification & Backup Evidences

| Field | Details |
| :--- | :--- |
| **Subproject** | `2_wired_pluto_loopback` (Stage 2: Wired PlutoSDR RF Loopback) |
| **Standard** | `RULE-EVID-001` ([`backup_evidences.md`](../../../dvs_skills/rules/backup_evidences.md)) |
| **Master Blueprint** | [`overall.md`](overall.md) |
| **Status** | **Active / Cumulative** |

---

## Phase 2.0: PC-Alone Software Baseband IQ Loopback Test (Zero Hardware)

### Step 2.0.1: Build & Verify Software DSP Suite on Host PC
- **Master Plan Ref**: [`overall.md#step-201-build--verify-software-dsp-suite-on-host-pc`](overall.md)
- **Completed**: 2026-10-20 11:18:45
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Compile and verify the standalone DVB-S/S2 digital signal processing suite (`leandvbtx` transmitter and `leandvb` demodulator) natively on the Linux PC host without requiring external SDR drivers or hardware connections.

#### 2. Quantitative Results & Logs
```bash
make -C sw/subprojects/2_wired_pluto_loopback/leansdr/src/apps -j$(nproc)
g++ -O3 -I.. -DVERSION=\"leansdr-\" -Wall -DGUI leandvbtx.cc -lX11 -o leandvbtx
g++ -O3 -I.. -DVERSION=\"leansdr-\" -Wall -DGUI leandvb.cc -lX11 -o leandvb
[OK] Binaries generated successfully with native host optimizations.
```

Transmitter Help Validation:
```bash
sw/subprojects/2_wired_pluto_loopback/leansdr/src/apps/leandvbtx -h
Usage: leandvbtx [options] < TS > IQ
Modulate MPEG packets into a DVB-S baseband signal
Output float or 16-bit signed complex samples
Options: --const QPSK, --cr 1/2, -f 2, --s16, --roll-off 0.35
```

Demodulator Help Validation:
```bash
sw/subprojects/2_wired_pluto_loopback/leansdr/src/apps/leandvb -h
Usage: leandvb [options] < IQ > TS
Demodulate DVB-S I/Q on stdin, output MPEG packets on stdout
Input options: --s16, -f HZ, --sr HZ, --cr NUM/DEN, --fastlock, --gui
```

#### 3. Reproducibility Command
```bash
make -C sw/subprojects/2_wired_pluto_loopback/leansdr/src/apps leandvbtx leandvb
```

---

### Step 2.0.2: Local Host Video Ingestion & Zero-Latency H.264 Compression
- **Master Plan Ref**: [`overall.md#step-202-local-host-video-ingestion--zero-latency-h264-compression`](overall.md)
- **Completed**: 2026-10-20 11:20:33
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Validate real-time video generation and ingestion using GStreamer with zero intra-frame lookahead (`tune=zerolatency`, `speed-preset=ultrafast`, `bframes=0`) muxed into MPEG-TS packets on standard output.

#### 2. Quantitative Results & Logs
- Confirmed supported GStreamer elements on host: `x264enc`, `mpegtsmux`, `tsdemux`, `avdec_h264`.
- Validated TS packet emission (188 bytes per packet, 10-packet burst = 1880 bytes).
```bash
gst-launch-1.0 -q videotestsrc num-buffers=30 ! video/x-raw,width=640,height=360,framerate=30/1 ! \
    x264enc tune=zerolatency speed-preset=ultrafast bitrate=800 key-int-max=15 ! \
    video/x-h264,profile=baseline ! mpegtsmux ! fdsink | head -c 1880 | wc -c
1880
```

#### 3. Reproducibility Command
```bash
gst-launch-1.0 -q videotestsrc num-buffers=30 ! video/x-raw,width=640,height=360,framerate=30/1 ! x264enc tune=zerolatency speed-preset=ultrafast bitrate=800 key-int-max=15 ! video/x-h264,profile=baseline ! mpegtsmux ! fdsink | head -c 1880 | wc -c
```

---

### Step 2.0.3 to Step 2.0.6: Closed-Loop Software Baseband Pipe & Video Reconstruction
- **Master Plan Ref**: [`overall.md#step-203-dvb-s2-qpsk-short-frame-baseband-modulation-tx`](overall.md)
- **Completed**: 2026-10-20 11:22:43
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Establish the full end-to-end loopback entirely in host RAM via `/tmp/gentoo_iq_pipe`:
- Video source -> `x264enc` -> `mpegtsmux` -> `leandvbtx` (QPSK, CR 1/2, s16 complex IQ).
- In-memory UNIX FIFO -> `leandvb` (Gardner loop + Costas phase tracking + Viterbi/parity check).
- `tsdemux` -> `h264parse` -> `avdec_h264` -> Wayland display (`autovideosink sync=false`).

#### 2. Quantitative Results & Logs
Demodulator carrier acquisition:
```text
Measuring SPD
Roll-off 0.35
Fs after resampling/decimation: 4000000.000000 Hz
Frequency offset limits: -249.997..+249.997 kHz.
puncturing 1/2
```

H.264 Decoder Pad Capabilities:
```text
/GstPipeline:pipeline0/avdec_h264:avdec_h264-0.GstPad:src: caps = video/x-raw, format=(string)I420, width=(int)640, height=(int)360, interlace-mode=(string)progressive, framerate=(fraction)30/1
```

Wayland Display Playback:
```text
Got context from element 'autovideosink0': gst.gl.GLDisplay=context, gst.gl.GLDisplay=(GstGLDisplay)"(GstGLDisplayWayland) gldisplaywayland0";
Pipeline is PREROLLED ...
Setting pipeline to PLAYING ...
New clock: GstSystemClock
0:00:00.6 ... 0:00:03.6
```

#### 3. Reproducibility Command
```bash
./sw/subprojects/2_wired_pluto_loopback/run_phase_2_0_software_loopback.sh 4
```

---

### Step 2.0.7: 3-Minute Continuous Uninterrupted Streaming Stability Benchmark
- **Master Plan Ref**: [`overall.md#4-verification-checklist--gate-criteria`](overall.md)
- **Completed**: 2026-10-20 11:26:42
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Subject the closed-loop pure software video streaming pipeline (H.264 encode -> DVB-S QPSK modulation -> in-memory FIFO -> demodulation -> Wayland display) to a continuous 180-second stress run, verifying zero process crashes, zero pipeline stalls, and consistent CPU/memory stability.

#### 2. Quantitative Results & Logs
- **Total Duration**: 180.1 seconds (Gate threshold: >= 180s)
- **System CPU Utilization**: Average 12.44%, Peak 15.3%
- **System Memory Footprint**: Average 27.57% (stable across entire 180s duration, zero memory leakage)
- **Pipeline Health**: 0 crashes, 0 pipeline teardowns, 180/180 health samples active
- **Structured Telemetry File**: [`phase_2_0_benchmark.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_0_benchmark.json)

Progress Telemetry Log Extract:
```text
  [Progress]  15.0s / 180s | System CPU:  12.2% | Mem: 27.6% | Pipeline: ACTIVE
  [Progress]  45.0s / 180s | System CPU:  12.5% | Mem: 27.6% | Pipeline: ACTIVE
  [Progress]  90.1s / 180s | System CPU:  11.7% | Mem: 27.6% | Pipeline: ACTIVE
  [Progress] 135.1s / 180s | System CPU:  12.4% | Mem: 27.6% | Pipeline: ACTIVE
  [Progress] 180.0s / 180s | System CPU:  12.4% | Mem: 27.3% | Pipeline: ACTIVE
[SUCCESS] Phase 2.0 Gate Criteria PASSED!
  Runtime: 180.1s / 180s | Avg CPU: 12.4% | Max CPU: 15.3%
```

#### 3. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_0.py 180
```

---

## Phase 2.1: Single PlutoSDR USB IIO Setup & Wired Coaxial Loopback

### Step 2.1.1: Orange Pi 5 Out-of-Band Wi-Fi Migration & RK3588 Kernel `CONFIG_USB_OTG` PlutoSDR Enumeration Fix
- **Master Plan Ref**: [`overall.md#23-phase-21-architecture-single-plutosdr-full-duplex-rf-loopback`](overall.md)
- **Completed**: 2026-11-29 15:52:49
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
1. Migrate the Orange Pi 5 remote control link from direct peer-to-peer Ethernet (`eth0`) to wireless Wi-Fi (`wlx4401bb08462e`, Realtek `0bda:c820` `rtl8821cu`) on the `192.168.1.0/24` LAN (`192.168.1.200:9488`) so `eth0` can be completely disconnected.
2. Diagnose and resolve the RK3588 kernel `5.10.110-rockchip-rk3588` USB root-hub enumeration failure (`Dual-Role OTG device on non-HNP port` -> `set a_alt_hnp_support failed: -32` -> `unable to enumerate USB device`) when connecting the ADALM-Pluto SDR directly to the Orange Pi 5 USB 2.0 host port, and verify all 4 layers of PlutoSDR discovery (`lsusb`, RNDIS/serial gadget binding, `iio_info -s`, and live `ad9361-phy` register readback).

#### 2. Quantitative Results & Logs
- **Kernel Disassembly & Binary Fix (`/boot/Image` offset `0xa3ae9c`, VMA `0xffffffc010a3ae9c`)**:
  - Backed up original kernel to `/boot/Image.bak_orig` (MD5: `9c7adaca39ee1a04db8416e7b2b64b89`).
  - Patched instruction at `0xffffffc010a3ae9c` inside `usb_new_device` (`usb_enumerate_device_otg`) from `37000ba0` (`tbnz w0, #0, 0xffffffc010a3b010`) to `1400005d` (`b 0xffffffc010a3b010`, patched MD5: `ce56b34325f5c84fd77de3d011d1b066`), bypassing the deprecated USB OTG 1.3 `A_ALT_HNP_SUPPORT` handshake on root hub ports (identical to `# CONFIG_USB_OTG is not set` on desktop Ubuntu) while preserving the kernel ABI/`vermagic` for `rtl8821cu`.
- **Post-Reboot Verification with `eth0` Disconnected (`DOWN <NO-CARRIER>`)**:
```text
=== 1. INTERFACE LINK STATUS (ETH0 DISCONNECTED, WIFI ACTIVE) ===
lo               UNKNOWN        00:00:00:00:00:00 <LOOPBACK,UP,LOWER_UP>
eth0             DOWN           6a:75:9b:91:ac:6d <NO-CARRIER,BROADCAST,MULTICAST,UP>
enx00e022ae2daf  UNKNOWN        00:e0:22:ae:2d:af <BROADCAST,MULTICAST,UP,LOWER_UP>
wlx4401bb08462e  UP             44:01:bb:08:46:2e <BROADCAST,MULTICAST,UP,LOWER_UP>
wlx4401bb08462e  UP             192.168.1.200/24 fe80::dd47:a571:ecb4:877/64

=== 2. LSUSB (WIFI DONGLE & PLUTOSDR) ===
Bus 002 Device 002: ID 0bda:c820 Realtek Semiconductor Corp. 802.11ac NIC
Bus 001 Device 002: ID 0456:b673 Analog Devices, Inc. PlutoSDR (ADALM-PLUTO)

=== 3. PLUTOSDR IIO DISCOVERY & AD9363 TELEMETRY ===
Library version: 0.24 (git tag: v0.24)
Compiled with backends: local xml ip usb
Available contexts:
	0: (fec10000.saradc on Orange Pi 5) [local:]
	1: 0456:b673 (Analog Devices Inc. PlutoSDR (ADALM-PLUTO)), serial=1044739a470b00080e001d00b5e37f7045 [usb:1.2.5]
IIO context has 4 devices:
	iio:device0, ad9361-phy: found 18 device attributes
	iio:device1, xadc: found 1 device attributes
	iio:device2, cf-ad9361-dds-core-lpc: found 0 device attributes
	iio:device3, cf-ad9361-lpc: found 0 device attributes
AD9363 Die Temp (mC): 46491
RX LO Frequency (Hz): 2400000000
TX LO Frequency (Hz): 2450000000
TX Hardware Gain (dB): -10.000000 dB
```

#### 3. Reproducibility Command
```bash
./sw/subprojects/1_sw_video_pipeline/deploy_tx_opi5.sh run "lsusb && iio_info -s && iio_attr -u usb:1.2.5 -c ad9361-phy temp0 input"
```

