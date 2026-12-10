#!/usr/bin/env python3
"""Push local 8-agent corridor risk/opportunity scores to Power Scraper Worker."""

import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python push_swarm_scores.py <scores.json>", file=sys.stderr)
        return 2

    payload_path = Path(sys.argv[1])
    if not payload_path.is_file():
        print(f"File not found: {payload_path}", file=sys.stderr)
        return 2

    token = os.environ.get("ADMIN_REFRESH_TOKEN", "").strip()
    if not token:
        print("Missing ADMIN_REFRESH_TOKEN environment variable", file=sys.stderr)
        return 2

    base_url = os.environ.get(
        "POWER_SCRAPER_WORKER_URL",
        "https://power-scraper-worker.engpierre.workers.dev",
    ).rstrip("/")

    raw_text = payload_path.read_text(encoding="utf-8-sig")
    json.loads(raw_text)
    raw_bytes = raw_text.encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/api/admin/ingest",
        data=raw_bytes,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; PowerScraperSwarmPush/1.0)",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            print(f"HTTP {resp.status}: {body}")
            return 0 if resp.status == 200 else 1
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"HTTP {exc.code}: {body}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
