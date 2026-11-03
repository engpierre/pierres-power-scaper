import argparse
from datetime import datetime
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

# Safeguard sys.stdout and sys.stderr against NoneType under pythonw.exe
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

import webview

# Centralized Path Definitions
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
log_handlers = []
try:
    log_handlers.append(logging.FileHandler(DATA_DIR / "app.log", encoding="utf-8"))
except Exception:
    pass
if sys.stderr is not None and not isinstance(sys.stderr, io.StringIO):
    log_handlers.append(logging.StreamHandler(sys.stderr))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=log_handlers
)
logger = logging.getLogger("PowerScraper")

# Centralized Path Definitions
RAW_DATA_DIR = DATA_DIR / "raw"
STORAGE_PATH = DATA_DIR / "webview_cache"
INJECTOR_PATH = BASE_DIR / "src" / "injector.js"
ENBRIDGE_GEOJSON_PATH = DATA_DIR / "enbridge_corridors.geojson"
AUTH_VAULT_PATH = DATA_DIR / "auth_vault.json"
AUTH_BACKUP_DIR = DATA_DIR / "auth_vault_backup"

# Explicitly lock Private Mode to False in pywebview state to preserve cookies & localStorage
if hasattr(webview, '_state'):
    webview._state['private_mode'] = False

# Map position: Focused on Canada / Northern US macro corridor (native filter drawer open)
INITIAL_URL = (
    "https://opengridworks.com/power-plants"
    "?lat=49.5&lng=-96.0&z=3.8"
    "&layers=tx,datacenters,hpoints,rowTx,rowSubs"
)


def preflight_webview_cleanup(storage_dir: Path) -> Path:
    """Pre-flight check: clears stale WebView2 profile lockfile while strictly preserving active Google OAuth profile."""
    lockfile = storage_dir / "EBWebView" / "lockfile"
    if lockfile.is_file():
        try:
            lockfile.unlink(missing_ok=True)
            logger.info("Cleared stale WebView2 profile lockfile.")
        except PermissionError:
            logger.warning("Lockfile actively held. Attempting graceful cleanup of orphan scraper processes...")
            try:
                current_pid = os.getpid()
                script = f"""
                Get-CimInstance Win32_Process | Where-Object {{
                    (($_.CommandLine -like '*pierres_power_scraper*main.py*') -and ($_.ProcessId -ne {current_pid})) -or
                    (($_.Name -eq 'msedgewebview2.exe') -and ($_.CommandLine -like '*pierres_power_scraper*'))
                }} | Stop-Process -Force -ErrorAction SilentlyContinue
                """
                subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                    capture_output=True,
                    timeout=3
                )
                time.sleep(0.5)
                lockfile.unlink(missing_ok=True)
                logger.info("Successfully cleared lockfile after process cleanup.")
            except Exception as e:
                logger.warning("Could not unlink held lockfile: %s", e)
        except Exception as e:
            logger.warning("Lockfile cleanup note: %s", e)

    # ALWAYS return permanent storage_dir so Pierre's Google OAuth session is never reset
    return storage_dir


class PowerScraperAPI:
    """Python <-> JS Bridge exposed to pywebview window."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        AUTH_BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    def get_enbridge_geojson(self) -> dict:
        """Return the pre-compiled Enbridge pipelines & assets GeoJSON."""
        try:
            if ENBRIDGE_GEOJSON_PATH.is_file():
                with open(ENBRIDGE_GEOJSON_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
            return {"type": "FeatureCollection", "features": []}
        except Exception as e:
            logger.error("Error loading Enbridge GeoJSON: %s", e)
            return {"type": "FeatureCollection", "features": [], "error": str(e)}

    def save_auth_vault(self, payload: dict) -> dict:
        """Persist frontend localStorage/cookie tokens to auth vault on disk."""
        try:
            with open(AUTH_VAULT_PATH, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            token_count = len(payload.get("localStorage", {}))
            logger.info("Auth Vault locked & persisted: %d keys saved.", token_count)
            self.backup_fs_auth_vault()
            return {"status": "success", "keys_saved": token_count}
        except Exception as e:
            logger.error("Failed to save auth vault: %s", e)
            return {"status": "error", "message": str(e)}

    def load_auth_vault(self) -> dict:
        """Retrieve persisted auth tokens for instant frontend session recovery."""
        try:
            if AUTH_VAULT_PATH.is_file():
                with open(AUTH_VAULT_PATH, "r", encoding="utf-8") as f:
                    vault = json.load(f)
                logger.info("Auth Vault loaded for session restoration.")
                return vault
            return {}
        except Exception as e:
            logger.error("Failed to load auth vault: %s", e)
            return {}

    def get_login_config(self) -> dict:
        """Expose Proton authentication config to frontend safely from .env."""
        try:
            from dotenv import load_dotenv
            load_dotenv(BASE_DIR / ".env")
            
            account_registered = False
            if AUTH_VAULT_PATH.is_file():
                try:
                    with open(AUTH_VAULT_PATH, "r", encoding="utf-8") as f:
                        vault_data = json.load(f)
                    if vault_data.get("account_registered") is True:
                        account_registered = True
                    else:
                        ls = vault_data.get("localStorage", {})
                        if any(k in ls for k in ["__clerk_client_jwt", "clerk-db-jwt", "__clerk_session"]):
                            account_registered = True
                except Exception:
                    pass
            if os.getenv("OPENGRID_REGISTERED", "").lower() in ["true", "1"]:
                account_registered = True

            return {
                "email": os.getenv("PROTON_EMAIL", "engpierre@proton.me"),
                "password": os.getenv("PROTON_PASSWORD", ""),
                "first_name": "Pierre",
                "last_name": "Rouleau",
                "auto_login": True,
                "account_registered": account_registered
            }
        except Exception as e:
            logger.error("Failed to load login config: %s", e)
            return {
                "email": "engpierre@proton.me",
                "password": "",
                "first_name": "Pierre",
                "last_name": "Rouleau",
                "auto_login": True,
                "account_registered": False
            }

    def mark_account_registered(self) -> dict:
        """Record account_registered: True into data/auth_vault.json."""
        try:
            vault_data = {}
            if AUTH_VAULT_PATH.is_file():
                try:
                    with open(AUTH_VAULT_PATH, "r", encoding="utf-8") as f:
                        vault_data = json.load(f)
                except Exception:
                    vault_data = {}
            vault_data["account_registered"] = True
            vault_data["registered_at"] = datetime.now().isoformat()
            with open(AUTH_VAULT_PATH, "w", encoding="utf-8") as f:
                json.dump(vault_data, f, indent=2, ensure_ascii=False)
            logger.info("Marked OpenGridWorks account as registered in Auth Vault.")
            return {"status": "success", "account_registered": True}
        except Exception as e:
            logger.error("Failed to mark account registered: %s", e)
            return {"status": "error", "message": str(e)}

    def get_email_otp(self, timeout_seconds: int = 45, sender_filter: str = "") -> dict:
        """Automated 6-digit verification code retrieval from Proton Mail."""
        try:
            start_time = time.time()
            from src.proton_otp import ProtonOTPClient
            client = ProtonOTPClient(headless=True)
            result = client.get_latest_otp(
                timeout_seconds=timeout_seconds,
                sender_filter=sender_filter if sender_filter else None,
                since_timestamp=start_time
            )
            return result
        except Exception as e:
            logger.error("Failed to extract Proton OTP: %s", e)
            return {"status": "error", "message": str(e)}

    def backup_fs_auth_vault(self) -> None:
        """Create filesystem snapshot of WebView2 Cookies and Local Storage databases even while actively locked."""
        try:
            default_dir = STORAGE_PATH / "EBWebView" / "Default"
            cookies_file = default_dir / "Network" / "Cookies"
            if cookies_file.is_file() and cookies_file.stat().st_size > 0:
                dest_cookies = AUTH_BACKUP_DIR / "Cookies"
                self._copy_file_shared(cookies_file, dest_cookies)

            ls_dir = default_dir / "Local Storage" / "leveldb"
            if ls_dir.is_dir():
                dest_ls = AUTH_BACKUP_DIR / "leveldb"
                dest_ls.mkdir(parents=True, exist_ok=True)
                for item in ls_dir.iterdir():
                    if item.is_file():
                        self._copy_file_shared(item, dest_ls / item.name)
            logger.info("Filesystem Auth Vault snapshot successfully created.")
        except Exception as e:
            logger.warning("Filesystem Auth Vault backup notice: %s", e)

    def _copy_file_shared(self, src: Path, dst: Path) -> bool:
        """Copy file on Windows using shared read/write mode to bypass lock contention."""
        try:
            import ctypes
            import msvcrt
            import shutil

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.CreateFileW(
                str(src), 0x80000000, 1 | 2 | 4, None, 3, 0x80, None
            )
            if handle != -1 and handle != 0xFFFFFFFF:
                fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
                with open(fd, 'rb', closefd=True) as f_in, open(dst, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
                return True
            import shutil
            shutil.copy2(src, dst)
            return True
        except Exception:
            return False

    def restore_fs_auth_vault(self) -> None:
        """Restore Cookies from backup vault if corrupted or missing."""
        try:
            default_net = STORAGE_PATH / "EBWebView" / "Default" / "Network"
            cookies_file = default_net / "Cookies"
            backup_cookies = AUTH_BACKUP_DIR / "Cookies"
            if (not cookies_file.is_file() or cookies_file.stat().st_size == 0) and backup_cookies.is_file():
                default_net.mkdir(parents=True, exist_ok=True)
                import shutil
                shutil.copy2(backup_cookies, cookies_file)
                logger.info("Restored Cookies database from Auth Vault backup.")
        except Exception as e:
            logger.warning("Filesystem Auth Vault restore notice: %s", e)

    def save_snapshot(self, payload: dict) -> dict:
        """Persist captured corridor, rendered vector features, and DOM telemetry to disk."""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            corridor_name = payload.get("corridor", "snapshot")
            corridor_slug = (
                corridor_name.replace(" ", "_")
                .replace("➔", "to")
                .replace("/", "-")
                .replace(":", "-")
                .replace("🛢️", "enb")
                .strip("_")
                .lower()
            )
            target_file = self.output_dir / f"{corridor_slug}_{timestamp}.json"

            # Structured schema extraction
            structured_payload = {
                "corridor": corridor_name,
                "url": payload.get("url"),
                "timestamp": payload.get("timestamp", datetime.now().isoformat()),
                "viewport": payload.get("viewport", {}),
                "summary_metrics": payload.get("summary_metrics", {}),
                "panel_summary": payload.get("panel_summary", {}),
                "plants": payload.get("plants", []),
                "transmission_lines": payload.get("transmission_lines", []),
                "datacenters": payload.get("datacenters", []),
                "substations": payload.get("substations", []),
                "rendered_features": payload.get("rendered_features", [])
            }

            with open(target_file, "w", encoding="utf-8") as f:
                json.dump(structured_payload, f, indent=2, ensure_ascii=False)

            plant_count = len(structured_payload["plants"])
            line_count = len(structured_payload["transmission_lines"])
            dc_count = len(structured_payload["datacenters"])
            feat_count = len(structured_payload["rendered_features"])

            logger.info(
                "Saved Vector Snapshot for '%s' -> %s | Plants: %d, Lines: %d, DataCenters: %d, Features: %d",
                corridor_name, target_file.name, plant_count, line_count, dc_count, feat_count
            )

            return {
                "status": "success",
                "file": str(target_file),
                "filename": target_file.name,
                "metrics": {
                    "plants": plant_count,
                    "transmission_lines": line_count,
                    "datacenters": dc_count,
                    "total_features": feat_count
                }
            }
        except Exception as e:
            logger.error("Error saving vector snapshot: %s", e)
            return {"status": "error", "message": str(e)}

    def log_client_event(self, message: str) -> None:
        """Receive frontend console logs directly inside Python."""
        logger.info("[WebView2 Client] %s", message)


def inject_custom_hud(window):
    """Injects the custom header, corridor presets, and modal handlers."""
    if not INJECTOR_PATH.is_file():
        logger.warning("Injector script not found at expected path: %s", INJECTOR_PATH)
        return

    try:
        with open(INJECTOR_PATH, "r", encoding="utf-8") as f:
            js_payload = f.read()
        window.evaluate_js(js_payload)
        logger.info("Custom HUD successfully injected into WebView2.")
    except Exception as e:
        logger.error("Failed to inject custom HUD: %s", e)


def main():
    parser = argparse.ArgumentParser(description="Pierre's Power Scraper Desktop Client")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable Chromium DevTools inspector and verbose debug logging"
    )
    args, _ = parser.parse_known_args()

    if args.debug:
        logger.setLevel(logging.DEBUG)

    # Ensure cache and raw output directories exist
    STORAGE_PATH.mkdir(parents=True, exist_ok=True)
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    AUTH_BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    # Run pre-flight cleanup to prevent black screen lock contention while preserving OAuth
    active_storage_path = preflight_webview_cleanup(STORAGE_PATH)

    # Initialize Python <-> JS API Bridge
    scraper_api = PowerScraperAPI(RAW_DATA_DIR)
    scraper_api.restore_fs_auth_vault()

    window = webview.create_window(
        title="Pierre's Power Scraper — Canada & Northern US",
        url=INITIAL_URL,
        width=1920,
        height=1080,
        resizable=True,
        maximized=True,
        min_size=(1024, 700),
        background_color="#0a0d14",
        js_api=scraper_api
    )

    # Resilient event binding across pywebview versions
    window.events.loaded += lambda *args, **kwargs: inject_custom_hud(window)

    # Graceful exit watchdog: backup session vault without premature hard-exit
    def on_closed():
        logger.info("Window closed. Flushing Auth Vault snapshot to disk...")
        try:
            scraper_api.backup_fs_auth_vault()
        except Exception as e:
            logger.warning("Auth Vault exit flush notice: %s", e)

    window.events.closed += on_closed

    # private_mode=False and persistent storage_path preserve all Google OAuth cookies and session tokens permanently
    webview.start(
        gui="edgechromium",
        debug=args.debug,
        private_mode=False,
        storage_path=str(active_storage_path)
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.exception("Fatal unhandled exception in main: %s", e)
        raise
