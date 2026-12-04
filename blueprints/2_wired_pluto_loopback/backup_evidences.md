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


---

### Step 2.2.1: Dual-Pluto 4.00 MSps Safe RF Configuration & Half-Duplex IIO DMA Calibration
- **Phase**: [`phase_2_2.md#51-step-221-dual-pluto-400-msps-safe-rf-configuration--half-duplex-iio-dma-calibration`](phase_2_2.md#51-step-221-dual-pluto-400-msps-safe-rf-configuration--half-duplex-iio-dma-calibration)
- **Completed**: 2026-11-30 19:52:49
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Extend `pluto_fullduplex_io.c` with dedicated half-duplex `--mode tx` / `--mode rx` streaming and `F_SETPIPE_SZ` pipe clamping, resolve the host `192.168.2.0/24` subnet collision by permanently migrating PlutoSDR #2 (`Serial 10447376de0b0002f8ff0900fafa99f54d`) to `192.168.3.1` (`192.168.3.10/24` host), deterministically lock safe `915.0 MHz`, `4.00 MSps` (`16.00 MB/s`) RF attributes across Orange Pi 5 PlutoSDR #1 (`usb:1.3.5`, `-50.0 dB` TX) and Linux PC PlutoSDR #2 (`usb:1.12.5`, `25.0 dB` manual RX with unused TX muted at `-89.75 dB @ 965.0 MHz`), and validate `10.0` seconds (`40,000,000` complex samples) of sustained distributed half-duplex USB 2.0 DMA across the SMA coaxial cable with zero ADC clipping.

#### 2. Quantitative Results & Logs
- **Zynq-7010 `iiiod` USB Transaction Overhead Sweep at `4.00 MSps` (`usb:1.12.5`)**:
  - At `buf = 4,096` samples (`1.024 ms` per block = `976.5` synchronous `iiiod` `READBUF`/`WRITEBUF` round-trips/s), PlutoSDR's Cortex-A9 `iiiod` USB protocol turnaround capped throughput at `3.282 MSps` TX (`OPi5`) and `3.214 MSps` RX (`Linux PC`).
  - Sweeping `(buf_samples, kbufs)` identified `3 x 16,384` samples (`4.096 ms` per block = `244` URBs/s, `12.288 ms` total ring—`2.5x` lower latency than Phase 2.1's `31.2 ms` full-duplex ring) as the optimal knee achieving `99.98%` bit-exact `4.000 MSps`:

| IIO Ring Config (`kbufs x buf_samples`) | Block Period (`@ 4.00 MSps`) | Total Ring Latency | Measured RX Rate (`MSps`) | Rate Error |
| :---: | :---: | :---: | :---: | :---: |
| `2 x 4,096` | `1.024 ms` | `2.048 ms` | `3.214 MSps` | `-19.65%` |
| `2 x 8,192` | `2.048 ms` | `4.096 ms` | `3.881 MSps` | `-2.98%` |
| `3 x 8,192` | `2.048 ms` | `6.144 ms` | `3.936 MSps` | `-1.60%` |
| `2 x 16,384` | `4.096 ms` | `8.192 ms` | `3.940 MSps` | `-1.50%` |
| **`3 x 16,384` (Selected)** | **`4.096 ms`** | **`12.288 ms`** | **`3.998 MSps`** | **`-0.05%`** |

- **10-Second Distributed Dual-Pluto `4.00 MSps` Coaxial DMA Log**:
```text
[OK] Linux PC RX PlutoSDR #2 : usb:1.12.5 (192.168.3.1 / host 192.168.3.10/24)
  [PC RX] RX LO Frequency   : 914999998 Hz
  [PC RX] Unused TX LO Park : 965000000 Hz (-89.750000 dB)
  [PC RX] Sampling Rate     : 4000000 Sps
  [PC RX] RF Bandwidth      : 4000000 Hz
  [PC RX] RX Gain Mode/Val  : manual / 25.000000 dB
  [PC RX] AD9363 Die Temp   : 41228 mC
  [OPi5 TX] Detected URI    : usb:1.3.5
  [OPi5 TX] TX LO Frequency : 914999998 Hz (Unused RX LO parked @ 864999998 Hz)
  [OPi5 TX] Sampling Rate   : 4000000 Sps
  [OPi5 TX] RF Bandwidth    : 4000000 Hz
  [OPi5 TX] TX Hardware Gain: -50.000000 dB
  [OPi5 TX] AD9363 Die Temp : 42982 mC
  [OPi5 TX] [pluto_io] DONE mode=tx elapsed=13.003s tx_samples=52002816 tx_msps=3.999 rx_samples=0 rx_msps=0.000 rssi="N/A" kbufs=3 buf=16384
  [PC   RX] [pluto_io] DONE mode=rx elapsed=10.004s tx_samples=0 tx_msps=0.000 rx_samples=40000000 rx_msps=3.998 rssi="64.75 dB" kbufs=3 buf=16384
  Distributed RX Capture    : 40,000,000 complex samples (160.00 MB in 10.004s)
  Half-Duplex USB 2.0 Rates : OPi5 TX = 3.999 MSps (16.00 MB/s) | PC RX = 3.998 MSps (15.99 MB/s)
  IIO Ring Buffer Latency   : 3 x 16384 samples = 12.288 ms per radio
  PC Pluto #2 12-Bit ADC    : RMS=46.1, Peak=119 / 2047 (5.8% FS), Clipped Samples=0
```

#### 3. Visual & Timing Evidence
- **Half-Duplex DMA Timing Budget**: Each PlutoSDR operates with `3 x 16,384` sample kernel buffers (`4.096 ms` per USB bulk URB, `12.288 ms` maximum ring depth at `4.00 MSps`), achieving `3.999 MSps` (`16.00 MB/s`) on OPi5 `usb:1.3.5` and `3.998 MSps` (`15.99 MB/s`) on Linux PC `usb:1.12.5` simultaneously across the `915.0 MHz` SMA coaxial jumper (`-64.75 dBm` RSSI, `Peak = 119 / 2047` = `5.8%` full scale, `0` clipped samples).

#### 4. Reproducibility Command
```bash
./sw/subprojects/2_wired_pluto_loopback/configure_dual_pluto_rf.sh --verify-dma
```

---

### Step 2.2.2: Zero-Calibration Blind Carrier Lock Verification Across Two Independent 40 MHz Crystals
- **Phase**: [`phase_2_2.md#52-step-222-zero-calibration-blind-carrier-lock-verification-across-two-independent-40-mhz-crystals`](phase_2_2.md#52-step-222-zero-calibration-blind-carrier-lock-verification-across-two-independent-40-mhz-crystals)
- **Completed**: 2026-11-30 20:49:38
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Verify plug-and-play **Zero-Calibration Blind Carrier Lock** (`+-250.0 kHz` automatic Costas pull-in at `2.00 MSym/s` `CR 3/4`, zero `--tune` pre-calibration) across the two independent `40 MHz` crystals of Orange Pi 5 PlutoSDR #1 (`usb:1.3.5`) and Linux PC PlutoSDR #2 (`usb:1.2.5` / `192.168.3.1`) over `15.0` seconds (`60,000,000` RX IQ samples at `4.00 MSps`, `915.0 MHz`), confirming `< 1.0 s` blind lock acquisition, `MER > 20 dB`, `VBER = 0.000000`, and `0` dropped `188`-byte MPEG-TS packets.

#### 2. Quantitative Results & Logs
- **Desktop `x86_64` `leandvb` (`-O3 -march=native -funroll-loops`, Strict IEEE-754) Mode Benchmark**:
  - Compiling with `-Ofast` (`-ffast-math`) corrupted IEEE-754 phase-modulo rounding inside `leansdr`, whereas strict `-O3 -march=native -funroll-loops` enabled clean AVX2 throughput.
  - Benchmarking `2.00 MSym/s` (`4.00 MSps`) `CR 3/4` modes revealed that `leansdr`'s scalar `--viterbi` template caps at `2.06 MSps` (`< 4.00 MSps` real-time), whereas the vectorized RRC + algebraic syndrome path (`--sampler rrc --rrc-rej 15`) sustains **`33.31 MSps` (`8.3x` real-time)**:

| `leandvb` Configuration (`-O3 -march=native`, `4.00 MSps` `CR 3/4`) | Achieved CPU Rate (`MSps`) | Real-Time Margin (`vs 4.00 MSps`) | Reference `MER` (`dB`) |
| :--- | :---: | :---: | :---: |
| `--sampler linear` (Algebraic FEC) | `35.03 MSps` | `8.76x` | `17.2 dB` |
| `--sampler rrc --rrc-rej 10` (Algebraic FEC) | `35.13 MSps` | `8.78x` | `22.9 dB` |
| **`--sampler rrc --rrc-rej 15` (Algebraic FEC — Selected)** | **`33.31 MSps`** | **`8.33x`** | **`24.6 dB`** |
| `--sampler rrc --rrc-rej 10 --viterbi` (Scalar 64-State Viterbi) | `2.06 MSps` | `0.52x` *(Overruns)* | `22.9 dB` |

- **15-Second Zero-Calibration Blind Lock Telemetry ([`step_2_2_2_blind_lock.json`](../../hw/subprojects/2_wired_pluto_loopback/step_2_2_2_blind_lock.json))**:
```text
  [PC RX IIO] [pluto_io] DONE mode=rx elapsed=15.005s tx_samples=0 tx_msps=0.000 rx_samples=60000000 rx_msps=3.999 rssi="46.50 dB" kbufs=3 buf=16384
  [OPi5 TX  ] [pluto_io] DONE mode=tx elapsed=15.716s tx_samples=62881792 tx_msps=4.001 rx_samples=0 rx_msps=0.000 rssi="N/A" kbufs=4 buf=32768
  LOCK State Timeline       : [(0.029, 0), (0.046, 1)]
  Blind Lock Acquisition    : 46.0 ms (Target < 1000 ms, 0 pre-tuning)
  Lock Drops Over 15s       : 0
  Dual-Crystal Natural CFO  : Mean = +1607.2 Hz (+1.76 ppm @ 915 MHz) | Range = [+1184, +1976] Hz
  Blind Pull-In Headroom    : |1.61 kHz| / 250.00 kHz (0.6% of window used)
  Modulation Error Ratio    : Mean = 22.51 dB (Min 20.9 dB, Max 23.1 dB)
  Steady-State Max VBER     : 0.000000
  Recovered 0x47 MPEG-TS    : 27,536 pkts (1835.7 pkt/s = 2.761 Mbps, Seq Checked=25,809, Gaps=0)
[SUCCESS] Step 2.2.2 PASSED: Plug-and-play blind carrier lock verified!
```

#### 3. Visual & Timing Evidence
- **Blind Acquisition & Crystal Drift Budget**: Without any `--tune` hint, `leandvb` locked onto the distributed `915.0 MHz` `2.00 MSym/s` carrier in **`46.0 ms`** (`LOCK 0` at `29 ms` -> `LOCK 1` at `46 ms`, `0` drops over `15.005 s`), tracking a natural inter-crystal offset of **`+1,607.2 Hz` (`+1.76 ppm`)**—consuming just **`0.6%`** of the `+-250.0 kHz` automatic blind pull-in range while delivering **`2.761 Mbps`** (`27,536` MPEG-TS packets, `0` sequence gaps).

#### 4. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/verify_dual_pluto_blind_lock.py --duration 15
```

---

### Step 2.2.3: Distributed Recorded 5-Second 1080p30 Video Playback over 915 MHz Coaxial Link
- **Phase**: [`phase_2_2.md#53-step-223-distributed-recorded-5-second-1080p30-video-playback-over-915-mhz-coaxial-link`](phase_2_2.md#53-step-223-distributed-recorded-5-second-1080p30-video-playback-over-915-mhz-coaxial-link)
- **Completed**: 2026-12-01 18:18:11
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Record a deterministic `5.0-second` (`150`-frame) native `1920x1080 @ 30 fps` (`2.10 Mbps` Constrained Baseline MPP H.264) reference clip (`opi5_webcam_1080p30_5s_ref.ts`) from `/dev/video0` on the Orange Pi 5, stream it in seamless `2.765 Mbps` CBR loop (`--mode recorded`) from Orange Pi 5 PlutoSDR #1 (`usb:1.3.5`) across the `915.0 MHz` SMA coaxial jumper (`2.00 MSym/s`, `4.00 MSps`, QPSK `CR 3/4`) into Linux PC PlutoSDR #2 (`usb:1.2.5` -> blind-locking `leandvb` -> `tsdemux ignore-pcr=true latency=0` -> `avdec_h264` -> `:8080` web viewer) for `30.0` seconds, and verify `1920x1080` decoding, `0` lock drops, `VBER = 0.000000`, and `< 15 kbps` Orange Pi 5 Wi-Fi TX traffic (`zero Wi-Fi video`).

#### 2. Quantitative Results & Logs
- **1080p30 Reference Recording Verification (`record_opi5_5s_clip.sh --1080p30`)**:
  - `ffprobe` & host decode confirmed `150/150` frames (`5.009356 s`), `1920x1080 @ 30 fps` Constrained Baseline H.264, `1,314,684 B` (`6,993` TS packets = `2,099,565 bps` / `2.100 Mbps`, leaving `24.1%` margin inside the `2.765 Mbps` `CR 3/4` RF link), midpoint luma `mean = 101.5`, `std = 76.8`.
- **GIL-Free Asset Export & Fast `3 ms` `lsusb` URI Discovery**:
  - Replaced `iio_info -s` (`5.0 s` mDNS timeout) at TX/RX launch with `lsusb` `0456:b673` bus/device parsing (`3 ms`), cutting cold-start blind lock latency from `5,484 ms` to **`144.2 ms`**.
  - Offloaded `75`-frame animated `.webp` encoding to an isolated child process (`subprocess.run`) so Python's GIL never stalls the `leandvb` -> `tsdemux` stream (`0` lock drops).
- **30-Second Distributed `1080p30` Coaxial RF Telemetry ([`phase_2_2_recorded_benchmark.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_2_recorded_benchmark.json))**:
```text
[INFO] PC Pluto #2 Blind RX Active on usb:1.2.5 -> http://localhost:8080
  [  1.0s / 30s] LOCK=1 (drops=0) | MER=21.60 dB | VBER=0.000000 | CFO=+1765.0 Hz | Decoded=   2 (1920x1080 @ 54.3 fps)
  [  3.0s / 30s] LOCK=1 (drops=0) | MER=23.10 dB | VBER=0.000000 | CFO=+1618.0 Hz | Decoded=  74 (1920x1080 @ 40.6 fps)
  [ 10.0s / 30s] LOCK=1 (drops=0) | MER=22.80 dB | VBER=0.000000 | CFO=+1389.0 Hz | Decoded= 265 (1920x1080 @ 26.5 fps)
  [ 20.0s / 30s] LOCK=1 (drops=0) | MER=22.00 dB | VBER=0.000000 | CFO=+1951.0 Hz | Decoded= 535 (1920x1080 @ 26.2 fps)
  [ 25.0s / 30s] LOCK=1 (drops=0) | MER=22.10 dB | VBER=0.000000 | CFO=+1628.0 Hz | Decoded= 671 (1920x1080 @ 26.3 fps)
Blind Lock: 144.2 ms | Lock Drops: 0 | Mean MER: 22.44 dB (Max 23.1 dB) | Steady-State Max VBER: 0.000000
Decoded: 807 frames (1920x1080 @ 30.67 fps, 54,103 TS packets) | OPi5 Wi-Fi TX: 2.15 kbps (8,953 B in 33.34s = ZERO Wi-Fi video!)
Thermals: RK3588 Load 0.35 (38.8 C) | OPi5 Pluto #1: 43.0 C | PC Pluto #2: 43.0 C
```

#### 3. Visual & Timing Evidence
Native `1920x1080` Full HD frame and looping animated `.webp` ([`rf_dual_pluto_1080p30_recorded_5s.webp`](../../hw/subprojects/2_wired_pluto_loopback/rf_dual_pluto_1080p30_recorded_5s.webp)) decoded directly from Linux PC PlutoSDR #2 (`usb:1.2.5`) after `915.0 MHz` `2.00 MSym/s` QPSK `CR 3/4` coaxial RF transit from Orange Pi 5 PlutoSDR #1 (`usb:1.3.5`):

![Post-915 MHz Dual-Pluto RF-Recovered 1920x1080 Frame (Recorded 5s Clip)](../../hw/subprojects/2_wired_pluto_loopback/rf_dual_pluto_1080p30_recorded_5s.jpg)

#### 4. Reproducibility Command
```bash
./sw/subprojects/2_wired_pluto_loopback/record_opi5_5s_clip.sh --1080p30
python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode recorded --duration 30
```

---

### Step 2.2.4: Distributed Real-Time Live 1080p30 Webcam Feed (180s Endurance) over 915 MHz Coaxial Link
- **Phase**: [`phase_2_2.md#54-step-224-distributed-real-time-live-1080p30-webcam-feed-180s-endurance-over-915-mhz-coaxial-link`](phase_2_2.md#54-step-224-distributed-real-time-live-1080p30-webcam-feed-180s-endurance-over-915-mhz-coaxial-link)
- **Completed**: 2026-12-01 19:26:37
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Stream live optical `1920x1080 @ 30 fps` MJPG video from `/dev/video0` on the Orange Pi 5 through Rockchip MPP hardware H.264 compression (`2.05–2.20 Mbps`), whitened `2.765 Mbps` CBR null-packet stuffing (`cbr_ts_pacer.py`), native ARM64 `leandvbtx` (`2.00 MSym/s` QPSK `CR 3/4`), and `pluto_fullduplex_io -m tx` (`4.00 MSps` on `usb:1.3.5`) across the `915.0 MHz` SMA coaxial cable into Linux PC PlutoSDR #2 (`usb:1.2.5`) -> blind-locking AVX2 `leandvb` -> zero-GIL C `ts_udp_bridge` -> GStreamer `tsdemux ignore-pcr=true latency=0` -> `:8080` Tailscale live web viewer for `180.0` continuous seconds (`720,000,000` IQ samples).

#### 2. Quantitative Results & Logs
- **Zero-GIL C Loopback Bridge (`ts_udp_bridge.c`) & Wi-Fi Background Scan Cushion (`6 x 32,768`)**:
  - Replacing the Python `_ts_forwarder` thread with a compiled C `MSG_DONTWAIT` pipe-to-UDP forwarder (`ts_udp_bridge.c`) decoupled `leandvb` completely from Python's GIL when streaming `30 fps` `960x540` MJPEG over Tailscale (`http://100.122.199.31:8080`).
  - Expanding OPi5 TX kernel buffers from `4 x 32,768` (`32.8 ms`) to `6 x 32,768` (`49.1 ms`) absorbed periodic `130-second` `rtl8821cu` Wi-Fi background scan IRQ spikes while `/dev/video0` streamed live `1080p30` MJPG concurrently, achieving **`0` lock drops** across the full `180.0 s` run.
- **180-Second Distributed Live `1080p30` RF Endurance Telemetry ([`phase_2_2_benchmark.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_2_benchmark.json))**:
```text
[INFO] PC Pluto #2 Blind RX Active on usb:1.2.5 -> http://localhost:8080
  [  1.0s / 180s] LOCK=1 (drops=0) | MER=22.20 dB | VBER=0.000000 | CFO=+1871.0 Hz | Decoded=   5 (1920x1080 @ 39.3 fps)
  [ 30.1s / 180s] LOCK=1 (drops=0) | MER=22.80 dB | VBER=0.000000 | CFO=+1816.0 Hz | Decoded= 882 (1920x1080 @ 30.3 fps)
  [ 60.1s / 180s] LOCK=1 (drops=0) | MER=21.90 dB | VBER=0.000000 | CFO=+1919.0 Hz | Decoded=1783 (1920x1080 @ 30.0 fps)
  [ 90.2s / 180s] LOCK=1 (drops=0) | MER=22.90 dB | VBER=0.000000 | CFO=+1916.0 Hz | Decoded=2683 (1920x1080 @ 30.0 fps)
  [120.2s / 180s] LOCK=1 (drops=0) | MER=22.80 dB | VBER=0.000000 | CFO=+1230.0 Hz | Decoded=3584 (1920x1080 @ 33.1 fps)
  [150.2s / 180s] LOCK=1 (drops=0) | MER=22.70 dB | VBER=0.000000 | CFO=+1443.0 Hz | Decoded=4484 (1920x1080 @ 32.1 fps)
  [175.3s / 180s] LOCK=1 (drops=0) | MER=22.90 dB | VBER=0.000000 | CFO=+1650.0 Hz | Decoded=5234 (1920x1080 @ 32.5 fps)
Blind Lock: 571.9 ms | Lock Drops: 0 | Mean MER: 22.58 dB (Min 21.1, Max 23.5 dB) | Steady-State Max VBER: 0.000000
Dual-Crystal CFO: Mean +1,547.7 Hz (Range [+1,183.0, +1,987.0] Hz = 804 Hz peak-to-peak thermal drift over 180s)
Total Decoded: 5,384 Full HD 1920x1080 frames (31.02 fps) | OPi5 Wi-Fi TX: 2.19 kbps (50,203 B in 183.3s = ZERO Wi-Fi video!)
Thermals & Load: RK3588 Load 1.31 (41.6 C) | OPi5 Pluto #1: 44.7 C | PC Pluto #2: 44.7 C
```

#### 3. Visual & Timing Evidence
Live `1920x1080` Full HD webcam frame and looping animated `.webp` ([`rf_dual_pluto_1080p30_live_webcam.webp`](../../hw/subprojects/2_wired_pluto_loopback/rf_dual_pluto_1080p30_live_webcam.webp)) captured directly from Linux PC PlutoSDR #2 (`usb:1.2.5`) during the `180-second` distributed `915.0 MHz` coaxial endurance run:

![Post-915 MHz Dual-Pluto RF-Recovered Live 1080p30 Webcam Frame](../../hw/subprojects/2_wired_pluto_loopback/rf_dual_pluto_1080p30_live_webcam.jpg)

#### 4. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode live --duration 180
```


---

### Step 2.2.5: Low-Jitter Frame Pacing, Smooth MJPEG Streaming & Optical Timer Integration
- **Phase**: [`phase_2_2.md#55-step-225-low-jitter-frame-pacing-smooth-mjpeg-streaming--optical-timer-integration`](phase_2_2.md#55-step-225-low-jitter-frame-pacing-smooth-mjpeg-streaming--optical-timer-integration)
- **Completed**: 2026-12-02 07:54:14
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Eliminate browser live-view frame-arrival jitter (`> 100 ms` `p95` bursts observed in Step 2.2.4 despite `0` RF drops) while simultaneously removing hidden MPEG-TS mux/demux holdback latency and integrating a `60 fps` `HH:MM:SS.mmm` optical stopwatch (`/timer` and `127.0.0.1` auto-overlay) for Phase 2.3 glass-to-glass OCR latency testing. Target acceptance criteria: `mean_dt_ms` within `33.3 +- 1.5 ms`, `p95_dt_ms < 48.0 ms`, `0` lock drops, `Mean MER >= 20.0 dB`, `Steady-State VBER < 1e-4` (`target 0`), and `< 15 kbps` OPi5 Wi-Fi TX traffic over a `30.0 s` live `1920x1080 @ 30 fps` RF run.

#### 2. Quantitative Results & Logs
- **Root-Cause Stage-by-Stage Jitter Isolation (`v4l2src` -> `leandvb` -> `tsdemux` -> `appsink`)**:
  - **Orange Pi 5 Encoder Baseline (`v4l2src` -> `mpph264enc` -> `mpegtsmux`)**: Clockwork `mean = 33.4 ms`, `std = 2.0 ms`, `p95 = 36.5 ms` across `109` consecutive live `1080p30` frames.
  - **RK3588 `mpph264enc gop=60` Hardware Bug Discovered**: Probing NAL unit output on the Orange Pi 5 revealed `gop=60` emitted only **1 IDR frame** at frame 0 out of `130` frames (`{9: 130, 7: 1, 8: 1, 5: 1, 1: 129}`), causing any late-joining RF receiver to drop every subsequent P-frame. Stepping to **`gop=45`** (`1.5 s` interval, `qp-init=32 qp-min=30 qp-max=48`) emitted clean periodic IDRs + SPS/PPS (`39.5–49.5 KB`) while keeping `97.8%` (`44/45`) of frames as compact `~4–5 KB` P-frames (`~10–12 ms` wire transit at `CR 7/8`).
  - **`mpegtsmux alignment=7` Tail-Packet Holdback & `tsdemux` Oscillation Discovered**: Even when `PUSI=1` PES headers exited `leandvb` smoothly (`p95 = 39.8 ms`), `tsdemux` output exhibited periodic `[9–13 ms, 53–61 ms]` pairs (`p95 = 66.64 ms`). Tracing `(dt_ms, au_bytes)` proved that `mpegtsmux alignment=7` buffered the last `1–6` trailing TS packets of every non-multiple-of-7 frame for a full `33.3 ms` frame period until the next frame arrived, and `tsdemux` ignored bounded `PES_packet_length` headers.
  - **Fix Deployed (`mpegtsmux alignment=1` + Zero-Latency C PES-to-H.264 AU Bridge + `avdec_h264 thread-type=slice max-threads=1` + `TCP_NODELAY=1`)**: Switching to `mpegtsmux alignment=1` on the Orange Pi 5 and upgrading `ts_udp_bridge.c` to parse exact `PES_packet_length` on `PID 0x41` and flush complete H.264 Access Units via `AF_UNIX` `SOCK_DGRAM` (`MSG_DONTWAIT`) into `appsrc caps=video/x-h264,stream-format=byte-stream,alignment=au` bypassed `tsdemux` and `h264parse` 1-frame lookahead completely, slashing `p95_dt_ms` from `> 100 ms` (`Step 2.2.4`) -> `66.64 ms` (`alignment=7`) -> **`40.68 ms`** (`appsink`)!

| Pipeline Iteration (Live `1080p30` over `915 MHz` Dual-Pluto Coax) | FEC / TS Rate | `mean_dt_ms` | `p95_dt_ms` | `Mean MER` | `VBER` | Lock Drops |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Step 2.2.4 (`avdec max-threads=4`, `gop=15`, `alignment=7`, `tsdemux`) | `CR 3/4` (`2.765 Mbps`) | `~33.3 ms` | `> 100 ms` *(4-frame burst)* | `22.58 dB` | `0.000000` | `0` |
| Step 2.2.5 Rev A (`slice max-threads=1`, `gop=45`, `alignment=7`, `tsdemux`) | `CR 7/8` (`3.225 Mbps`) | `33.26 ms` | `66.64 ms` *(tail holdback)* | `22.69 dB` | `0.000000` | `0` |
| **Step 2.2.5 Final (`alignment=1`, C PES->H264 AU Bridge, `appsrc`, `TCP_NODELAY`)** | **`CR 7/8` (`3.225 Mbps`)** | **`33.35 ms`** | **`40.68 ms`** | **`22.57 dB`** | **`0.000000`** | **`0`** |

- **30-Second Low-Jitter `CR 7/8` Live RF Telemetry ([`phase_2_2_lowjitter_benchmark.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_2_lowjitter_benchmark.json))**:
```text
[INFO] PC Pluto #2 Blind RX Active on usb:1.2.5 -> http://localhost:8080
  [  3.0s / 30s] LOCK=1 (drops=0) | MER=23.10 dB | VBER=0.000000 | CFO=+1108.0 Hz | Decoded=  33 (1920x1080 @ 34.0 fps) | dt_std= 6.4ms p95=47.4ms
  [ 10.0s / 30s] LOCK=1 (drops=0) | MER=22.90 dB | VBER=0.000000 | CFO= +950.0 Hz | Decoded= 244 (1920x1080 @ 30.0 fps) | dt_std=20.7ms p95=44.7ms
  [ 20.7s / 30s] LOCK=1 (drops=0) | MER=21.40 dB | VBER=0.000000 | CFO=+1016.0 Hz | Decoded= 563 (1920x1080 @ 30.0 fps) | dt_std=21.8ms p95=40.5ms
  [ 25.7s / 30s] LOCK=1 (drops=0) | MER=22.90 dB | VBER=0.000000 | CFO= +940.0 Hz | Decoded= 714 (1920x1080 @ 30.0 fps) | dt_std=20.0ms p95=40.5ms
Final Summary:
  Code Rate: CR 7/8 (3.225 Mbps TS @ 2.00 MSym/s) | Blind Lock: 1131.5 ms | Lock Drops: 0
  Mean MER: 22.57 dB (Min 21.4, Max 23.1 dB) | Steady-State Max VBER: 0.000000 | Mean CFO: +1,159.0 Hz
  Decoded: 864 live 1920x1080 frames (30.34 fps) | Inter-Frame Jitter: mean=33.35 ms, p95=40.68 ms (300 samples)
  OPi5 Wi-Fi TX: 2.15 kbps (8,922 B in 33.2s = ZERO Wi-Fi video) | RK3588: 38.8 C (load 1.05) | Plutos: 42.1 C TX / 38.6 C RX
[SUCCESS] Phase 2.2 Low-Jitter (live 1080p30) Passed!
```

#### 3. Visual & Timing Evidence
- Verified smooth `TCP_NODELAY = 1` + single atomic `sendall()` + `2`-frame MJPEG FIFO live stream at `http://localhost:8080` and `http://100.122.199.31:8080`, plus integrated `60 fps` `HH:MM:SS.mmm` optical stopwatch (`/timer` and `POST /api/timer_mode?enable=1` auto-overlay on `127.0.0.1`) and `GET /api/latest_frame.npy` arrival-timestamped native `1080p` frame endpoint for Phase 2.3 optical OCR.
- Updated low-jitter `1920x1080` snapshot ([`rf_dual_pluto_1080p30_live_webcam.jpg`](../../hw/subprojects/2_wired_pluto_loopback/rf_dual_pluto_1080p30_live_webcam.jpg)) and looping `.webp` ([`rf_dual_pluto_1080p30_live_webcam.webp`](../../hw/subprojects/2_wired_pluto_loopback/rf_dual_pluto_1080p30_live_webcam.webp)) exported with `0` RF drops.

#### 4. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode live --duration 30 --cr 7/8
```


---

### Step 2.2.6: Native 1080p30 RK3588 Hardware Rolling Intra-Refresh (Zero Periodic IDR Hitch)
- **Phase**: [`phase_2_2.md#56-step-226-native-1080p30-rk3588-hardware-rolling-intra-refresh-zero-periodic-idr-hitch`](phase_2_2.md#56-step-226-native-1080p30-rk3588-hardware-rolling-intra-refresh-zero-periodic-idr-hitch)
- **Completed**: 2026-12-03 20:58:22
- **Status**: **VERIFIED PASS**

#### 1. Verification Objective
Eliminate the periodic `~0.19 s` (`166–190 ms`) display freeze occurring every `1.5 s` (`gop=45`)—caused by `~50–75 KB` `1080p` H.264 IDR keyframes draining across the fixed `3.225 Mbps` (`403 KB/s`) `CR 7/8` RF link—while keeping **full native `1920x1080 @ 30 fps` resolution**. Target acceptance criteria: per-frame steady-state byte size `<= 13.4 KB` (`< 33.3 ms` wire time), clean mid-stream NO-IDR Gradual Decoding Refresh (GDR) late-join recovery within `<= 2.0 s`, `max_dt_ms < 65 ms`, `std_dt_ms < 8 ms`, `p95_dt_ms < 45 ms`, `0` lock drops, `Mean MER >= 20 dB`, and `VBER == 0.000000`.

#### 2. Quantitative Results & Logs
- **Native RK3588 `VEPU580` Hardware GDR (`librockchip_mpp` 2026-11-03 local build)**:
  - Stock Debian `librockchip-mpp1 1.5.0-1` (`2022-08`) lacked `rc:refresh_en` / `rc:refresh_mode` / `rc:refresh_num`. Shallow-cloned and compiled official `rockchip-linux/mpp` (`9b56348`) into the subproject-local `mpp_local/` prefix on the Orange Pi 5 (zero `sudo`, zero system library changes), fixing a 1-line `access("/dev/dma_heap", F_OK | R_OK)` -> `access("/dev/dma_heap/system", R_OK | W_OK)` check in `osal/mpp_runtime.c` so non-root `video`-group users fall back cleanly to `/dev/dri/card0` (`allocator_drm`).
  - Authored [opi5_mpp_ir_enc.c](../../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c): High Profile CABAC (`profile=100`, `cabac_en=1`, `trans8x8=1`, `const_intra=1`), `rc:refresh_en=1`, `rc:refresh_mode=0` (MB row sweep), `rc:refresh_num=2` (`32 px` + VEPU580 `32 px` overlap), `rc:gop=35` (`34`-frame = `1.13 s` continuous sweep replacing periodic IDRs), periodic `SPS+PPS` + ISO/IEC 14496-10 D.1.7 `recovery_point` SEI (`~50 B` every `15` frames = `0.5 s`), and built-in zero-holdback exact-`PES_packet_length` MPEG-TS `PID 0x41` muxing. Used `fdsink fd=3 3>&1 1>/dev/null` with `1920x1088` (`3,133,440 B`) 16-aligned `mppjpegdec` NV12 stride to avoid `librga` stdout banner corruption and vertical stride drift.
- **Standalone Flat-Frame & NO-IDR Late-Join Recovery Proof (`120` live `1080p30` frames)**:
  - `IDR count in F1..F119: 0` (single initial IDR at `F0000` only!).
  - Steady-state `F10..F119` frame sizes: `min = 4.52 KB`, **`avg = 7.41 KB` (`18.4 ms` wire time)**, **`std = 1.22 KB` (`+-3.0 ms`)**, `p95 = 9.58 KB`, **`max = 9.95 KB` (`25.3 ms` wire time — `7.5x` smaller than `75 KB` / `186 ms` IDRs, every single frame `< 33.3 ms`!)**.
  - Dropping `F0..F29` (zero IDR frames sent) and feeding `F30..F119` into `avdec_h264 output-corrupt=true discard-corrupted-frames=false` decoded `79` frames and swept cleanly from top to bottom (`ir_gdr35_mid_sweep.jpg` -> `ir_gdr35_full_recovered.jpg`, 100% artifact-free true-color `1920x1080`).

| Pipeline Iteration (Live `1920x1080 @ 30 fps` over `915 MHz` Coax) | Steady Frame Max | `mean_dt_ms` | `std_dt_ms` | `p95_dt_ms` | **`max_dt_ms`** | `VBER` / Drops |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Step 2.2.4 (`max-threads=4`, `gop=15`, `CR 3/4`, `alignment=7`, `tsdemux`) | `~55 KB` | `~33.3 ms` | `> 35 ms` | `> 100 ms` | `> 200 ms` | `0.0` / `0` |
| Step 2.2.5 (`slice max-threads=1`, `gop=45`, `CR 7/8`, `alignment=1`, C AU) | `~75 KB` *(IDR)* | `33.35 ms` | `20.92 ms` | `40.68 ms` | `166.09 ms` *(189.7 live)* | `0.0` / `0` |
| **Step 2.2.6 (`opi5_mpp_ir_enc` HW VEPU580 GDR, `gop=35`, `ir_rows=2`)** | **`9.95 KB`** | **`33.34 ms`** | **`7.16 ms`** | **`44.99 ms`** | **`55.07 ms`** | **`0.0` / `0`** |

- **30-Second Live `1080p30` Hardware Intra-Refresh RF Telemetry ([`phase_2_2_intra_refresh_benchmark.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_2_intra_refresh_benchmark.json))**:
```text
[INFO] PC Pluto #2 Blind RX Active on usb:1.2.5 -> http://localhost:8080
  [  2.0s / 30s] LOCK=1 (drops=0) | MER=22.50 dB | VBER=0.000000 | CFO=+1810.0 Hz | Decoded=  31 (1920x1080 @ 30.6 fps) | dt_std= 4.2ms p95=39.6ms
  [ 10.0s / 30s] LOCK=1 (drops=0) | MER=22.60 dB | VBER=0.000000 | CFO=+1197.0 Hz | Decoded= 271 (1920x1080 @ 30.0 fps) | dt_std= 8.7ms p95=47.4ms
  [ 20.0s / 30s] LOCK=1 (drops=0) | MER=22.80 dB | VBER=0.000000 | CFO=+1890.0 Hz | Decoded= 572 (1920x1080 @ 30.0 fps) | dt_std= 7.6ms p95=44.8ms
  [ 25.0s / 30s] LOCK=1 (drops=0) | MER=22.40 dB | VBER=0.000000 | CFO=+1216.0 Hz | Decoded= 722 (1920x1080 @ 30.0 fps) | dt_std= 7.3ms p95=44.0ms
Final Summary:
  Resolution: 1920x1080 @ 30.01 fps (872 live frames) | Code Rate: CR 7/8 (3.225 Mbps) | Blind Lock: 748.9 ms | Drops: 0
  Mean MER: 22.38 dB (Min 21.4, Max 23.1 dB) | Steady-State Max VBER: 0.000000 | Mean CFO: +1,521.8 Hz
  Inter-Frame Jitter (300 samples): mean=33.34 ms, std=7.16 ms, p95=44.99 ms, min=15.61 ms, max=55.07 ms
  OPi5 Wi-Fi TX: 2.27 kbps (9,417 B in 33.2s = ZERO Wi-Fi video) | RK3588: 43.5 C (load 0.76) | Plutos: 45.6 C TX / 44.7 C RX
  Remote /stream.mjpg preview (800x450 @ q=58): 30.5 fps, avg 31.1 KB/frame = 7.77 Mbps (down from 11.27 Mbps)
[SUCCESS] Phase 2.2 Low-Jitter (live 1080p30) Passed!
```

#### 3. Visual & Timing Evidence
- Mid-sweep NO-IDR hardware intra-refresh curtain (`18` frames after joining mid-stream with zero IDRs):
  ![RK3588 VEPU580 GDR Mid-Sweep Recovery (No IDR)](../../hw/subprojects/2_wired_pluto_loopback/ir_gdr35_mid_sweep.jpg)
- Completed NO-IDR hardware intra-refresh frame (`50` frames after joining, zero IDRs, 100% artifact-free `1920x1080` High Profile CABAC):
  ![RK3588 VEPU580 GDR Full 1080p Recovery (No IDR)](../../hw/subprojects/2_wired_pluto_loopback/ir_gdr35_full_recovered.jpg)
- Live post-`915.0 MHz` dual-Pluto RF frame captured during the `30 s` Step 2.2.6 benchmark (`rf_dual_pluto_1080p30_live_webcam.jpg` & `.webp`), also proving `boot_id` automatic browser reload on `127.0.0.1:8080`.

#### 4. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/benchmark_phase_2_2.py --mode live --duration 30 --cr 7/8 \
  --json-out hw/subprojects/2_wired_pluto_loopback/phase_2_2_intra_refresh_benchmark.json
```


---

## <span style="color: #88C0D0;">**Phase 2.3: End-to-End Wired RF Optical Latency Benchmark, Budget Breakdown & Optimization**</span>

### Step 2.3.1: Dual Optical Gray-Code Barcode + Stopwatch & Baseline Measurement (`1080p30`)
- **Phase**: [phase_2_3.md — Step 2.3.1](phase_2_3.md#31-step-231-dual-optical-barcode--stopwatch-target--automated-100-frame-baseline-measurement)
- **Completed**: 2026-12-03 21:11:00
- **Status**: VERIFIED PASS

#### 1. Verification Objective
Eliminate cross-node NTP clock skew and `1/30 s` shutter-blur OCR errors by embedding a `16`-tile self-calibrating `12-bit` Gray-code `60 Hz` optical barcode directly beneath the human-readable `HH:MM:SS.mmm` stopwatch in `rx_phase_2_2_web_viewer.py` (`http://127.0.0.1:8080`, pushed automatically to the open MSI laptop Chrome tab via `boot_id` auto-reload), stamping exact host arrival time (`X-Arrival-Epoch-Ms`) inside `_on_new_sample()`, and measuring the baseline Phase 2.2 live `1920x1080 @ 30 fps` `915.0 MHz` dual-Pluto coaxial RF latency:

$$
L_i = t_{\text{arrival},i} - t_{\text{screen},i}
$$

#### 2. Quantitative Results & Logs
- **Data File**: [`phase_2_3_baseline_latency.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_3_baseline_latency.json)
- **Baseline Configuration**: Phase 2.2 Step 2.2.6 live `1920x1080 @ 30.00 fps` (`gst-launch-1.0 v4l2src ! mppjpegdec ! fdsink | opi5_mpp_ir_enc | cbr_ts_pacer.py | leandvbtx | pluto_fullduplex_io -k 12 -p 131072` -> `915.0 MHz` coax, `4.00 MSps` / `2.00 MSym/s` DVB-S QPSK `CR 7/8` = `3.225 Mbps` net TS -> PC `pluto_fullduplex_io -b 16384 -k 8 | leandvb --buf-factor 2 | ts_udp_bridge | avdec_h264`).
- **Valid Reads**: `85 / 260` (`32.7%` — expected at `1/30 s` auto-exposure spanning 2–3 `60 Hz` ticks; strict 1-bit Gray adjacency cleanly rejected `114` multi-bit and `61` non-adjacent transitions with `0` outliers).
- **Baseline Distribution**: `Mean = 323.42 ms`, `Median (p50) = 325.06 ms`, `Std = 9.59 ms`, `Min = 298.88 ms`, `p10 = 309.45 ms`, `p90 = 333.71 ms`, `p95 = 335.49 ms`, `Max = 345.78 ms`.
- **RF Link Health**: `MER = 22.6 dB`, `VBER = 0.000000`, `CFO = +1,237.0 Hz`, `lock_drops_during_test = 0`.
- **Visual Cross-Check (`phase_2_3_baseline_sample.jpg`, `contrast = 215`)**: Printed LCD digits `21:11:00.088`, automated Gray-code decode `21:11:00.085` (`3 ms` delta), `t_arrival = 21:11:00.399`, `L = 314.3 ms`.

#### 3. Visual & Timing Evidence
![Phase 2.3 Baseline Annotated Optical Sample](../../hw/subprojects/2_wired_pluto_loopback/phase_2_3_baseline_sample.jpg)

#### 4. Reproducibility Command
```bash
python3 sw/subprojects/2_wired_pluto_loopback/measure_phase_2_3_latency.py \
  --samples 100 --max-attempts 260 --tag baseline
```

---

### Step 2.3.2: Stage-by-Stage Millisecond Latency Budget Decomposition & Controls
- **Phase**: [phase_2_3.md — Step 2.3.2](phase_2_3.md#32-step-232-stage-by-stage-millisecond-latency-budget-decomposition)
- **Completed**: 2026-12-03 21:27:23
- **Status**: VERIFIED PASS

#### 1. Verification Objective
Identify and empirically isolate every millisecond of the `323.42 ms` baseline latency across browser display scanout, webcam ingestion, NV12 IPC copy, H.264 encode/decode, `cbr_ts_pacer.py`, `leandvbtx` internal `pipebuf`s, DVB-S `I=12` RS interleaver, frame serialization, PlutoSDR USB 2.0 DMA rings, and `leandvb` RX buffering.

#### 2. Quantitative Results & Logs
- **Biggest Hidden Culprit Found (`leandvbtx.cc`)**: Under AD9363 DAC backpressure at `2.00 MSym/s`, upstream `leandvbtx` allocated `BUF_PACKETS = 24` and two `BUF_SYMBOLS = 78,336` `pipebuf`s (`156,672` symbols total), which sat **100% FULL** and injected **`127.3 ms`** of pure hidden FIFO delay (`cbr_ts_pacer.py`'s `8,192 B` backpressured stdout pipe added another **`20.3 ms`** -> **`147.6 ms`** combined!).
- **Direct Component Micro-Benchmarks**:
  - `gst-launch-1.0 fdsink -> pipe -> read(3,133,440 B)` NV12 IPC copy at `1080p60` (`90` frames): **`mean = 11.63 ms`**, `p50 = 9.41 ms`, `max = 35.90 ms` (`50%` of 1 core, `376 MB/s` redundant DDR traffic).
  - Direct zero-copy C `opi5_mpp_ir_enc --v4l2 /dev/video0 --v4l2-bufs 2` (`120` `1080p60` frames): **`dec_avg = 3.20 ms`** (hardware MJPEG -> native `1920x1088` NV12 DRM buffer) + **`enc_avg = 5.01 ms`** (`VEPU580` GDR) = **`8.21 ms` total** (`0` bytes NV12 copied, `5.5–5.9%` CPU!).
  - PC host GStreamer H.264 decode micro-benchmark (`35` `1080p` Annex-B AUs, zero B-frames):
    - `h264parse + avdec_h264 (slice, 1t) + videoconvert (2t)`: `held = 0`, `mean = 4.40 ms` (`I420` decode alone = `1.91 ms`).
    - `h264parse + avdec_h264 (slice, 4t) + videoconvert (4t)`: **`held = 0`, `mean = 3.16 ms`** (`min 2.32`, `max 3.90 ms`).
    - `h264parse + nvh264dec + videoconvert (4t)`: `held = 2` frames (`+33.3 ms` reorder buffer — rejected!).
  - **Same-Browser No-SDR Control (`1080p60`, `8 ms` shutter, OPi5 -> PC Wi-Fi `ping rtt avg = 5.038 ms` -> `2.52 ms` one-way)**:
    - `CTRL_ZEROCOPY_RTP_1080p60` (`v4l2src ! mppjpegdec ! mpph264enc ! RTP/UDP`): `n = 30`, `mean = 97.69 ms`, **`p50 = 89.86 ms`**, `min = 83.86 ms` -> **`87.4 ms` net optical base** (`+28.8 ms` Chrome `requestAnimationFrame` triple-buffered Wayland swap-chain overhead above Stage 1's `58.6 ms` direct `cv2.imshow` `screen_timer.py`!).
    - `CTRL_PIPE_IR_ENC_1080p60` (`fdsink` NV12 pipe + `opi5_mpp_ir_enc` + `tsdemux`): `n = 30`, `mean = 124.36 ms`, `p50 = 122.51 ms` (`+32.7 ms` vs zero-copy RTP due to NV12 pipe + `tsdemux`).
  - **PlutoSDR USB 2.0 DMA Hardware Ceiling Sweep**:
    - OPi5 TX (`usb:1.3.5`, `ehci-platform`): `b=8192` capped at `3.62 MSps` (`iiiod` URB rate limit); `b=16384` sustained `4.011–4.019 MSps` @ `4.00 MSps`, **`4.505 MSps`** @ `4.50 MSps`, capped at `4.87–4.91 MSps` (`19.5 MB/s`) at `5.0–6.0 MSps`.
    - PC RX (`usb:1.2.5`, USB 3.0 `xhci`): sustained `3.994 MSps` @ `b=8192, k=4` and **`4.494 MSps`** @ `b=8192, k=12`.
    - USB Bus Isolation (`lsusb -t` on OPi5): Webcam = `Bus 07 xhci`, Pluto #1 = `Bus 01 ehci`, Wi-Fi = `Bus 02 ehci` (zero shared bus contention).

| Latency Stage | Baseline `1080p30` (`ms`) | Certified `0`-Drop `1080p60` `k=6` (`ms`) | Reduction (`ms`) |
| :--- | :---: | :---: | :---: |
| Webcam + MPP Encode + Host Decode + LCD Scanout | `78.0` | `58.6` | `-19.4` |
| Chrome `rAF` / Wayland Swap Chain (vs Stage 1 `cv2.imshow`) | `28.8` | `28.8` | `0.0` *(test target)* |
| `cbr_ts_pacer.py` Pipe (`8,192 B`) / NV12 Pipe Copy | `20.3` | `0.0` | `-20.3` |
| `leandvbtx` Internal Backpressured `pipebuf`s | `127.3` | `8.2` | `-119.1` |
| DVB-S `I=12` RS Interleaver (TX+RX) + Frame Wire Serialization | `29.0` | `14.3` | `-14.7` |
| Pluto #1 TX + Pluto #2 RX USB 2.0 IIO DMA + IQ Pipe (effective) | `40.0` | `28.6` | `-11.4` |
| **Total Raw Optical Latency (Measured Mean)** | **`323.4 ms`** | **`138.5 ms`** | **`-184.9 ms (-57.2%)`** |

#### 3. Visual & Timing Evidence
See two-panel stacked breakdown in Step 2.3.3 (`phase_2_3_latency_comparison.png`).

#### 4. Reproducibility Command
```bash
# Re-verify OPi5 zero-copy V4L2 -> MPP MJPEG -> VEPU580 GDR timing (120 frames @ 60 fps):
./opi5_mpp_ir_enc --v4l2 /dev/video0 --v4l2-bufs 2 --fps 60 --bps 1700000 --bps-max 1900000 \
  --gop 35 --ir-rows 2 --hdr-interval 30 --frames 120 --stats > /dev/null
```

---

### Step 2.3.3: Low-Latency Optimization Sweep, `60 s` Endurance & Final `100`-Frame Certification
- **Phase**: [phase_2_3.md — Step 2.3.3](phase_2_3.md#33-step-233-low-latency-buffer--link-optimization-sweep-100-frame-final-verification)
- **Completed**: 2026-12-03 21:40:06
- **Status**: **VERIFIED STABILITY PASS / `< 80 ms` LATENCY GATE NOT MET (`138.54 ms` raw, `110.0 ms` direct-display equiv.)**

#### 1. Verification Objective
Implement zero-buffer `leandvbtx_ll` (`sw/subprojects/2_wired_pluto_loopback/leandvbtx_ll.patch.py`, inline `O_NONBLOCK` `xorshift32`-whitened `PID 0x1FFF` `--fill` removing Python `cbr_ts_pacer.py`), direct zero-copy `V4L2 (2 bufs) -> MPP MJPEG DEC -> VEPU580 H.264 GDR` (`opi5_mpp_ir_enc --v4l2 /dev/video0`, removing GStreamer and the `11.63 ms` NV12 pipe copy), dedicated RK3588 Cortex-A76 core pinning (`5/6/7`), and `4`-thread slice `avdec_h264` + `rx_k=12` zero-latency-cost reserve ring. Sweep TX/RX ring depths and sample rates, then certify the fastest configuration achieving **`0` lock drops and `VBER = 0.000000`** across a continuous `60 s` live `1080p60` RF run plus `100`-frame optical measurement.

#### 2. Quantitative Results & Logs
- **Note on `leandvb --buf-factor 1`**: Although offline file tests reached `24.34 MSps`, live streaming with `16,384`-sample pipe reads caused `leandvb --buf-factor 1` to exit cleanly (`rc = 0`) after `0.014 s` due to `leansdr` scheduler starvation when unlocked; `--buf-factor 2` (`BUF_BASEBAND = 8,192`) was kept for `100%` lock reliability.
- **Complete Controlled Optimization Sweep Matrix (All Native `1920x1080`, Live `915.0 MHz` Dual-Pluto Coax, `CR 7/8`)**:

| Run / JSON Tag | FPS / Shutter | Pipeline | Sample Rate / TX Ring / RX Block | Valid / Attempts | Raw Mean (`ms`) | Clean Mean / `p50` (`ms`) | Clean `Min` / `p95` / `Max` (`ms`) | `MER` (`dB`) | `VBER` | Drops / Outliers |
| :--- | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A: `baseline`** | `30` / auto | GSt pipe + `cbr_ts_pacer` + `leandvbtx` | `4.00M` / `k=12, p=128K` / `b=16K, k=8` | `85/260` (`32.7%`) | `323.42` | `323.42` / `325.06` | `298.88` / `335.49` / `345.78` | `22.6` | `0.0` | `0` / `0` |
| **B: `opt_1080p30_ll`** | `30` / auto | GSt pipe + `leandvbtx_ll` (no pacer) | `4.00M` / `k=4, p=16K` / `b=16K, k=3` | `100/247` (`40.5%`) | `166.63` | `166.63` / `164.25` | `149.29` / `184.49` / `190.99` | `22.7` | `0.0` | `0` / `0` |
| **C: `opt_1080p60_ll`** | `60` / `8 ms` | GSt pipe + `leandvbtx_ll` (`4/5/6/7`) | `4.00M` / `k=4, p=16K` / `b=16K, k=3` | `100/100` (`100%`) | `138.19` | `135.53` / `136.00` | `120.37` / `143.68` / `173.51` | `21.4` | `0.0` | `0` / `1` *(401.6 ms)* |
| **D: `opt_1080p60_zc_4m`** | `60` / `8 ms` | **Zero-copy V4L2+MPP** + `leandvbtx_ll` | `4.00M` / `k=4, p=16K` / `b=8K, k=4` | `100/100` (`100%`) | `144.20` | `123.16` / `121.14` | `113.10` / `132.02` / `139.26` | `22.9` | `0.0` | `0` / `2` *(1239 ms)* |
| **E: `opt_1080p60_zc_4p5m`** | `60` / `8 ms` | **Zero-copy V4L2+MPP** + `leandvbtx_ll` | `4.50M` / `k=4, p=32K` / `b=8K, k=12` | `100/100` (`100%`) | `126.75` | `124.39` / `125.14` | `109.08` / `132.80` / `170.38` | `22.6` | `0.0` | `0` / `1` *(361.1 ms; drops 2/20s)* |
| **F: `opt_1080p60_zc_4m_k5`** | `60` / `8 ms` | **Zero-copy V4L2+MPP** + `leandvbtx_ll` | `4.00M` / `k=5, p=16K` / `b=8K, k=12` | `100/119` (`84.0%`) | `135.67` | `128.28` / `127.10` | `120.25` / `137.74` / `157.62` | `22.8` | `0.0` | `1` / `2` *(1 drop in 60s)* |
| **G: `optimized` (WINNER)** | **`60` / `8 ms`** | **Zero-copy V4L2+MPP + `leandvbtx_ll`** | **`4.00M` / `k=6, p=64K` / `b=16K, k=12`** | **`100/100` (`100%`)** | **`138.54`** | **`138.54` / `138.83`** | **`122.75` / `154.18` / `184.16`** | **`22.7`** | **`0.0`** | **`0` / `0` (`60s` clean!)** |

- **60-Second Certified Endurance Log ([`phase_2_3_endurance_60s.json`](../../hw/subprojects/2_wired_pluto_loopback/phase_2_3_endurance_60s.json))**:
```text
=== 60s ENDURANCE START (tx_k=6, tx_pipe=65536, rx_b=16384, rx_k=12, wifi_tx_bytes=207570330) ===
  t=  0.0s | frames= 298 | fps=59.99 | dt=16.68±4.14ms (p95=21.17, max=34.18) | lock=1 drops=0 MER=23.0dB VBER=0.0
  t= 10.0s | frames= 897 | fps=60.33 | dt=16.67±3.86ms (p95=22.10, max=33.72) | lock=1 drops=0 MER=21.3dB VBER=0.0
  t= 20.0s | frames=1498 | fps=60.13 | dt=16.66±4.34ms (p95=24.16, max=37.35) | lock=1 drops=0 MER=21.8dB VBER=0.0
  t= 30.0s | frames=2098 | fps=59.99 | dt=16.67±3.15ms (p95=20.89, max=35.58) | lock=1 drops=0 MER=22.6dB VBER=0.0
  t= 40.0s | frames=2698 | fps=59.91 | dt=16.67±2.79ms (p95=20.68, max=25.49) | lock=1 drops=0 MER=22.9dB VBER=0.0
  t= 50.0s | frames=3298 | fps=60.12 | dt=16.66±4.13ms (p95=23.92, max=36.70) | lock=1 drops=0 MER=22.7dB VBER=0.0
  t= 60.0s | frames=3898 | fps=60.14 | dt=16.66±3.99ms (p95=23.87, max=32.70) | lock=1 drops=0 MER=22.7dB VBER=0.0
=== 60s SUMMARY: frames=3600 (59.98 fps), drops_delta=0 (total=0), mean_MER=22.43 dB (min=21.3, max=23.0), max_VBER=0.0, mean_std_dt=3.71 ms, mean_p95_dt=22.6 ms, worst_max_dt=37.35 ms, wifi_tx=3.05 kbps ===
RK3588: 44.4 C | load 0.97 | opi5_mpp_ir_enc: 5.9% CPU (core 5) | leandvbtx_ll: 32.8% CPU (core 6) | pluto_fullduplex_io: 11.5% CPU (core 7)
```
- **Visual Cross-Check (`phase_2_3_optimized_sample.jpg`, `contrast = 255`, `ambig = 0`)**: Printed LCD digits `21:40:00.025`, automated Gray-code decode **`21:40:00.025` (`0.0 ms` exact match!)**, `t_arrival = 21:40:00.167`, `L = 142.2 ms`.
- **Exact Dual-Pluto SDR RF Latency Adder**:

$$
\Delta_{\text{SDR}} = L_{\text{p50,RF}} - L_{\text{p50,ChromeCtrl}} = 138.83\text{ ms} - 87.4\text{ ms} = +51.4\text{ ms}
$$

- **Honest Stage 2 Gate Verdict (`< 80 ms`)**: **NOT MET** (`138.54 ms` certified `0`-drop raw optical mean = `+58.54 ms` above `80 ms`; `110.0 ms` equivalent on Stage 1's direct `cv2.imshow` target without Chrome's `28.8 ms` swap chain = `+30.0 ms` above `80 ms`). Note `leandvbtx_ll` offline TX throughput benchmarked at `29.08 MSps` (`7.3x` RT on RK3588).

#### 3. Visual & Timing Evidence
- Annotated certified `0`-drop `1080p60` optical sample (`0.0 ms` Gray-code vs LCD digit delta, `contrast = 255`):
  ![Phase 2.3 Optimized Annotated Optical Sample](../../hw/subprojects/2_wired_pluto_loopback/phase_2_3_optimized_sample.jpg)
- Two-panel optical latency histogram & stacked millisecond budget breakdown:
  ![Phase 2.3 Latency Comparison & Budget Breakdown](../../hw/subprojects/2_wired_pluto_loopback/phase_2_3_latency_comparison.png)

#### 4. Reproducibility Command
```bash
# On Orange Pi 5 (zero-copy 1080p60 GDR + leandvbtx_ll, default tx_k=6 tx_pipe=65536):
./run_phase_2_2_tx_opi5.sh --mode live --cr 7/8 --fps 60 --bps 1700000 --bps-max 1900000 \
  --tx-k 6 --tx-pipe 65536 --exposure 80 --duration 0

# On Linux PC host:
curl -sf -X POST "http://127.0.0.1:8080/api/start_rx?mode=live&cr=7/8&fs=4000000&sr=2000000&rx_b=16384&rx_k=12&rx_pipe=131072&bf=2"
python3 sw/subprojects/2_wired_pluto_loopback/measure_phase_2_3_latency.py \
  --samples 100 --max-attempts 250 --tag optimized
```
