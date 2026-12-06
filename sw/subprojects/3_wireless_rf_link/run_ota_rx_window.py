#!/usr/bin/env python3
"""Project Gentoo LLWVS - Stage 3 Standalone Native Low-Latency RF Window Player.

Bypasses the browser and MJPEG re-encoding completely:
  PlutoSDR #2 (usb:...) -> leandvb (--buf-factor 2, blind Costas)
  -> ts_udp_bridge (exact-PES C H.264 AU + Opus PID 0x0042 extractor over AF_UNIX)
  -> Video: GStreamer appsrc -> h264parse -> avdec_h264 (4-thread slice, GDR)
            -> videoconvert -> autovideosink sync=false (zero browser / zero JPEG loss!)
  -> Audio: OpusAudioRx (libopus FEC/PLC, 48 kHz mono) -> appsrc -> autoaudiosink sync=false

Run directly from a normal desktop terminal on the Linux Host PC.
Automatically asks any running :8080 web viewer to release usb:1.2.5 first.
"""
import argparse
import os
import pty
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
from opus_audio_rx import OpusAudioRx


def discover_pluto_uri() -> str:
    out = subprocess.check_output(["lsusb"], text=True)
    for line in out.splitlines():
        if "0456:b673" in line:
            parts = line.split()
            return f"usb:{int(parts[1])}.{int(parts[3].rstrip(':'))}.5"
    raise RuntimeError("No PlutoSDR (0456:b673) found on USB bus!")


def release_web_viewer_rx() -> bool:
    try:
        req = urllib.request.Request("http://127.0.0.1:8080/api/stop_rx", method="POST")
        with urllib.request.urlopen(req, timeout=1.5):
            print("[INFO] Released PlutoSDR #2 from :8080 web viewer.")
            time.sleep(0.4)
            return True
    except Exception:
        return False


def rearm_web_viewer_rx(cr: str):
    try:
        req = urllib.request.Request(f"http://127.0.0.1:8080/api/start_rx?mode=live&cr={cr}", method="POST")
        with urllib.request.urlopen(req, timeout=2.0):
            print("[INFO] Re-armed :8080 web viewer RX automatically.")
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser(description="Gentoo LLWVS Native Zero-JPEG RF Window")
    ap.add_argument("--cr", default="7/8", help="DVB-S code rate (7/8, 3/4, 2/3, 1/2)")
    ap.add_argument("--fs", type=int, default=4000000, help="Sample rate Hz (default 4000000)")
    ap.add_argument("--sr", type=int, default=2000000, help="Symbol rate sym/s (default 2000000)")
    ap.add_argument("--rx-b", type=int, default=16384, help="IIO block size samples")
    ap.add_argument("--rx-k", type=int, default=12, help="IIO empty reserve kernel buffers")
    ap.add_argument("--bf", type=int, default=2, help="leandvb --buf-factor (default 2)")
    ap.add_argument("--sink", default="autovideosink", help="GStreamer video sink (autovideosink, glimagesink, xvimagesink, waylandsink)")
    ap.add_argument("--no-audio", action="store_true", help="Disable live Opus PID 0x0042 audio playback")
    ap.add_argument("--audio-sink", default="pulsesink", help="GStreamer audio sink (pulsesink, autoaudiosink, pipewiresink, alsasink, fakesink)")
    ap.add_argument("--audio-buf-ms", type=int, default=25, help="Audio sink ring buffer in ms (default 25)")
    ap.add_argument("--audio-pid", default="0x0042", help="MPEG-TS PID for Opus audio (default 0x0042)")
    args = ap.parse_args()

    for b in ("/tmp/pluto_fullduplex_io", "/tmp/leandvb", "/tmp/ts_udp_bridge"):
        if not os.path.exists(b):
            sys.exit(f"[ERROR] Missing required binary: {b}")

    released_web = release_web_viewer_rx()
    uri = discover_pluto_uri()
    print(f"[NATIVE RX] Using PlutoSDR #2 on {uri} | CR {args.cr} | {args.fs/1e6:.2f} MSps | sink={args.sink}")

    sock_path = f"/tmp/gentoo_native_au_{os.getpid()}.sock"
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    au_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    au_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1048576)
    au_sock.bind(sock_path)
    au_sock.settimeout(0.25)

    aud_sock_path = f"/tmp/gentoo_native_aud_{os.getpid()}.sock"
    aud_sock = None
    aud_rx = None
    aud_pipeline = None
    aud_appsrc = None
    if os.path.exists(aud_sock_path):
        os.unlink(aud_sock_path)

    Gst.init(None)
    pipe_str = (
        "appsrc name=src is-live=true format=time do-timestamp=true "
        "caps=video/x-h264,stream-format=byte-stream,alignment=au ! "
        "h264parse ! "
        "avdec_h264 thread-type=slice max-threads=4 output-corrupt=true "
        "discard-corrupted-frames=false lowres=0 skip-frame=0 ! "
        f"videoconvert n-threads=4 ! {args.sink} sync=false"
    )
    pipeline = Gst.parse_launch(pipe_str)
    appsrc = pipeline.get_by_name("src")
    pipeline.set_state(Gst.State.PLAYING)

    if not args.no_audio:
        try:
            aud_rx = OpusAudioRx(sample_rate=48000, channels=1, framed=True)
            aud_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            aud_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
            aud_sock.bind(aud_sock_path)
            aud_sock.settimeout(0.05)

            sink_name = args.audio_sink
            if sink_name == "pulsesink" and Gst.ElementFactory.find("pulsesink") is None:
                sink_name = "autoaudiosink"
            buf_us = max(15, args.audio_buf_ms) * 1000
            lat_us = max(5, min(10, args.audio_buf_ms // 2)) * 1000

            aud_pipe_str = (
                "appsrc name=asrc is-live=true format=time do-timestamp=true "
                "max-bytes=3840 block=false "
                "caps=audio/x-raw,format=S16LE,layout=interleaved,rate=48000,channels=1 ! "
                "audioconvert ! audioresample ! "
                f"{sink_name} name=asink sync=false"
            )
            aud_pipeline = Gst.parse_launch(aud_pipe_str)
            aud_appsrc = aud_pipeline.get_by_name("asrc")
            if aud_appsrc.find_property("leaky-type") is not None:
                aud_appsrc.set_property("leaky-type", 2)  # downstream (drop oldest)
            asink = aud_pipeline.get_by_name("asink")

            def _tune_audio_sink(_bin, child, _name=None):
                try:
                    if child.find_property("buffer-time") is not None:
                        child.set_property("buffer-time", buf_us)
                    if child.find_property("latency-time") is not None:
                        child.set_property("latency-time", lat_us)
                    if child.find_property("provide-clock") is not None:
                        child.set_property("provide-clock", False)
                except Exception:
                    pass

            if asink is not None:
                _tune_audio_sink(None, asink)
                if isinstance(asink, Gst.Bin):
                    asink.connect("element-added", _tune_audio_sink)

            abus = aud_pipeline.get_bus()
            abus.add_signal_watch()
            abus.connect("message::error", lambda _b, m: print(f"\n[AUD WARN] {m.parse_error()[0]} (video continues)"))
            aud_pipeline.set_state(Gst.State.PLAYING)
            print(f"[NATIVE RX] Opus audio enabled ({aud_rx.version}, PID {args.audio_pid}, sink={sink_name}, buf={args.audio_buf_ms}ms)")
        except Exception as exc:
            print(f"[AUD WARN] Failed to start audio ({exc}); continuing video-only.")
            if aud_sock:
                aud_sock.close()
                aud_sock = None
            if aud_rx:
                aud_rx.close()
                aud_rx = None
            aud_pipeline = None
            aud_appsrc = None

    master_fd, slave_fd = pty.openpty()
    p_io = subprocess.Popen(
        ["/tmp/pluto_fullduplex_io", "-m", "rx", "-u", uri, "-b", str(args.rx_b), "-k", str(args.rx_k), "-p", "131072"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    p_dv = subprocess.Popen(
        ["/tmp/leandvb", "--s16", "-f", str(args.fs), "--sr", str(args.sr), "--cr", args.cr,
         "--anf", "0", "--sampler", "rrc", "--rrc-rej", "15", "--buf-factor", str(args.bf), "--fd-info", "2"],
        stdin=p_io.stdout, stdout=subprocess.PIPE, stderr=slave_fd, close_fds=True,
    )
    os.close(slave_fd)
    p_io.stdout.close()
    br_cmd = ["/tmp/ts_udp_bridge", sock_path, "0x0041"]
    if aud_sock is not None:
        br_cmd += ["--audio-sock", aud_sock_path, "--audio-pid", str(args.audio_pid), "--audio-hdr"]
    p_br = subprocess.Popen(
        br_cmd,
        stdin=p_dv.stdout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    p_dv.stdout.close()

    running = True
    au_cnt = 0
    rf = {"lock": 0, "mer": 0.0, "vber": 0.0, "cfo": 0.0}

    def au_loop():
        nonlocal au_cnt
        while running:
            try:
                data = au_sock.recv(262144)
            except socket.timeout:
                continue
            except OSError:
                break
            if data:
                appsrc.emit("push-buffer", Gst.Buffer.new_wrapped(data))
                au_cnt += 1

    def aud_loop():
        while running and aud_sock is not None and aud_rx is not None:
            try:
                dgram = aud_sock.recv(8192)
            except socket.timeout:
                plc = aud_rx.decode_timeout_plc(max_streak=2)
                if plc and aud_appsrc is not None:
                    aud_appsrc.emit("push-buffer", Gst.Buffer.new_wrapped(plc))
                continue
            except OSError:
                break
            if not dgram:
                continue
            for pcm in aud_rx.decode_datagram(dgram):
                if aud_appsrc is not None:
                    aud_appsrc.emit("push-buffer", Gst.Buffer.new_wrapped(pcm))

    def info_loop():
        buf = ""
        last_print = 0.0
        while running:
            try:
                chunk = os.read(master_fd, 4096).decode(errors="ignore")
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.strip()
                if line.startswith("LOCK "):
                    rf["lock"] = int(line.split()[1])
                elif line.startswith("MER "):
                    try: rf["mer"] = float(line.split()[1])
                    except ValueError: pass
                elif line.startswith("VBER "):
                    try: rf["vber"] = float(line.split()[1])
                    except ValueError: pass
                elif line.startswith("FREQ "):
                    try: rf["cfo"] = float(line.split()[1])
                    except ValueError: pass
            now = time.monotonic()
            if now - last_print >= 1.0:
                last_print = now
                aud_str = ""
                if aud_rx is not None:
                    at = aud_rx.get_telemetry()
                    if at["active"]:
                        aud_str = f" | AUD={at['packets']} ({at['rms_dbfs']:5.1f}dB {at['kbps']:4.1f}k lost={at['lost']})"
                    else:
                        aud_str = f" | AUD=idle ({at['packets']})"
                print(
                    f"\r[RF] LOCK={rf['lock']} | MER={rf['mer']:5.1f} dB | VBER={rf['vber']:.6f} "
                    f"| CFO={rf['cfo']:+6.0f} Hz | AUs={au_cnt:<6d}{aud_str}   ",
                    end="", flush=True,
                )

    threading.Thread(target=au_loop, daemon=True).start()
    if aud_sock is not None:
        threading.Thread(target=aud_loop, daemon=True).start()
    threading.Thread(target=info_loop, daemon=True).start()

    loop = GLib.MainLoop()

    def stop_all(*_):
        nonlocal running
        running = False
        if loop.is_running():
            loop.quit()

    bus = pipeline.get_bus()
    bus.add_signal_watch()
    bus.connect("message::error", lambda b, m: (print(f"\n[GST ERR] {m.parse_error()}"), stop_all()))
    bus.connect("message::eos", lambda b, m: stop_all())

    signal.signal(signal.SIGINT, stop_all)
    signal.signal(signal.SIGTERM, stop_all)
    print("[NATIVE RX] Window active — press Ctrl+C or close window to stop.")
    try:
        loop.run()
    finally:
        running = False
        print("\n[NATIVE RX] Stopping...")
        pipeline.set_state(Gst.State.NULL)
        if aud_pipeline is not None:
            aud_pipeline.set_state(Gst.State.NULL)
        for p in (p_br, p_dv, p_io):
            try: p.terminate()
            except Exception: pass
        for p in (p_br, p_dv, p_io):
            try: p.wait(timeout=1.5)
            except Exception: p.kill()
        try: os.close(master_fd)
        except OSError: pass
        try: au_sock.close()
        except OSError: pass
        if aud_sock is not None:
            try: aud_sock.close()
            except OSError: pass
        if aud_rx is not None:
            aud_rx.close()
        if os.path.exists(sock_path):
            os.unlink(sock_path)
        if os.path.exists(aud_sock_path):
            os.unlink(aud_sock_path)
        if released_web:
            time.sleep(0.3)
            rearm_web_viewer_rx(args.cr)


if __name__ == "__main__":
    main()
