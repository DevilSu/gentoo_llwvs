#!/usr/bin/env python3
"""Hardware-Backpressured MPEG-TS Constant-Bitrate (CBR) Pacer & Null-Packet Stuffer.

Hardware Clock Principle (RULE-HW-001):
  Never throttle total TS output with software sleep() timers, which will drift
  below the AD9363 DAC crystal clock and cause TX DMA underflows! Instead, let
  downstream Unix pipe backpressure from pluto_fullduplex_io (iio_buffer_push)
  govern the exact total TS symbol rate, while using monotonic wall-clock time
  solely to decide whether the next emitted 188-byte slot carries a real video
  TS packet (800.7 kbps) or an ISO/IEC 13818-1 PID 0x1FFF Null TS packet.
"""
import argparse
import fcntl
import os
import signal
import sys
import time

TS_PKT_BYTES = 188
# Pre-generate 256 whitened ISO/IEC 13818-1 PID 0x1FFF Null TS packets.
# Constant 0xFF payloads create a periodic spectral spur at f_sym/12 (87.5 kHz @ 1.05 MSym/s)
# across DVB-S's I=12 convolutional interleaver during V4L2 camera warmup, causing Costas false-lock!
NULL_POOL = [bytes([0x47, 0x1F, 0xFF, 0x10]) + os.urandom(184) for _ in range(256)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=str, default="", help="Loop recorded .ts file at video rate")
    parser.add_argument("--clip-duration", type=float, default=5.009322, help="Duration of --file in s")
    parser.add_argument("--stdin", action="store_true", help="Read live MPEG-TS from stdin")
    parser.add_argument("--duration", type=float, default=0.0, help="Stop after N seconds (0 = infinite)")
    args = parser.parse_args()

    stop = False

    def _sig(_s, _f):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    out_fd = sys.stdout.fileno()
    t0 = time.monotonic()

    if args.file:
        with open(args.file, "rb") as f:
            raw = f.read()
        n_clip_pkts = len(raw) // TS_PKT_BYTES
        if n_clip_pkts == 0:
            raise RuntimeError(f"Empty TS file: {args.file}")
        clip_pkt_rate = n_clip_pkts / args.clip_duration

        emitted_video = 0
        clip_idx = 0
        null_idx = 0
        lead_in_s = 0.40

        while not stop:
            elapsed = time.monotonic() - t0
            if args.duration > 0 and elapsed >= args.duration:
                break

            # Emit small bursts (8 TS packets = 1504 bytes) governed purely by downstream pipe backpressure
            chunk = bytearray()
            video_elapsed = max(0.0, elapsed - lead_in_s)
            due_video = int(video_elapsed * clip_pkt_rate)

            for _ in range(8):
                if elapsed >= lead_in_s and emitted_video < due_video:
                    off = clip_idx * TS_PKT_BYTES
                    chunk.extend(raw[off : off + TS_PKT_BYTES])
                    clip_idx = (clip_idx + 1) % n_clip_pkts
                    emitted_video += 1
                else:
                    chunk.extend(NULL_POOL[null_idx])
                    null_idx = (null_idx + 1) & 0xFF

            try:
                os.write(out_fd, chunk)
            except BrokenPipeError:
                break

    elif args.stdin:
        in_fd = sys.stdin.fileno()
        fl = fcntl.fcntl(in_fd, fcntl.F_GETFL)
        fcntl.fcntl(in_fd, fcntl.F_SETFL, fl | os.O_NONBLOCK)

        buf = bytearray()
        null_idx = 0
        while not stop:
            elapsed = time.monotonic() - t0
            if args.duration > 0 and elapsed >= args.duration:
                break

            try:
                while len(buf) < 65536:
                    data = os.read(in_fd, 16384)
                    if not data:
                        break
                    buf.extend(data)
            except BlockingIOError:
                pass

            chunk = bytearray()
            for _ in range(8):
                if len(buf) >= TS_PKT_BYTES:
                    if buf[0] != 0x47:
                        idx = buf.find(0x47)
                        if idx == -1:
                            buf.clear()
                            chunk.extend(NULL_POOL[null_idx])
                            null_idx = (null_idx + 1) & 0xFF
                            continue
                        del buf[:idx]
                        if len(buf) < TS_PKT_BYTES:
                            chunk.extend(NULL_POOL[null_idx])
                            null_idx = (null_idx + 1) & 0xFF
                            continue
                    chunk.extend(buf[:TS_PKT_BYTES])
                    del buf[:TS_PKT_BYTES]
                else:
                    chunk.extend(NULL_POOL[null_idx])
                    null_idx = (null_idx + 1) & 0xFF

            try:
                os.write(out_fd, chunk)
            except BrokenPipeError:
                break
    else:
        raise RuntimeError("Specify either --file or --stdin")

    return 0


if __name__ == "__main__":
    sys.exit(main())
