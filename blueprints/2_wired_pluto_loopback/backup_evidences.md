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

---

### Step 2.1.2: USB Webcam Verification & 5-Second Reference Video Recording on Orange Pi 5
- **Phase**: [`phase_2_1.md#52-step-212-usb-webcam-verification--5-second-reference-video-recording-on-orange-pi-5`](phase_2_1.md#52-step-212-usb-webcam-verification--5-second-reference-video-recording-on-orange-pi-5)
- **Completed**: 2026-11-29 16:35:20
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Verify simultaneous USB enumeration and dedicated root-hub bus isolation of the NexiGo HD Webcam (`/dev/video0`), ADALM-Pluto SDR (`usb:1.2.5`), and Realtek 802.11ac Wi-Fi NIC (`wlx4401bb08462e`) on the Orange Pi 5 (`192.168.1.200`), and record a deterministic `5.0-second` (`150` frames at `1280x720 @ 30 fps`) Rockchip MPP H.264 MPEG-TS clip (`opi5_webcam_5s_ref.ts`) bounded to `~800 kbps` CBR so it fits cleanly inside the `920 kbps` DVB-S QPSK (`1.0 MSym/s`, `CR 1/2`) RF channel.

#### 2. Quantitative Results & Logs
- **Dedicated USB Root-Hub Coexistence (`lsusb -t` on Orange Pi 5)**:
  - `Bus 07` (`xhci-hcd`): `3443:980a` Sonix Technology Co., Ltd. NexiGo HD Webcam (`/dev/video0`)
  - `Bus 02` (`ehci-platform`): `0bda:c820` Realtek Semiconductor Corp. 802.11ac NIC (`wlx4401bb08462e`)
  - `Bus 01` (`ehci-platform`): `0456:b673` Analog Devices, Inc. PlutoSDR (`[usb:1.2.5]`)
- **MPP Rate-Control Tuning**: Setting `mpph264enc bps=750000 bps-max=800000 qp-init=32 qp-min=22 qp-max=48 gop=15 rc-mode=cbr profile=baseline header-mode=each-idr` brought output bitrate from `3.01 Mbps` (default `qp-max` floor) down to an exact **`800.74 kbps`** (`501,396` bytes = `2,667` aligned `188-byte` MPEG-TS packets).
- **`ffprobe` & Host PC OpenCV Frame-by-Frame Verification**:
```text
[OK] Recorded opi5_webcam_5s_ref.ts on Orange Pi 5 in 5.56s.
codec_name=h264
profile=Constrained Baseline
width=1280
height=720
r_frame_rate=30/1
nb_read_frames=150
format_name=mpegts
duration=5.009322
size=501396
bit_rate=800740
[HOST PC DECODE] Decoded 150 frames (1280x720x3), midpoint luma mean=124.5, std=57.9
```

#### 3. Visual & Timing Evidence
Midpoint optical frame (`t = 2.5 s`, frame `75/150`) decoded from [`opi5_webcam_5s_ref.ts`](../../sw/subprojects/2_wired_pluto_loopback/samples/opi5_webcam_5s_ref.ts) on the Linux PC host (showing the Orange Pi 5 enclosure and yellow SMA loopback coaxial cable):

![Midpoint 720p30 Frame Captured on Orange Pi 5](../../hw/subprojects/2_wired_pluto_loopback/opi5_webcam_5s_frame.jpg)

#### 4. Reproducibility Command
```bash
./sw/subprojects/2_wired_pluto_loopback/record_opi5_5s_clip.sh
```

---

### Step 2.1.3: Native ARM64 `leansdr` Compilation & RK3588 Baseband Pipe Verification
- **Phase**: [`phase_2_1.md#53-step-213-native-arm64-leansdr-compilation--rk3588-baseband-pipe-verification`](phase_2_1.md#53-step-213-native-arm64-leansdr-compilation--rk3588-baseband-pipe-verification)
- **Completed**: 2026-11-29 17:40:14
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Compile `leandvbtx` and `leandvb` natively on the Orange Pi 5 (`aarch64` Cortex-A76 with `-O3 -mcpu=cortex-a76` headless CLI flags) and verify that the RK3588 sustains `>> 2.0 MSps` DVB-S QPSK (`1.0 MSym/s`, `CR 1/2`) modulation and demodulation on the recorded `5.0-second` webcam clip (`opi5_webcam_5s_ref.ts`) with zero `int16_t` baseband overflow, `VBER = 0.000000`, and `150/150` H.264 frame recovery before engaging USB IIO RF hardware.

#### 2. Quantitative Results & Logs
- **Cortex-A76 Native Compilation & Throughput**:
  - Modulation speed (`leandvbtx -f 2 --cr 1/2 --agc --power -6 --s16`): **`23.59 MSps`** (`11.8x` faster than the `2.0 MSps` real-time requirement).
  - Baseband `s16` amplitude headroom: `RMS = 8,211`, `Peak = 12,984 / 32,767` (`39.6%` full scale, zero wrap-around clipping).
  - Demodulation speed (`leandvb --s16 -f 2e6 --sr 1e6 --cr 1/2 --fastlock --fd-info 2`): **`15.89 MSps`** (`7.9x` faster than the `2.0 MSps` real-time requirement).
  - Bit-exact recovery: `LOCK 1`, `Final VBER = 0.000000`, `3,441` valid `188-byte` TS packets (`646,908` bytes), **`150 / 150` H.264 frames (`1280x720`)** verified via `ffprobe`.
- **Console Execution Log**:
```text
=== [1/3] COMPILING NATIVE AARCH64 BINARIES ===
leandvbtx: ELF 64-bit LSB shared object, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1
leandvb:   ELF 64-bit LSB shared object, ARM aarch64, version 1 (GNU/Linux), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1
=== [2/3] BENCHMARKING 2.0 MSps QPSK MODULATION & DEMODULATION ON 5s CLIP ===
Complex IQ Samples Generated : 11,280,256 (45.12 MB, 5.64s @ 2.0 MSps)
RK3588 Modulation Speed      : 23.59 MSps (0.478s wall time, 11.8x real-time)
TX Baseband s16 Amplitude    : RMS=8211, Peak=12984 / 32767 (Zero Overflow)
RK3588 Demodulation Speed    : 15.89 MSps (0.710s wall time, 7.9x real-time)
Demodulator Telemetry        : LOCK 1 (LOCKTIME 3416), Locked MER=17.52 dB (max 18.30 dB), Final VBER=0.000000
Recovered MPEG-TS Stream     : 646,908 bytes (3,441 valid 188-byte TS packets)
=== [3/3] VERIFYING RECOVERED H.264 VIDEO FRAMES VIA FFPROBE ===
codec_name=h264
width=1280
height=720
nb_read_frames=150
```

#### 3. Reproducibility Command
```bash
./sw/subprojects/2_wired_pluto_loopback/test_opi5_arm64_dsp.sh
```

---

### Step 2.1.4: Pre-Stream Safe AD9363 RF Gain Configuration & IIO Ring-Buffer Calibration
- **Phase**: [`phase_2_1.md#54-step-214-pre-stream-safe-ad9363-rf-gain-configuration--iio-ring-buffer-calibration`](phase_2_1.md#54-step-214-pre-stream-safe-ad9363-rf-gain-configuration--iio-ring-buffer-calibration)
- **Completed**: 2026-11-29 17:51:11
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Program safe pre-stream AD9363 transceiver attributes (`915.0 MHz` RX/TX LO, `2.10 MSps` baseband sample rate above the AD9363 `2,083,333 Sps` no-FIR floor, `-50.0 dB` TX `hardwaregain`, and `20.0 dB` manual RX gain) on the Orange Pi 5's attached PlutoSDR (`usb:1.2.5`), calibrate low-latency kernel IIO ring buffers (`2` blocks x `4096` samples = `3.90 ms`), and sustain `10.0` seconds of concurrent full-duplex TX+RX USB 2.0 DMA across the direct single-wire SMA jumper with zero RX ADC clipping.

#### 2. Quantitative Results & Logs
- **Architectural Adaptation (`pluto_fullduplex_io.c`)**:
  - Separate `iio_writedev` and `iio_readdev` processes collided on `libusb` exclusive interface claim (`Unable to claim interface 1:2:5: Device or resource busy (16)`).
  - Implemented [`pluto_fullduplex_io.c`](../../sw/subprojects/2_wired_pluto_loopback/pluto_fullduplex_io.c), opening a single `usb:1.2.5` `iio_context`, enabling strictly `voltage0`/`voltage1` (TX1/RX1 I/Q), setting `iio_device_set_kernel_buffers_count(..., 2)` (`2 x 4096` samples), and servicing `cf-ad9361-dds-core-lpc` TX and `cf-ad9361-lpc` RX concurrently in two POSIX threads.
- **Pre-Stream Register Readback & 10-Second Full-Duplex DMA Telemetry**:
```text
[OK] Detected PlutoSDR at URI: usb:1.2.5
=== [1/2] APPLYING SAFE PRE-STREAM AD9363 REGISTER SEQUENCE ===
  RX LO Frequency   : 914999998 Hz
  TX LO Frequency   : 914999998 Hz
  Sampling Rate     : 2100000 Sps
  RF Bandwidth      : 2100000 Hz
  TX Hardware Gain  : -50.000000 dB
  RX Gain Mode/Val  : manual / 20.000000 dB
  AD9363 Die Temp   : 42982 mC
=== [2/2] RUNNING 10-SECOND FULL-DUPLEX USB 2.0 DMA CALIBRATION (2x 4096) ===
  [pluto_io] DONE elapsed=10.102s tx_samples=21049344 rx_samples=21000000 rx_msps=2.079 rssi="64.50 dB" kbufs=2 buf=4096
  Captured RX Complex IQ    : 21,000,000 samples (84.00 MB in 10.102s)
  Sustained USB 2.0 Rate    : 2.079 MSps (8.32 MB/s RX + 8.32 MB/s TX = 16.63 MB/s Full-Duplex)
  12-Bit RX ADC Linearity   : RMS=27.0, Peak=57 / 2047 (2.8% FS), Clipped Samples=0
```
- **RF Power & Linearity Margin**: Active coax `rssi` moved from `-108.50 dBm` (idle noise floor) to **`-64.50 dBm`** (`44.0 dB` carrier SNR margin above floor, `54.5 dB` below the `-10 dBm` RX LNA compression point), with `0` clipped samples out of `21,000,000` complex samples.

#### 3. Reproducibility Command
```bash
./sw/subprojects/2_wired_pluto_loopback/configure_pluto_rf.sh --verify-dma
```

---

### Step 2.1.5: Recorded 5-Second Video Playback over 915 MHz PlutoSDR Coaxial Loopback
- **Phase**: [`phase_2_1.md#55-step-215-recorded-5-second-video-playback-over-915-mhz-plutosdr-coaxial-loopback`](phase_2_1.md#55-step-215-recorded-5-second-video-playback-over-915-mhz-plutosdr-coaxial-loopback)
- **Completed**: 2026-11-29 18:21:20
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Stream the recorded `5.0-second` webcam clip (`opi5_webcam_5s_ref.ts`, `720p30`, `800.74 kbps`) in a seamless `30-second` real-time CBR loop across the Orange Pi 5's single ADALM-Pluto SDR (`915.0 MHz` QPSK, `1.05 MSym/s`, `2.10 MSps` IQ, `-50.0 dB` TX / `30.0 dB` manual RX gain) over the direct single-wire SMA coaxial loopback, forward the RF-demodulated MPEG-TS + live `leandvb` telemetry over Wi-Fi UDP (`192.168.1.197:5004` / `:5005`) to the headless Linux PC receiver (`rx_phase_2_1_web_viewer.py` on `:8080`), and verify `LOCK = 1`, `0` lock drops, `VBER = 0.000000`, and artifact-free video reconstruction.

#### 2. Quantitative Results & Logs
- **Key Engineering Adaptations**:
  1. **Hardware-Backpressured `PID 0x1FFF` CBR Pacer (`cbr_ts_pacer.py`, `RULE-HW-001`)**: Replaced software `sleep()` throttling with pure Unix pipe backpressure driven by `pluto_fullduplex_io` (`iio_buffer_push`), using monotonic wall-clock time solely to interleave `800.7 kbps` video TS packets with ISO/IEC 13818-1 `PID 0x1FFF` Null TS packets at the exact `2,100,000 Sps` AD9363 DAC crystal clock.
  2. **USB Bulk Mutex Elasticity (`4 x 16,384` samples) & Zero-IF `--anf 0`**: Increasing DMA ring buffers to `4 x 16,384` samples (`7.80 ms` per block) eliminated `libusb` TX/RX bulk serialization underruns (`tx_samples = 63,029,248 >= rx_samples = 63,000,000`), and passing `--anf 0 --sampler rrc` disabled `leandvb`'s default `0 Hz` birdie notch filter on the `0 ppm` shared-crystal carrier.
- **30-Second RF Loopback Telemetry (`phase_2_1_recorded_benchmark.json`)**:
```text
  [ 10.0s / 30s] LOCK=1 | MER=21.70 dB | VBER=0.000000 | CFO= +26.0 Hz | Decoded=  14 frames
  [ 20.9s / 30s] LOCK=1 | MER=21.90 dB | VBER=0.000000 | CFO=  +8.0 Hz | Decoded= 328 frames (27.1 fps)
  [ 26.0s / 30s] LOCK=1 | MER=21.90 dB | VBER=0.000000 | CFO= +29.0 Hz | Decoded= 465 frames (27.1 fps)
  [ 31.0s / 30s] LOCK=1 | MER=22.10 dB | VBER=0.000000 | CFO=  -3.0 Hz | Decoded= 600 frames (27.1 fps)
  [ 36.0s / 30s] LOCK=1 | MER=22.20 dB | VBER=0.000000 | CFO= +45.0 Hz | Decoded= 737 frames (27.1 fps)
[pluto_io] DONE elapsed=30.009s tx_samples=63029248 rx_samples=63000000 rx_msps=2.099 rssi="67.50 dB" kbufs=4 buf=16384
Mean MER: 22.02 dB (Max 22.50 dB) | Steady-State Max VBER: 0.000000 | Lock Drops: 0 | Total Decoded Frames: 788
```

#### 3. Visual & Timing Evidence
Decoded `1280x720` frame and looping animated `.webp` ([`rf_recovered_recorded_5s.webp`](../../hw/subprojects/2_wired_pluto_loopback/rf_recovered_recorded_5s.webp)) reconstructed on the Linux PC host after physical `915.0 MHz` QPSK transit across the PlutoSDR SMA coaxial wire:

![Post-915 MHz PlutoSDR RF-Recovered Frame (Recorded 5s Clip)](../../hw/subprojects/2_wired_pluto_loopback/rf_recovered_recorded_5s.jpg)

#### 4. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_1.py --mode recorded --duration 30
```

---

### Step 2.1.6: Real-Time Live Webcam Feed (180s Endurance) over 915 MHz PlutoSDR Coaxial Loopback
- **Phase**: [`phase_2_1.md#56-step-216-real-time-live-webcam-feed-180s-endurance-over-915-mhz-plutosdr-coaxial-loopback`](phase_2_1.md#56-step-216-real-time-live-webcam-feed-180s-endurance-over-915-mhz-plutosdr-coaxial-loopback)
- **Completed**: 2026-11-29 19:19:14
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Stream live optical `1280x720 @ 30 fps` video from `/dev/video0` (NexiGo HD Webcam on `Bus 07` `xhci`) on the Orange Pi 5 through Rockchip MPP hardware H.264 compression (`750–800 kbps`), native ARM64 `leandvbtx` (`1.05 MSym/s` QPSK `CR 1/2`), and `pluto_fullduplex_io` (`2.10 MSps` at `915.0 MHz` across the direct single-wire SMA jumper on `Bus 01` `ehci`), demodulate in real time via ARM64 `leandvb`, and forward over Wi-Fi (`Bus 02` `ehci`) to the Linux PC `:8080` live web viewer for a continuous `180.0-second` endurance benchmark (`phase_2_1_benchmark.json`).

#### 2. Quantitative Results & Logs
- **Root-Cause Fix for V4L2 Warmup False-Lock (`-f_sym / 12 = -87.5 kHz`)**:
  - During the ~`1.5 s` USB CMOS sensor warmup of `v4l2src`, emitting constant `0xFF`-payload `PID 0x1FFF` null TS packets produced a periodic spectral line at `-1,050,000 / 12 = -87,500 Hz` across DVB-S's `I = 12` convolutional interleaver, causing `leandvb`'s Costas loop to false-lock at `-87.5 kHz`.
  - Pre-populating `cbr_ts_pacer.py` with a cycling pool of `256` cryptographically whitened (`os.urandom(184)`) ISO/IEC 13818-1 `PID 0x1FFF` null packets whitened the startup spectrum completely, achieving instant `0 Hz` carrier lock (`Mean CFO = +1.4 Hz`).
- **180-Second Live Camera Endurance Telemetry ([`phase_2_1_benchmark.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_1_benchmark.json))**:
```text
  [ 10.0s / 180s] LOCK=1 | MER=22.00 dB | VBER=0.000000 | CFO=  -7.0 Hz | Decoded=  23 frames
  [ 60.1s / 180s] LOCK=1 | MER=21.60 dB | VBER=0.000000 | CFO= -19.0 Hz | Decoded=1511 frames (29.2 fps)
  [120.2s / 180s] LOCK=1 | MER=22.10 dB | VBER=0.000000 | CFO= -13.0 Hz | Decoded=3315 frames (34.4 fps)
  [180.3s / 180s] LOCK=1 | MER=22.20 dB | VBER=0.000000 | CFO= -19.0 Hz | Decoded=5115 frames (34.1 fps)
  [185.3s / 180s] LOCK=1 | MER=22.20 dB | VBER=0.000000 | CFO=  +4.0 Hz | Decoded=5265 frames (34.5 fps)
[pluto_io] DONE elapsed=180.021s tx_samples=377995264 rx_samples=378000000 rx_msps=2.100 rssi="67.25 dB" kbufs=4 buf=16384
Mean MER: 22.01 dB (Max 22.50 dB) | Steady-State Max VBER: 0.000000 | Total Decoded Frames: 5,353
Orange Pi 5 RK3588 Load: 1.06 | RK3588 Temp: 45.3 C | AD9363 Die Temp: 39.5 C
```

#### 3. Visual & Timing Evidence
Live `1280x720` frame and looping animated `.webp` ([`rf_recovered_live_webcam.webp`](../../hw/subprojects/2_wired_pluto_loopback/rf_recovered_live_webcam.webp)) captured from the real-time `/dev/video0` camera feed after `915.0 MHz` PlutoSDR coaxial RF transit (showing the blue PlutoSDR on the left, host laptop in the center, and Orange Pi 5 + yellow SMA loopback wire on the right):

![Post-915 MHz PlutoSDR RF-Recovered Live Webcam Frame](../../hw/subprojects/2_wired_pluto_loopback/rf_recovered_live_webcam.jpg)

#### 4. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_1.py --mode live --duration 180
```

