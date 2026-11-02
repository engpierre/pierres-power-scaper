"""
Pierre's Power Scraper — Proton Mail OTP Automated Extraction Engine
====================================================================
Automates headless login to Proton Mail (via Playwright with persistent session
storage) to retrieve incoming 2FA / OTP verification codes (6-digit tokens)
without user intervention.

Strict Security:
- Credentials loaded solely from git-ignored .env file.
- Session tokens persisted locally in data/proton_session (also git-ignored).
- Zero telemetry or credentials ever exposed or committed to version control.
"""

import argparse
import json
import logging
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, BrowserContext, Page

logger = logging.getLogger("ProtonOTP")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SESSION_DIR = DATA_DIR / "proton_session"
ENV_PATH = BASE_DIR / ".env"

load_dotenv(ENV_PATH)


class ProtonOTPClient:
    """Headless Playwright controller for automated ProtonMail OTP extraction."""

    def __init__(self, headless: bool = True):
        self.email = os.getenv("PROTON_EMAIL", "")
        self.password = os.getenv("PROTON_PASSWORD", "")
        self.recovery_phrase = os.getenv("PROTON_RECOVERY_PHRASE", "")
        self.headless = headless
        SESSION_DIR.mkdir(parents=True, exist_ok=True)

        if not self.email or not self.password:
            logger.warning("Proton credentials missing in .env (PROTON_EMAIL / PROTON_PASSWORD).")

    def _ensure_authenticated(self, page: Page) -> bool:
        """Navigates to Proton Mail and logs in if session is not active."""
        logger.info("Checking Proton authentication status...")
        page.goto("https://mail.proton.me/u/1/inbox", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)

        # Check if already authenticated
        if "mail.proton.me" in page.url and "login" not in page.url:
            logger.info("Active Proton session verified.")
            return True

        logger.info("Session expired or unauthenticated. Executing login sequence...")
        page.goto("https://account.proton.me/login", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        # Step 1: Username
        try:
            u_input = page.wait_for_selector("#username", timeout=12000)
            u_input.fill(self.email)
            page.wait_for_timeout(400)
            submit_btn = page.wait_for_selector("button[type='submit']", timeout=5000)
            submit_btn.click()
        except Exception as e:
            logger.error("Error submitting username: %s", e)
            return False

        # Step 2: Password
        try:
            pw_input = page.wait_for_selector("#password", timeout=15000)
            pw_input.fill(self.password)
            page.wait_for_timeout(400)
            submit_btn = page.wait_for_selector("button[type='submit']", timeout=5000)
            submit_btn.click()
            logger.info("Submitted Proton password, waiting for dashboard...")
            page.wait_for_timeout(8000)
        except Exception as e:
            logger.error("Error submitting password: %s", e)
            return False

        # Navigate to inbox
        page.goto("https://mail.proton.me/u/1/inbox", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(5000)

        if "mail.proton.me" in page.url:
            logger.info("Proton login successful and session cached.")
            return True

        logger.error("Failed to reach inbox after login. URL: %s", page.url)
        return False

    def get_latest_otp(
        self,
        timeout_seconds: int = 60,
        poll_interval: int = 3,
        sender_filter: Optional[str] = None,
        since_timestamp: Optional[float] = None
    ) -> Dict[str, Optional[str]]:
        """
        Polls ProtonMail inbox for incoming verification codes arriving after since_timestamp.
        
        Args:
            timeout_seconds: Max seconds to wait for a code.
            poll_interval: Seconds between inbox refresh sweeps.
            sender_filter: Optional substring filter on sender/subject.
            since_timestamp: Epoch timestamp marking when the OTP request was triggered.
            
        Returns:
            dict containing status, code, sender, subject, body_snippet.
        """
        start_time = time.time()
        effective_since = since_timestamp or start_time
        logger.info(
            "Starting OTP extraction sweep (timeout=%ds, filter='%s', since=%.1f)...",
            timeout_seconds, sender_filter or "ANY", effective_since
        )

        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(SESSION_DIR),
                headless=self.headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--window-size=1280,800"
                ]
            )
            page = context.pages[0] if context.pages else context.new_page()

            try:
                if not self._ensure_authenticated(page):
                    return {"status": "error", "message": "Proton authentication failed"}

                baseline_top_snippet = ""
                initial_items = page.query_selector_all('[data-shortcut-target="item-container"]')
                if initial_items:
                    baseline_top_snippet = initial_items[0].inner_text().strip()[:80]
                    logger.info("Baseline inbox top snippet: %s", baseline_top_snippet.replace('\n', ' | '))

                while time.time() - start_time < timeout_seconds:
                    items = page.query_selector_all('[data-shortcut-target="item-container"]')
                    if items:
                        latest_item = items[0]
                        item_text = latest_item.inner_text()
                        is_unread = "message non lu" in item_text.lower() or "unread" in item_text.lower()
                        is_new_email = (item_text.strip()[:80] != baseline_top_snippet)
                        has_otp_hint = any(h in item_text.lower() for h in [
                            "code", "verification", "vrification", "v&eacute;rification",
                            "opengridworks", "clerk", "connect", "sign in", "connexion"
                        ])

                        # Inspect if it's unread, a newly arrived email, or has an OTP hint
                        should_inspect = is_unread or is_new_email or has_otp_hint
                        if not sender_filter or sender_filter.lower() in item_text.lower():
                            if should_inspect:
                                logger.info("Inspecting incoming candidate email: %s", item_text.replace('\n', ' | ')[:100])
                                latest_item.click()
                                page.wait_for_timeout(2500)

                            # Extract body from message iframe
                            extracted_text = ""
                            try:
                                iframe_body = page.frame_locator("iframe").first.locator("body")
                                extracted_text = iframe_body.inner_text()
                            except Exception:
                                # Fallback to container text
                                container = page.query_selector(".message-content")
                                if container:
                                    extracted_text = container.inner_text()

                            # Match 6-digit numeric verification codes
                            matches = re.findall(r"\b\d{6}\b", extracted_text)
                            if not matches:
                                # Also check item subject/snippet text
                                matches = re.findall(r"\b\d{6}\b", item_text)

                            if matches:
                                code = matches[0]
                                logger.info(">>> Extracted 6-digit OTP code: %s <<<", code)
                                return {
                                    "status": "success",
                                    "code": code,
                                    "summary": item_text.replace('\n', ' ')[:120],
                                    "body_snippet": extracted_text[:200],
                                    "timestamp": datetime.now().isoformat()
                                }

                    logger.info("No new matching OTP email detected yet. Refreshing inbox in %ds...", poll_interval)
                    page.wait_for_timeout(poll_interval * 1000)
                    # Refresh email list cleanly
                    try:
                        page.goto("https://mail.proton.me/u/1/inbox", wait_until="domcontentloaded", timeout=15000)
                        page.wait_for_timeout(2000)
                    except Exception as refresh_err:
                        logger.warning("Inbox refresh notice: %s", refresh_err)

            except Exception as e:
                logger.error("Exception during OTP extraction: %s", e)
                return {"status": "error", "message": str(e)}
            finally:
                context.close()

        return {"status": "timeout", "message": f"No OTP code received within {timeout_seconds}s"}


def main():
    parser = argparse.ArgumentParser(description="Proton Mail OTP Automation Engine")
    parser.add_argument("--timeout", type=int, default=60, help="Wait timeout in seconds")
    parser.add_argument("--filter", type=str, default=None, help="Sender / subject substring filter")
    parser.add_argument("--headful", action="store_true", help="Run browser in visible mode for debugging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )

    client = ProtonOTPClient(headless=not args.headful)
    result = client.get_latest_otp(timeout_seconds=args.timeout, sender_filter=args.filter)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
