import argparse
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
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
if sys.stderr is not None:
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
                Get-CimInstance Win32_Process | Where-Object {{ ($_.CommandLine -like '*pierres_power_scraper*main.py*') -and ($_.ProcessId -ne {current_pid}) }} | Stop-Process -Force -ErrorAction SilentlyContinue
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

    # Run pre-flight cleanup to prevent black screen lock contention while preserving OAuth
    active_storage_path = preflight_webview_cleanup(STORAGE_PATH)

    # Initialize Python <-> JS API Bridge
    scraper_api = PowerScraperAPI(RAW_DATA_DIR)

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

    # Graceful exit watchdog to allow WebView2 to flush IndexedDB & Google session cookies
    def on_closed():
        logger.info("Window closed cleanly. Allowing WebView2 to flush Google session cookies to disk...")
        timer = threading.Timer(1.5, lambda: os._exit(0))
        timer.daemon = True
        timer.start()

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
