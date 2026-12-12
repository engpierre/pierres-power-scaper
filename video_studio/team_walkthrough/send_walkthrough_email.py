#!/usr/bin/env python3
"""Send Pierre's Power Scraper 16:9 Team Walkthrough video via Proton Mail."""

from __future__ import annotations

import argparse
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
    parser = argparse.ArgumentParser(description="Send a 16:9 Power Scraper walkthrough video via Proton Mail.")
    parser.add_argument("--video", default=VIDEO_PATH.name, help="Video filename or path (resolved relative to script folder)")
    parser.add_argument("--to", default="", help="Override recipient email address")
    parser.add_argument("--subject", default="", help="Override email subject")
    parser.add_argument("--body", default="", help="Override email body text")
    parser.add_argument("--receipt", default=RECEIPT_PATH.name, help="Receipt JSON filename or path inside script folder")
    args = parser.parse_args()

    video_path = Path(args.video)
    if not video_path.is_absolute():
        video_path = WORK_DIR / video_path
    receipt_path = Path(args.receipt)
    if not receipt_path.is_absolute():
        receipt_path = WORK_DIR / receipt_path

    if not video_path.exists():
        raise FileNotFoundError(f"Missing video: {video_path}")

    size_bytes = video_path.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    env_vals = etp._parse_env_readonly(etp.EMAIL_AGENT_ENV)
    from_email = (
        env_vals.get("PREFERRED_PROTON_SENDER", "").strip()
        or env_vals.get("PROTON_EMAIL", "").strip()
    )
    to_email = (
        args.to.strip()
        or env_vals.get("DEFAULT_EMAIL_RECIPIENT", "").strip()
        or env_vals.get("AUTHORIZED_SENDERS", "").split(",")[0].strip()
    )
    login_email = env_vals.get("PROTON_EMAIL", "").strip() or from_email
    login_password = env_vals.get("PROTON_PASSWORD", "")
    if not login_email or not login_password or not to_email:
        raise RuntimeError("Missing Proton credentials or recipient in pierres_email_agent/.env")

    prepare_local_proton_session()
    etp.SESSION_ROOT = SESSION_DIR

    subject = args.subject.strip() or "[12 DEC 2026] Power Scraper — 16:9 Retina Team Walkthrough Video (iPad / QuickTime Ready)"
    body = args.body.strip() or (
        "TEAM WALKTHROUGH VIDEO — POWER SCRAPER (16:9 / 1080p RETINA, IPAD / QUICKTIME READY)\n"
        "------------------------------------------------------------\n"
        "Attached is the synced English walkthrough captured at 2x Retina from https://pierrepowerscraper.ca, "
        "covering 1,837 consolidated power stations (including Bruce Power's 6,550 MW / 8 CANDU units, Darlington, and Pickering), "
        "43 bulk substations, 30 hyperscale datacenters, 16 TC Canadian Mainline upstream corridors/gates, "
        "14 Enbridge corridors, weekday 08:15 UTC IESO telemetry + neutral AI Grid Brief, and 20 December 2026 "
        "CNSC/CER/OEB/IESO Future Projects.\n\n"
        "LINKS & SPEC:\n"
        "------------------------------------------------------------\n"
        "- Live App:   https://pierrepowerscraper.ca\n"
        f"- Attachment: {video_path.name} ({size_mb:.2f} MB)\n"
        "- Spec:       92.37s | 1920x1080 (16:9) | 30fps | H.264 (avc1) BT.709 TV-range + 48 kHz AAC Stereo\n"
    )

    used_headless = True
    try:
        ok, note = etp._send_via_proton_playwright(
            from_email=from_email,
            to_email=to_email,
            subject=subject,
            body=body,
            video_path=video_path,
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
            video_path=video_path,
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
        "attachment_path": str(video_path),
        "attachment_size_bytes": size_bytes,
        "status": "SENT_VERIFIED",
        "headless_mode": used_headless,
        "notes": note,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"STATUS={receipt['status']} TO={to_email} SIZE={size_mb:.2f}MB RECEIPT={receipt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
