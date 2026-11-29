#!/usr/bin/env python3
"""
Project Gentoo LLWVS - Stage 1: Software Video Pipeline
tx_streamer.py: Orange Pi 5 Ultra-Low Latency Video Transmitter

Captures live video from V4L2 USB camera (/dev/video0) and streams zero-latency
compressed video (H.264, H.265, MJPEG) over UDP/RTP sockets across peer-to-peer Ethernet.
Supports both native Rockchip MPP hardware acceleration (mppjpegdec, mpph264enc)
and standard software encoders (x264enc, x265enc).
"""

import argparse
import os
import shlex
import signal
import subprocess
import sys
import time
import shutil


def check_element_available(element_name):
    """Checks whether a GStreamer element is registered and inspectable."""
    if not shutil.which("gst-inspect-1.0"):
        return False
    res = subprocess.run(
        ["gst-inspect-1.0", element_name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0


def build_pipeline(args):
    """Constructs the optimized zero-latency GStreamer pipeline string."""
    elements = []

    # 1. Video Source
    num_buf = f"num-buffers={args.buffers}" if args.buffers > 0 else ""
    elements.append(f"v4l2src device={args.device} {num_buf}")

    # Determine encoding engine
    engine = args.engine
    if engine == "auto":
        if check_element_available("mpph264enc") and check_element_available("mppjpegdec"):
            engine = "mpp"
        else:
            engine = "software"

    # 2. Camera Ingestion & Decode
    if args.format == "mjpg":
        elements.append(
            f"image/jpeg,width={args.width},height={args.height},framerate={args.fps}/1"
        )
        if args.codec == "mjpeg" and args.protocol == "udp":
            # Direct pass-through of camera MJPEG stream without transcode
            pass
        elif engine == "mpp":
            elements.append("mppjpegdec")
        else:
            elements.append("jpegdec ! videoconvert")
    else:  # YUYV
        elements.append(
            f"video/x-raw,format=YUY2,width={args.width},height={args.height},framerate={args.fps}/1"
        )
        elements.append("videoconvert")

    # 3. Compression / Encoding
    if args.codec == "h264":
        if engine == "mpp":
            # Rockchip MPP Hardware H.264 Encoder
            bps = args.bitrate * 1000
            elements.append(f"mpph264enc bps={bps} gop={args.key_int} rc-mode=cbr")
        else:
            # Software x264 Zero-Latency
            elements.append(
                f"x264enc tune=zerolatency speed-preset=ultrafast bframes=0 "
                f"key-int-max={args.key_int} bitrate={args.bitrate}"
            )
    elif args.codec == "h265":
        if engine == "mpp":
            bps = args.bitrate * 1000
            elements.append(f"mpph265enc bps={bps} gop={args.key_int} rc-mode=cbr")
        else:
            elements.append(
                f"x265enc tune=zerolatency speed-preset=ultrafast bframes=0 "
                f"key-int-max={args.key_int} bitrate={args.bitrate}"
            )
    elif args.codec == "mjpeg":
        if args.format != "mjpg" or args.protocol != "udp":
            if engine == "mpp":
                elements.append("mppjpegenc")
            else:
                elements.append("jpegenc quality=85")

    # 4. Payloading & Network Sink
    if args.protocol == "rtp":
        if args.codec == "h264":
            elements.append("rtph264pay config-interval=1 pt=96 mtu=1400")
        elif args.codec == "h265":
            elements.append("rtph265pay config-interval=1 pt=96 mtu=1400")
        elif args.codec == "mjpeg":
            elements.append("rtpjpegpay")
    else:  # raw UDP
        if args.codec == "h264":
            elements.append("h264parse")
        elif args.codec == "h265":
            elements.append("h265parse")

    elements.append(
        f"udpsink host={args.host} port={args.port} sync=false async=false"
    )

    pipeline_str = " ! ".join(elements)
    return pipeline_str, engine


def main():
    parser = argparse.ArgumentParser(
        description="Gentoo LLWVS - Orange Pi 5 Ultra-Low Latency Video Transmitter"
    )
    parser.add_argument("--device", default="/dev/video0", help="V4L2 camera device (default: /dev/video0)")
    parser.add_argument("--width", type=int, default=1280, help="Frame width (default: 1280)")
    parser.add_argument("--height", type=int, default=720, help="Frame height (default: 720)")
    parser.add_argument("--fps", type=int, default=60, help="Frame rate (default: 60)")
    parser.add_argument(
        "--format", choices=["mjpg", "yuyv"], default="mjpg", help="Camera input pixel format (default: mjpg)"
    )
    parser.add_argument(
        "--codec", choices=["h264", "h265", "mjpeg"], default="h264", help="Video compression codec (default: h264)"
    )
    parser.add_argument(
        "--engine", choices=["auto", "mpp", "software"], default="auto", help="Encoding engine (default: auto)"
    )
    parser.add_argument("--bitrate", type=int, default=3000, help="Target bitrate in kbps (default: 3000)")
    parser.add_argument("--key-int", type=int, default=15, help="Keyframe / GOP interval (default: 15)")
    parser.add_argument(
        "--protocol", choices=["rtp", "udp"], default="rtp", help="Transport protocol (default: rtp)"
    )
    parser.add_argument(
        "--host",
        default="fe80::dc7b:d306:73d2:fada%eth0",
        help="Target receiver host IPv4 or IPv6 (default: PC link-local fe80::dc7b:d306:73d2:fada%%eth0)",
    )
    parser.add_argument("--port", type=int, default=5000, help="Destination UDP port (default: 5000)")
    parser.add_argument("--buffers", type=int, default=0, help="Buffers to transmit before exit (0 for infinite)")
    parser.add_argument("--print-pipeline", action="store_true", help="Print GStreamer pipeline string and exit")

    args = parser.parse_args()
    pipeline_str, engine_used = build_pipeline(args)

    if args.print_pipeline:
        print(f"Engine: {engine_used}")
        print(f"Pipeline: gst-launch-1.0 {pipeline_str}")
        sys.exit(0)

    print("\033[1;34m=== Gentoo LLWVS TX Video Streamer ===\033[0m")
    print(f"  Camera Device : {args.device} ({args.width}x{args.height} @ {args.fps}fps, format={args.format})")
    print(f"  Codec Engine  : {args.codec.upper()} via {engine_used.upper()} ({args.bitrate} kbps, GOP={args.key_int})")
    print(f"  Destination   : [{args.host}]:{args.port} ({args.protocol.upper()})")
    print(f"  Pipeline      : gst-launch-1.0 {pipeline_str}")
    print("\033[1;32m[OK]\033[0m Starting streaming pipeline. Press Ctrl+C to terminate.")

    cmd = f"gst-launch-1.0 -e {pipeline_str}"
    start_time = time.time()
    proc = subprocess.Popen(shlex.split(cmd))

    def handle_signal(sig, frame):
        elapsed = time.time() - start_time
        print(f"\n\033[1;33m[INFO]\033[0m Stopping video stream after {elapsed:.1f}s...")
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    ret = proc.wait()
    elapsed = time.time() - start_time
    print(f"\033[1;32m[OK]\033[0m Video stream ended (elapsed: {elapsed:.1f}s, exit code: {ret})")
    sys.exit(ret)


if __name__ == "__main__":
    main()
