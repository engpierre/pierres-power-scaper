#!/usr/bin/env python3
"""
render_security_ai.py
=====================
Audio-first, Retina 2x HiDPI 16:9 (1920x1080) Physical Security, Canadian
Industry Risk & AI Triage walkthrough pipeline for https://pierrepowerscraper.ca.

Strict isolation:
  Runs inside C:\\Anti-Gravity-Core\\pierres_power_scraper\\video_studio\\team_walkthrough\\
  and reuses shared local TTS / MuseTalk checkpoints read-only.
  Preserves existing CNSC/Bruce walkthrough files untouched.

Stages (sequential GPU VRAM hygiene on cuda:1):
  1. Synthesize 4 conversational English beats with local Qwen3-TTS (`cuda:1`),
     then tear down TTS so cuda:1 returns to 0 MiB.
  2. Master audio (`atempo=1.04`, 2-pass EBU R128 loudnorm, 1.5s lead-in /
     tail-out silence, 48 kHz AAC-ready WAV) and run CPU `faster-whisper`
     word-level alignment to resolve exact phrase cues & subtitle timestamps.
  3. Capture continuous live browser motion at 1440x810 Retina 2x (2880x1620
     CDP screencast downsampled via Lanczos to 1920x1080), driven by audio cues
     with zero frozen holds > 3s and session-only DOM sanitization.
  4. Render MuseTalk v1.5 speech-gated avatar over active speech window (`cuda:1`),
     placed dynamically at upper-right (`~10%` right, `~11%` top, `170x170`),
     then tear down cleanly so cuda:1 returns to 0 MiB.
  5. Export QuickTime-safe BT.709 H.264 MP4s:
     - power_scraper_team_security_ai_clean.mp4 (`--no-avatar` clean HUD)
     - power_scraper_team_security_ai.mp4 (speech-gated avatar)
     with QuickTime-safe subtitles (`y ~ 0.86`), 0 watermarks, and 0 tickers.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import difflib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

WORK_DIR = Path(__file__).resolve().parent
REPO_ROOT = WORK_DIR.parent.parent
ENV_PATH = REPO_ROOT / ".env"

CAPTURES_DIR = WORK_DIR / "captures" / "security_ai"
TMP_DIR = WORK_DIR / "tmp" / "security_ai"
AUDIO_TMP_DIR = TMP_DIR / "audio"
OVERLAYS_TMP_DIR = TMP_DIR / "overlays"
QC_DIR = WORK_DIR / "qc" / "security_ai"

FINAL_AVATAR_MP4 = WORK_DIR / "power_scraper_team_security_ai.mp4"
FINAL_CLEAN_MP4 = WORK_DIR / "power_scraper_team_security_ai_clean.mp4"

WORKER_URL = "https://pierrepowerscraper.ca"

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
OLLAMA_BASE_URL = "http://127.0.0.1:11434"
MIN_GPU1_FREE_MIB = 6000

OUT_W = 1920
OUT_H = 1080
VP_W = 1440
VP_H = 810
FPS = 30
LEAD_IN_SEC = 1.500
GAP_SEC = 0.250
TAIL_OUT_SEC = 1.500

SCENES: list[dict[str, str]] = [
    {
        "id": "s1_triage",
        "tts_text": (
            "Monitoring over twenty-one hundred Canadian energy and industrial nodes manually takes hours "
            "across disconnected spreadsheets. Power Scraper maps eighteen hundred thirty-seven stations and three hundred forty-six gigawatts—"
            "opening the Weekday AI Grid Brief right from morning unlock to distill national load, fuel-mix shifts, "
            "backbone high-voltage corridors, substations, and datacenters into one immediate morning risk picture."
        ),
        "display_text": (
            "Monitoring over 2,100 Canadian energy and industrial nodes manually takes hours "
            "across disconnected spreadsheets. Power Scraper maps 1,837 stations and 346 GW—"
            "opening the Weekday AI Grid Brief right from morning unlock to distill national load, fuel-mix shifts, "
            "backbone high-voltage corridors, substations, and datacenters into one immediate morning risk picture."
        ),
    },
    {
        "id": "s2_corridors",
        "tts_text": (
            "Click Corridor Watch to zero in on physical bottlenecks across Canada. Here, AI-scored Operational Drivers pair with live corridor views "
            "spanning the Bruce-to-Milton manufacturing belt, the Sarnia-Dawn petrochemical hub, and Ontario-Quebec interties. "
            "Opening Milton five-hundred-kilovolt Switching Station reveals a critical bulk transmission choke point "
            "where a single physical outage could cascade directly into regional manufacturing, refining, and supply chains."
        ),
        "display_text": (
            "Click Corridor Watch to zero in on physical bottlenecks across Canada. Here, AI-scored Operational Drivers pair with live corridor views "
            "spanning the Bruce-to-Milton manufacturing belt, the Sarnia–Dawn petrochemical hub, and Ontario–Quebec interties. "
            "Opening Milton 500 kV Switching Station reveals a critical bulk transmission choke point "
            "where a single physical outage could cascade directly into regional manufacturing, refining, and supply chains."
        ),
    },
    {
        "id": "s3_cascades",
        "tts_text": (
            "Next, click Gas-Electric Links to trace cross-sector interdependencies before trouble spreads across provinces. "
            "We glide along the TC Canadian Mainline through Dawn and Parkway Gate Stations into Enbridge regional corridors. "
            "Using instant search to open Goreway Power Station highlights its Grid Role and Upstream Dependency callout—"
            "showing exactly how an upstream gate disruption cascades into regional electricity generation and industry."
        ),
        "display_text": (
            "Next, click Gas–Electric Links to trace cross-sector interdependencies before trouble spreads across provinces. "
            "We glide along the TC Canadian Mainline through Dawn and Parkway Gate Stations into Enbridge regional corridors. "
            "Using instant search to open Goreway Power Station highlights its Grid Role & Upstream Dependency callout—"
            "showing exactly how an upstream gate disruption cascades into regional electricity generation and industry."
        ),
    },
    {
        "id": "s4_future",
        "tts_text": (
            "Finally, Future Projects maps twenty twenty-seven to twenty thirty-two protection priorities for critical infrastructure teams. "
            "Tapping Datacenters, Grid, Gas, and Nuclear filter chips and scrolling the megawatt-ranked drawer pinpoints where "
            "future risk is concentrating—from hundred-megawatt-plus hyperscale compute clusters in Montreal and Southwestern Ontario "
            "to Hydro One's Waasigan and GTA five-hundred-kilovolt reinforcements, plus new nuclear and pipeline buildouts."
        ),
        "display_text": (
            "Finally, Future Projects maps 2027–2032 protection priorities for critical infrastructure teams. "
            "Tapping Datacenters, Grid, Gas, and Nuclear filter chips and scrolling the MW-ranked drawer pinpoints where "
            "future risk is concentrating—from 100 MW+ hyperscale compute clusters in Montreal and Southwestern Ontario "
            "to Hydro One's Waasigan and GTA 500 kV reinforcements, plus new nuclear and pipeline buildouts."
        ),
    },
]


@dataclass
class SubtitleChunk:
    index: int
    scene_id: str
    start_sec: float
    end_sec: float
    text: str


def resolve_tool(name: str) -> str:
    candidate = WINGET_FFMPEG_BIN_DIR / f"{name}.exe"
    if candidate.exists():
        return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"Required executable '{name}' not found")


def load_font(px: int) -> ImageFont.FreeTypeFont:
    for fp in (FONT_BOLD, FALLBACK_FONT_BOLD):
        if fp.exists():
            return ImageFont.truetype(str(fp), px)
    return ImageFont.load_default()


def read_pin_from_env() -> str:
    if not ENV_PATH.exists():
        raise FileNotFoundError(f"Missing .env file: {ENV_PATH}")
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        k, v = raw.split("=", 1)
        if k.strip() == "POWER_SCRAPER_PIN":
            pin = v.strip().strip('"').strip("'")
            if len(pin) == 6 and pin.isdigit():
                return pin
    raise ValueError("POWER_SCRAPER_PIN not found in .env")


def run_cmd(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (rc={proc.returncode}): {' '.join(cmd[:6])}\n"
            f"STDOUT:\n{proc.stdout[-1200:]}\nSTDERR:\n{proc.stderr[-1200:]}"
        )
    return proc


def probe_video_info(media_path: Path) -> dict:
    ffprobe = resolve_tool("ffprobe")
    res = run_cmd([
        ffprobe, "-v", "error",
        "-show_entries", "format=duration,size:format_tags:stream=codec_type,codec_name,codec_tag_string,pix_fmt,color_range,color_space,color_primaries,color_transfer,width,height,sample_rate,channels",
        "-of", "json", str(media_path),
    ])
    return json.loads(res.stdout)


def probe_duration(media_path: Path) -> float:
    info = probe_video_info(media_path)
    return float(info["format"]["duration"])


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
    try:
        with urllib.request.urlopen(f"{OLLAMA_BASE_URL}/api/ps", timeout=10) as resp:
            ps_data = json.loads(resp.read().decode("utf-8"))
        models = ps_data.get("models") or []
        names = list(dict.fromkeys(
            str(m.get("name") or m.get("model") or "").strip()
            for m in models
            if (m.get("name") or m.get("model"))
        ))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        names = []
    for model_name in names:
        payload = json.dumps({"model": model_name, "keep_alive": 0}).encode("utf-8")
        req = urllib.request.Request(
            f"{OLLAMA_BASE_URL}/api/generate",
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
# STAGE 1: Sequential Qwen3-TTS (`cuda:1`), EBU R128 Audio Mastering & Whisper Sync
# ---------------------------------------------------------------------------

def _stop_tts_servers() -> None:
    try:
        urllib.request.urlopen(f"{TTS_BASE_URL}/shutdown", timeout=2)
    except (urllib.error.URLError, TimeoutError, OSError):
        pass
    time.sleep(1.0)
    try:
        subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*tts_server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }",
            ],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def _tts_health() -> bool:
    try:
        with urllib.request.urlopen(f"{TTS_BASE_URL}/health", timeout=2) as r:
            return r.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def synthesize_scenes_tts() -> list[Path]:
    if not VOICE_STUDIO_PYTHON.exists() or not VOICE_STUDIO_SERVER.exists():
        raise FileNotFoundError("Voice Studio python or tts_server.py missing")
    unload_ollama_if_needed()
    AUDIO_TMP_DIR.mkdir(parents=True, exist_ok=True)
    _stop_tts_servers()

    ref_wav = PRIMARY_REF_WAV if PRIMARY_REF_WAV.exists() else FALLBACK_REF_WAV
    if not ref_wav.exists():
        raise FileNotFoundError(f"Missing reference WAV: {ref_wav}")

    env = os.environ.copy()
    env["CUDA_VISIBLE_DEVICES"] = "1"
    env["PIERRE_TTS_VOICE"] = PIERRE_VOICE_ID
    env["PIERRE_TTS_REF_WAV"] = str(ref_wav)

    proc: subprocess.Popen[bytes] | None = None
    raw_paths: list[Path] = []
    try:
        proc = subprocess.Popen(
            [str(VOICE_STUDIO_PYTHON), str(VOICE_STUDIO_SERVER), "--api-only"],
            cwd=str(VOICE_STUDIO_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 90.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"tts_server.py exited unexpectedly rc={proc.returncode}")
            if _tts_health():
                break
            time.sleep(1.0)
        if not _tts_health():
            raise RuntimeError("tts_server.py failed health check within 90s")

        for sc in SCENES:
            out_wav = AUDIO_TMP_DIR / f"{sc['id']}_raw.wav"
            req = urllib.request.Request(
                f"{TTS_BASE_URL}/v1/audio/speech",
                data=json.dumps({
                    "model": "qwen3-tts",
                    "input": sc["tts_text"],
                    "voice": PIERRE_VOICE_ID,
                    "response_format": "wav",
                    "speed": 1.0,
                    "language": "English",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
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


def extract_whisper_words(master_wav: Path) -> list[dict]:
    """Run CPU int8 Whisper word_timestamps on mastered WAV (zero GPU VRAM impact)."""
    from faster_whisper import WhisperModel

    model = WhisperModel("base.en", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(master_wav), word_timestamps=True, vad_filter=False)
    words: list[dict] = []
    for seg in segments:
        for w in seg.words or []:
            tok = (w.word or "").strip()
            if not tok:
                continue
            words.append({
                "word": tok,
                "norm": re.sub(r"[^a-z0-9]", "", tok.lower()),
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
            })
    (TMP_DIR / "whisper_words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")
    print(f"[Whisper CPU] Extracted {len(words)} word timestamps", flush=True)
    return words


def master_audio_and_timeline(raw_paths: list[Path], atempo: float = 1.04) -> dict:
    ffmpeg = resolve_tool("ffmpeg")
    silence_filter = (
        "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.22:stop_threshold=-45dB,"
        "aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo"
    )
    scaled_paths: list[Path] = []
    scaled_durs: list[float] = []

    for sc, raw in zip(SCENES, raw_paths):
        tr = AUDIO_TMP_DIR / f"{sc['id']}_trim.wav"
        run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw), "-af", silence_filter, str(tr)])

        sc_wav = AUDIO_TMP_DIR / f"{sc['id']}_scaled.wav"
        af = (
            f"atempo={atempo:.4f},"
            "afade=t=in:st=0:d=0.015,"
            "aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo"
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
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur:.3f}", str(p),
        ])

    entries = [lead_wav]
    cur = LEAD_IN_SEC
    scene_timings = []
    for idx, (sc, sp, dur) in enumerate(zip(SCENES, scaled_paths, scaled_durs)):
        st = round(cur, 3)
        en = round(cur + dur, 3)
        scene_timings.append({
            "id": sc["id"],
            "tts_text": sc["tts_text"],
            "display_text": sc["display_text"],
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
        f"offset={ln['target_offset']}:linear=true,"
        "aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo"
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
        "-i", str(master_wav), "-ar", "44100", str(speech_wav),
    ])

    words = extract_whisper_words(master_wav)

    timeline = {
        "atempo": atempo,
        "total_sec": total_sec,
        "speech_start_sec": speech_start,
        "speech_end_sec": speech_end,
        "speech_duration_sec": speech_dur,
        "scenes": scene_timings,
        "words": words,
        "master_wav": str(master_wav),
        "speech_wav": str(speech_wav),
    }
    (TMP_DIR / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    print(f"[Audio] Mastered {total_sec:.2f}s (speech {speech_start:.2f}s..{speech_end:.2f}s)", flush=True)
    return timeline


def find_phrase_time(words: list[dict], scene: dict, keywords: list[str], fallback_frac: float) -> float:
    st, en = scene["start_sec"], scene["end_sec"]
    sc_words = [w for w in words if (st - 0.15) <= ((w["start"] + w["end"]) * 0.5) <= (en + 0.15)]
    norms = [re.sub(r"[^a-z0-9]", "", k.lower()) for k in keywords if k.strip()]
    for w in sc_words:
        if any(nk and (nk == w["norm"] or (len(nk) >= 5 and nk in w["norm"])) for nk in norms):
            return round(max(st, min(en - 0.3, w["start"] - 0.10)), 3)
    return round(st + fallback_frac * (en - st), 3)


# ---------------------------------------------------------------------------
# STAGE 2: Audio-Timed Continuous Retina 2x Live Playwright Capture
# ---------------------------------------------------------------------------

def _wait_until(t_anchor: float, target_offset_sec: float) -> None:
    rem = (t_anchor + target_offset_sec) - time.monotonic()
    if rem > 0.02:
        time.sleep(rem)


def _close_any_popup(page) -> None:
    btn = page.locator(".leaflet-popup-close-button")
    if btn.count() > 0 and btn.first.is_visible():
        btn.first.evaluate("el => el.click()")
        time.sleep(0.15)


def _scroll_popup_smoothly(page, frac: float) -> None:
    page.evaluate(
        """(frac) => {
          const el = document.querySelector('.leaflet-popup-content');
          if (el) el.scrollTo({ top: Math.round(el.scrollHeight * frac), behavior: 'smooth' });
        }""",
        frac,
    )


def _sanitize_dom_session(page) -> None:
    """Session-only DOM branding cleanup so zero personal names appear on captured frames."""
    page.evaluate("""() => {
      document.title = 'Power Scraper — Grid Situational Awareness';
      const h1 = document.querySelector('h1.visually-hidden');
      if (h1) h1.textContent = 'Power Scraper — North American Grid Telemetry & Intelligence';
      const brand = document.querySelector('#filter-drawer .brand');
      if (brand) brand.textContent = 'Grid Intel HUD';
      const mini = document.getElementById('pierre-mini-badge');
      if (mini) {
        const sp = mini.querySelectorAll('span');
        if (sp.length > 1) sp[sp.length - 1].textContent = '⚡ Grid Intel [+]';
      }
      const dockBrand = document.querySelector('#pierre-floating-dock .pierre-dock-brand span');
      if (dockBrand) dockBrand.textContent = '⚡ Grid Intel HUD';
    }""")


def _open_search_target(
    page,
    query: str,
    badge: str | None = None,
    text_hint: str | None = None,
    clear_first: bool = True,
    pan_offset: tuple[int, int] = (0, -90),
    wait_after_click: float = 1.25,
) -> None:
    _close_any_popup(page)
    inp = page.locator("#hud-global-search")
    inp.evaluate("el => el.focus()")
    if clear_first:
        inp.fill("")
    inp.type(query, delay=34)
    page.wait_for_selector("#hud-global-search-results .global-search-item", state="visible", timeout=8000)
    items = page.locator("#hud-global-search-results .global-search-item")
    pick = items.first
    if badge or text_hint:
        for i in range(items.count()):
            txt = items.nth(i).inner_text()
            if (not badge or badge in txt) and (not text_hint or text_hint.lower() in txt.lower()):
                pick = items.nth(i)
                break
    onclick_attr = pick.get_attribute("onclick") or ""
    m_focus = re.search(r"focusMapFeature\(\s*'([^']+)'\s*,\s*'([^']+)'", onclick_attr)
    time.sleep(0.18)
    pick.evaluate("el => el.click()")
    time.sleep(wait_after_click)
    dx, dy = pan_offset
    if m_focus:
        f_kind, f_id = m_focus.group(1), m_focus.group(2)
        page.evaluate(
            """async ([kind, fid, dx, dy]) => {
              if (typeof ensureFeatureLayerEnabled === 'function') ensureFeatureLayerEnabled(kind);
              if (kind === 'plant' && map && map.getZoom() < 11) {
                const entry0 = FEATURE_LAYER_REFS.get(`${kind}:${fid}`);
                if (entry0?.latlng) map.setView(entry0.latlng, 11, { animate: false });
                else map.setZoom(11, { animate: false });
              }
              if (kind === 'plant' && typeof renderPlants === 'function') await renderPlants();
              if (map && (dx || dy)) map.panBy([dx, dy], { animate: false });
              const refreshed = FEATURE_LAYER_REFS.get(`${kind}:${fid}`);
              if (refreshed?.layer) {
                if (typeof refreshed.layer.getPopup === 'function' && refreshed.layer.getPopup()) {
                  refreshed.layer.getPopup().options.autoPan = false;
                }
                if (refreshed.layer.openPopup) refreshed.layer.openPopup();
              }
            }""",
            [f_kind, f_id, dx, dy],
        )
    elif dx or dy:
        page.evaluate("([dx, dy]) => { if (map) map.panBy([dx, dy], { animate: false }); }", [dx, dy])
    page.wait_for_selector(".leaflet-popup-content", state="visible", timeout=8000)
    time.sleep(0.25)


def capture_live_walkthrough_video(pin: str, timeline: dict) -> dict:
    """Authenticate, sanitize visible session labels, then record 2x Retina 2880x1620 CDP frames synced to audio cues."""
    import base64

    frames_dir = TMP_DIR / "cdp_frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)

    storage_json = TMP_DIR / "storage_state.json"
    sc_map = {s["id"]: s for s in timeline["scenes"]}
    words = timeline.get("words", [])
    total_sec = timeline["total_sec"]
    cue_log: list[dict] = []
    recorded_frames: list[tuple[float, Path]] = []

    def mark(name: str, target_sec: float, t0: float) -> None:
        actual = round(time.monotonic() - t0, 3)
        drift = round(actual - target_sec, 3)
        cue_log.append({"cue": name, "target_sec": round(target_sec, 3), "actual_sec": actual, "drift_sec": drift})
        print(f"[Cue] {name}: target={target_sec:.2f}s actual={actual:.2f}s drift={drift:+.2f}s", flush=True)

    s1 = sc_map["s1_triage"]
    s2 = sc_map["s2_corridors"]
    s3 = sc_map["s3_cascades"]
    s4 = sc_map["s4_future"]

    # Resolve audio-driven phrase cues from Whisper timestamps
    c_s1_brief = find_phrase_time(words, s1, ["weekday", "brief"], 0.36)
    c_s1_fuel = find_phrase_time(words, s1, ["distill", "national", "load", "fuel"], 0.56)
    c_s1_risk = find_phrase_time(words, s1, ["substations", "datacenters", "morning", "risk"], 0.78)

    c_s2_bruce = find_phrase_time(words, s2, ["bruce", "milton", "manufacturing"], 0.24)
    c_s2_sarnia = find_phrase_time(words, s2, ["sarnia", "dawn", "petrochemical"], 0.38)
    c_s2_qc = find_phrase_time(words, s2, ["quebec", "interties"], 0.50)
    c_s2_milton = find_phrase_time(words, s2, ["opening", "switching", "station"], 0.60)
    c_s2_cascade = find_phrase_time(words, s2, ["cascade", "manufacturing", "refining"], 0.84)

    c_s3_dawn = find_phrase_time(words, s3, ["mainline", "dawn"], 0.28)
    c_s3_parkway = find_phrase_time(words, s3, ["parkway", "enbridge"], 0.44)
    c_s3_goreway = find_phrase_time(words, s3, ["search", "goreway"], 0.58)
    c_s3_upstream = find_phrase_time(words, s3, ["upstream", "dependency", "callout"], 0.78)

    c_s4_dc = find_phrase_time(words, s4, ["datacenters"], 0.20)
    c_s4_grid = find_phrase_time(words, s4, ["grid"], 0.25)
    c_s4_gas = find_phrase_time(words, s4, ["gas"], 0.30)
    c_s4_nuc = find_phrase_time(words, s4, ["nuclear"], 0.35)
    c_s4_scroll = find_phrase_time(words, s4, ["scrolling", "megawatt", "drawer"], 0.44)
    c_s4_mtl = find_phrase_time(words, s4, ["montreal", "southwestern", "hyperscale"], 0.56)
    c_s4_waas = find_phrase_time(words, s4, ["waasigan"], 0.74)
    c_s4_gta = find_phrase_time(words, s4, ["reinforcements", "buildouts"], 0.88)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--force-device-scale-factor=2", "--high-dpi-support=1"],
        )
        try:
            # 1. Authenticate cleanly into storage_state so recorded frame 0 has no PIN gate
            auth_ctx = browser.new_context(viewport={"width": VP_W, "height": VP_H}, device_scale_factor=2)
            auth_page = auth_ctx.new_page()
            auth_page.goto(WORKER_URL, wait_until="domcontentloaded", timeout=30000)
            auth_page.wait_for_selector("#pin-overlay", state="visible", timeout=15000)
            for digit in pin:
                auth_page.locator("#pin-overlay .pin-btn", has_text=digit).first.click()
                time.sleep(0.05)
            auth_page.wait_for_selector("#team-topbar", state="visible", timeout=20000)
            auth_page.wait_for_timeout(800)
            auth_ctx.storage_state(path=str(storage_json))
            auth_ctx.close()

            # 2. Continuous 2x Retina 2880x1620 CDP Screencast Capture
            rec_ctx = browser.new_context(
                storage_state=str(storage_json),
                viewport={"width": VP_W, "height": VP_H},
                device_scale_factor=2,
            )
            page = rec_ctx.new_page()
            page.goto(WORKER_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#team-topbar", state="visible", timeout=20000)
            _sanitize_dom_session(page)
            page.evaluate("""() => {
              if (typeof toggleFilterDrawer === 'function') toggleFilterDrawer(false);
              if (typeof toggleLegend === 'function') toggleLegend(false);
              if (typeof toggleGridBrief === 'function') toggleGridBrief(false);
              if (map) map.setView([46.6, -87.0], 4.8, { animate: false });
            }""")
            page.wait_for_timeout(1200)

            cdp = rec_ctx.new_cdp_session(page)
            frame_counter = {"n": 0}

            def on_frame(ev: dict) -> None:
                idx = frame_counter["n"]
                frame_counter["n"] += 1
                ts = float(ev.get("metadata", {}).get("timestamp") or time.time())
                out_jpg = frames_dir / f"f_{idx:05d}.jpg"
                out_jpg.write_bytes(base64.b64decode(ev["data"]))
                recorded_frames.append((ts, out_jpg))
                try:
                    cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
                except Exception:
                    pass

            cdp.on("Page.screencastFrame", on_frame)
            cdp.send("Page.startScreencast", {
                "format": "jpeg",
                "quality": 93,
                "maxWidth": 2880,
                "maxHeight": 1620,
                "everyNthFrame": 1,
            })

            t0 = time.monotonic()
            t_start_epoch = time.time()

            # Lead-in continuous sweep across Canada's Live Grid
            page.evaluate("() => { if (map) map.panBy([120, 35], { animate: true, duration: 1.4 }); }")

            # --- BEAT 1: Rapid AI Triage at National Scale ---
            _wait_until(t0, s1["start_sec"])
            mark("s1_start_national_pan", s1["start_sec"], t0)
            page.evaluate("""() => {
              const card = document.getElementById('grid-brief-card');
              if (card) card.hidden = true;
              if (map) map.flyTo([45.6, -81.8], 5.6, { animate: true, duration: 2.3 });
            }""")

            # Keep motion cadence <= 2.9s prior to Weekday AI Grid Brief cue
            t_cur = s1["start_sec"]
            while c_s1_brief - t_cur > 2.9:
                t_cur = round(t_cur + 2.7, 3)
                _wait_until(t0, t_cur)
                mark(f"s1_pan_{t_cur:.1f}", t_cur, t0)
                page.evaluate("() => { if (map) map.panBy([80, 18], { animate: true, duration: 2.1 }); }")

            t_b1_brief = max(t_cur + 0.5, c_s1_brief)
            _wait_until(t0, t_b1_brief)
            mark("s1_open_ai_brief", t_b1_brief, t0)
            page.evaluate("""() => {
              const card = document.getElementById('grid-brief-card');
              if (card) { card.hidden = false; card.style.left = '16px'; card.style.right = 'auto'; card.style.top = '72px'; }
              if (typeof toggleGridBrief === 'function') toggleGridBrief(true);
              if (map) map.setView([44.3, -79.4], 6.4, { animate: true, duration: 2.2 });
            }""")

            t_b1_fuel = max(t_b1_brief + 2.2, min(c_s1_fuel, t_b1_brief + 2.9))
            _wait_until(t0, t_b1_fuel)
            mark("s1_hover_fuel_mix", t_b1_fuel, t0)
            box = page.locator("#brief-fuel-mix-wrap").bounding_box()
            if box:
                page.mouse.move(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.5, steps=8)
                time.sleep(0.22)
                page.mouse.move(box["x"] + box["width"] * 0.72, box["y"] + box["height"] * 0.5, steps=8)
            page.evaluate("() => { if (map) map.panBy([-75, 22], { animate: true, duration: 2.0 }); }")

            t_b1_sub = min(s1["end_sec"] - 3.6, max(t_b1_fuel + 2.5, c_s1_risk - 2.4))
            if t_b1_sub > t_b1_fuel + 1.8:
                _wait_until(t0, t_b1_sub)
                mark("s1_pan_substations", t_b1_sub, t0)
                page.evaluate("() => { if (map) map.panBy([70, -14], { animate: true, duration: 2.0 }); }")
                t_b1_prev = t_b1_sub
            else:
                t_b1_prev = t_b1_fuel

            t_risk = min(s1["end_sec"] - 1.4, max(t_b1_prev + 2.4, c_s1_risk))
            _wait_until(t0, t_risk)
            mark("s1_pan_morning_risk", t_risk, t0)
            page.evaluate("() => { if (map) map.panBy([-50, 15], { animate: true, duration: 1.8 }); }")

            _wait_until(t0, s1["end_sec"] - 0.6)
            page.evaluate("""() => {
              if (typeof toggleGridBrief === 'function') toggleGridBrief(false);
              const card = document.getElementById('grid-brief-card');
              if (card) { card.style.left = ''; card.style.right = ''; card.style.top = ''; card.hidden = true; }
            }""")

            # --- BEAT 2: Pinpointing Physical Choke Points (Corridor Watch) ---
            _wait_until(t0, s2["start_sec"])
            mark("s2_corridor_watch", s2["start_sec"], t0)
            page.locator("#preset-corridor_watch").evaluate("el => el.click()")
            page.wait_for_selector("#intel-side-drawer:not([hidden])", timeout=8000)
            page.evaluate("""() => {
              if (typeof toggleGridBrief === 'function') toggleGridBrief(false);
              const card = document.getElementById('grid-brief-card');
              if (card) card.hidden = true;
              const d = document.getElementById('intel-side-drawer');
              if (d) { d.style.right = 'auto'; d.style.left = '16px'; d.style.top = '72px'; }
              if (typeof filterState !== 'undefined' && filterState.master) filterState.master.clusterPlants = false;
              if (map) map.flyTo([44.1, -80.1], 6.8, { animate: true, duration: 2.0 });
            }""")

            t_b2_bruce = max(s2["start_sec"] + 2.3, min(c_s2_bruce, s2["start_sec"] + 2.9))
            _wait_until(t0, t_b2_bruce)
            mark("s2_glide_bruce_milton", t_b2_bruce, t0)
            page.evaluate("() => { if (map) map.flyTo([43.85, -80.55], 7.8, { animate: true, duration: 2.1 }); }")

            t_b2_sarnia = max(t_b2_bruce + 2.4, min(c_s2_sarnia, t_b2_bruce + 2.9))
            _wait_until(t0, t_b2_sarnia)
            mark("s2_glide_sarnia_dawn", t_b2_sarnia, t0)
            page.evaluate("""() => {
              if (map) map.flyTo([42.85, -82.25], 8.4, { animate: true, duration: 2.1 });
              const b = document.getElementById('intel-drawer-body');
              if (b) b.scrollTo({ top: 140, behavior: 'smooth' });
            }""")

            t_b2_qc = max(t_b2_sarnia + 2.4, min(c_s2_qc, t_b2_sarnia + 2.9))
            _wait_until(t0, t_b2_qc)
            mark("s2_glide_on_qc_interties", t_b2_qc, t0)
            page.evaluate("() => { if (map) map.flyTo([45.25, -75.20], 7.2, { animate: true, duration: 2.0 }); }")

            t_b2_milton = max(t_b2_qc + 2.3, min(c_s2_milton, t_b2_qc + 2.9))
            _wait_until(t0, t_b2_milton)
            mark("s2_open_milton_500kv", t_b2_milton, t0)
            _open_search_target(page, "Milton 500", badge="SUB", pan_offset=(-150, -95), wait_after_click=1.10)

            t_b2_mid = min(s2["end_sec"] - 3.4, t_b2_milton + 2.7)
            if t_b2_mid > t_b2_milton + 2.0:
                _wait_until(t0, t_b2_mid)
                mark("s2_scroll_milton_mid", t_b2_mid, t0)
                _scroll_popup_smoothly(page, 0.45)
                page.evaluate("() => { if (map) map.panBy([35, 0], { animate: true, duration: 1.6 }); }")
                t_b2_prev = t_b2_mid
            else:
                t_b2_prev = t_b2_milton

            t_b2_cas = min(s2["end_sec"] - 1.3, max(t_b2_prev + 2.4, c_s2_cascade))
            _wait_until(t0, t_b2_cas)
            mark("s2_scroll_milton_popup", t_b2_cas, t0)
            _scroll_popup_smoothly(page, 0.90)
            page.evaluate("() => { if (map) map.panBy([-35, 0], { animate: true, duration: 1.6 }); }")

            t_b2_cur = t_b2_cas
            while (s2["end_sec"] - 0.8) - t_b2_cur > 2.9:
                t_b2_cur = round(t_b2_cur + 2.7, 3)
                _wait_until(t0, t_b2_cur)
                mark(f"s2_pan_{t_b2_cur:.1f}", t_b2_cur, t0)
                page.evaluate("() => { if (map) map.panBy([40, 12], { animate: true, duration: 2.0 }); }")

            _wait_until(t0, s2["end_sec"] - 0.6)
            _close_any_popup(page)
            page.evaluate("""() => {
              if (typeof closeIntelDrawer === 'function') closeIntelDrawer();
              const d = document.getElementById('intel-side-drawer');
              if (d) { d.style.right = ''; d.style.left = ''; d.style.top = ''; }
            }""")

            # --- BEAT 3: Tracing Cross-Sector Cascades (Gas-Electric Links) ---
            _wait_until(t0, s3["start_sec"])
            mark("s3_gas_electric_links", s3["start_sec"], t0)
            page.locator("#preset-gas_electric").evaluate("el => el.click()")
            page.evaluate("""() => {
              if (typeof toggleGridBrief === 'function') toggleGridBrief(false);
              const card = document.getElementById('grid-brief-card');
              if (card) card.hidden = true;
              if (map) map.flyTo([43.15, -80.95], 7.4, { animate: true, duration: 2.2 });
            }""")

            t_b3_dawn = max(s3["start_sec"] + 2.4, min(c_s3_dawn, s3["start_sec"] + 2.9))
            _wait_until(t0, t_b3_dawn)
            mark("s3_glide_dawn_hub", t_b3_dawn, t0)
            page.evaluate("() => { if (map) map.flyTo([42.98, -81.95], 8.2, { animate: true, duration: 2.2 }); }")

            t_b3_pk = max(t_b3_dawn + 2.4, min(c_s3_parkway, t_b3_dawn + 2.9))
            _wait_until(t0, t_b3_pk)
            mark("s3_glide_parkway_enbridge", t_b3_pk, t0)
            page.evaluate("() => { if (map) map.flyTo([43.62, -79.82], 9.6, { animate: true, duration: 2.2 }); }")

            t_b3_gor = max(t_b3_pk + 2.3, min(c_s3_goreway, t_b3_pk + 2.9))
            _wait_until(t0, t_b3_gor)
            mark("s3_open_goreway", t_b3_gor, t0)
            _open_search_target(page, "Goreway power", badge="PLANT", pan_offset=(0, -165), wait_after_click=1.10)

            t_b3_mid = min(s3["end_sec"] - 3.6, t_b3_gor + 2.6)
            if t_b3_mid > t_b3_gor + 2.0:
                _wait_until(t0, t_b3_mid)
                mark("s3_scroll_goreway_mid", t_b3_mid, t0)
                _scroll_popup_smoothly(page, 0.45)
                t_b3_prev = t_b3_mid
            else:
                t_b3_prev = t_b3_gor

            t_b3_up1 = min(s3["end_sec"] - 1.6, max(t_b3_prev + 2.2, c_s3_upstream))
            _wait_until(t0, t_b3_up1)
            mark("s3_scroll_upstream_dep", t_b3_up1, t0)
            _scroll_popup_smoothly(page, 0.90)
            page.evaluate("() => { if (map) map.panBy([30, 8], { animate: true, duration: 1.5 }); }")

            t_b3_cur = t_b3_up1
            while (s3["end_sec"] - 0.7) - t_b3_cur > 2.9:
                t_b3_cur = round(t_b3_cur + 2.7, 3)
                _wait_until(t0, t_b3_cur)
                mark(f"s3_pan_{t_b3_cur:.1f}", t_b3_cur, t0)
                page.evaluate("() => { if (map) map.panBy([-32, 10], { animate: true, duration: 1.9 }); }")

            _wait_until(t0, s3["end_sec"] - 0.5)
            _close_any_popup(page)

            # --- BEAT 4: Anticipating 2027-2032 Protection Priorities (Future Projects) ---
            _wait_until(t0, s4["start_sec"])
            mark("s4_future_projects_open", s4["start_sec"], t0)
            page.locator("#preset-future_projects").evaluate("el => el.click()")
            page.wait_for_selector("#intel-side-drawer:not([hidden])", timeout=8000)
            page.evaluate("""() => {
              if (typeof toggleGridBrief === 'function') toggleGridBrief(false);
              const card = document.getElementById('grid-brief-card');
              if (card) card.hidden = true;
              const d = document.getElementById('intel-side-drawer');
              if (d) { d.style.right = 'auto'; d.style.left = '16px'; d.style.top = '72px'; }
              if (map) map.flyTo([45.3, -80.4], 5.6, { animate: true, duration: 1.8 });
            }""")

            if c_s4_dc - s4["start_sec"] > 2.9:
                t_b4_pre = round(s4["start_sec"] + 2.6, 3)
                _wait_until(t0, t_b4_pre)
                mark("s4_pan_future_overview", t_b4_pre, t0)
                page.evaluate("() => { if (map) map.panBy([75, -15], { animate: true, duration: 2.0 }); }")

            # Tap Datacenters, Grid, Gas, Nuclear chips on Whisper cues
            t_dc = max(s4["start_sec"] + 1.8, c_s4_dc)
            _wait_until(t0, t_dc)
            mark("s4_chip_datacenters", t_dc, t0)
            page.locator("#intel-drawer-body .fp-cat-chip", has_text="Datacenters").evaluate("el => el.click()")

            t_grid = max(t_dc + 0.55, c_s4_grid)
            _wait_until(t0, t_grid)
            mark("s4_chip_grid", t_grid, t0)
            page.locator("#intel-drawer-body .fp-cat-chip", has_text="Grid").evaluate("el => el.click()")

            t_gas = max(t_grid + 0.55, c_s4_gas)
            _wait_until(t0, t_gas)
            mark("s4_chip_gas", t_gas, t0)
            page.locator("#intel-drawer-body .fp-cat-chip", has_text="Gas").evaluate("el => el.click()")

            t_nuc = max(t_gas + 0.55, c_s4_nuc)
            _wait_until(t0, t_nuc)
            mark("s4_chip_nuclear", t_nuc, t0)
            page.locator("#intel-drawer-body .fp-cat-chip", has_text="Nuclear").evaluate("el => el.click()")

            t_scr = max(t_nuc + 1.2, c_s4_scroll)
            _wait_until(t0, t_scr)
            mark("s4_scroll_mw_drawer", t_scr, t0)
            page.locator("#intel-drawer-body .fp-cat-chip", has_text="All").evaluate("el => el.click()")
            page.evaluate("""() => {
              const b = document.getElementById('intel-drawer-body');
              if (b) b.scrollTo({ top: 240, behavior: 'smooth' });
              if (map) map.panBy([60, -25], { animate: true, duration: 1.6 });
            }""")

            if c_s4_mtl - t_scr > 2.9:
                t_scr2 = round(t_scr + 2.5, 3)
                _wait_until(t0, t_scr2)
                mark("s4_scroll_mw_drawer_2", t_scr2, t0)
                page.evaluate("""() => {
                  const b = document.getElementById('intel-drawer-body');
                  if (b) b.scrollTo({ top: 520, behavior: 'smooth' });
                  if (map) map.panBy([50, 15], { animate: true, duration: 1.8 });
                }""")
                t_prev4 = t_scr2
            else:
                t_prev4 = t_scr

            t_mtl = max(t_prev4 + 2.0, min(c_s4_mtl, t_prev4 + 2.9))
            _wait_until(t0, t_mtl)
            mark("s4_fly_montreal_dc", t_mtl, t0)
            _open_search_target(page, "Montreal", badge="FUTURE", pan_offset=(-150, -115), wait_after_click=1.10)

            t_waas = max(t_mtl + 2.6, min(c_s4_waas, t_mtl + 2.9))
            _wait_until(t0, t_waas)
            mark("s4_fly_waasigan_tx", t_waas, t0)
            _open_search_target(page, "Waasigan", badge="FUTURE", pan_offset=(-150, -115), wait_after_click=1.10)
            _scroll_popup_smoothly(page, 0.55)

            t_gta = min(total_sec - 2.6, max(t_waas + 2.6, c_s4_gta))
            _wait_until(t0, t_gta)
            mark("s4_fly_gta_500kv", t_gta, t0)
            _open_search_target(page, "Bowmanville-GTA", badge="FUTURE", pan_offset=(-150, -175), wait_after_click=1.10)
            _scroll_popup_smoothly(page, 0.85)

            _wait_until(t0, total_sec - 1.2)
            mark("s4_tail_pan", total_sec - 1.2, t0)
            page.evaluate("() => { if (map) map.panBy([28, 0], { animate: true, duration: 1.3 }); }")

            _wait_until(t0, total_sec + 0.4)
            mark("capture_end", total_sec + 0.4, t0)
            t_end_epoch = time.time()

            try:
                cdp.send("Page.stopScreencast")
            except Exception:
                pass
            rec_ctx.close()
        finally:
            browser.close()

    if not recorded_frames:
        raise RuntimeError("No CDP Retina frames captured!")

    manifest_txt = TMP_DIR / "cdp_concat.txt"
    lines: list[str] = []
    start_idx = 0
    for idx, (ts, _) in enumerate(recorded_frames):
        if ts >= t_start_epoch:
            start_idx = max(0, idx - 1)
            break

    trimmed = recorded_frames[start_idx:]
    with Image.open(trimmed[0][1]) as sample_im:
        raw_w, raw_h = sample_im.size

    for i, (ts, fpath) in enumerate(trimmed):
        lines.append(f"file '{fpath.resolve().as_posix()}'")
        if i < len(trimmed) - 1:
            dt = max(0.015, trimmed[i + 1][0] - ts)
        else:
            dt = max(0.25, t_end_epoch - ts)
        lines.append(f"duration {dt:.4f}")
    lines.append(f"file '{trimmed[-1][1].resolve().as_posix()}'")
    manifest_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    sum_dt = sum(
        max(0.015, trimmed[i + 1][0] - trimmed[i][0]) if i < len(trimmed) - 1 else max(0.25, t_end_epoch - trimmed[i][0])
        for i in range(len(trimmed))
    )
    print(f"[Retina Capture] {len(trimmed)} CDP frames @ {raw_w}x{raw_h} | span={sum_dt:.2f}s (target={total_sec:.2f}s)", flush=True)
    return {
        "concat_manifest": str(manifest_txt),
        "raw_width": raw_w,
        "raw_height": raw_h,
        "frames_count": len(trimmed),
        "cues": cue_log,
    }


# ---------------------------------------------------------------------------
# STAGE 3: Sequential MuseTalk v1.5 Lip-Sync Avatar (`cuda:1`)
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
    tmp_yaml = TMP_DIR / "_tmp_security_ai_avatar.yaml"
    clip_key = "power_scraper_security_ai_speech"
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
        print(f"[MuseTalk] Rendered speech avatar in {time.perf_counter() - t0:.1f}s", flush=True)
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
# STAGE 4: Word-Synced QuickTime-Safe Subtitles & BT.709 Compositing
# ---------------------------------------------------------------------------

def _wrap_lines(text: str, max_chars: int = 52, max_lines: int = 2) -> list[str]:
    words = text.split()
    if len(words) <= 1 or len(text) <= max_chars:
        return [text]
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
    w = min(1620, max_w + pad_x * 2)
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


def _align_scene_word_times(display_words: list[str], whisper_words: list[dict], sc_start: float, sc_end: float) -> list[tuple[float, float]]:
    """Map clean display tokens to Whisper word timestamps with monotonic interpolation for unaligned numbers/acronyms."""
    sc_w = [w for w in whisper_words if (sc_start - 0.15) <= ((w["start"] + w["end"]) * 0.5) <= (sc_end + 0.15)]
    disp_norm = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in display_words]
    wh_norm = [w["norm"] for w in sc_w]

    n = len(display_words)
    times: list[tuple[float, float] | None] = [None] * n
    if sc_w:
        sm = difflib.SequenceMatcher(None, disp_norm, wh_norm, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    w_obj = sc_w[j1 + k]
                    times[i1 + k] = (
                        max(sc_start, min(sc_end, w_obj["start"])),
                        max(sc_start, min(sc_end, w_obj["end"])),
                    )

    # Fill gaps monotonically between matched anchors
    idx = 0
    while idx < n:
        if times[idx] is not None:
            idx += 1
            continue
        gap_start = idx
        while idx < n and times[idx] is None:
            idx += 1
        gap_end = idx
        t_left = times[gap_start - 1][1] if gap_start > 0 and times[gap_start - 1] is not None else sc_start
        t_right = times[gap_end][0] if gap_end < n and times[gap_end] is not None else sc_end
        t_right = max(t_left + 0.05 * (gap_end - gap_start), t_right)
        span = t_right - t_left
        cnt = gap_end - gap_start
        for k in range(cnt):
            s_t = t_left + span * (k / cnt)
            e_t = t_left + span * ((k + 1) / cnt)
            times[gap_start + k] = (round(s_t, 3), round(e_t, 3))

    return [t if t is not None else (sc_start, sc_end) for t in times]


def build_subtitle_chunks(timeline: dict) -> list[SubtitleChunk]:
    chunks: list[SubtitleChunk] = []
    whisper_words = timeline.get("words", [])
    idx = 0
    for sc in timeline["scenes"]:
        disp_words = sc["display_text"].split()
        w_times = _align_scene_word_times(disp_words, whisper_words, sc["start_sec"], sc["end_sec"])

        # Group words into chunks <= 88 chars (fitting cleanly in <= 2 lines of <= 52 chars)
        # Prefer breaking cleanly on sentence/em-dash boundaries.
        groups: list[tuple[int, int]] = []
        cur_start = 0
        cur_chars = 0
        for wi, w_str in enumerate(disp_words):
            cand_chars = cur_chars + (1 if cur_chars else 0) + len(w_str)
            ends_sentence = w_str.endswith((".", "!", "?", "—"))
            ends_clause = w_str.endswith(",") and cand_chars >= 48
            if cur_chars > 0 and cand_chars > 88:
                groups.append((cur_start, wi))
                cur_start = wi
                cur_chars = len(w_str)
            elif (ends_sentence or ends_clause) and cand_chars >= 36:
                groups.append((cur_start, wi + 1))
                cur_start = wi + 1
                cur_chars = 0
            else:
                cur_chars = cand_chars
        if cur_start < len(disp_words):
            groups.append((cur_start, len(disp_words)))

        # Balance trailing orphan chunks (< 4 words) by splitting previous group if needed
        for gi, (g_s, g_e) in enumerate(groups):
            phrase = " ".join(disp_words[g_s:g_e])
            st = sc["start_sec"] if gi == 0 else round(w_times[g_s][0], 3)
            en = sc["end_sec"] if gi == len(groups) - 1 else round(w_times[g_e - 1][1], 3)
            en = max(st + 0.35, en)
            chunks.append(SubtitleChunk(
                index=idx,
                scene_id=sc["id"],
                start_sec=st,
                end_sec=en,
                text=phrase,
            ))
            idx += 1

    # Ensure zero gaps or overlaps between consecutive chunks inside the same scene
    for k in range(len(chunks) - 1):
        if chunks[k].scene_id == chunks[k + 1].scene_id:
            chunks[k].end_sec = chunks[k + 1].start_sec

    return chunks


def encode_variant(capture_meta: dict, timeline: dict, subtitle_overlays: list[dict], avatar_mp4: Path | None, out_mp4: Path) -> Path:
    ffmpeg = resolve_tool("ffmpeg")
    concat_manifest = Path(capture_meta["concat_manifest"])
    total_sec = float(timeline["total_sec"])

    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_manifest),
        "-i", str(timeline["master_wav"]),
    ]

    next_idx = 2
    av_idx = None
    mt_idx = None
    if avatar_mp4 is not None and avatar_mp4.exists() and AVATAR_MATTE_MP4.exists():
        av_idx = next_idx
        mt_idx = next_idx + 1
        cmd.extend(["-i", str(avatar_mp4), "-stream_loop", "-1", "-i", str(AVATAR_MATTE_MP4)])
        next_idx += 2

    ov_indices: list[tuple[int, dict]] = []
    for ov in subtitle_overlays:
        cmd.extend(["-i", str(ov["path"])])
        ov_indices.append((next_idx, ov))
        next_idx += 1

    fo_vid = max(0.0, total_sec - 0.35)
    fparts: list[str] = [
        f"[0:v]scale={OUT_W}:{OUT_H}:flags=lanczos,fps={FPS},format=rgba,"
        f"fade=t=in:st=0:d=0.35,fade=t=out:st={fo_vid:.3f}:d=0.35[vbase]"
    ]
    cur_label = "vbase"
    for step, (idx, ov) in enumerate(ov_indices):
        out_label = f"vs{step}"
        fparts.append(
            f"[{cur_label}][{idx}:v]overlay=x={ov['x']}:y={ov['y']}:repeatlast=1:"
            f"enable='between(t,{ov['start']:.3f},{ov['end']:.3f})'[{out_label}]"
        )
        cur_label = out_label

    if av_idx is not None and mt_idx is not None:
        # Dynamic upper-right inset placement relative to active canvas bounds
        slide_x, slide_y, slide_w, slide_h = 0, 0, OUT_W, OUT_H
        av_size = 170
        av_x = slide_x + slide_w - int(round(0.10 * slide_w)) - av_size
        av_y = slide_y + int(round(0.11 * slide_h))
        st = timeline["speech_start_sec"]
        en = timeline["speech_end_sec"]
        dur = timeline["speech_duration_sec"]
        fo_st = max(st, en - 0.20)
        fparts.append(
            f"[{av_idx}:v]crop=ih:ih:(iw-ih)/2:0,scale={av_size}:{av_size}:flags=lanczos,fps={FPS},format=rgba[av];"
            f"[{mt_idx}:v]crop=ih:ih:(iw-ih)/2:0,scale={av_size}:{av_size}:flags=lanczos,fps={FPS},format=gray,lut=c0='clip(round((val-22)*255/213),0,255)'[mt];"
            f"[av][mt]alphamerge,format=yuva420p,trim=0:{dur:.3f},"
            f"setpts=PTS-STARTPTS+{st:.3f}/TB,"
            f"fade=t=in:st={st:.3f}:d=0.20:alpha=1,"
            f"fade=t=out:st={fo_st:.3f}:d=0.20:alpha=1[fg];"
            f"[{cur_label}][fg]overlay=x={av_x}:y={av_y}:eof_action=pass:"
            f"enable='between(t,{st:.3f},{en:.3f})':format=auto[vpre]"
        )
        cur_label = "vpre"

    fparts.append(
        f"[{cur_label}]scale=in_color_matrix=auto:out_color_matrix=bt709:out_range=tv,"
        f"format=yuv420p,setsar=1[vfinal]"
    )

    cmd.extend([
        "-filter_complex", ";".join(fparts),
        "-map", "[vfinal]",
        "-map", "1:a",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-profile:v", "high",
        "-level:v", "4.1",
        "-tag:v", "avc1",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv",
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-bsf:v", "h264_metadata=video_full_range_flag=0:colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
        "-movflags", "+faststart",
        "-map_metadata", "-1",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-ac", "2",
        "-t", f"{total_sec:.3f}",
        str(out_mp4),
    ])
    run_cmd(cmd, timeout=420)
    print(f"[Composite] Encoded {out_mp4.name} ({out_mp4.stat().st_size / (1024 * 1024):.2f} MB)", flush=True)
    return out_mp4


def prepare_subtitle_overlays(timeline: dict) -> list[dict]:
    OVERLAYS_TMP_DIR.mkdir(parents=True, exist_ok=True)
    overlays: list[dict] = []
    chunks = build_subtitle_chunks(timeline)
    # Place lower-third subtitles centered around y = 0.855 * 1080 (~14% above bottom to clear QuickTime scrubber)
    max_bottom = int(round(0.905 * OUT_H))
    target_center_y = int(round(0.855 * OUT_H))
    for ch in chunks:
        png = OVERLAYS_TMP_DIR / f"sub_{ch.index:02d}.png"
        lines = _wrap_lines(ch.text, max_chars=52, max_lines=2)
        w, h = _render_subtitle_png(lines, png)
        x = (OUT_W - w) // 2
        y = min(max_bottom - h, target_center_y - h // 2)
        overlays.append({"path": png, "x": x, "y": y, "start": ch.start_sec, "end": ch.end_sec})
    return overlays


def extract_qc_frames(mp4_path: Path, timeline: dict, capture_meta: dict) -> list[Path]:
    ffmpeg = resolve_tool("ffmpeg")
    if QC_DIR.exists():
        for old_png in QC_DIR.glob("*.png"):
            old_png.unlink(missing_ok=True)
    QC_DIR.mkdir(parents=True, exist_ok=True)
    cues = {c["cue"]: c["actual_sec"] for c in capture_meta.get("cues", [])}
    targets = [
        (0.50, QC_DIR / "qc_leadin_0.5s.png"),
        (round(cues.get("s1_open_ai_brief", 11.0) + 1.6, 2), QC_DIR / "qc_b1_triage_brief.png"),
        (round(cues.get("s2_scroll_milton_mid", 34.6) + 0.4, 2), QC_DIR / "qc_b2_corridor_milton500.png"),
        (round(cues.get("s3_scroll_goreway_mid", 55.3) + 0.4, 2), QC_DIR / "qc_b3_gas_goreway.png"),
        (round(cues.get("s4_fly_waasigan_tx", 81.9) + 2.4, 2), QC_DIR / "qc_b4_future_waasigan.png"),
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
    parser = argparse.ArgumentParser(description="Render 16:9 Retina & QuickTime-safe Physical Security & AI Triage Walkthrough Video")
    parser.add_argument("--no-avatar", action="store_true", help="Skip MuseTalk avatar pass and export only _clean.mp4")
    parser.add_argument("--reuse-audio", action="store_true", help="Reuse existing mastered WAV & timeline.json if present")
    parser.add_argument("--reuse-avatar", action="store_true", help="Reuse existing avatar_speech.mp4 if present")
    args = parser.parse_args()

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    pin = read_pin_from_env()

    # Stage 1: Sequential Qwen3-TTS on cuda:1 + 48kHz EBU R128 audio mastering + CPU Whisper word sync
    tl_path = TMP_DIR / "timeline.json"
    if args.reuse_audio and tl_path.exists() and (TMP_DIR / "master_audio.wav").exists() and (TMP_DIR / "speech_audio.wav").exists():
        timeline = json.loads(tl_path.read_text(encoding="utf-8"))
        print(f"[Audio] Reused {timeline['total_sec']:.2f}s timeline from {tl_path.name}", flush=True)
    else:
        raw_wavs = synthesize_scenes_tts()
        timeline = master_audio_and_timeline(raw_wavs, atempo=1.04)

    # Stage 2: Continuous Retina 2x live Playwright capture driven by Whisper audio cues
    capture_meta = capture_live_walkthrough_video(pin, timeline)
    (TMP_DIR / "capture_meta.json").write_text(json.dumps(capture_meta, indent=2), encoding="utf-8")

    # Stage 3: Prepare word-synced QuickTime-safe subtitles + Sequential MuseTalk avatar (if enabled)
    overlays = prepare_subtitle_overlays(timeline)
    avatar_mp4: Path | None = None
    cached_av = TMP_DIR / "avatar_speech.mp4"
    if not args.no_avatar:
        if args.reuse_avatar and cached_av.exists() and cached_av.stat().st_size > 0:
            avatar_mp4 = cached_av
            print(f"[MuseTalk] Reused {cached_av.name}", flush=True)
        else:
            avatar_mp4 = render_musetalk_speech(Path(timeline["speech_wav"]), cached_av)

    # Stage 4: Export QuickTime-safe BT.709 H.264 MP4s
    exported: list[Path] = []
    clean_out = encode_variant(capture_meta, timeline, overlays, None, FINAL_CLEAN_MP4)
    exported.append(clean_out)
    if avatar_mp4 is not None:
        av_out = encode_variant(capture_meta, timeline, overlays, avatar_mp4, FINAL_AVATAR_MP4)
        exported.append(av_out)

    qc_frames = extract_qc_frames(exported[-1], timeline, capture_meta)
    for mp4 in exported:
        meta = probe_video_info(mp4)
        dur = float(meta["format"]["duration"])
        size_mb = int(meta["format"]["size"]) / (1024 * 1024)
        tags = meta["format"].get("tags", {})
        vs = next(s for s in meta["streams"] if s["codec_type"] == "video")
        a_s = next(s for s in meta["streams"] if s["codec_type"] == "audio")
        print(
            f"EXPORT={mp4.name} | size={size_mb:.2f}MB | dur={dur:.2f}s | "
            f"{vs['width']}x{vs['height']} {vs['codec_name']}({vs.get('codec_tag_string')}) "
            f"{vs.get('pix_fmt')}/{vs.get('color_range')}/{vs.get('color_primaries')}/{vs.get('color_transfer')}/{vs.get('color_space')} | "
            f"{a_s['codec_name']} {a_s.get('sample_rate')}Hz {a_s.get('channels')}ch | tags={tags}",
            flush=True,
        )

    gpu1 = query_gpu1_vram()
    max_drift = max((abs(c["drift_sec"]) for c in capture_meta.get("cues", [])), default=0.0)
    print(f"MAX_CUE_DRIFT={max_drift:.3f}s", flush=True)
    print("QC_FRAMES=" + ", ".join(str(p) for p in qc_frames), flush=True)
    print(f"GPU1_VRAM_AFTER={gpu1}", flush=True)


if __name__ == "__main__":
    main()
