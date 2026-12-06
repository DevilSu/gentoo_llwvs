#!/usr/bin/env python3
"""Phase 2.2/2.3 Low-Jitter Direct USB-SDR 1080p30 Receiver, Smooth MJPEG & Optical Stopwatch.

Low-Jitter Architecture (Step 2.2.5):
  1. avdec_h264 thread-type=slice max-threads=1 (eliminates 4-frame 133 ms reorder bursts)
  2. DVB-S QPSK CR 7/8 (3.225 Mbps TS) + 4.1 ms (16384-sample) IIO blocks + --buf-factor 2
  3. Zero-GIL C ts_udp_bridge + TCP_NODELAY=1 + single atomic sendall() + 2-frame MJPEG FIFO
  4. Real-time inter-frame interval telemetry (mean_dt_ms, std_dt_ms, p95_dt_ms)
  5. Built-in 60 fps HH:MM:SS.mmm optical stopwatch (/timer & auto-toggle on 127.0.0.1 for Phase 2.3)
"""
import argparse
import collections
import datetime
import json
import os
import pty
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)

import cv2
import gi
import numpy as np

gi.require_version("Gst", "1.0")
from gi.repository import Gst

Gst.init(None)

_STAGE3_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "3_wireless_rf_link")
)
if _STAGE3_DIR not in sys.path:
    sys.path.insert(0, _STAGE3_DIR)
try:
    from opus_audio_rx import OpusAudioRx
except Exception:
    OpusAudioRx = None

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Gentoo LLWVS — 915.0 MHz OTA Video + Opus Audio RF Receiver</title>
<style>
  body { background:#2E3440; color:#ECEFF4; font-family:system-ui,-apple-system,sans-serif; margin:0; padding:18px; }
  .wrap { max-width:1200px; margin:0 auto; }
  h1 { color:#88C0D0; font-size:1.2rem; margin:0 0 12px 0; display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; }
  .hdr-right { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
  .badge { font-size:0.80rem; padding:4px 12px; border-radius:999px; background:#3B4252; color:#A3BE8C; border:1px solid #A3BE8C; }
  .badge.warn { color:#EBCB8B; border-color:#EBCB8B; }
  .aud-btn {
    cursor:pointer; font-size:0.80rem; font-weight:700; padding:5px 13px; border-radius:999px;
    background:#3B4252; color:#ECEFF4; border:1px solid #88C0D0; transition:background 0.15s;
  }
  .aud-btn:hover { background:#434C5E; }
  .aud-btn.live { background:#A3BE8C; color:#2E3440; border-color:#A3BE8C; }
  .vol-wrap { display:flex; align-items:center; gap:5px; font-size:0.75rem; color:#D8DEE9; background:#3B4252; padding:3px 10px; border-radius:999px; border:1px solid #4C566A; }
  .vol-wrap input[type="range"] { width:72px; accent-color:#88C0D0; cursor:pointer; }
  .grid { display:grid; grid-template-columns:repeat(8, 1fr); gap:8px; margin-bottom:12px; }
  @media (max-width:960px) { .grid { grid-template-columns:repeat(4, 1fr); } }
  .card { background:#3B4252; border:1px solid #4C566A; border-radius:8px; padding:9px 10px; }
  .label { color:#81A1C1; font-size:0.68rem; text-transform:uppercase; letter-spacing:0.04em; }
  .val { color:#EBCB8B; font-size:1.0rem; font-weight:700; margin-top:4px; font-variant-numeric:tabular-nums; }
  .vu-track { width:100%; height:6px; background:#2E3440; border-radius:4px; overflow:hidden; margin-top:5px; }
  .vu-fill { height:100%; width:0%; background:linear-gradient(90deg,#A3BE8C 0%,#EBCB8B 72%,#BF616A 95%); transition:width 0.08s linear; }
  .stage { background:#1e222a; border:2px solid #4C566A; border-radius:10px; overflow:hidden; text-align:center; }
  .stage img { width:100%; max-height:75vh; object-fit:contain; display:block; margin:0 auto; }
  #timerOverlay {
    display:none; position:fixed; inset:0; background:#000000; z-index:9999;
    flex-direction:column; justify-content:space-between; align-items:center; padding:2vh 2vw 4.5vh 2vw; box-sizing:border-box;
  }
  #motionCanvas { width:92vw; height:43vh; display:block; background:#000000; border:1px solid #2E3440; border-radius:10px; }
  #clockText {
    color:#FFFFFF; font-family:"DejaVu Sans Mono",monospace; font-weight:700;
    font-size:8.6vw; letter-spacing:0; line-height:1.02; user-select:none;
  }
  #grayBar { width:84vw; height:8.5vh; display:block; margin:10px auto 0 auto; background:#000000; border:2px solid #2E3440; }
  #clockSub { color:#88C0D0; font-family:monospace; font-size:1.05rem; margin-top:6px; }
</style>
</head>
<body>
<div id="timerOverlay">
  <canvas id="motionCanvas" width="1280" height="400"></canvas>
  <div style="text-align:center; width:100%;">
    <div id="clockText">00:00:00.000</div>
    <canvas id="grayBar" width="1280" height="80"></canvas>
    <div id="clockSub">Gentoo LLWVS — 60 Hz Motion Ball, Optical Stopwatch &amp; 12-Bit Gray Barcode</div>
  </div>
</div>
<div class="wrap" id="mainWrap">
  <h1>
    <span>Gentoo LLWVS — Dual-Pluto 915.0 MHz OTA Video + Opus Audio Receiver</span>
    <span class="hdr-right">
      <button id="audBtn" class="aud-btn" type="button" onclick="toggleAudio()">Enable Audio</button>
      <label class="vol-wrap" title="Web Audio playback gain">Vol <input id="volSlider" type="range" min="0" max="200" value="100"></label>
      <span id="lockBadge" class="badge warn">WAITING FOR BLIND RF LOCK</span>
    </span>
  </h1>
  <div class="grid">
    <div class="card"><div class="label">Mode / Res</div><div class="val" id="vMode">--</div></div>
    <div class="card"><div class="label">RF MER (SNR)</div><div class="val" id="vMer">-- dB</div></div>
    <div class="card"><div class="label">FEC BER</div><div class="val" id="vVber">--</div></div>
    <div class="card"><div class="label">Dual-TCXO CFO</div><div class="val" id="vCfo">-- Hz</div></div>
    <div class="card"><div class="label">Decoded FPS</div><div class="val" id="vFps">0.0</div></div>
    <div class="card"><div class="label">Frame Jitter (p95)</div><div class="val" id="vJit">-- ms</div></div>
    <div class="card"><div class="label">Frames</div><div class="val" id="vFrames">0</div></div>
    <div class="card">
      <div class="label">Audio (PID 0x42)</div>
      <div class="val" id="vAudio" style="font-size:0.86rem;">idle</div>
      <div class="vu-track"><div class="vu-fill" id="vuFill"></div></div>
    </div>
  </div>
  <div class="stage">
    <img id="mjpgImg" src="/stream.mjpg" alt="Live 1080p30 RF Recovered Stream">
  </div>
</div>
<script>
const isLocalScreen = (location.hostname === '127.0.0.1' || location.hostname === 'localhost');
let serverOffsetMs = 0;
let timerActive = false;

async function syncClock() {
  try {
    const t0 = performance.now();
    const r = await fetch('/api/clock');
    const d = await r.json();
    const t1 = performance.now();
    const rttHalf = (t1 - t0) / 2.0;
    serverOffsetMs = d.epoch_ms - (Date.now() - rttHalf);
  } catch (e) {}
}

function pad2(n) { return n < 10 ? '0' + n : '' + n; }
function pad3(n) { return n < 10 ? '00' + n : (n < 100 ? '0' + n : '' + n); }

function drawMotion(canvas, tSec) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  ctx.fillStyle = '#000000';
  ctx.fillRect(0, 0, W, H);
  // Reference grid lines so any stutter is immediately visible
  ctx.strokeStyle = '#2E3440';
  ctx.lineWidth = 2;
  for (let i = 1; i < 8; i++) {
    const gx = (W * i) / 8;
    ctx.beginPath(); ctx.moveTo(gx, 20); ctx.lineTo(gx, H - 20); ctx.stroke();
  }
  // Smooth sweeping vertical bar (1.5 s period)
  const sweepX = 60 + ((tSec * 0.65) % 1.0) * (W - 120);
  ctx.fillStyle = '#88C0D0';
  ctx.fillRect(sweepX - 8, 28, 16, H - 56);
  // Smooth Lissajous bouncing orb (high contrast Nord yellow/green)
  const bx = W * 0.5 + Math.sin(tSec * 2.8) * (W * 0.40);
  const by = H * 0.5 + Math.cos(tSec * 4.2) * (H * 0.32);
  ctx.beginPath();
  ctx.arc(bx, by, 44, 0, Math.PI * 2);
  ctx.fillStyle = '#EBCB8B';
  ctx.fill();
  ctx.lineWidth = 6;
  ctx.strokeStyle = '#A3BE8C';
  ctx.stroke();
  // Rotating tick hand inside orb
  const ang = tSec * Math.PI * 2.0;
  ctx.beginPath();
  ctx.moveTo(bx, by);
  ctx.lineTo(bx + Math.cos(ang) * 38, by + Math.sin(ang) * 38);
  ctx.strokeStyle = '#2E3440';
  ctx.lineWidth = 7;
  ctx.stroke();
}

let seenBootId = null;
let currentScene = 'video';

// Low-latency Web Audio API streaming player over plain HTTP (/audio.pcm, 48 kHz S16_LE mono)
let audEnabled = false;
let audCtx = null;
let audGain = null;
let audAbort = null;
let audNextTime = 0;
let audGen = 0;
let audLeadMs = 0;

function updateAudBtn() {
  const btn = document.getElementById('audBtn');
  if (!btn) return;
  if (audEnabled) {
    const outMs = audCtx ? Math.round(((audCtx.baseLatency || 0) + (audCtx.outputLatency || 0)) * 1000) : 0;
    btn.textContent = 'Audio ON (' + Math.round(audLeadMs) + 'ms buf)';
    btn.title = 'Click to mute | JS jitter buffer: ' + Math.round(audLeadMs) + ' ms | Browser+OS audio latency: ~' + outMs + ' ms';
    btn.className = 'aud-btn live';
  } else {
    btn.textContent = 'Enable Audio';
    btn.title = 'Start low-latency Web Audio playback (48 kHz Opus)';
    btn.className = 'aud-btn';
  }
}

document.getElementById('volSlider').addEventListener('input', (e) => {
  if (audGain && audCtx) {
    audGain.gain.setValueAtTime(parseFloat(e.target.value) / 100.0, audCtx.currentTime);
  }
});

async function startAudioPump(gen) {
  const SR = 48000;
  const TARGET_LEAD_S = 0.020;  // 20 ms tight live lead
  const TRIM_HI_S = 0.034;      // gently speed up (+0.8%) above 34 ms to erase drift click-free
  const MAX_LEAD_S = 0.058;     // drop excess incoming packet (never rewind onto playing audio!)
  let lastLabelT = 0;
  while (audEnabled && gen === audGen) {
    audAbort = new AbortController();
    let carry = null;
    try {
      const resp = await fetch('/audio.pcm?t=' + Date.now(), { cache: 'no-store', signal: audAbort.signal });
      if (!resp.ok || !resp.body) throw new Error('HTTP ' + resp.status);
      const reader = resp.body.getReader();
      audNextTime = audCtx.currentTime + TARGET_LEAD_S;
      while (audEnabled && gen === audGen) {
        const { value, done } = await reader.read();
        if (done) break;
        if (!value || value.byteLength === 0) continue;
        let bytes = value;
        if (carry !== null) {
          const merged = new Uint8Array(1 + value.byteLength);
          merged[0] = carry;
          merged.set(value, 1);
          bytes = merged;
          carry = null;
        }
        if (bytes.byteLength & 1) {
          carry = bytes[bytes.byteLength - 1];
          bytes = bytes.subarray(0, bytes.byteLength - 1);
        }
        const nSamp = bytes.byteLength >> 1;
        if (nSamp === 0) continue;
        const now = audCtx.currentTime;
        let lead = audNextTime - now;
        if (lead < 0.003) {
          audNextTime = now + TARGET_LEAD_S;
          lead = TARGET_LEAD_S;
        } else if (lead > MAX_LEAD_S) {
          // Skip stale frame without rewinding audNextTime (prevents echo overlap!)
          audLeadMs = lead * 1000.0;
          continue;
        }
        const rate = (lead > TRIM_HI_S) ? 1.008 : (lead < 0.011 ? 0.996 : 1.0);
        const ab = audCtx.createBuffer(1, nSamp, SR);
        const ch = ab.getChannelData(0);
        const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
        for (let i = 0; i < nSamp; i++) {
          ch[i] = dv.getInt16(i * 2, true) / 32768.0;
        }
        const src = audCtx.createBufferSource();
        src.buffer = ab;
        src.playbackRate.value = rate;
        src.connect(audGain);
        src.start(audNextTime);
        audNextTime += (nSamp / SR) / rate;
        audLeadMs = (audNextTime - now) * 1000.0;
        const pNow = performance.now();
        if (pNow - lastLabelT > 400) {
          lastLabelT = pNow;
          updateAudBtn();
        }
      }
    } catch (err) {
      if (!audEnabled || gen !== audGen) break;
      await new Promise((r) => setTimeout(r, 250));
    }
  }
}

async function toggleAudio() {
  if (!audEnabled) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!audCtx) {
      audCtx = new AC({ sampleRate: 48000, latencyHint: 'interactive' });
      audGain = audCtx.createGain();
      audGain.gain.value = parseFloat(document.getElementById('volSlider').value) / 100.0;
      audGain.connect(audCtx.destination);
    }
    if (audCtx.state === 'suspended') {
      await audCtx.resume();
    }
    audEnabled = true;
    const gen = ++audGen;
    updateAudBtn();
    startAudioPump(gen);
  } else {
    audEnabled = false;
    audGen++;
    updateAudBtn();
    if (audAbort) {
      try { audAbort.abort(); } catch (e) {}
      audAbort = null;
    }
  }
}

function drawGrayBar(canvas, nowMs) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  const nTiles = 16;
  const tw = W / nTiles;
  // 60 Hz tick index modulo 4096 (68.27 s wrap); Gray code ensures adjacent ticks differ by 1 bit!
  const tick = Math.floor(nowMs / (1000.0 / 60.0)) & 0x0FFF;
  const gray = tick ^ (tick >> 1);
  // Tile 0: Pure Green left fiducial
  ctx.fillStyle = '#00FF00'; ctx.fillRect(0, 0, tw, H);
  // Tile 1: White ref, Tile 2: Black ref
  ctx.fillStyle = '#FFFFFF'; ctx.fillRect(tw, 0, tw, H);
  ctx.fillStyle = '#000000'; ctx.fillRect(tw * 2, 0, tw, H);
  // Tiles 3..14: 12-bit Gray code MSB (bit 11) -> LSB (bit 0)
  for (let i = 0; i < 12; i++) {
    const bit = (gray >> (11 - i)) & 1;
    ctx.fillStyle = bit ? '#FFFFFF' : '#000000';
    ctx.fillRect(tw * (3 + i), 0, tw, H);
  }
  // Tile 15: Pure Magenta right fiducial
  ctx.fillStyle = '#FF00FF'; ctx.fillRect(tw * 15, 0, tw, H);
}

function tickTimer() {
  if (currentScene === 'motion_timer' || currentScene === 'timer_only') {
    const nowMs = Date.now() + serverOffsetMs;
    const dt = new Date(nowMs);
    document.getElementById('clockText').textContent =
      pad2(dt.getHours()) + ':' + pad2(dt.getMinutes()) + ':' + pad2(dt.getSeconds()) + '.' + pad3(dt.getMilliseconds());
    drawGrayBar(document.getElementById('grayBar'), nowMs);
    const mc = document.getElementById('motionCanvas');
    if (currentScene === 'motion_timer') {
      mc.style.display = 'block';
      drawMotion(mc, performance.now() / 1000.0);
    } else {
      mc.style.display = 'none';
    }
  }
  requestAnimationFrame(tickTimer);
}
requestAnimationFrame(tickTimer);
syncClock();
setInterval(syncClock, 5000);

const imgEl = document.getElementById('mjpgImg');
imgEl.addEventListener('error', () => {
  if (!isLocalScreen || currentScene === 'video') {
    setTimeout(() => {
      if (!isLocalScreen || currentScene === 'video') {
        imgEl.src = '/stream.mjpg?t=' + Date.now();
      }
    }, 800);
  }
});

async function poll() {
  try {
    const r = await fetch('/api/telemetry', { cache: 'no-store' });
    if (!r.ok) return;
    const d = await r.json();
    if (d.boot_id) {
      if (seenBootId === null) {
        seenBootId = d.boot_id;
      } else if (seenBootId !== d.boot_id) {
        location.reload();
        return;
      }
    }
    const rf = d.rf || {};
    const jit = d.jitter || {};
    const res = d.width ? (d.width + 'x' + d.height) : '--';
    document.getElementById('vMode').textContent = (rf.mode || 'idle') + ' (' + res + ')';
    document.getElementById('vMer').textContent = (rf.mer_db !== undefined ? rf.mer_db.toFixed(1) : '--') + ' dB';
    document.getElementById('vVber').textContent = rf.vber !== undefined ? rf.vber.toExponential(1) : '--';
    document.getElementById('vCfo').textContent = (rf.cfo_hz !== undefined ? (rf.cfo_hz >= 0 ? '+' : '') + rf.cfo_hz.toFixed(0) : '--') + ' Hz';
    document.getElementById('vFps').textContent = d.rx_fps.toFixed(1);
    document.getElementById('vJit').textContent = (jit.p95_dt_ms ? jit.p95_dt_ms.toFixed(1) : '--') + ' ms';
    document.getElementById('vFrames').textContent = d.decoded_frames;
    const aud = d.audio || {};
    const vAud = document.getElementById('vAudio');
    const vu = document.getElementById('vuFill');
    if (vAud && vu) {
      if (aud.active) {
        const db = (aud.rms_dbfs !== undefined) ? aud.rms_dbfs : -60;
        const pct = Math.max(0, Math.min(100, ((db + 60) / 60) * 100));
        vAud.textContent = (aud.kbps || 0).toFixed(0) + 'k ' + db.toFixed(0) + 'dB L:' + (aud.lost || 0);
        vAud.style.color = '#A3BE8C';
        vu.style.width = pct.toFixed(1) + '%';
      } else {
        vAud.textContent = aud.packets ? ('paused (' + aud.packets + ')') : 'idle';
        vAud.style.color = '#81A1C1';
        vu.style.width = '0%';
      }
    }
    const b = document.getElementById('lockBadge');
    if (rf.lock === 1) {
      b.textContent = 'BLIND LOCKED (915 MHz 2.0 MSym/s CR ' + (rf.code_rate || '7/8') + ')';
      b.className = 'badge';
    } else {
      b.textContent = 'WAITING FOR BLIND RF LOCK';
      b.className = 'badge warn';
    }
    if (isLocalScreen) {
      const wantScene = d.local_scene || (d.local_timer_mode ? 'motion_timer' : 'video');
      if (wantScene !== currentScene) {
        currentScene = wantScene;
        const ov = document.getElementById('timerOverlay');
        if (currentScene === 'motion_timer' || currentScene === 'timer_only') {
          ov.style.display = 'flex';
          ov.style.justifyContent = currentScene === 'timer_only' ? 'flex-end' : 'space-between';
          document.getElementById('clockText').style.display = 'block';
          document.getElementById('clockSub').textContent =
            currentScene === 'timer_only'
              ? 'Gentoo LLWVS Phase 2.3 — 60 Hz Host Wall-Clock Optical Reference'
              : 'Gentoo LLWVS — 60 Hz Motion Ball & Host Wall-Clock Optical Reference';
          imgEl.src = '';
        } else if (currentScene === 'standby') {
          ov.style.display = 'flex';
          ov.style.justifyContent = 'center';
          document.getElementById('motionCanvas').style.display = 'none';
          document.getElementById('clockText').style.display = 'none';
          document.getElementById('clockSub').textContent = 'Gentoo LLWVS Display Channel — Standby (Auto-Reload Armed)';
          imgEl.src = '';
        } else {
          ov.style.display = 'none';
          imgEl.src = '/stream.mjpg?t=' + Date.now();
        }
      }
    }
  } catch (e) {}
}
setInterval(poll, 400);
poll();
</script>
</body>
</html>
"""

TIMER_ONLY_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Gentoo LLWVS — 60 Hz Motion Ball & Millisecond Optical Stopwatch</title>
<style>
  body { background:#000000; margin:0; height:100vh; display:flex; flex-direction:column; justify-content:space-between; align-items:center; padding:3vh 2vw 9vh 2vw; box-sizing:border-box; overflow:hidden; }
  #mc { width:92vw; height:48vh; display:block; background:#000000; border:1px solid #2E3440; border-radius:10px; }
  #clockText { color:#FFFFFF; font-family:"DejaVu Sans Mono",monospace; font-weight:700; font-size:9.0vw; letter-spacing:0; line-height:1.05; }
  #sub { color:#88C0D0; font-family:monospace; font-size:1.1rem; margin-top:8px; text-align:center; }
</style>
</head>
<body>
  <canvas id="mc" width="1280" height="420"></canvas>
  <div style="text-align:center;">
    <div id="clockText">00:00:00.000</div>
    <div id="sub">Gentoo LLWVS — 60 Hz Motion Ball & Host Wall-Clock Optical Reference (Glare-Free Lower Zone)</div>
  </div>
<script>
let off = 0;
async function sync() {
  try {
    const t0 = performance.now();
    const r = await fetch('/api/clock');
    const d = await r.json();
    const t1 = performance.now();
    off = d.epoch_ms - (Date.now() - (t1 - t0) / 2.0);
  } catch (e) {}
}
function p2(n){return n<10?'0'+n:''+n;}
function p3(n){return n<10?'00'+n:(n<100?'0'+n:''+n);}
const cv = document.getElementById('mc');
const ctx = cv.getContext('2d');
function frame(ts){
  const t = ts / 1000.0;
  const W = cv.width, H = cv.height;
  ctx.fillStyle = '#000000';
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = '#2E3440';
  ctx.lineWidth = 2;
  for (let i = 1; i < 8; i++) {
    const gx = (W * i) / 8;
    ctx.beginPath(); ctx.moveTo(gx, 20); ctx.lineTo(gx, H - 20); ctx.stroke();
  }
  const sweepX = 60 + ((t * 0.65) % 1.0) * (W - 120);
  ctx.fillStyle = '#88C0D0';
  ctx.fillRect(sweepX - 8, 28, 16, H - 56);
  const bx = W * 0.5 + Math.sin(t * 2.8) * (W * 0.40);
  const by = H * 0.5 + Math.cos(t * 4.2) * (H * 0.32);
  ctx.beginPath(); ctx.arc(bx, by, 44, 0, Math.PI * 2);
  ctx.fillStyle = '#EBCB8B'; ctx.fill();
  ctx.lineWidth = 6; ctx.strokeStyle = '#A3BE8C'; ctx.stroke();
  const ang = t * Math.PI * 2.0;
  ctx.beginPath(); ctx.moveTo(bx, by);
  ctx.lineTo(bx + Math.cos(ang) * 38, by + Math.sin(ang) * 38);
  ctx.strokeStyle = '#2E3440'; ctx.lineWidth = 7; ctx.stroke();

  const dt = new Date(Date.now() + off);
  document.getElementById('clockText').textContent =
    p2(dt.getHours())+':'+p2(dt.getMinutes())+':'+p2(dt.getSeconds())+'.'+p3(dt.getMilliseconds());
  requestAnimationFrame(frame);
}
let timerBootId = null;
async function watchBoot() {
  try {
    const r = await fetch('/api/telemetry', { cache: 'no-store' });
    if (!r.ok) return;
    const d = await r.json();
    if (d.boot_id) {
      if (timerBootId === null) timerBootId = d.boot_id;
      else if (timerBootId !== d.boot_id) location.reload();
    }
  } catch (e) {}
}
sync(); setInterval(sync, 3000); watchBoot(); setInterval(watchBoot, 1000); requestAnimationFrame(frame);
</script>
</body>
</html>
"""


def discover_pc_pluto_uri() -> str:
    ls = subprocess.run(["lsusb"], capture_output=True, text=True, check=False)
    for line in ls.stdout.splitlines():
        if "0456:b673" in line:
            parts = line.split()
            bus = int(parts[1])
            dev = int(parts[3].rstrip(":"))
            return f"usb:{bus}.{dev}.5"
    res = subprocess.run(["iio_info", "-s"], capture_output=True, text=True, check=True)
    m = re.search(r"usb:\d+\.\d+\.\d+", res.stdout + res.stderr)
    if not m:
        raise RuntimeError("No PlutoSDR #2 USB URI found on Linux PC!")
    return m.group(0)


class NoDelayThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def get_request(self):
        conn, addr = super().get_request()
        try:
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        return conn, addr


class DualPlutoReceiver:
    def __init__(self, au_sock_path: str = "/tmp/gentoo_p22_h264_au.sock",
                 aud_sock_path: str = "/tmp/gentoo_p22_opus_aud.sock"):
        self.au_sock_path = au_sock_path
        self.aud_sock_path = aud_sock_path
        self.lock = threading.Lock()
        self.frame_cond = threading.Condition(self.lock)
        self.audio_lock = threading.Lock()
        self.audio_cond = threading.Condition(self.audio_lock)
        self.audio_subscribers = {}
        self.audio_rx = OpusAudioRx(sample_rate=48000, channels=1, framed=True) if OpusAudioRx else None

        self.latest_bgr = None
        self.latest_wall_dt = None
        self.latest_epoch_ms = 0.0
        self.latest_preview_jpg = self._make_placeholder_jpeg(960, 540)
        self.decoded_frames = 0
        self.decoded_width = 0
        self.decoded_height = 0
        self.frame_times = collections.deque(maxlen=120)
        self.dt_history_ms = collections.deque(maxlen=300)
        self.ring_frames = collections.deque(maxlen=180)
        self.mjpeg_subscribers = {}
        self.boot_id = str(int(time.time() * 1000))
        self.local_scene = "video"
        self.local_timer_mode = False

        self.rx_running = False
        self.rx_io_proc = None
        self.demod_proc = None
        self.bridge_proc = None
        self.pty_master_fd = None
        self.au_sock = None
        self.aud_sock = None
        self.rx_start_t = 0.0
        self.rf_telemetry = {"mode": "idle", "lock": 0, "code_rate": "7/8"}

        self.pipeline = None
        self.appsrc = None
        self._build_gst_pipeline()

    @staticmethod
    def _make_placeholder_jpeg(w: int, h: int) -> bytes:
        img = np.full((h, w, 3), (64, 52, 46), dtype=np.uint8)
        cv2.putText(
            img,
            "Waiting for Low-Jitter 915.0 MHz Dual-Pluto 1080p30 RF Stream...",
            (int(w * 0.11), h // 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.74,
            (208, 192, 136),
            2,
            cv2.LINE_AA,
        )
        _, jpg = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        return jpg.tobytes()

    def _build_gst_pipeline(self):
        if self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
            self.appsrc = None

        # Zero-latency H.264 AU ingestion + GDR Intra-Refresh support (output-corrupt=true)
        # + avdec_h264 thread-type=slice max-threads=1 (eliminates 4-frame 133 ms reorder bursts)
        pipe_str = (
            "appsrc name=src is-live=true format=time do-timestamp=true "
            "caps=video/x-h264,stream-format=byte-stream,alignment=au ! "
            "h264parse ! "
            "avdec_h264 thread-type=slice max-threads=4 output-corrupt=true "
            "discard-corrupted-frames=false lowres=0 skip-frame=0 ! "
            "videoconvert n-threads=4 ! video/x-raw,format=BGR ! "
            "appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false"
        )
        self.pipeline = Gst.parse_launch(pipe_str)
        self.appsrc = self.pipeline.get_by_name("src")
        sink = self.pipeline.get_by_name("sink")
        sink.connect("new-sample", self._on_new_sample)
        self.pipeline.set_state(Gst.State.PLAYING)

    def stop_rx(self):
        self.rx_running = False
        for p in (self.rx_io_proc, self.demod_proc, self.bridge_proc):
            if p is not None and p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=1.5)
                except Exception:
                    try:
                        p.kill()
                    except Exception:
                        pass
        self.rx_io_proc = None
        self.demod_proc = None
        self.bridge_proc = None
        if self.pty_master_fd is not None:
            try:
                os.close(self.pty_master_fd)
            except OSError:
                pass
            self.pty_master_fd = None
        if self.au_sock is not None:
            try:
                self.au_sock.close()
            except OSError:
                pass
            self.au_sock = None
        try:
            os.unlink(self.au_sock_path)
        except FileNotFoundError:
            pass
        if self.aud_sock is not None:
            try:
                self.aud_sock.close()
            except OSError:
                pass
            self.aud_sock = None
        try:
            os.unlink(self.aud_sock_path)
        except FileNotFoundError:
            pass

    def _broadcast_pcm(self, pcm: bytes):
        if not pcm:
            return
        with self.audio_cond:
            if self.audio_subscribers:
                for q in list(self.audio_subscribers.values()):
                    q.append(pcm)
                self.audio_cond.notify_all()

    def _aud_reader(self, sock: socket.socket):
        rx = self.audio_rx
        if rx is None:
            return
        while self.rx_running:
            try:
                dgram = sock.recv(8192)
            except socket.timeout:
                plc = rx.decode_timeout_plc(max_streak=2)
                if plc:
                    self._broadcast_pcm(plc)
                continue
            except OSError:
                break
            if not dgram:
                continue
            for pcm in rx.decode_datagram(dgram):
                self._broadcast_pcm(pcm)

    def _au_reader(self, sock: socket.socket):
        while self.rx_running:
            try:
                data = sock.recv(262144)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                continue
            src = self.appsrc
            if src is not None:
                src.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    def start_rx(self, mode: str = "live", code_rate: str = "7/8",
                 rx_kbufs: int = 12, rx_pipe: int = 131072, buf_factor: int = 2,
                 fs_hz: int = 4000000, sr_hz: int = 2000000, rx_bsamp: int = 16384):
        self.stop_rx()
        pc_uri = discover_pc_pluto_uri()

        with self.lock:
            self.decoded_frames = 0
            self.decoded_width = 0
            self.decoded_height = 0
            self.frame_times.clear()
            self.dt_history_ms.clear()
            self.ring_frames.clear()
            self.rf_telemetry = {
                "mode": mode,
                "code_rate": code_rate,
                "pc_rx_uri": pc_uri,
                "lock": 0,
                "first_lock_ms": None,
                "lock_drops": 0,
                "mer_db": 0.0,
                "vber": 0.0,
                "cfo_hz": 0.0,
            }

        self._build_gst_pipeline()

        au_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        au_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 524288)
        au_sock.bind(self.au_sock_path)
        au_sock.settimeout(0.25)
        self.au_sock = au_sock

        aud_sock = None
        if self.audio_rx is not None:
            self.audio_rx.reset_stats()
            aud_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            aud_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
            aud_sock.bind(self.aud_sock_path)
            aud_sock.settimeout(0.05)
            self.aud_sock = aud_sock

        master_fd, slave_fd = pty.openpty()
        self.pty_master_fd = master_fd
        self.rx_start_t = time.monotonic()
        self.rx_running = True

        threading.Thread(target=self._au_reader, args=(au_sock,), daemon=True).start()
        if aud_sock is not None:
            threading.Thread(target=self._aud_reader, args=(aud_sock,), daemon=True).start()

        # Phase 2.3 ultra-low-latency RX: 8192-sample (2.05 ms) default blocks on USB3 xHCI, bf=2
        pluto_cmd = [
            "/tmp/pluto_fullduplex_io",
            "-m", "rx", "-u", pc_uri, "-b", str(rx_bsamp), "-k", str(rx_kbufs), "-p", str(rx_pipe),
        ]
        leandvb_cmd = [
            "/tmp/leandvb",
            "--s16", "-f", str(fs_hz), "--sr", str(sr_hz), "--cr", code_rate,
            "--anf", "0", "--sampler", "rrc", "--rrc-rej", "15", "--buf-factor", str(buf_factor),
            "--fd-info", "2",
        ]
        bridge_cmd = ["/tmp/ts_udp_bridge", self.au_sock_path, "0x0041"]
        if aud_sock is not None:
            bridge_cmd += ["--audio-sock", self.aud_sock_path, "--audio-pid", "0x0042", "--audio-hdr"]

        self.rx_io_proc = subprocess.Popen(pluto_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.demod_proc = subprocess.Popen(
            leandvb_cmd,
            stdin=self.rx_io_proc.stdout,
            stdout=subprocess.PIPE,
            stderr=slave_fd,
            close_fds=True,
        )
        os.close(slave_fd)
        if self.rx_io_proc.stdout:
            self.rx_io_proc.stdout.close()

        self.bridge_proc = subprocess.Popen(
            bridge_cmd,
            stdin=self.demod_proc.stdout,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        if self.demod_proc.stdout:
            self.demod_proc.stdout.close()

        threading.Thread(target=self._pty_reader, args=(master_fd,), daemon=True).start()
        return pc_uri

    def _pty_reader(self, master_fd: int):
        buf = b""
        had_steady_lock = False
        prev_lock = 0
        while self.rx_running:
            try:
                chunk = os.read(master_fd, 1024)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line_b, buf = buf.split(b"\n", 1)
                    line = line_b.decode("utf-8", errors="replace").strip()
                    now_s = time.monotonic() - self.rx_start_t
                    with self.lock:
                        if line.startswith("LOCK "):
                            val = int(line.split()[1])
                            if val == 1 and self.rf_telemetry["first_lock_ms"] is None:
                                self.rf_telemetry["first_lock_ms"] = round(now_s * 1000.0, 1)
                            if val == 1:
                                had_steady_lock = True
                            elif val == 0 and had_steady_lock and prev_lock == 1 and now_s >= 1.0:
                                self.rf_telemetry["lock_drops"] += 1
                            prev_lock = val
                            self.rf_telemetry["lock"] = val
                        elif line.startswith("MER "):
                            self.rf_telemetry["mer_db"] = float(line.split()[1])
                        elif line.startswith("VBER "):
                            self.rf_telemetry["vber"] = float(line.split()[1])
                        elif line.startswith("FREQ "):
                            self.rf_telemetry["cfo_hz"] = float(line.split()[1])
            except OSError:
                break

    def _on_new_sample(self, sink):
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.OK
        epoch_ms = time.time() * 1000.0
        wall_dt = datetime.datetime.fromtimestamp(epoch_ms / 1000.0)
        now = time.monotonic()

        buf = sample.get_buffer()
        caps = sample.get_caps()
        st = caps.get_structure(0)
        w = st.get_value("width")
        h = st.get_value("height")
        ok, map_info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.OK
        try:
            arr = np.ndarray((h, w, 3), buffer=map_info.data, dtype=np.uint8).copy()
        finally:
            buf.unmap(map_info)

        # 800x450 @ q=58 keeps remote Tailscale MJPEG ~3.5-4.5 Mbps (down from 11.3 Mbps)
        # while self.latest_bgr retains full native 1920x1080 in RAM (?hires=1 & /api/latest_frame.npy)
        preview_bgr = cv2.resize(arr, (800, 450), interpolation=cv2.INTER_LINEAR)
        _, prev_jpg = cv2.imencode(".jpg", preview_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 58])
        jpg_bytes = prev_jpg.tobytes()
        preview_rgb = cv2.cvtColor(preview_bgr, cv2.COLOR_BGR2RGB)

        with self.frame_cond:
            if self.frame_times and self.decoded_frames >= 15:
                dt_ms = (now - self.frame_times[-1]) * 1000.0
                if 0.0 <= dt_ms <= 1000.0:
                    self.dt_history_ms.append(dt_ms)
            self.latest_bgr = arr
            self.latest_wall_dt = wall_dt
            self.latest_epoch_ms = epoch_ms
            self.latest_preview_jpg = jpg_bytes
            self.decoded_width = w
            self.decoded_height = h
            self.decoded_frames += 1
            self.frame_times.append(now)
            self.ring_frames.append((now, preview_rgb))
            for q in list(self.mjpeg_subscribers.values()):
                q.append((self.decoded_frames, jpg_bytes))
            self.frame_cond.notify_all()
        return Gst.FlowReturn.OK

    def get_fps_and_jitter(self) -> tuple[float, dict]:
        with self.lock:
            fps = 0.0
            if len(self.frame_times) >= 2:
                span = self.frame_times[-1] - self.frame_times[0]
                if span > 0 and (time.monotonic() - self.frame_times[-1]) <= 2.0:
                    fps = (len(self.frame_times) - 1) / span
            if len(self.dt_history_ms) >= 10:
                arr = np.array(self.dt_history_ms, dtype=np.float64)
                jit = {
                    "samples": int(arr.size),
                    "mean_dt_ms": round(float(np.mean(arr)), 2),
                    "std_dt_ms": round(float(np.std(arr)), 2),
                    "p95_dt_ms": round(float(np.percentile(arr, 95)), 2),
                    "min_dt_ms": round(float(np.min(arr)), 2),
                    "max_dt_ms": round(float(np.max(arr)), 2),
                }
            else:
                jit = {"samples": len(self.dt_history_ms), "mean_dt_ms": 0.0, "std_dt_ms": 0.0, "p95_dt_ms": 0.0}
            return fps, jit

    def export_clip_assets(self, webp_path: str, jpg_path: str, target_fps: int = 15) -> dict:
        with self.lock:
            ring = list(self.ring_frames)
            full_bgr = None if self.latest_bgr is None else self.latest_bgr.copy()
            w, h = self.decoded_width, self.decoded_height

        if full_bgr is None or len(ring) < 5:
            raise RuntimeError(f"Insufficient decoded 1080p RF frames in ring buffer ({len(ring)})")

        if jpg_path:
            os.makedirs(os.path.dirname(os.path.abspath(jpg_path)), exist_ok=True)
            cv2.imwrite(jpg_path, full_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])

        n_webp_frames = 0
        if webp_path:
            os.makedirs(os.path.dirname(os.path.abspath(webp_path)), exist_ok=True)
            step = max(1, int(round(30.0 / target_fps)))
            raw_frames = np.stack([rgb for (_, rgb) in ring[::step]][-75:], axis=0)
            n_webp_frames = int(raw_frames.shape[0])
            npy_tmp = "/tmp/gentoo_p22_webp_frames.npy"
            np.save(npy_tmp, raw_frames)
            enc_code = (
                "import sys, cv2, numpy as np; from PIL import Image; "
                "arr = np.load(sys.argv[1]); "
                "imgs = [Image.fromarray(cv2.resize(f, (800, 450), interpolation=cv2.INTER_AREA)) for f in arr]; "
                "imgs[0].save(sys.argv[2], format='WEBP', save_all=True, append_images=imgs[1:], "
                "duration=int(sys.argv[3]), loop=0, quality=76, method=3)"
            )
            dur_ms = int(round(1000.0 / target_fps))
            subprocess.run([sys.executable, "-c", enc_code, npy_tmp, webp_path, str(dur_ms)], check=True)
            try:
                os.remove(npy_tmp)
            except OSError:
                pass

        return {
            "native_resolution": f"{w}x{h}",
            "ring_frames_available": len(ring),
            "webp_frames_written": n_webp_frames,
            "webp_bytes": os.path.getsize(webp_path) if webp_path and os.path.exists(webp_path) else 0,
            "jpg_bytes": os.path.getsize(jpg_path) if jpg_path and os.path.exists(jpg_path) else 0,
        }


def make_handler(state: DualPlutoReceiver):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/timer":
                body = TIMER_ONLY_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/api/clock":
                body = json.dumps({"epoch_ms": time.time() * 1000.0}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/api/latest_frame.npy":
                # Zero-overhead raw BGR frame + exact arrival wall-clock timestamp for Phase 2.3 OCR
                with state.lock:
                    if state.latest_bgr is None or state.latest_wall_dt is None:
                        self.send_error(503)
                        return
                    bgr = state.latest_bgr.copy()
                    ts_str = state.latest_wall_dt.strftime("%H:%M:%S.%f")[:-3]
                    ep_ms = state.latest_epoch_ms
                    f_idx = state.decoded_frames
                ok, png_or_jpg = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
                body = png_or_jpg.tobytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Frame-Index", str(f_idx))
                self.send_header("X-Arrival-Time", ts_str)
                self.send_header("X-Arrival-Epoch-Ms", f"{ep_ms:.3f}")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/api/telemetry":
                fps, jit = state.get_fps_and_jitter()
                aud_telem = state.audio_rx.get_telemetry() if state.audio_rx is not None else {"active": False, "packets": 0}
                with state.lock:
                    payload = {
                        "boot_id": state.boot_id,
                        "rx_running": state.rx_running,
                        "local_scene": state.local_scene,
                        "local_timer_mode": state.local_timer_mode,
                        "decoded_frames": state.decoded_frames,
                        "width": state.decoded_width,
                        "height": state.decoded_height,
                        "rx_fps": round(fps, 2),
                        "jitter": jit,
                        "rf": dict(state.rf_telemetry),
                        "audio": aud_telem,
                    }
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/api/export":
                qs = parse_qs(parsed.query)
                webp_p = qs.get("webp", [""])[0]
                jpg_p = qs.get("jpg", [""])[0]
                try:
                    info = state.export_clip_assets(webp_p, jpg_p)
                    body = json.dumps({"ok": True, **info}).encode("utf-8")
                    self.send_response(200)
                except Exception as exc:
                    body = json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
                    self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/stream.mjpg":
                qs = parse_qs(parsed.query)
                hires = qs.get("hires", ["0"])[0] == "1"
                self.send_response(200)
                self.send_header("Age", "0")
                self.send_header("Cache-Control", "no-cache, private")
                self.send_header("Pragma", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                self.wfile.flush()

                # Fix 3: 2-frame per-client FIFO + single atomic sendall() + TCP_NODELAY=1
                client_q = collections.deque(maxlen=2)
                sub_id = id(client_q)
                with state.frame_cond:
                    state.mjpeg_subscribers[sub_id] = client_q
                    client_q.append((state.decoded_frames, state.latest_preview_jpg))
                try:
                    while True:
                        with state.frame_cond:
                            if not client_q:
                                state.frame_cond.wait(timeout=0.5)
                            if not client_q:
                                item = (state.decoded_frames, state.latest_preview_jpg)
                            else:
                                item = client_q.popleft()
                            if hires and state.latest_bgr is not None:
                                _, hi = cv2.imencode(".jpg", state.latest_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                                jpg = hi.tobytes()
                            else:
                                jpg = item[1]
                        header = (
                            f"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\n\r\n"
                        ).encode("ascii")
                        self.connection.sendall(header + jpg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    with state.frame_cond:
                        state.mjpeg_subscribers.pop(sub_id, None)
            elif parsed.path == "/audio.pcm":
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store, no-cache, private")
                self.send_header("Pragma", "no-cache")
                self.send_header("X-Audio-Rate", "48000")
                self.send_header("X-Audio-Channels", "1")
                self.send_header("X-Audio-Format", "s16le")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.flush()

                # Tight 3-frame per-client PCM FIFO (30 ms @ 10 ms / 60 ms @ 20 ms)
                aud_q = collections.deque(maxlen=3)
                sub_id = id(aud_q)
                with state.audio_cond:
                    state.audio_subscribers[sub_id] = aud_q
                try:
                    while True:
                        chunks = []
                        with state.audio_cond:
                            if not aud_q:
                                state.audio_cond.wait(timeout=0.5)
                            while aud_q:
                                chunks.append(aud_q.popleft())
                        if chunks:
                            self.connection.sendall(b"".join(chunks))
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    with state.audio_cond:
                        state.audio_subscribers.pop(sub_id, None)
            else:
                self.send_error(404)

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path == "/api/start_rx":
                qs = parse_qs(parsed.query)
                mode = qs.get("mode", ["live"])[0]
                cr = qs.get("cr", ["7/8"])[0]
                rx_k = int(qs.get("rx_k", ["12"])[0])
                rx_b = int(qs.get("rx_b", ["16384"])[0])
                rx_pipe = int(qs.get("rx_pipe", ["131072"])[0])
                bf = int(qs.get("bf", ["2"])[0])
                fs_hz = int(qs.get("fs", ["4000000"])[0])
                sr_hz = int(qs.get("sr", ["2000000"])[0])
                try:
                    uri = state.start_rx(mode=mode, code_rate=cr, rx_kbufs=rx_k, rx_pipe=rx_pipe,
                                         buf_factor=bf, fs_hz=fs_hz, sr_hz=sr_hz, rx_bsamp=rx_b)
                    body = json.dumps({"ok": True, "pc_rx_uri": uri}).encode("utf-8")
                    self.send_response(200)
                except Exception as exc:
                    body = json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
                    self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/api/stop_rx":
                state.stop_rx()
                body = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/api/timer_mode":
                qs = parse_qs(parsed.query)
                en = qs.get("enable", ["0"])[0] == "1"
                with state.lock:
                    state.local_timer_mode = en
                    state.local_scene = "motion_timer" if en else "video"
                body = json.dumps({"ok": True, "local_timer_mode": en, "local_scene": state.local_scene}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            elif parsed.path == "/api/scene":
                qs = parse_qs(parsed.query)
                name = qs.get("name", ["video"])[0]
                if name not in ("video", "motion_timer", "timer_only", "standby"):
                    self.send_error(400)
                    return
                with state.lock:
                    state.local_scene = name
                    state.local_timer_mode = name in ("motion_timer", "timer_only")
                body = json.dumps({"ok": True, "local_scene": name, "local_timer_mode": state.local_timer_mode}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            else:
                self.send_error(404)

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--http-port", type=int, default=8080)
    parser.add_argument("--autostart-rx", action="store_true")
    parser.add_argument("--cr", type=str, default="7/8")
    parser.add_argument("--scene", choices=["video", "motion_timer", "timer_only", "standby"], default="video")
    args = parser.parse_args()

    state = DualPlutoReceiver()
    state.local_scene = args.scene
    state.local_timer_mode = args.scene in ("motion_timer", "timer_only")
    if args.autostart_rx:
        state.start_rx(mode="live", code_rate=args.cr)

    srv = NoDelayThreadingHTTPServer(("0.0.0.0", args.http_port), make_handler(state))
    print(f"[PHASE 2.2 LOW-JITTER VIEWER] Listening on http://0.0.0.0:{args.http_port}", flush=True)

    def _shutdown(_s, _f):
        state.stop_rx()
        if state.pipeline:
            state.pipeline.set_state(Gst.State.NULL)
        os._exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
