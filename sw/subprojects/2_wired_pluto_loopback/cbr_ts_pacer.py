#!/usr/bin/env python3
"""Hardware-Backpressured MPEG-TS Constant-Bitrate (CBR) Pacer & Null-Packet Stuffer.

Hardware Clock Principle (RULE-HW-001):
  Never throttle total TS output with software sleep() timers, which will drift
  below the AD9363 DAC crystal clock and cause TX DMA underflows! Instead, let
  downstream Unix pipe backpressure from pluto_fullduplex_io (iio_buffer_push)
  govern the exact total TS symbol rate, while using monotonic wall-clock time
  solely to decide whether the next emitted 188-byte slot carries a real video
  TS packet or a whitened ISO/IEC 13818-1 PID 0x1FFF Null TS packet.
"""
import argparse
import fcntl
import gc
import os
import signal
import struct
import sys
import time

TS_PKT_BYTES = 188
F_SETPIPE_SZ = 1031  # Linux fcntl F_SETPIPE_SZ

# Pre-generate 256 whitened ISO/IEC 13818-1 PID 0x1FFF Null TS packets.
# Constant 0xFF payloads create a periodic spectral spur at -f_sym/12 across
# DVB-S's I=12 convolutional interleaver during V4L2 camera warmup!
NULL_POOL = [bytes([0x47, 0x1F, 0xFF, 0x10]) + os.urandom(184) for _ in range(256)]


def maybe_clamp_pipe(fd: int, pipe_bytes: int) -> None:
    if pipe_bytes <= 0:
        return
    try:
        fcntl.fcntl(fd, F_SETPIPE_SZ, pipe_bytes)
    except OSError:
        pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=str, default="", help="Loop recorded .ts file at video rate")
    parser.add_argument("--clip-duration", type=float, default=5.009322, help="Duration of --file in s")
    parser.add_argument("--stdin", action="store_true", help="Read live MPEG-TS from stdin")
    parser.add_argument("--null-only", action="store_true", help="Emit continuous whitened test TS stream")
    parser.add_argument("--duration", type=float, default=0.0, help="Stop after N seconds (0 = infinite)")
    parser.add_argument("--pipe-bytes", type=int, default=0, help="Clamp stdin/stdout Linux pipe bytes (e.g. 4096)")
    parser.add_argument("--max-buf-pkts", type=int, default=64, help="Max internal TS packet queue in --stdin mode")
    args = parser.parse_args()

    stop = False

    def _sig(_s, _f):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    gc.disable()  # Prevent cyclic GC pauses from starving real-time SDR TX DMA

    out_fd = sys.stdout.fileno()
    maybe_clamp_pipe(out_fd, args.pipe_bytes)
    t0 = time.monotonic()

    if args.null_only:
        seq = 0
        null_idx = 0
        while not stop:
            elapsed = time.monotonic() - t0
            if args.duration > 0 and elapsed >= args.duration:
                break
            chunk = bytearray()
            for _ in range(32):
                # Stamp monotonic 64-bit sequence ID inside whitened PID 0x1FFF payload
                base = bytearray(NULL_POOL[null_idx])
                struct.pack_into(">Q", base, 4, seq)
                chunk.extend(base)
                null_idx = (null_idx + 1) & 0xFF
                seq += 1
            try:
                os.write(out_fd, chunk)
            except BrokenPipeError:
                break

    elif args.file:
        with open(args.file, "rb") as f:
            raw = f.read()
        n_clip_pkts = len(raw) // TS_PKT_BYTES
        if n_clip_pkts == 0:
            raise RuntimeError(f"Empty TS file: {args.file}")
        clip_pkt_rate = n_clip_pkts / args.clip_duration

        emitted_video = 0
        clip_idx = 0
        null_idx = 0
        lead_in_s = 0.35

        while not stop:
            elapsed = time.monotonic() - t0
            if args.duration > 0 and elapsed >= args.duration:
                break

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

        max_buf_bytes = max(8, args.max_buf_pkts) * TS_PKT_BYTES
        buf = bytearray()
        null_idx = 0
        while not stop:
            elapsed = time.monotonic() - t0
            if args.duration > 0 and elapsed >= args.duration:
                break

            try:
                while len(buf) < max_buf_bytes:
                    data = os.read(in_fd, 8192)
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
        raise RuntimeError("Specify --file, --stdin, or --null-only")

    return 0


if __name__ == "__main__":
    sys.exit(main())
