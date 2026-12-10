#!/usr/bin/env python3
"""Send Pierre's Power Scraper 16:9 Team Walkthrough video via Proton Mail."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

WORK_DIR = Path(__file__).resolve().parent
SESSION_DIR = WORK_DIR / "tmp" / "proton_session"
VIDEO_PATH = WORK_DIR / "power_scraper_team_walkthrough.mp4"
RECEIPT_PATH = WORK_DIR / "email_dispatch_receipt.json"

PIPELINE_DIR = Path(r"C:\Anti-Gravity-Core\pierre-training-video\pipeline")
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import email_tiktok_package as etp  # type: ignore[import-not-found]


def prepare_local_proton_session() -> None:
    """Clones read-only Proton session strictly inside video_studio/team_walkthrough."""
    resolved = SESSION_DIR.resolve()
    if not resolved.is_relative_to(WORK_DIR.resolve()):
        raise PermissionError(f"Write containment violation: {resolved}")
    if resolved.exists() and any(resolved.iterdir()):
        for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
            lf = resolved / lock_name
            if lf.exists():
                try:
                    lf.unlink()
                except OSError:
                    pass
        return
    resolved.parent.mkdir(parents=True, exist_ok=True)
    if etp.EMAIL_AGENT_SESSION.is_dir():
        shutil.copytree(
            etp.EMAIL_AGENT_SESSION,
            resolved,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(
                "Singleton*",
                "lockfile",
                "*.lock",
                "Crashpad",
                "Service Worker",
                "Cache",
                "Code Cache",
            ),
        )
    else:
        resolved.mkdir(parents=True, exist_ok=True)


def main() -> int:
    if not VIDEO_PATH.exists():
        raise FileNotFoundError(f"Missing video: {VIDEO_PATH}")

    size_bytes = VIDEO_PATH.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    env_vals = etp._parse_env_readonly(etp.EMAIL_AGENT_ENV)
    from_email = (
        env_vals.get("PREFERRED_PROTON_SENDER", "").strip()
        or env_vals.get("PROTON_EMAIL", "").strip()
    )
    to_email = (
        env_vals.get("DEFAULT_EMAIL_RECIPIENT", "").strip()
        or env_vals.get("AUTHORIZED_SENDERS", "").split(",")[0].strip()
    )
    login_email = env_vals.get("PROTON_EMAIL", "").strip() or from_email
    login_password = env_vals.get("PROTON_PASSWORD", "")
    if not login_email or not login_password or not to_email:
        raise RuntimeError("Missing Proton credentials or recipient in pierres_email_agent/.env")

    prepare_local_proton_session()
    etp.SESSION_ROOT = SESSION_DIR

    subject = "[10 DEC 2026] Pierre's Power Scraper — 16:9 Team Walkthrough Video"
    body = (
        "TEAM WALKTHROUGH VIDEO — PIERRE'S POWER SCRAPER (16:9 / 1080p)\n"
        "------------------------------------------------------------\n"
        "Attached is the email-ready team walkthrough covering the D1-backed grid map "
        "(1,876 plants, 43 bulk substations, 30 datacenters, 14 Enbridge corridors), "
        "daily 06:15 EST IESO telemetry + AI Grid Brief, and the 4-button Satellite / "
        "Street View / Official Site / OSM inspection workflow.\n\n"
        "LINKS & TELEMETRY:\n"
        "------------------------------------------------------------\n"
        "- Live Worker App: https://power-scraper-worker.engpierre.workers.dev\n"
        "- Custom Domain:   https://pierrepowerscraper.ca\n"
        f"- Attachment:      {VIDEO_PATH.name} ({size_mb:.2f} MB)\n"
        "- Spec:            76.73s | 1920x1080 (16:9) | 30fps | H.264 + AAC\n"
    )

    used_headless = True
    try:
        ok, note = etp._send_via_proton_playwright(
            from_email=from_email,
            to_email=to_email,
            subject=subject,
            body=body,
            video_path=VIDEO_PATH,
            login_email=login_email,
            login_password=login_password,
            headless=True,
        )
    except Exception as exc:
        msg = str(exc)
        if "captcha" in msg.lower() or "2fa" in msg.lower():
            raise
        ok, note = False, msg

    if not ok:
        used_headless = False
        ok, note = etp._send_via_proton_playwright(
            from_email=from_email,
            to_email=to_email,
            subject=subject,
            body=body,
            video_path=VIDEO_PATH,
            login_email=login_email,
            login_password=login_password,
            headless=False,
        )
    if not ok:
        raise RuntimeError(f"Proton Mail dispatch failed: {note}")

    receipt = {
        "sent_at_utc": datetime.now(timezone.utc).isoformat(),
        "from_address": from_email,
        "to_address": to_email,
        "subject": subject,
        "attachment_path": str(VIDEO_PATH),
        "attachment_size_bytes": size_bytes,
        "status": "SENT_VERIFIED",
        "headless_mode": used_headless,
        "notes": note,
    }
    RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"STATUS={receipt['status']} TO={to_email} SIZE={size_mb:.2f}MB RECEIPT={RECEIPT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
