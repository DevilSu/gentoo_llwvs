#!/usr/bin/env python3
"""Project Gentoo LLWVS - Stage 3 Native Zero-Browser Optical Stopwatch & Gray Barcode.

Replaces the Chrome HTML5 Canvas stopwatch with a direct native OpenCV HighGUI
(`cv2.imshow`) window (matching Stage 1's `screen_timer.py` display path) so we
can directly measure native glass-to-glass RF latency WITHOUT Chrome's ~28.8 ms
requestAnimationFrame / Viz GPU swap-chain overhead.

Renders the exact bit-identical 16-tile 12-bit 60 Hz Gray-code barcode +
HH:MM:SS.mmm digital clock consumed by `measure_phase_2_3_latency.py`.

Controls:
  q / ESC : quit
  f       : toggle fullscreen / windowed (e.g. side-by-side with run_ota_rx_window.py)
"""
import argparse
import datetime
import math
import time

import cv2
import numpy as np

TICK_MS = 1000.0 / 60.0


def render_timer_frame(canvas: np.ndarray, now_ms: float, show_ball: bool = True) -> np.ndarray:
    h, w = canvas.shape[:2]
    # Clear only active rows (much faster than zeroing entire canvas)
    if show_ball:
        canvas[int(h * 0.05):int(h * 0.38), :] = 0
    canvas[int(h * 0.61):int(h * 0.80), :] = 0

    if show_ball:
        t_s = now_ms / 1000.0
        # Sweeping vertical cyan bar
        bar_y0, bar_y1 = int(h * 0.06), int(h * 0.36)
        bx_bar = int(w * 0.08 + ((t_s * 0.65) % 1.0) * (w * 0.84))
        cv2.rectangle(canvas, (bx_bar - 6, bar_y0), (bx_bar + 6, bar_y1), (208, 192, 136), -1)
        # Bouncing white ball with rotating spoke
        cy = int(h * 0.21 + math.sin(t_s * 3.1) * (h * 0.10))
        cx = int(w * 0.50 + math.sin(t_s * 2.2) * (w * 0.35))
        rad = max(18, int(h * 0.04))
        cv2.circle(canvas, (cx, cy), rad, (244, 239, 236), -1, cv2.LINE_AA)
        ang = t_s * math.pi * 2.0
        cv2.line(canvas, (cx, cy), (int(cx + math.cos(ang) * rad), int(cy + math.sin(ang) * rad)), (64, 52, 46), 5, cv2.LINE_AA)

    # Human-auditable HH:MM:SS.mmm stopwatch (single host wall clock)
    dt = datetime.datetime.fromtimestamp(now_ms / 1000.0)
    txt = f"{dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}.{dt.microsecond // 1000:03d}"
    font = cv2.FONT_HERSHEY_DUPLEX
    scale = max(1.5, w / 285.0)
    thick = max(3, int(round(scale * 1.9)))
    (tw_txt, th_txt), _ = cv2.getTextSize(txt, font, scale, thick)
    tx = (w - tw_txt) // 2
    ty = int(h * 0.77)
    cv2.putText(canvas, txt, (tx, ty), font, scale, (255, 255, 255), thick, cv2.LINE_AA)

    # 16-tile self-calibrating 12-bit 60 Hz Gray-code optical barcode (low strip avoids ceiling glare!)
    bx0 = int(w * 0.08)
    bx1 = int(w * 0.92)
    by0 = int(h * 0.82)
    by1 = int(h * 0.93)
    span = bx1 - bx0
    tick = int(math.floor(now_ms / TICK_MS)) & 0x0FFF
    gray = tick ^ (tick >> 1)

    for t in range(16):
        x_a = bx0 + (t * span) // 16
        x_b = bx0 + ((t + 1) * span) // 16
        if t == 0:
            col = (0, 255, 0)       # Pure Green left fiducial (#00FF00)
        elif t == 1:
            col = (255, 255, 255)   # White dynamic calibration ref
        elif t == 2:
            col = (0, 0, 0)         # Black dynamic calibration ref
        elif t == 15:
            col = (255, 0, 255)     # Pure Magenta right fiducial (#FF00FF)
        else:
            bit = (gray >> (11 - (t - 3))) & 1
            col = (255, 255, 255) if bit else (0, 0, 0)
        canvas[by0:by1, x_a:x_b] = col

    # Subtle border around tile strip + caption
    cv2.rectangle(canvas, (bx0 - 2, by0 - 2), (bx1 + 2, by1 + 2), (64, 52, 46), 2)
    sub = "Gentoo LLWVS - Native cv2.imshow Optical Stopwatch & 12-Bit 60 Hz Gray Barcode (ESC/q: quit, f: fullscreen)"
    cv2.putText(canvas, sub, (bx0, min(h - 10, by1 + 28)), cv2.FONT_HERSHEY_SIMPLEX, max(0.48, w / 2300.0), (208, 192, 136), 1, cv2.LINE_AA)
    return canvas


def main():
    ap = argparse.ArgumentParser(description="Native Zero-Browser Optical Timer + 12-Bit Gray Barcode")
    ap.add_argument("--width", type=int, default=1280, help="Canvas width (default 1280, GPU-scaled fullscreen)")
    ap.add_argument("--height", type=int, default=720, help="Canvas height (default 720, GPU-scaled fullscreen)")
    ap.add_argument("--windowed", action="store_true", help="Start windowed instead of fullscreen")
    ap.add_argument("--no-ball", action="store_true", help="Hide moving ball/bar")
    ap.add_argument("--hz", type=float, default=60.0, help="Target blit rate Hz (default 60 tick-locked, no tearing)")
    args = ap.parse_args()

    win = "Gentoo LLWVS Native Optical Timer"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    fullscreen = not args.windowed
    if fullscreen:
        cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    else:
        cv2.resizeWindow(win, args.width, args.height)

    canvas = np.zeros((args.height, args.width, 3), dtype=np.uint8)
    period = 1.0 / max(30.0, args.hz)
    print(f"[NATIVE TIMER] Running ({args.width}x{args.height}, target {args.hz:.0f} Hz, fullscreen={fullscreen}). Press q/ESC to exit.")

    try:
        while True:
            t0 = time.monotonic()
            now_ms = time.time() * 1000.0
            render_timer_frame(canvas, now_ms, show_ball=not args.no_ball)
            cv2.imshow(win, canvas)
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q")):
                break
            if key == ord("f"):
                fullscreen = not fullscreen
                cv2.setWindowProperty(
                    win, cv2.WND_PROP_FULLSCREEN,
                    cv2.WINDOW_FULLSCREEN if fullscreen else cv2.WINDOW_NORMAL,
                )
            rem = period - (time.monotonic() - t0)
            if rem > 0.001:
                time.sleep(rem)
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
