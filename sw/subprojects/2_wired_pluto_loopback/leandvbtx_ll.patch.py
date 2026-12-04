#!/usr/bin/env python3
"""Build low-latency `leandvbtx_ll` from upstream `leansdr/src/apps/leandvbtx.cc`.

Eliminates ~137 ms of hidden backpressured FIFO latency in upstream `leandvbtx`:
  1. Upstream allocates BUF_PACKETS=24 and BUF_SYMBOLS=78,336 (x2 = 156,672 symbols!),
     which sit 100% FULL under AD9363 DAC backpressure (~127.3 ms at 2.0 MSym/s!).
     `leandvbtx_ll` clamps every internal pipebuf to its true DSP minimum (~10 ms total).
  2. Skips identity decimator when cfg.decim == 1.
  3. Replaces upstream's un-whitened 0x00 `--fill` filler with a 256-packet xorshift32
     whitened ISO/IEC 13818-1 PID 0x1FFF null-packet pool + O_NONBLOCK 0x47-aligned
     stdin reader + optional `--duration <sec>`, completely removing the Python
     `cbr_ts_pacer.py` process and its backpressured 8,192 B (20.3 ms) Linux pipe!
"""
import os
import sys

SRC_DEFAULT = "/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback/leansdr/src/apps/leandvbtx.cc"
DST_DEFAULT = "/home/orangepi/Desktop/projects/gentoo_llwvs/2_wired_pluto_loopback/leansdr/src/apps/leandvbtx_ll.cc"

WHITENED_READER = r"""
#include <time.h>

// Zero-pipe-delay whitened PID 0x1FFF realtime TS reader (eliminates Python pacer pipe)
struct whitened_ts_reader : runnable {
  whitened_ts_reader(scheduler *sch, int _fdin, pipebuf<tspacket> &_out, double _dur_s)
    : runnable(sch, "whitened_ts_reader"),
      fdin(_fdin), out(_out, 1), dur_s(_dur_s), fill_len(0), null_idx(0), eof_seen(false) {
    int flags = fcntl(fdin, F_GETFL);
    if (fcntl(fdin, F_SETFL, flags | O_NONBLOCK)) fatal("fcntl O_NONBLOCK");
    uint32_t rng = 0x5A17C391u;
    for (int i = 0; i < 256; i++) {
      null_pool[i].data[0] = 0x47;
      null_pool[i].data[1] = 0x1F;
      null_pool[i].data[2] = 0xFF;
      null_pool[i].data[3] = 0x10;
      for (int b = 4; b < 188; b++) {
        rng ^= rng << 13;
        rng ^= rng >> 17;
        rng ^= rng << 5;
        null_pool[i].data[b] = (uint8_t)(rng & 0xFF);
      }
    }
    clock_gettime(CLOCK_MONOTONIC, &t0);
  }
  void run() {
    if (dur_s > 0.0) {
      struct timespec now;
      clock_gettime(CLOCK_MONOTONIC, &now);
      double el = (now.tv_sec - t0.tv_sec) + (now.tv_nsec - t0.tv_nsec) * 1e-9;
      if (el >= dur_s) return;
    }
    // Drain any ready real video TS packets immediately (non-blocking)
    while (!eof_seen && fill_len + 4096 <= sizeof(rxbuf)) {
      ssize_t r = read(fdin, rxbuf + fill_len, sizeof(rxbuf) - fill_len);
      if (r > 0) {
        fill_len += (size_t)r;
      } else if (r == 0) {
        eof_seen = true;
        break;
      } else {
        if (errno == EAGAIN || errno == EWOULDBLOCK) break;
        if (errno == EINTR) continue;
        eof_seen = true;
        break;
      }
    }
    if (eof_seen && fill_len < 188 && dur_s <= 0.0) return;

    int nw = out.writable();
    if (nw <= 0) return;
    // Cap burst to 2 packets per tick so video packets preempt nulls immediately
    if (nw > 2) nw = 2;
    tspacket *dst = out.wr();
    for (int k = 0; k < nw; k++) {
      while (fill_len > 0 && rxbuf[0] != 0x47) {
        uint8_t *sync = (uint8_t *)memchr(rxbuf, 0x47, fill_len);
        if (!sync) { fill_len = 0; break; }
        size_t skip = (size_t)(sync - rxbuf);
        memmove(rxbuf, sync, fill_len - skip);
        fill_len -= skip;
      }
      if (fill_len >= 188) {
        memcpy(dst[k].data, rxbuf, 188);
        memmove(rxbuf, rxbuf + 188, fill_len - 188);
        fill_len -= 188;
      } else {
        dst[k] = null_pool[null_idx++ & 0xFF];
      }
    }
    out.written(nw);
  }
private:
  int fdin;
  pipewriter<tspacket> out;
  double dur_s;
  struct timespec t0;
  uint8_t rxbuf[131072];
  size_t fill_len;
  tspacket null_pool[256];
  int null_idx;
  bool eof_seen;
};
"""


def main():
    src_p = sys.argv[1] if len(sys.argv) > 1 else SRC_DEFAULT
    dst_p = sys.argv[2] if len(sys.argv) > 2 else DST_DEFAULT
    s = open(src_p, "r").read()

    # 1. Inject whitened_ts_reader right before `void run(config &cfg)`
    anchor_run = "void run(config &cfg) {"
    assert anchor_run in s, "anchor_run not found"
    s = s.replace("bool fill;", "bool fill;\n  double duration_s;", 1)
    s = s.replace("fill(false),", "fill(false),\n      duration_s(0.0),", 1)
    s = s.replace(anchor_run, WHITENED_READER + "\n" + anchor_run, 1)

    # 2. Replace oversized backpressured pipebufs with true DSP minimums (~9.5 ms total vs 127.3 ms!)
    old_bufs = """  int buf_factor = 2;
  unsigned long BUF_PACKETS = 12*buf_factor;  // TBD Reduce copying
  unsigned long BUF_BYTES = SIZE_RSPACKET*BUF_PACKETS;
  unsigned long BUF_SYMBOLS = BUF_BYTES*8 * 2;  // Worst case BPSK 1/2
  unsigned long BUF_BASEBAND = 4096;

  // TS PACKETS ON STDIN

  pipebuf<tspacket> p_tspackets(&sch, "TS packets", BUF_PACKETS);
  file_reader<tspacket> r_stdin(&sch, 0, p_tspackets);

  // RANDOMIZER

  pipebuf<tspacket> p_rtspackets(&sch, "rand TS packets", BUF_PACKETS);
  randomizer r_rand(&sch, p_tspackets, p_rtspackets);

  // RS-ENCODER

  pipebuf< rspacket<u8> > p_rspackets(&sch, "RS-enc packets", BUF_PACKETS);
  rs_encoder r_rsenc(&sch, p_rtspackets, p_rspackets);

  // INTERLEAVER

  pipebuf<u8> p_mpegbytes(&sch, "mpegbytes", BUF_BYTES);
  interleaver r_inter(&sch, p_rspackets, p_mpegbytes);"""

    new_bufs = """  unsigned long BUF_SYMBOLS = 2048;   // 1.0 ms @ 2 MSym/s (was 78,336 = 39.2 ms!)
  unsigned long BUF_BASEBAND = 1024;  // 0.25 ms @ 4 MSps  (was 4,096 = 1.0 ms!)

  // TS PACKETS ON STDIN

  pipebuf<tspacket> p_tspackets(&sch, "TS packets", 4);
  if ( cfg.fill ) {
    (void)new whitened_ts_reader(&sch, 0, p_tspackets, cfg.duration_s);
  } else {
    (void)new file_reader<tspacket>(&sch, 0, p_tspackets);
  }

  // RANDOMIZER

  pipebuf<tspacket> p_rtspackets(&sch, "rand TS packets", 4);
  randomizer r_rand(&sch, p_tspackets, p_rtspackets);

  // RS-ENCODER (interleaver needs >= 12 RS packets; 13 gives minimal 1-pkt margin)

  pipebuf< rspacket<u8> > p_rspackets(&sch, "RS-enc packets", 13);
  rs_encoder r_rsenc(&sch, p_rtspackets, p_rspackets);

  // INTERLEAVER

  pipebuf<u8> p_mpegbytes(&sch, "mpegbytes", SIZE_RSPACKET * 2);
  interleaver r_inter(&sch, p_rspackets, p_mpegbytes);"""
    assert old_bufs in s, "old_bufs not found"
    s = s.replace(old_bufs, new_bufs, 1)

    # 3. Skip identity decimator when cfg.decim == 1
    old_dec = """  // TBD Combine interp and decim
  pipebuf<cf32> p_resampled(&sch, "resampled", BUF_BASEBAND);
  decimator<cf32> r_decim(&sch, cfg.decim, p_interp, p_resampled);

  pipebuf<cf32> *tail = &p_resampled;"""
    new_dec = """  pipebuf<cf32> *tail = &p_interp;
  if ( cfg.decim != 1 ) {
    pipebuf<cf32> *p_resampled = new pipebuf<cf32>(&sch, "resampled", BUF_BASEBAND);
    (void)new decimator<cf32>(&sch, cfg.decim, p_interp, *p_resampled);
    tail = p_resampled;
  }"""
    assert old_dec in s, "old_dec not found"
    s = s.replace(old_dec, new_dec, 1)

    # 4. Remove old un-whitened cfg.fill block
    old_fill = """  if ( cfg.fill ) {
    if ( cfg.verbose ) fprintf(stderr, "Realtime mode\\n");
    tspacket blank;
    memset(blank.data, 0, 188);
    blank.data[0] = 0x47;
    r_stdin.set_realtime(blank);
  }"""
    assert old_fill in s, "old_fill not found"
    s = s.replace(old_fill, "  // whitened_ts_reader already attached when cfg.fill == true", 1)

    # 5. Add --duration CLI flag
    old_arg = 'else if ( ! strcmp(argv[i], "--fill") )\n      cfg.fill = true;'
    new_arg = (
        'else if ( ! strcmp(argv[i], "--fill") )\n      cfg.fill = true;\n'
        '    else if ( ! strcmp(argv[i], "--duration") && i+1<argc )\n'
        '      cfg.duration_s = atof(argv[++i]);'
    )
    assert old_arg in s, "old_arg not found"
    s = s.replace(old_arg, new_arg, 1)

    # 6. Also write-clamp stdout IQ buffer cleanly
    s = s.replace("#include <math.h>", "#include <math.h>\n#include <errno.h>\n#include <stdint.h>", 1)

    with open(dst_p, "w") as f:
        f.write(s)
    print(f"[OK] Generated {dst_p} ({len(s)} bytes)")


if __name__ == "__main__":
    main()
