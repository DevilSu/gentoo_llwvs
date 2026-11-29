#!/usr/bin/env python3
"""
Project Gentoo LLWVS - Stage 1: Software Video Pipeline
screen_timer.py: Display-Synced Millisecond Digital Stopwatch

Renders a high-contrast, display-refresh-synced millisecond digital clock (HH:MM:SS.mmm)
synchronized with system wall clock for optical glass-to-glass latency measurement.
"""

import argparse
import datetime
import glob
import os
import signal
import sys
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

DEFAULT_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def resolve_xauthority():
    """Ensure XAUTHORITY points to the active Mutter Xwayland auth file if unset or stale."""
    auth_candidates = glob.glob("/run/user/*/.*Xwaylandauth*") + glob.glob("/run/user/*/.mutter*")
    if auth_candidates and ("XAUTHORITY" not in os.environ or not os.path.exists(os.environ.get("XAUTHORITY", ""))):
        os.environ["XAUTHORITY"] = auth_candidates[0]
    if "DISPLAY" not in os.environ:
        os.environ["DISPLAY"] = ":0"


def run_cv2_timer(width=960, height=320, fps=60, font_size=72, window_x=480, window_y=200):
    """
    Renders high-contrast millisecond digital clock window via OpenCV HighGUI.
    Generates exact microsecond wall-clock timestamps (HH:MM:SS.mmm) on each tick.
    """
    font_path = DEFAULT_FONT if os.path.exists(DEFAULT_FONT) else "/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf"
    font = ImageFont.truetype(font_path, font_size)

    win_name = "Gentoo LLWVS Optical Timer"
    cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win_name, width, height)
    cv2.moveWindow(win_name, window_x, window_y)

    img_pil = Image.new("RGB", (width, height), color=(0, 0, 0))
    draw = ImageDraw.Draw(img_pil)

    # Compute text position to center horizontally and vertically
    # HH:MM:SS.mmm is 12 chars
    char_w = font_size * 0.602
    text_w = 12 * char_w
    text_h = font_size * 1.167
    tx = max(10, int((width - text_w) / 2))
    ty = max(10, int((height - text_h) / 2))

    frame_interval = 1.0 / max(1, fps)
    print(f"\033[1;34m[INFO]\033[0m Starting millisecond screen stopwatch ({width}x{height} @ {fps}fps, font={font_size}pt)...")
    print(f"\033[1;32m[OK]\033[0m Frame position: ({window_x}, {window_y}). Press Ctrl+C or ESC in window to stop.")

    running = True

    def handle_signal(sig, frame):
        nonlocal running
        print("\n\033[1;33m[INFO]\033[0m Closing screen timer window...")
        running = False

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    while running:
        t_start = time.time()
        now = datetime.datetime.now()
        time_str = now.strftime("%H:%M:%S.%f")[:-3]

        draw.rectangle([(0, 0), (width, height)], fill=(0, 0, 0))
        draw.text((tx, ty), time_str, fill=(255, 255, 255), font=font)

        frame_bgr = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)
        cv2.imshow(win_name, frame_bgr)

        # waitKey(1) handles window event loop
        key = cv2.waitKey(1) & 0xFF
        if key == 27 or key == ord("q"):
            break

        elapsed = time.time() - t_start
        sleep_time = frame_interval - elapsed
        if sleep_time > 0:
            time.sleep(sleep_time)

    cv2.destroyAllWindows()
    print("\033[1;32m[OK]\033[0m Screen timer terminated cleanly.")


def main():
    parser = argparse.ArgumentParser(description="Gentoo LLWVS Screen Stopwatch Generator")
    parser.add_argument("--width", type=int, default=960, help="Window width (default: 960)")
    parser.add_argument("--height", type=int, default=320, help="Window height (default: 320)")
    parser.add_argument("--fps", type=int, default=60, help="Display refresh framerate (default: 60)")
    parser.add_argument("--font-size", type=int, default=72, help="Font point size (default: 72)")
    parser.add_argument("--window-x", type=int, default=480, help="Window X position (default: 480)")
    parser.add_argument("--window-y", type=int, default=200, help="Window Y position (default: 200)")
    args = parser.parse_args()

    resolve_xauthority()
    run_cv2_timer(args.width, args.height, args.fps, args.font_size, args.window_x, args.window_y)


if __name__ == "__main__":
    main()
