#!/usr/bin/env python3
"""Shared low-latency Opus RF audio decoder (ctypes wrapper around system libopus.so.0).

Consumes datagrams emitted by `ts_udp_bridge --audio-sock <path> --audio-hdr`:
  8-byte big-endian header: uint16 seq | uint16 lost_before | uint32 pts90k_lo
  followed by exact raw RFC 6716 Opus payload bytes.

Supports:
  - Dynamic frame-size detection (5 / 10 / 20 / 40 / 60 ms @ 48 kHz mono)
  - RFC 6716 in-band LBRR FEC recovery (`decode_fec=1`) on 1-packet RF drops
  - Bounded Packet Loss Concealment (PLC) on burst fades without latency creep
  - Real-time RMS/peak dBFS VU metering and bitrate/loss telemetry
"""
import collections
import ctypes
import math
import struct
import threading
import time

MAX_FRAME_SAMPLES = 2880  # 60 ms @ 48 kHz


class OpusAudioRx:
    def __init__(self, sample_rate: int = 48000, channels: int = 1, framed: bool = True):
        self.sample_rate = int(sample_rate)
        self.channels = int(channels)
        self.framed = bool(framed)

        lib = ctypes.CDLL("libopus.so.0")
        lib.opus_get_version_string.argtypes = []
        lib.opus_get_version_string.restype = ctypes.c_char_p
        lib.opus_decoder_create.argtypes = [ctypes.c_int32, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        lib.opus_decoder_create.restype = ctypes.c_void_p
        lib.opus_decoder_destroy.argtypes = [ctypes.c_void_p]
        lib.opus_decoder_destroy.restype = None
        lib.opus_decode.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_int32,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_int,
            ctypes.c_int,
        ]
        lib.opus_decode.restype = ctypes.c_int
        lib.opus_packet_get_nb_samples.argtypes = [ctypes.c_char_p, ctypes.c_int32, ctypes.c_int32]
        lib.opus_packet_get_nb_samples.restype = ctypes.c_int

        self._lib = lib
        self.version = lib.opus_get_version_string().decode("ascii", errors="replace")
        err = ctypes.c_int(0)
        dec = lib.opus_decoder_create(self.sample_rate, self.channels, ctypes.byref(err))
        if not dec or err.value != 0:
            raise RuntimeError(f"opus_decoder_create failed: err={err.value}")
        self._dec = dec
        self._pcm_buf = (ctypes.c_int16 * (MAX_FRAME_SAMPLES * self.channels))()

        self._lock = threading.Lock()
        self.reset_stats()

    def reset_stats(self):
        with self._lock:
            self.packets = 0
            self.lost = 0
            self.fec_recovered = 0
            self.plc_frames = 0
            self.decode_errors = 0
            self.last_frame_samples = (self.sample_rate * 20) // 1000
            self.last_pkt_t = 0.0
            self.last_pts90k = 0
            self.timeout_plc_streak = 0
            self.last_pts_valid = False
            self.rms_dbfs = -60.0
            self.peak_dbfs = -60.0
            self._byte_hist = collections.deque(maxlen=150)

    def close(self):
        dec = getattr(self, "_dec", None)
        if dec:
            self._lib.opus_decoder_destroy(dec)
            self._dec = None

    def _decode_one(self, payload: bytes | None, frame_samples: int, decode_fec: int = 0) -> bytes:
        if not self._dec:
            return b""
        if frame_samples <= 0 or frame_samples > MAX_FRAME_SAMPLES:
            frame_samples = (self.sample_rate * 20) // 1000
        if payload is None:
            n = self._lib.opus_decode(self._dec, None, 0, self._pcm_buf, frame_samples, 0)
        else:
            n = self._lib.opus_decode(
                self._dec, payload, len(payload), self._pcm_buf, frame_samples, int(decode_fec)
            )
        if n <= 0:
            return b""
        return ctypes.string_at(self._pcm_buf, n * self.channels * 2)

    @staticmethod
    def _measure_dbfs(pcm_bytes: bytes) -> tuple[float, float]:
        n = len(pcm_bytes) // 2
        if n <= 0:
            return -60.0, -60.0
        samples = struct.unpack(f"<{n}h", pcm_bytes)
        acc = 0
        pk = 0
        for s in samples:
            a = -s if s < 0 else s
            if a > pk:
                pk = a
            acc += s * s
        rms = math.sqrt(acc / n) / 32768.0
        peak = pk / 32768.0
        rms_db = max(-60.0, 20.0 * math.log10(rms)) if rms > 1e-3 else -60.0
        peak_db = max(-60.0, 20.0 * math.log10(peak)) if peak > 1e-3 else -60.0
        return rms_db, peak_db

    def decode_datagram(self, dgram: bytes) -> list[bytes]:
        """Decode one AF_UNIX datagram into 1..N S16_LE PCM chunks (including FEC/PLC if needed)."""
        if not self._dec or not dgram:
            return []
        lost_before = 0
        pts90k = 0
        if self.framed:
            if len(dgram) <= 8:
                return []
            _seq, lost_before, pts90k = struct.unpack_from("!HHI", dgram, 0)
            payload = dgram[8:]
        else:
            payload = dgram

        nb_samp = self._lib.opus_packet_get_nb_samples(payload, len(payload), self.sample_rate)
        if nb_samp <= 0 or nb_samp > MAX_FRAME_SAMPLES:
            with self._lock:
                self.decode_errors += 1
            return []

        now = time.monotonic()
        with self._lock:
            dt = (now - self.last_pkt_t) if self.last_pkt_t > 0.0 else 999.0
            prev_samp = self.last_frame_samples
            prev_pts = self.last_pts90k
            pts_valid = self.last_pts_valid

        # If a long RF fade wraps the 4-bit MPEG-TS CC (mod 16), estimate true loss via 33-bit PTS
        reported_lost = lost_before
        if self.framed and pts_valid and dt > 0.16 and pts90k != 0:
            d_pts = (pts90k - prev_pts) & 0xFFFFFFFF
            step_pts = max(1, (nb_samp * 90000) // self.sample_rate)
            est = int(round(d_pts / step_pts)) - 1
            if 0 < est < 50000 and est > reported_lost:
                reported_lost = est

        out_chunks: list[bytes] = []
        fec_cnt = 0
        plc_cnt = 0

        # Recover brief drops without letting a long RF fade build stale audio latency
        if lost_before > 0 and dt <= 0.16:
            if lost_before == 1:
                c = self._decode_one(payload, prev_samp, decode_fec=1)
                if c:
                    out_chunks.append(c)
                    fec_cnt += 1
            elif lost_before <= 4:
                n_plc = min(2, lost_before - 1)
                for _ in range(n_plc):
                    c = self._decode_one(None, prev_samp, decode_fec=0)
                    if c:
                        out_chunks.append(c)
                        plc_cnt += 1
                c = self._decode_one(payload, prev_samp, decode_fec=1)
                if c:
                    out_chunks.append(c)
                    fec_cnt += 1

        main_pcm = self._decode_one(payload, nb_samp, decode_fec=0)
        if not main_pcm:
            with self._lock:
                self.decode_errors += 1
            return out_chunks
        out_chunks.append(main_pcm)

        rms_db, peak_db = self._measure_dbfs(main_pcm)
        with self._lock:
            self.packets += 1
            if reported_lost > 0:
                self.lost += reported_lost
            self.fec_recovered += fec_cnt
            self.plc_frames += plc_cnt
            self.last_frame_samples = nb_samp
            self.last_pkt_t = now
            self.last_pts90k = pts90k
            self.last_pts_valid = pts90k != 0
            self.timeout_plc_streak = 0
            # Fast attack, smooth decay VU response
            self.rms_dbfs = rms_db if rms_db > self.rms_dbfs else (0.72 * self.rms_dbfs + 0.28 * rms_db)
            self.peak_dbfs = peak_db if peak_db > self.peak_dbfs else (0.65 * self.peak_dbfs + 0.35 * peak_db)
            self._byte_hist.append((now, len(payload)))
        return out_chunks

    def decode_timeout_plc(self, max_streak: int = 2) -> bytes:
        """Emit up to `max_streak` soft PLC fade-out frames when RF packets pause briefly."""
        now = time.monotonic()
        with self._lock:
            if self.packets == 0 or (now - self.last_pkt_t) > 0.25 or self.timeout_plc_streak >= max_streak:
                if (now - self.last_pkt_t) > 0.4:
                    self.rms_dbfs = max(-60.0, self.rms_dbfs - 4.0)
                    self.peak_dbfs = max(-60.0, self.peak_dbfs - 5.0)
                return b""
            n_samp = self.last_frame_samples
            self.timeout_plc_streak += 1
            self.plc_frames += 1
        return self._decode_one(None, n_samp, decode_fec=0)

    def get_telemetry(self) -> dict:
        now = time.monotonic()
        with self._lock:
            while self._byte_hist and (now - self._byte_hist[0][0]) > 1.2:
                self._byte_hist.popleft()
            kbps = 0.0
            if len(self._byte_hist) >= 2:
                span = self._byte_hist[-1][0] - self._byte_hist[0][0]
                if span > 0.05 and (now - self._byte_hist[-1][0]) <= 1.0:
                    total_b = sum(b for (_, b) in self._byte_hist)
                    kbps = (total_b * 8.0) / span / 1000.0
            active = self.packets > 0 and (now - self.last_pkt_t) <= 0.8
            rms_out = self.rms_dbfs if active else -60.0
            peak_out = self.peak_dbfs if active else -60.0
            frame_ms = round((self.last_frame_samples * 1000.0) / self.sample_rate, 1)
            return {
                "active": active,
                "codec": "opus",
                "pid": "0x0042",
                "sample_rate": self.sample_rate,
                "channels": self.channels,
                "frame_ms": frame_ms,
                "packets": self.packets,
                "lost": self.lost,
                "fec_recovered": self.fec_recovered,
                "plc_frames": self.plc_frames,
                "decode_errors": self.decode_errors,
                "kbps": round(kbps, 1),
                "rms_dbfs": round(rms_out, 1),
                "peak_dbfs": round(peak_out, 1),
            }
