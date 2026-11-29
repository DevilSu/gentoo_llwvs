#!/usr/bin/env python3
"""
Project Gentoo LLWVS - Stage 1: Software Video Pipeline
rx_player.py: Linux PC Host Ultra-Low Latency Video Receiver & Player

Ingests zero-latency video streams (H.264, H.265, MJPEG) over UDP/RTP sockets
from Orange Pi 5 across peer-to-peer Ethernet link, decodes frames with minimal
buffering, and renders directly to an unsynchronized display surface.
"""

import argparse
import glob
import os
import shlex
import signal
import subprocess
import sys
import time


def resolve_xauthority():
    """Ensure XAUTHORITY and DISPLAY point to the active Xwayland session."""
    auth_candidates = glob.glob("/run/user/*/.*Xwaylandauth*") + glob.glob("/run/user/*/.mutter*")
    if auth_candidates and ("XAUTHORITY" not in os.environ or not os.path.exists(os.environ.get("XAUTHORITY", ""))):
        os.environ["XAUTHORITY"] = auth_candidates[0]
    if "DISPLAY" not in os.environ:
        os.environ["DISPLAY"] = ":0"


def build_pipeline(args):
    """Constructs the optimized low-latency receiver GStreamer pipeline string."""
    elements = []

    # 1. Network Ingestion
    elements.append(f"udpsrc address=:: port={args.port}")

    # 2. Caps & Depayloading
    if args.protocol == "rtp":
        if args.codec == "h264":
            elements.append(
                'caps="application/x-rtp, media=video, clock-rate=90000, encoding-name=H264, payload=96"'
            )
            elements.append("rtph264depay")
            elements.append("h264parse")
            elements.append("avdec_h264 lowres=0 skip-frame=0 max-threads=2")
        elif args.codec == "h265":
            elements.append(
                'caps="application/x-rtp, media=video, clock-rate=90000, encoding-name=H265, payload=96"'
            )
            elements.append("rtph265depay")
            elements.append("h265parse")
            elements.append("avdec_h265 lowres=0 skip-frame=0 max-threads=2")
        elif args.codec == "mjpeg":
            elements.append(
                'caps="application/x-rtp, media=video, clock-rate=90000, encoding-name=JPEG, payload=26"'
            )
            elements.append("rtpjpegdepay")
            elements.append("jpegdec")
    else:  # raw UDP
        if args.codec == "h264":
            elements.append("h264parse")
            elements.append("avdec_h264 low-res=0 skip-frame=0 max-threads=2")
        elif args.codec == "h265":
            elements.append("h265parse")
            elements.append("avdec_h265 low-res=0 skip-frame=0 max-threads=2")
        elif args.codec == "mjpeg":
            elements.append("jpegdec")

    elements.append("videoconvert")

    # 3. Output Sink (Display or Snapshot)
    if args.snapshot:
        elements.append(f"jpegenc quality=90 ! multifilesink location={args.snapshot} max-files=1")
    else:
        # Zero-buffer unsynchronized display surface
        elements.append("autovideosink sync=false async=false")

    pipeline_str = " ! ".join(elements)
    return pipeline_str


def main():
    parser = argparse.ArgumentParser(
        description="Gentoo LLWVS - Linux PC Host Low-Latency Video Receiver"
    )
    parser.add_argument("--port", type=int, default=5000, help="Listen UDP port (default: 5000)")
    parser.add_argument(
        "--protocol", choices=["rtp", "udp"], default="rtp", help="Transport protocol (default: rtp)"
    )
    parser.add_argument(
        "--codec", choices=["h264", "h265", "mjpeg"], default="h264", help="Video codec (default: h264)"
    )
    parser.add_argument(
        "--snapshot", type=str, default="", help="Save single decoded frame to specified path and exit"
    )
    parser.add_argument("--print-pipeline", action="store_true", help="Print GStreamer pipeline and exit")
    args = parser.parse_args()

    resolve_xauthority()
    pipeline_str = build_pipeline(args)

    if args.print_pipeline:
        print(f"Pipeline: gst-launch-1.0 {pipeline_str}")
        sys.exit(0)

    print("\033[1;34m=== Gentoo LLWVS RX Video Player ===\033[0m")
    print(f"  Listen Port : {args.port} (Dual-Stack IPv6/IPv4, {args.protocol.upper()})")
    print(f"  Video Codec : {args.codec.upper()}")
    if args.snapshot:
        print(f"  Mode        : Frame Capture -> {args.snapshot}")
    else:
        print(f"  Mode        : Live Low-Latency Desktop Playback (sync=false)")
    print(f"  Pipeline    : gst-launch-1.0 {pipeline_str}")
    print("\033[1;32m[OK]\033[0m Starting receiver pipeline. Press Ctrl+C to terminate.")

    cmd = f"gst-launch-1.0 {pipeline_str}"
    start_time = time.time()
    proc = subprocess.Popen(shlex.split(cmd))

    def handle_signal(sig, frame):
        elapsed = time.time() - start_time
        print(f"\n\033[1;33m[INFO]\033[0m Closing video player after {elapsed:.1f}s...")
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    ret = proc.wait()
    elapsed = time.time() - start_time
    print(f"\033[1;32m[OK]\033[0m Receiver ended (elapsed: {elapsed:.1f}s, exit code: {ret})")
    sys.exit(ret)


if __name__ == "__main__":
    main()
