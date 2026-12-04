# <span style="color: #88C0D0;">**Stage 4 Overall Architecture & Plan: Autonomous Orange Pi 5 Field TX Appliance (`4_orangepi5_mpp_tx`)**</span>

### <span style="color: #81A1C1;">**Filename:** `overall.md`</span>

| <span style="color: #EBCB8B;">**Field**</span> | <span style="color: #EBCB8B;">**Details**</span> |
| :--- | :--- |
| <span style="color: #EBCB8B;">**Project**</span> | Project Gentoo LLWVS (`gentoo_llwvs`) |
| <span style="color: #EBCB8B;">**Subproject**</span> | `4_orangepi5_mpp_tx` (Stage 4 of 5) |
| <span style="color: #EBCB8B;">**Platform**</span> | **Orange Pi 5** (Rockchip RK3588, 8-core ARM64, `8 GB` RAM, `mpp_local` `9b56348`) |
| <span style="color: #EBCB8B;">**Status**</span> | <span style="color: #88C0D0;">**Core MPP TX Already Delivered in Stage 2 — Field Packaging Planned**</span> |

---

## <span style="color: #88C0D0;">**1. Scope Update (Early Stage 2 Delivery)**</span>

The original Stage 4 objective — migrating the transmitter to the **Orange Pi 5** with native **Rockchip MPP hardware VPU encoding** — was **accelerated and verified ahead of schedule during Stage 2** ([`2_wired_pluto_loopback/summary.md`](../2_wired_pluto_loopback/summary.md)):

- [x] **Native ARM64 `leansdr` & Zero-Buffer `leandvbtx_ll`**: Compiled with `-O3 -mcpu=cortex-a76` (`29.08 MSps` offline = `7.3x` RT, `32.8%` of 1 core at `4.00 MSps`).
- [x] **Zero-Copy V4L2 → MPP MJPEG → `VEPU580` H.264 GDR Encoder** ([`opi5_mpp_ir_enc.c`](../../sw/subprojects/2_wired_pluto_loopback/opi5_mpp_ir_enc.c)): Eliminated GStreamer and Python completely (`dec_avg = 3.20 ms`, `enc_avg = 5.01 ms`, **`5.9%` CPU**, `44.4 °C`, `0` periodic IDRs, `0.57 s` rolling wave @ `1080p60`).
- [x] **RK3588 Kernel `CONFIG_USB_OTG` Root-Hub Fix**: Direct USB enumeration of ADALM-Pluto without external hub (`Bus 01 ehci`, isolated from webcam `Bus 07 xhci` and Wi-Fi `Bus 02 ehci`).

> [!NOTE]
> ADALM-Pluto SDR hardware contains a **USB 2.0 High-Speed (`480 Mbps`)** PHY — plugging it into a USB 3.0 port does not exceed USB 2.0's `~19.5 MB/s` (`4.87 MSps`) `iiiod` ceiling.

---

## <span style="color: #88C0D0;">**2. Remaining Stage 4 Field-Appliance Objectives**</span>

1. **Zero-Touch Autonomous Boot (`systemd` + `udev`)**: Auto-detect PlutoSDR (`0456:b673`) and `/dev/video0` on battery power-on, configure safe OTA RF attributes, and start the 3-binary TX pipeline with automatic watchdog restart (zero SSH / Wi-Fi required).
2. **`H.265` (HEVC) Hardware GDR Exploration (`VEPU580`)**: Test `MPP_VIDEO_CodingHEVC` with `rc:refresh_en=1` for `~30–40%` higher `1080p60` visual clarity at low long-range `CR 1/2` bitrates (`1.0–1.2 Mbps`).
3. **Thermal, Power & Battery Endurance Profiling**: Measure sustained wall/USB-C PD wattage (`W`), `RK3588` + `AD9363` thermal soak (`30–60 min` enclosed), and battery runtime on a portable carrier mount.
4. **Adaptive Bitrate / FEC Telemetry Hook**: Optional low-rate return channel or physical GPIO profile switch (`LOS CR 7/8` vs `Indoor CR 3/4` vs `Long-Range CR 1/2`).
