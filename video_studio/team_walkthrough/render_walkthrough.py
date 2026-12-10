#!/usr/bin/env python3
"""
render_walkthrough.py
=====================
Self-contained 16:9 (1920x1080) email-ready team walkthrough pipeline for Pierre's Power Scraper.

Isolated inside:
  C:\\Anti-Gravity-Core\\pierres_power_scraper\\video_studio\\team_walkthrough\\

Stages:
  1. Playwright 2x High-DPI live captures from https://power-scraper-worker.engpierre.workers.dev
  2. Sequential Qwen3-TTS (`cuda:1`) with Pierre's voice clone + 1.5s lead/tail silence + R128 mastering
  3. Sequential MuseTalk v1.5 (`cuda:1`) lip-sync avatar strictly over active speech window (optional --no-avatar)
  4. Single-pass FFmpeg 16:9 compositing (crossfades, upper-right 170x170 speech-gated avatar, lower-third subs)
  5. QC verification frames (0.5s lead-in, 35s mid-speech, final 0.5s tail-out)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

WORK_DIR = Path(__file__).resolve().parent
REPO_ROOT = WORK_DIR.parent.parent
ENV_PATH = REPO_ROOT / ".env"

CAPTURES_DIR = WORK_DIR / "captures"
TMP_DIR = WORK_DIR / "tmp"
AUDIO_TMP_DIR = TMP_DIR / "audio"
OVERLAYS_TMP_DIR = TMP_DIR / "overlays"
SEGS_TMP_DIR = TMP_DIR / "segs"
QC_DIR = WORK_DIR / "qc"
FINAL_MP4 = WORK_DIR / "power_scraper_team_walkthrough.mp4"

WORKER_URL = "https://power-scraper-worker.engpierre.workers.dev"

# Read-only reused local studio assets
VOICE_STUDIO_DIR = Path(r"C:\Anti-Gravity-Core\pierre-training-video\voice_studio")
VOICE_STUDIO_PYTHON = VOICE_STUDIO_DIR / ".venv" / "Scripts" / "python.exe"
VOICE_STUDIO_SERVER = VOICE_STUDIO_DIR / "tts_server.py"
PRIMARY_REF_WAV = VOICE_STUDIO_DIR / "reference_voices" / "pierre_ref.wav"
FALLBACK_REF_WAV = VOICE_STUDIO_DIR / "reference_voices" / "pierre_ref_master.wav"

TVS_ROOT = Path(r"C:\Anti-Gravity-Core\training-video-studio")
MUSETALK_PYTHON = TVS_ROOT / ".venv_musetalk" / "Scripts" / "python.exe"
MUSETALK_DIR = TVS_ROOT / "vendor" / "MuseTalk"
AVATAR_BASE_MP4 = TVS_ROOT / "assets" / "avatar" / "avatar_base_9s.mp4"
AVATAR_MATTE_MP4 = TVS_ROOT / "assets" / "avatar" / "avatar_base_9s_matte.mp4"
AVATAR_CACHE_DIR = TVS_ROOT / "assets" / "avatar" / "cache"
MUSETALK_AVATAR_DIR = MUSETALK_DIR / "results" / "v15" / "avatars" / "pierre_avatar"

FONT_BOLD = Path(r"C:\Anti-Gravity-Core\pierre-training-video\video_studio\resource\fonts\BeVietnamPro-Bold.ttf")
FALLBACK_FONT_BOLD = Path(r"C:\Windows\Fonts\arialbd.ttf")
WINGET_FFMPEG_BIN_DIR = (
    Path.home()
    / "AppData"
    / "Local"
    / "Microsoft"
    / "WinGet"
    / "Packages"
    / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
    / "ffmpeg-9.0-full_build"
    / "bin"
)

TTS_BASE_URL = "http://127.0.0.1:7861"
PIERRE_VOICE_ID = "pierre-clone-en-Male"
OLLAMA_GENERATE_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL_NAME = "qwen3.8-hardened:27b"
MIN_GPU1_FREE_MIB = 6000

OUT_W = 1920
OUT_H = 1080
VP_W = 1440
VP_H = 810
SCALE_FROM_VP = OUT_W / VP_W
FPS = 30
LEAD_IN_SEC = 1.500
GAP_SEC = 0.250
TAIL_OUT_SEC = 1.500
XFADE_SEC = 0.250

SCENES: list[dict[str, str]] = [
    {
        "id": "s1",
        "text": (
            "Seeing where power generation, pipelines, and hyperscale datacenters collide "
            "shouldn't take hours of digging. Power Scraper combines physical grid assets "
            "with daily live telemetry and AI briefs in one view."
        ),
    },
    {
        "id": "s2",
        "text": (
            "Enter the team PIN to load 1,876 power plants, 43 bulk substations, "
            "30 hyperscale datacenters, and 14 Enbridge corridors directly from Cloudflare. "
            "Toggle Dark, Satellite, or Street basemaps—and zoom past level eight "
            "to stream live high-voltage transmission lines."
        ),
    },
    {
        "id": "s3",
        "text": (
            "Rather than a static atlas, the backend updates automatically at 6:15 Eastern every morning. "
            "It pulls live Ontario demand and 14 cross-border intertie flows from IESO, "
            "then synthesizes a grounded daily brief flagging grid stress across key corridors."
        ),
    },
    {
        "id": "s4",
        "text": (
            "Click any facility to verify conditions on the ground. Every popup provides four direct links: "
            "overhead Satellite imagery at zoom 17, perimeter Street View, "
            "OpenStreetMap GIS tags, and the operator's Official Site."
        ),
    },
    {
        "id": "s5",
        "text": (
            "To test the workflow, trace a corridor you know—like Quebec-to-New York "
            "or Ontario's nuclear-and-datacenter cluster. And this platform is built to expand: "
            "I can plug in an AI model to assess any location on the map "
            "and identify potential physical security or cybersecurity risks."
        ),
    },
    {
        "id": "s6",
        "text": (
            "Take five minutes to stress-test it and send back your notes—missing data layers, "
            "UI friction, or which physical and cyber risk checks would be most useful to add next. "
            "Your feedback shapes the next iteration."
        ),
    },
]


@dataclass(slots=True)
class SubtitleChunk:
    index: int
    scene_id: str
    start_sec: float
    end_sec: float
    text: str


def resolve_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    cand = WINGET_FFMPEG_BIN_DIR / f"{name}.exe"
    if cand.exists():
        return str(cand)
    raise FileNotFoundError(f"Missing required tool: {name}")


def run_cmd(cmd: list[str], timeout: int = 240) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed (rc={proc.returncode}): {' '.join(cmd[:6])}\n{proc.stderr[-1200:]}")
    return proc


def probe_duration(media_path: Path) -> float:
    ffprobe = resolve_tool("ffprobe")
    proc = run_cmd(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        timeout=30,
    )
    return float(proc.stdout.strip())


def load_font(size: int) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if FONT_BOLD.exists() else FALLBACK_FONT_BOLD
    return ImageFont.truetype(str(path), size)


def read_pin_from_env() -> str:
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                if k.strip() == "POWER_SCRAPER_PIN":
                    return v.strip().strip('"').strip("'")
    pin = os.environ.get("POWER_SCRAPER_PIN", "").strip()
    if not pin:
        raise RuntimeError("POWER_SCRAPER_PIN missing in .env and environment.")
    return pin


def query_gpu1_vram() -> tuple[int, int] | None:
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,memory.used,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return None
        for line in proc.stdout.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == 3 and parts[0] == "1":
                return int(parts[1]), int(parts[2])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return None


def unload_ollama_if_needed() -> None:
    info = query_gpu1_vram()
    if info is None or info[1] >= MIN_GPU1_FREE_MIB:
        return
    payload = json.dumps({"model": OLLAMA_MODEL_NAME, "keep_alive": 0}).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_GENERATE_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        pass
    time.sleep(2.0)
    post = query_gpu1_vram()
    if post is not None and post[1] < MIN_GPU1_FREE_MIB:
        raise RuntimeError(f"Insufficient cuda:1 free VRAM: {post[1]} MiB < {MIN_GPU1_FREE_MIB} MiB")


def wait_gpu1_vram_zero(timeout_sec: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        info = query_gpu1_vram()
        if info is None or info[0] == 0:
            return
        time.sleep(0.5)


# ---------------------------------------------------------------------------
# STAGE 1: 16:9 High-DPI Playwright Live Captures
# ---------------------------------------------------------------------------

def _downscale_1080p(raw_png: Path, out_png: Path) -> None:
    with Image.open(raw_png) as im:
        rgb = im.convert("RGB")
        if rgb.size != (OUT_W, OUT_H):
            rgb = rgb.resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
        rgb.save(out_png, format="PNG")


def _draw_highlight_frame(png_path: Path, box_css: dict[str, float] | None, pad: int = 8) -> None:
    if not box_css:
        return
    x0 = max(6, int(round(box_css["x"] * SCALE_FROM_VP)) - pad)
    y0 = max(6, int(round(box_css["y"] * SCALE_FROM_VP)) - pad)
    x1 = min(OUT_W - 6, int(round((box_css["x"] + box_css["width"]) * SCALE_FROM_VP)) + pad)
    y1 = min(OUT_H - 6, int(round((box_css["y"] + box_css["height"]) * SCALE_FROM_VP)) + pad)
    with Image.open(png_path) as im:
        rgba = im.convert("RGBA")
        overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        d.rounded_rectangle((x0 - 3, y0 - 3, x1 + 3, y1 + 3), radius=18, outline=(56, 189, 248, 95), width=8)
        d.rounded_rectangle((x0, y0, x1, y1), radius=14, outline=(56, 189, 248, 245), width=4)
        merged = Image.alpha_composite(rgba, overlay).convert("RGB")
        merged.save(png_path, format="PNG")


def _build_s1_pin_inset(base_s1_png: Path, pin_crop_png: Path, out_png: Path) -> None:
    with Image.open(base_s1_png) as bg_im, Image.open(pin_crop_png) as pin_im:
        canvas = bg_im.convert("RGBA")
        pw, ph = pin_im.size
        target_w = 340
        target_h = int(round(ph * (target_w / max(1, pw))))
        pin_resized = pin_im.convert("RGBA").resize((target_w, target_h), Image.Resampling.LANCZOS)

        frame_pad = 12
        badge_h = 36
        box_w = target_w + frame_pad * 2
        box_h = target_h + frame_pad * 2 + badge_h
        bx, by = 56, 260
        if by + box_h > 855:
            by = 855 - box_h

        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        d.rounded_rectangle((bx, by, bx + box_w, by + box_h), radius=18, fill=(10, 17, 32, 238), outline=(56, 189, 248, 225), width=3)
        font = load_font(20)
        d.text((bx + frame_pad + 4, by + 10), "TEAM ACCESS // PIN GATE", font=font, fill=(56, 189, 248, 255))
        overlay.paste(pin_resized, (bx + frame_pad, by + badge_h + frame_pad // 2), pin_resized)
        Image.alpha_composite(canvas, overlay).convert("RGB").save(out_png, format="PNG")


def _add_s5_ai_badge(src_png: Path, out_png: Path) -> None:
    with Image.open(src_png) as im:
        canvas = im.convert("RGBA")
        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        title_font = load_font(25)
        sub_font = load_font(19)
        t1 = "Extensible AI Layer:"
        t2 = "Physical & Cyber Security Risk Assessment"
        w = max(int(math.ceil(title_font.getlength(t1))), int(math.ceil(sub_font.getlength(t2)))) + 56
        h = 94
        x, y = 64, 68
        d.rounded_rectangle((x, y, x + w, y + h), radius=14, fill=(11, 18, 34, 236), outline=(56, 189, 248, 230), width=3)
        d.text((x + 26, y + 16), t1, font=title_font, fill=(56, 189, 248, 255))
        d.text((x + 26, y + 50), t2, font=sub_font, fill=(248, 250, 252, 255))
        Image.alpha_composite(canvas, overlay).convert("RGB").save(out_png, format="PNG")


def _build_closing_slide(out_png: Path) -> None:
    img = Image.new("RGBA", (OUT_W, OUT_H), (10, 16, 30, 255))
    d = ImageDraw.Draw(img)

    # Subtle architectural coordinate gridlines (zero neon glow)
    for gx in range(0, OUT_W, 120):
        d.line([(gx, 0), (gx, OUT_H)], fill=(30, 41, 59, 65), width=1)
    for gy in range(0, OUT_H, 120):
        d.line([(0, gy), (OUT_W, gy)], fill=(30, 41, 59, 65), width=1)

    # Editorial card balanced left-of-center so upper-right 170x170 avatar stays 100% clear
    cx0, cy0, cx1, cy1 = 150, 200, 1460, 770
    d.rounded_rectangle((cx0, cy0, cx1, cy1), radius=24, fill=(15, 23, 42, 244), outline=(56, 189, 248, 175), width=3)

    f_kicker = load_font(22)
    f_url = load_font(62)
    f_author = load_font(28)
    f_bullet = load_font(27)

    d.text((cx0 + 64, cy0 + 54), "NORTH AMERICAN GRID INTELLIGENCE // TEAM REVIEW", font=f_kicker, fill=(56, 189, 248, 255))
    d.text((cx0 + 64, cy0 + 110), "pierrepowerscraper.ca", font=f_url, fill=(248, 250, 252, 255))
    d.text((cx0 + 64, cy0 + 198), "Created by MWO Pierre Rouleau", font=f_author, fill=(203, 213, 225, 255))

    d.line([(cx0 + 64, cy0 + 266), (cx1 - 64, cy0 + 266)], fill=(51, 65, 85, 220), width=2)
    d.text((cx0 + 64, cy0 + 296), "FEEDBACK AREAS FOR NEXT ITERATION", font=f_kicker, fill=(148, 163, 184, 255))

    bullets = "Missing Data Layers   •   Physical/Cyber Risk Checks   •   UI Friction"
    bx0, by0, bx1, by1 = cx0 + 64, cy0 + 344, cx1 - 64, cy0 + 448
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=14, fill=(30, 41, 59, 225), outline=(56, 189, 248, 130), width=2)
    bw = f_bullet.getlength(bullets)
    tx = bx0 + ((bx1 - bx0) - bw) / 2.0
    d.text((tx, by0 + 34), bullets, font=f_bullet, fill=(248, 250, 252, 255))

    img.convert("RGB").save(out_png, format="PNG")


def capture_live_scenes(pin: str) -> dict[str, Path]:
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    raw_dir = CAPTURES_DIR / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "s1_hook": CAPTURES_DIR / "s1_hook.png",
        "s1_hook_pin": CAPTURES_DIR / "s1_hook_pin.png",
        "s2a_layers": CAPTURES_DIR / "s2a_layers.png",
        "s2b_zoom_hifld": CAPTURES_DIR / "s2b_zoom_hifld.png",
        "s3_ieso_brief": CAPTURES_DIR / "s3_ieso_brief.png",
        "s4_facility_popup": CAPTURES_DIR / "s4_facility_popup.png",
        "s5_corridor_ai_risk": CAPTURES_DIR / "s5_corridor_ai_risk.png",
        "s6_closing": CAPTURES_DIR / "s6_closing.png",
    }
    pin_crop = raw_dir / "pin_card_crop.png"

    post_errors: list[str] = []
    page_errors: list[str] = []
    unlocked = False

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            viewport={"width": VP_W, "height": VP_H},
            device_scale_factor=2,
        )
        page = ctx.new_page()
        page.on("console", lambda m: post_errors.append(m.text) if (unlocked and m.type == "error") else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        page.goto(WORKER_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector("#pin-overlay[open]", timeout=12000)
        page.locator("#pin-card").screenshot(path=str(pin_crop))

        for digit in pin:
            page.click(f".pin-keypad button:has-text('{digit}')")
        page.wait_for_function("() => document.getElementById('pin-overlay').classList.contains('unlocked')", timeout=15000)
        unlocked = True
        page.wait_for_selector("#grid-brief-card:not([hidden])", timeout=12000)
        page.wait_for_timeout(2200)

        # Scene 1: Full unlocked North American macro corridor map (clean backdrop for hook + PIN inset)
        page.evaluate("""() => {
          toggleFilterDrawer(false);
          toggleGridBrief(false);
          toggleLegend(true);
          navigateCorridor(document.getElementById('pill-macro'), 'macro');
        }""")
        page.wait_for_timeout(2000)
        r1 = raw_dir / "s1.png"
        page.screenshot(path=str(r1))
        _downscale_1080p(r1, paths["s1_hook"])
        _build_s1_pin_inset(paths["s1_hook"], pin_crop, paths["s1_hook_pin"])

        # Scene 2A: Wide corridor view with Filter Drawer OPEN showing KPI counts (1876 plants, 43 subs, 30 dcs, 14 Enbridge)
        page.evaluate("""() => {
          toggleFilterDrawer(true);
          toggleGridBrief(false);
          map.setView([46.5, -84.0], 4.6, { animate: false });
        }""")
        page.wait_for_timeout(1800)
        r2a = raw_dir / "s2a.png"
        page.screenshot(path=str(r2a))
        _downscale_1080p(r2a, paths["s2a_layers"])

        # Scene 2B: Zoom past level 8 on Satellite Hybrid + Live ArcGIS HIFLD Transmission Lines ON
        page.evaluate("""() => {
          toggleFilterDrawer(false);
          switchBasemap('sat');
          if (!filterState.master.liveHifld) {
            toggleLiveHifldSwitch(document.getElementById('sw-live-hifld'));
          }
          map.setView([43.65, -79.40], 9.4, { animate: false });
        }""")
        page.wait_for_timeout(4200)
        r2b = raw_dir / "s2b.png"
        page.screenshot(path=str(r2b))
        _downscale_1080p(r2b, paths["s2b_zoom_hifld"])

        # Scene 3: Live IESO + Daily Grid Brief panel open, centered cleanly away from upper-right avatar
        page.evaluate("""() => {
          if (filterState.master.liveHifld) {
            toggleLiveHifldSwitch(document.getElementById('sw-live-hifld'));
          }
          map.setView([45.2, -76.5], 6.0, { animate: false });
          toggleGridBrief(true);
          const card = document.getElementById('grid-brief-card');
          card.style.left = '430px';
          card.style.right = 'auto';
          card.style.top = '90px';
          card.style.width = '520px';
        }""")
        page.wait_for_timeout(1600)
        brief_box = page.locator("#grid-brief-card").bounding_box()
        r3 = raw_dir / "s3.png"
        page.screenshot(path=str(r3))
        _downscale_1080p(r3, paths["s3_ieso_brief"])
        _draw_highlight_frame(paths["s3_ieso_brief"], brief_box, pad=10)

        # Restore brief card & collapse for clean Scene 4
        page.evaluate("""() => {
          const card = document.getElementById('grid-brief-card');
          card.style.left = '';
          card.style.right = '';
          card.style.top = '';
          card.style.width = '';
          toggleGridBrief(false);
          const f = PLANTS_DATA.features.find(x => (x.properties?.name || '').toLowerCase().includes('bruce nuclear'));
          map.setView([f.geometry.coordinates[1], f.geometry.coordinates[0]], 11, { animate: false });
        }""")
        page.wait_for_timeout(1800)

        # Scene 4: Bruce Nuclear popup with 4-button action bar highlighted
        opened = page.evaluate("""() => {
          const f = PLANTS_DATA.features.find(x => (x.properties?.name || '').toLowerCase().includes('bruce nuclear'));
          let target = null;
          _walkGroup(layers.plants, (l) => {
            if (!target && typeof l.getPopup === 'function' && l.getPopup() && typeof l.getLatLng === 'function') {
              const ll = l.getLatLng();
              if (Math.abs(ll.lat - f.geometry.coordinates[1]) < 0.03 && Math.abs(ll.lng - f.geometry.coordinates[0]) < 0.03) {
                target = l;
              }
            }
          });
          if (!target) return false;
          map.panBy([120, -40], { animate: false });
          target.openPopup();
          return true;
        }""")
        if not opened:
            raise RuntimeError("Failed to open Bruce Nuclear popup for Scene 4")
        page.wait_for_selector(".leaflet-popup-content .facility-actions a", timeout=8000)
        page.wait_for_timeout(1000)
        actions_box = page.locator(".leaflet-popup-content .facility-actions").bounding_box()
        r4 = raw_dir / "s4.png"
        page.screenshot(path=str(r4))
        _downscale_1080p(r4, paths["s4_facility_popup"])
        _draw_highlight_frame(paths["s4_facility_popup"], actions_box, pad=8)

        # Scene 5: QC-NY / Ontario Nuclear-to-Datacenter corridor with editorial AI Risk badge
        page.evaluate("""() => {
          map.closePopup();
          toggleGridBrief(false);
          map.setView([44.1, -76.1], 6.4, { animate: false });
        }""")
        page.wait_for_timeout(1800)
        r5 = raw_dir / "s5.png"
        page.screenshot(path=str(r5))
        _downscale_1080p(r5, CAPTURES_DIR / "_s5_raw.png")
        _add_s5_ai_badge(CAPTURES_DIR / "_s5_raw.png", paths["s5_corridor_ai_risk"])

        ctx.close()
        browser.close()

    if post_errors or page_errors:
        raise RuntimeError(f"Playwright errors: console={post_errors[:3]} page={page_errors[:3]}")

    _build_closing_slide(paths["s6_closing"])
    print(f"[Playwright] Captured 6 scenes (1920x1080, 0 console/page errors)", flush=True)
    return paths


# ---------------------------------------------------------------------------
# STAGE A: Sequential Qwen3-TTS (`cuda:1`) + Audio Mastering
# ---------------------------------------------------------------------------

def _tts_health() -> bool:
    try:
        with urllib.request.urlopen(f"{TTS_BASE_URL}/health", timeout=3.0) as resp:
            return resp.status == 200 and json.loads(resp.read().decode("utf-8")).get("status") == "ok"
    except Exception:
        return False


def _stop_tts_servers() -> None:
    ps = "\n".join([
        "$ErrorActionPreference = 'SilentlyContinue'",
        "$c = Get-NetTCPConnection -LocalPort 7860,7861 -State Listen -ErrorAction SilentlyContinue",
        "if ($c) { $c.OwningProcess | Sort-Object -Unique | ForEach-Object { if ($_ -gt 0) { Stop-Process -Id $_ -Force } } }",
        "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*tts_server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }",
    ])
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=15, check=False)
    time.sleep(0.6)


def synthesize_scenes_tts() -> list[Path]:
    if not VOICE_STUDIO_PYTHON.exists() or not VOICE_STUDIO_SERVER.exists():
        raise FileNotFoundError(f"Voice Studio missing: {VOICE_STUDIO_PYTHON}")
    if not (PRIMARY_REF_WAV.exists() or FALLBACK_REF_WAV.exists()):
        raise FileNotFoundError("Reference voice WAV missing.")

    AUDIO_TMP_DIR.mkdir(parents=True, exist_ok=True)
    unload_ollama_if_needed()

    raw_paths: list[Path] = []
    proc: subprocess.Popen[bytes] | None = None
    try:
        if not _tts_health():
            env = os.environ.copy()
            env.pop("CUDA_VISIBLE_DEVICES", None)
            env["QWEN_TTS_DEVICE"] = "cuda:1"
            if WINGET_FFMPEG_BIN_DIR.exists():
                env["PATH"] = f"{WINGET_FFMPEG_BIN_DIR}{os.pathsep}{env.get('PATH', '')}"
            proc = subprocess.Popen(
                [str(VOICE_STUDIO_PYTHON), str(VOICE_STUDIO_SERVER)],
                cwd=str(VOICE_STUDIO_DIR),
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
            deadline = time.monotonic() + 120.0
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"tts_server.py exited during startup (rc={proc.returncode})")
                if _tts_health():
                    break
                time.sleep(1.5)
            else:
                raise TimeoutError("Timed out waiting for tts_server.py /health")

        for sc in SCENES:
            out_wav = AUDIO_TMP_DIR / f"{sc['id']}_raw.wav"
            payload = json.dumps({
                "model": "qwen-tts",
                "voice": PIERRE_VOICE_ID,
                "input": sc["text"],
                "response_format": "wav",
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{TTS_BASE_URL}/v1/audio/speech",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"TTS HTTP {resp.status}")
                audio_bytes = resp.read()
            if len(audio_bytes) <= 1024 or audio_bytes[:4] != b"RIFF":
                raise RuntimeError(f"Invalid WAV returned for {sc['id']}")
            out_wav.write_bytes(audio_bytes)
            raw_paths.append(out_wav)
            print(f"[TTS] Synthesized {sc['id']} ({probe_duration(out_wav):.2f}s raw)", flush=True)
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.kill()
                except OSError:
                    pass
        _stop_tts_servers()
        wait_gpu1_vram_zero(12.0)

    return raw_paths


def master_audio_and_timeline(raw_paths: list[Path]) -> dict:
    ffmpeg = resolve_tool("ffmpeg")
    silence_filter = (
        "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.22:stop_threshold=-45dB,"
        "aresample=44100,aformat=sample_fmts=s16:channel_layouts=stereo"
    )
    atempo = 1.04
    scaled_paths: list[Path] = []
    scaled_durs: list[float] = []

    for sc, raw in zip(SCENES, raw_paths):
        tr = AUDIO_TMP_DIR / f"{sc['id']}_trim.wav"
        run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw), "-af", silence_filter, str(tr)])

        sc_wav = AUDIO_TMP_DIR / f"{sc['id']}_scaled.wav"
        af = (
            f"atempo={atempo:.4f},"
            "afade=t=in:st=0:d=0.015,"
            "aresample=44100,aformat=sample_fmts=s16:channel_layouts=stereo"
        )
        run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(tr), "-af", af, str(sc_wav)])
        dur = probe_duration(sc_wav)
        fade_wav = AUDIO_TMP_DIR / f"{sc['id']}_faded.wav"
        fo_st = max(0.0, dur - 0.025)
        run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(sc_wav), "-af", f"afade=t=out:st={fo_st:.3f}:d=0.025", str(fade_wav)])
        scaled_paths.append(fade_wav)
        scaled_durs.append(dur)

    lead_wav = AUDIO_TMP_DIR / "sil_lead.wav"
    gap_wav = AUDIO_TMP_DIR / "sil_gap.wav"
    tail_wav = AUDIO_TMP_DIR / "sil_tail.wav"
    for p, dur in [(lead_wav, LEAD_IN_SEC), (gap_wav, GAP_SEC), (tail_wav, TAIL_OUT_SEC)]:
        run_cmd([
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{dur:.3f}", str(p),
        ])

    entries = [lead_wav]
    cur = LEAD_IN_SEC
    scene_timings = []
    for idx, (sc, sp, dur) in enumerate(zip(SCENES, scaled_paths, scaled_durs)):
        st = round(cur, 3)
        en = round(cur + dur, 3)
        scene_timings.append({
            "id": sc["id"],
            "text": sc["text"],
            "start_sec": st,
            "end_sec": en,
            "duration_sec": round(dur, 3),
        })
        entries.append(sp)
        cur += dur
        if idx < len(SCENES) - 1:
            entries.append(gap_wav)
            cur += GAP_SEC
    entries.append(tail_wav)

    concat_list = AUDIO_TMP_DIR / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in entries) + "\n", encoding="utf-8")
    pre_norm = AUDIO_TMP_DIR / "pre_norm.wav"
    run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(pre_norm)])

    p1 = run_cmd([
        ffmpeg, "-hide_banner", "-i", str(pre_norm),
        "-af", "loudnorm=I=-14.0:TP=-1.5:LRA=11.0:print_format=json",
        "-f", "null", "NUL",
    ])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
    if not m:
        raise RuntimeError("Failed loudnorm pass 1 telemetry parse")
    ln = json.loads(m.group(0))

    master_wav = TMP_DIR / "master_audio.wav"
    ln_filter = (
        f"loudnorm=I=-14.0:TP=-1.5:LRA=11.0:"
        f"measured_I={ln['input_i']}:measured_TP={ln['input_tp']}:"
        f"measured_LRA={ln['input_lra']}:measured_thresh={ln['input_thresh']}:"
        f"offset={ln['target_offset']}:linear=true"
    )
    run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(pre_norm), "-af", ln_filter, str(master_wav)])

    total_sec = round(probe_duration(master_wav), 3)
    speech_start = round(LEAD_IN_SEC, 3)
    speech_end = round(total_sec - TAIL_OUT_SEC, 3)
    speech_dur = round(max(1.0, speech_end - speech_start), 3)

    speech_wav = TMP_DIR / "speech_audio.wav"
    run_cmd([
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{speech_start:.3f}", "-t", f"{speech_dur:.3f}",
        "-i", str(master_wav), str(speech_wav),
    ])

    timeline = {
        "atempo": atempo,
        "total_sec": total_sec,
        "speech_start_sec": speech_start,
        "speech_end_sec": speech_end,
        "speech_duration_sec": speech_dur,
        "scenes": scene_timings,
        "master_wav": str(master_wav),
        "speech_wav": str(speech_wav),
    }
    (TMP_DIR / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    print(f"[Audio] Mastered {total_sec:.2f}s (speech {speech_start:.2f}s..{speech_end:.2f}s)", flush=True)
    return timeline


# ---------------------------------------------------------------------------
# STAGE B: Sequential MuseTalk v1.5 Avatar (`cuda:1`)
# ---------------------------------------------------------------------------

def _sync_avatar_cache() -> None:
    req_files = ["coords.pkl", "latents.pt", "mask_coords.pkl", "avator_info.json"]
    if all((MUSETALK_AVATAR_DIR / f).exists() for f in req_files):
        return
    MUSETALK_AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    for f in req_files:
        shutil.copy2(AVATAR_CACHE_DIR / f, MUSETALK_AVATAR_DIR / f)
    for sub in ("full_imgs", "mask"):
        src, dst = AVATAR_CACHE_DIR / sub, MUSETALK_AVATAR_DIR / sub
        if src.exists() and not dst.exists():
            shutil.copytree(src, dst)


def render_musetalk_speech(speech_wav: Path, out_mp4: Path) -> Path:
    if not MUSETALK_PYTHON.exists():
        raise FileNotFoundError(f"Missing MuseTalk python: {MUSETALK_PYTHON}")
    _sync_avatar_cache()
    unload_ollama_if_needed()

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_yaml = TMP_DIR / "_tmp_walkthrough_avatar.yaml"
    clip_key = "power_scraper_walkthrough_speech"
    tmp_yaml.write_text(
        "\n".join([
            "pierre_avatar:",
            "  preparation: False",
            "  bbox_shift: 0",
            f'  video_path: "{AVATAR_BASE_MP4.resolve().as_posix()}"',
            "  audio_clips:",
            f'    {clip_key}: "{speech_wav.resolve().as_posix()}"',
            "",
        ]),
        encoding="utf-8",
    )

    runner_code = (
        "import sys, runpy, torch\n"
        "_orig_load = torch.load\n"
        "def _patched_load(*a, **kw):\n"
        "    kw.setdefault('weights_only', False)\n"
        "    return _orig_load(*a, **kw)\n"
        "torch.load = _patched_load\n"
        "import mmcv.utils.ext_loader as ext_loader\n"
        "class _Dummy:\n"
        "    def __getattr__(self, n):\n"
        "        raise NotImplementedError(n)\n"
        "ext_loader.load_ext = lambda name, funcs=None: _Dummy()\n"
        "sys.argv = [\n"
        "    'scripts/realtime_inference.py',\n"
        "    '--version', 'v15',\n"
        "    '--gpu_id', '0',\n"
        "    '--unet_config', './models/musetalkV15/musetalk.json',\n"
        "    '--unet_model_path', './models/musetalkV15/unet.pth',\n"
        "    '--vae_type', 'sd-vae',\n"
        "    '--whisper_dir', './models/whisper',\n"
        f"    '--inference_config', '{tmp_yaml.resolve().as_posix()}',\n"
        "    '--batch_size', '16',\n"
        "    '--fps', '25',\n"
        "]\n"
        "runpy.run_path('scripts/realtime_inference.py', run_name='__main__')\n"
    )
    env = os.environ.copy()
    env["CUDA_VISIBLE_DEVICES"] = "1"
    proc: subprocess.Popen[bytes] | None = None
    t0 = time.perf_counter()
    try:
        proc = subprocess.Popen(
            [str(MUSETALK_PYTHON), "-c", runner_code],
            cwd=str(MUSETALK_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        out_bytes, _ = proc.communicate(timeout=420)
        if proc.returncode != 0:
            raise RuntimeError(f"MuseTalk failed (rc={proc.returncode}):\n{out_bytes.decode('utf-8', 'replace')[-1200:]}")
        raw_vid = MUSETALK_AVATAR_DIR / "vid_output" / f"{clip_key}.mp4"
        if not raw_vid.exists() or raw_vid.stat().st_size == 0:
            raise RuntimeError(f"MuseTalk output missing: {raw_vid}")
        shutil.move(str(raw_vid), str(out_mp4))
        print(f"[MuseTalk] Rendered full speech avatar in {time.perf_counter() - t0:.1f}s", flush=True)
        return out_mp4
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.kill()
                except OSError:
                    pass
        tmp_yaml.unlink(missing_ok=True)
        wait_gpu1_vram_zero(12.0)


# ---------------------------------------------------------------------------
# STAGE C: Subtitles, Active 16:9 Bounds, Avatar Gate & Final Compositing
# ---------------------------------------------------------------------------

def detect_active_canvas_bounds(sample_png: Path) -> tuple[int, int, int, int]:
    """Detect non-letterboxed active 16:9 content bounds from captured scene."""
    with Image.open(sample_png) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        # Verify corners aren't solid pitch black letterbox bars
        px = rgb.load()
        top_dark = all(sum(px[x, 2]) < 15 for x in range(0, w, 80))
        bot_dark = all(sum(px[x, h - 3]) < 15 for x in range(0, w, 80))
        if not top_dark and not bot_dark:
            return 0, 0, w, h
        ys = []
        for y in range(h):
            if any(sum(px[x, y]) > 18 for x in range(0, w, 40)):
                ys.append(y)
        if not ys:
            return 0, 0, w, h
        y0, y1 = ys[0], ys[-1]
        return 0, y0, w, (y1 - y0 + 1)


def _wrap_lines(text: str, max_chars: int = 52, max_lines: int = 2) -> list[str]:
    words = text.split()
    total_chars = sum(len(w) for w in words)
    if len(words) <= 1 or len(text) <= max_chars:
        return [text]
    # Balance smoothly into 2 lines <= max_chars each
    best: tuple[int, str, str] | None = None
    for i in range(1, len(words)):
        l1 = " ".join(words[:i])
        l2 = " ".join(words[i:])
        if len(l1) <= max_chars and len(l2) <= max_chars:
            diff = abs(len(l1) - len(l2))
            if best is None or diff < best[0]:
                best = (diff, l1, l2)
    if best:
        return [best[1], best[2]]

    lines: list[str] = []
    cur = ""
    for idx, w in enumerate(words):
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                rem = " ".join([cur] + words[idx + 1 :])[:max_chars]
                lines.append(rem)
                return lines[:max_lines]
    if cur:
        lines.append(cur)
    return lines[:max_lines]


def _render_subtitle_png(lines: list[str], out_png: Path) -> tuple[int, int]:
    font = load_font(46)
    pad_x, pad_y = 32, 16
    line_h = int(round(46 * 1.22))
    max_w = max(int(math.ceil(font.getlength(ln))) for ln in lines)
    w = min(1580, max_w + pad_x * 2)
    h = len(lines) * line_h + pad_y * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=14, fill=(8, 13, 24, 232), outline=(56, 189, 248, 175), width=2)
    y = pad_y - 2
    for ln in lines:
        lw = font.getlength(ln)
        lx = (w - lw) / 2.0
        draw.text((lx + 2, y + 2), ln, font=font, fill=(0, 0, 0, 210))
        draw.text((lx, y), ln, font=font, fill=(248, 250, 252, 255))
        y += line_h
    img.save(out_png)
    return w, h


def build_subtitle_chunks(timeline: dict) -> list[SubtitleChunk]:
    chunks: list[SubtitleChunk] = []
    idx = 0
    for sc in timeline["scenes"]:
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|(?<=—)\s*", sc["text"]) if p.strip()]
        phrases: list[str] = []
        for part in parts:
            words = part.split()
            if len(part) <= 96:
                phrases.append(part)
            else:
                mid = len(words) // 2
                phrases.append(" ".join(words[:mid]))
                phrases.append(" ".join(words[mid:]))

        total_w = sum(max(1, len(p)) for p in phrases)
        t_cur = sc["start_sec"]
        dur = sc["end_sec"] - sc["start_sec"]
        for p_idx, ph in enumerate(phrases):
            share = dur * (max(1, len(ph)) / total_w)
            t_next = sc["end_sec"] if p_idx == len(phrases) - 1 else round(t_cur + share, 3)
            chunks.append(SubtitleChunk(
                index=idx,
                scene_id=sc["id"],
                start_sec=round(t_cur, 3),
                end_sec=round(t_next, 3),
                text=ph,
            ))
            idx += 1
            t_cur = t_next
    return chunks


def build_still_timeline(scene_paths: dict[str, Path], timeline: dict) -> list[tuple[Path, float]]:
    """Map captured 6-scene stills (8 visual segments) cleanly onto mastered audio bounds."""
    sc_list = timeline["scenes"]
    mids = [round((sc_list[i]["end_sec"] + sc_list[i + 1]["start_sec"]) / 2.0, 3) for i in range(len(sc_list) - 1)]
    total = timeline["total_sec"]

    b0 = 0.0
    b1, b2, b3, b4, b5 = mids
    s1_split = max(1.5, b1 - 2.0)
    s2_half = round((b2 - b1) * 0.5, 3)

    return [
        (scene_paths["s1_hook"], round(s1_split - b0, 3)),
        (scene_paths["s1_hook_pin"], round(b1 - s1_split, 3)),
        (scene_paths["s2a_layers"], s2_half),
        (scene_paths["s2b_zoom_hifld"], round((b2 - b1) - s2_half, 3)),
        (scene_paths["s3_ieso_brief"], round(b3 - b2, 3)),
        (scene_paths["s4_facility_popup"], round(b4 - b3, 3)),
        (scene_paths["s5_corridor_ai_risk"], round(b5 - b4, 3)),
        (scene_paths["s6_closing"], round(total - b5, 3)),
    ]


def composite_walkthrough(
    scene_paths: dict[str, Path],
    timeline: dict,
    avatar_mp4: Path | None,
) -> Path:
    ffmpeg = resolve_tool("ffmpeg")
    SEGS_TMP_DIR.mkdir(parents=True, exist_ok=True)
    OVERLAYS_TMP_DIR.mkdir(parents=True, exist_ok=True)

    slide_x, slide_y, slide_w, slide_h = detect_active_canvas_bounds(scene_paths["s1_hook"])
    segments = build_still_timeline(scene_paths, timeline)

    # 1. Render base 1920x1080 @ 30fps video track with subtle 0.25s crossfades
    seg_videos: list[Path] = []
    for idx, (png_path, disp_dur) in enumerate(segments):
        seg_out = SEGS_TMP_DIR / f"seg_{idx:02d}.mp4"
        raw_dur = disp_dur + (XFADE_SEC if idx < len(segments) - 1 else 0.15)
        run_cmd([
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-framerate", str(FPS), "-i", str(png_path),
            "-t", f"{raw_dur:.3f}",
            "-vf", f"scale={OUT_W}:{OUT_H}:flags=lanczos,fps={FPS},format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "16",
            str(seg_out),
        ])
        seg_videos.append(seg_out)

    base_mp4 = TMP_DIR / "base_scenes_1080p.mp4"
    xf_cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for sv in seg_videos:
        xf_cmd.extend(["-i", str(sv)])

    xf_parts: list[str] = []
    cur_v = "0:v"
    cum_offset = 0.0
    for i in range(1, len(segments)):
        cum_offset += segments[i - 1][1]
        out_v = f"xv{i}"
        xf_parts.append(
            f"[{cur_v}][{i}:v]xfade=transition=fade:duration={XFADE_SEC:.3f}:offset={cum_offset:.3f}[{out_v}]"
        )
        cur_v = out_v
    xf_cmd.extend([
        "-filter_complex", ";".join(xf_parts),
        "-map", f"[{cur_v}]",
        "-t", f"{timeline['total_sec']:.3f}",
        "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        str(base_mp4),
    ])
    run_cmd(xf_cmd, timeout=240)

    # 2. Render lower-third subtitle PNGs (bold 46px, <=52 chars/line, max 2 lines, y near 0.91)
    overlays: list[dict] = []
    chunks = build_subtitle_chunks(timeline)
    sub_center_y = slide_y + int(round(0.91 * slide_h))
    for ch in chunks:
        png = OVERLAYS_TMP_DIR / f"sub_{ch.index:02d}.png"
        lines = _wrap_lines(ch.text, max_chars=52, max_lines=2)
        w, h = _render_subtitle_png(lines, png)
        x = slide_x + (slide_w - w) // 2
        y = min(OUT_H - h - 14, sub_center_y - h // 2)
        overlays.append({"path": png, "x": x, "y": y, "start": ch.start_sec, "end": ch.end_sec})

    # Subtle bottom-left watermark
    wm_font = load_font(20)
    wm_txt = "Created by MWO Pierre Rouleau"
    wm_w = int(math.ceil(wm_font.getlength(wm_txt))) + 32
    wm_h = 38
    wm_png = OVERLAYS_TMP_DIR / "watermark.png"
    wm_im = Image.new("RGBA", (wm_w, wm_h), (0, 0, 0, 0))
    wm_d = ImageDraw.Draw(wm_im)
    wm_d.rounded_rectangle((0, 0, wm_w - 1, wm_h - 1), radius=10, fill=(10, 16, 30, 185), outline=(56, 189, 248, 105), width=1)
    wm_d.text((16, 9), wm_txt, font=wm_font, fill=(203, 213, 225, 230))
    wm_im.save(wm_png)
    overlays.append({"path": wm_png, "x": 24, "y": OUT_H - wm_h - 14, "start": 0.0, "end": timeline["total_sec"]})

    # 3. Single-pass final composite: base + subtitles/watermark + speech-gated 170x170 upper-right avatar
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(base_mp4), "-i", str(timeline["master_wav"])]
    next_idx = 2
    av_idx = None
    mt_idx = None
    if avatar_mp4 is not None and avatar_mp4.exists() and AVATAR_MATTE_MP4.exists():
        av_idx = next_idx
        mt_idx = next_idx + 1
        cmd.extend(["-i", str(avatar_mp4), "-stream_loop", "-1", "-i", str(AVATAR_MATTE_MP4)])
        next_idx += 2

    ov_indices: list[tuple[int, dict]] = []
    for ov in overlays:
        cmd.extend(["-i", str(ov["path"])])
        ov_indices.append((next_idx, ov))
        next_idx += 1

    fparts: list[str] = []
    cur_label = "0:v"
    for step, (idx, ov) in enumerate(ov_indices):
        out_label = f"v{step}"
        fparts.append(
            f"[{cur_label}][{idx}:v]overlay=x={ov['x']}:y={ov['y']}:repeatlast=1:"
            f"enable='between(t,{ov['start']:.3f},{ov['end']:.3f})'[{out_label}]"
        )
        cur_label = out_label

    if av_idx is not None and mt_idx is not None:
        av_size = 170
        av_x = slide_x + slide_w - int(round(0.10 * slide_w)) - av_size
        av_y = slide_y + int(round(0.11 * slide_h))
        st = timeline["speech_start_sec"]
        en = timeline["speech_end_sec"]
        dur = timeline["speech_duration_sec"]
        fo_st = max(st, en - 0.20)
        fparts.append(
            f"[{av_idx}:v]crop=ih:ih:(iw-ih)/2:0,scale={av_size}:{av_size}:flags=lanczos,fps={FPS},format=rgba[av];"
            f"[{mt_idx}:v]crop=ih:ih:(iw-ih)/2:0,scale={av_size}:{av_size}:flags=lanczos,fps={FPS},format=gray[mt];"
            f"[av][mt]alphamerge,format=yuva420p,trim=0:{dur:.3f},"
            f"setpts=PTS-STARTPTS+{st:.3f}/TB,"
            f"fade=t=in:st={st:.3f}:d=0.20:alpha=1,"
            f"fade=t=out:st={fo_st:.3f}:d=0.20:alpha=1[fg];"
            f"[{cur_label}][fg]overlay=x={av_x}:y={av_y}:eof_action=pass:"
            f"enable='between(t,{st:.3f},{en:.3f})':format=auto[vfinal]"
        )
        cur_label = "vfinal"
    else:
        fparts.append(f"[{cur_label}]copy[vfinal]")
        cur_label = "vfinal"

    cmd.extend([
        "-filter_complex", ";".join(fparts),
        "-map", f"[{cur_label}]",
        "-map", "1:a",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-t", f"{timeline['total_sec']:.3f}",
        str(FINAL_MP4),
    ])
    run_cmd(cmd, timeout=300)
    print(f"[Composite] Rendered {FINAL_MP4} ({FINAL_MP4.stat().st_size / (1024*1024):.2f} MB)", flush=True)
    return FINAL_MP4


def extract_qc_frames(mp4_path: Path, total_sec: float) -> list[Path]:
    ffmpeg = resolve_tool("ffmpeg")
    QC_DIR.mkdir(parents=True, exist_ok=True)
    tail_t = max(1.0, total_sec - 0.50)
    targets = [
        (0.50, QC_DIR / "qc_leadin_0.5s.png"),
        (min(35.0, max(5.0, total_sec * 0.5)), QC_DIR / "qc_midspeech_35s.png"),
        (tail_t, QC_DIR / "qc_tailout.png"),
    ]
    out_frames: list[Path] = []
    for ts, out_png in targets:
        run_cmd([
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{ts:.3f}", "-i", str(mp4_path), "-frames:v", "1", str(out_png),
        ])
        out_frames.append(out_png)
    return out_frames


def main() -> None:
    parser = argparse.ArgumentParser(description="Render 16:9 Power Scraper Team Walkthrough Video")
    parser.add_argument("--no-avatar", action="store_true", help="Skip MuseTalk GPU pass for fast layout preview")
    args = parser.parse_args()

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    pin = read_pin_from_env()

    # Stage 1: Playwright 6-scene 16:9 live capture
    scene_paths = capture_live_scenes(pin)

    # Stage A: Sequential TTS on cuda:1 + mastering
    raw_wavs = synthesize_scenes_tts()
    timeline = master_audio_and_timeline(raw_wavs)

    # Stage B: Sequential MuseTalk on cuda:1 over active speech window
    avatar_mp4: Path | None = None
    if not args.no_avatar:
        avatar_mp4 = render_musetalk_speech(Path(timeline["speech_wav"]), TMP_DIR / "avatar_speech.mp4")

    # Stage C: Composite & Export 1920x1080 email-ready H.264 MP4
    final_mp4 = composite_walkthrough(scene_paths, timeline, avatar_mp4)
    qc_frames = extract_qc_frames(final_mp4, timeline["total_sec"])

    ffprobe = resolve_tool("ffprobe")
    probe = run_cmd([
        ffprobe, "-v", "error",
        "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height",
        "-of", "json", str(final_mp4),
    ])
    meta = json.loads(probe.stdout)
    dur = float(meta["format"]["duration"])
    size_mb = int(meta["format"]["size"]) / (1024 * 1024)
    streams = meta.get("streams", [])
    v_stream = next(s for s in streams if s["codec_type"] == "video")
    a_stream = next(s for s in streams if s["codec_type"] == "audio")
    gpu1 = query_gpu1_vram()

    print(f"FINAL_MP4={final_mp4} | size={size_mb:.2f}MB | dur={dur:.2f}s | {v_stream['width']}x{v_stream['height']} {v_stream['codec_name']}+{a_stream['codec_name']}")
    print("QC_FRAMES=" + ", ".join(str(p) for p in qc_frames))
    print(f"GPU1_VRAM_AFTER={gpu1}")


if __name__ == "__main__":
    main()
