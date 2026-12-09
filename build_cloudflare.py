#!/usr/bin/env python3
"""
build_cloudflare.py
===================
Phase 2 (Step 2): Full North American High-Voltage Transmission Grid, Substations,
and Hyperscale Datacenters Injection with Live Keyless ArcGIS Tile/Feature Streaming.
COMPLETELY ISOLATED from desktop application (leaves main.py, web_server.py, and src/ 100% untouched).

Features:
1. Ingests and deduplicates ALL grid vector layers from:
   - data/raw/*.json & data/raw/*.geojson
   - data/cache/na_grid_enrichment.json (190 HV lines, 43 bulk substations, 30 datacenters)
   - data/enbridge_corridors.geojson (14 strategic energy corridors & hubs)
2. Interactive Map Layers with Full Popup Telemetry:
   - 🏭 1,876+ Power Plants (colored by fuel tech, sized by MW capacity)
   - ⚡ HV Transmission Lines (Color-coded: 735/765kV Magenta, 500kV Red-Orange, 345kV Amber, 230kV Lime, 115-138kV Cyan, HVDC Electric Blue)
   - 🔌 Bulk Substations (Custom diamond markers, voltage class, operator, bus metadata)
   - 🖥️ Hyperscale Datacenters & AI Hubs (Custom server-node markers, operator, MW load demand)
   - 🛢️ Enbridge Pipeline Corridors & Terminals (Dawn Hub, Line 5, Line 9, Mainline, Flamborough)
   - 🌐 Live HIFLD / ArcGIS FeatureServer Overlay (Streams local transmission lines dynamically at zoom >= 8)
3. Multi-Dimensional Filter Drawer (Desktop UI Parity):
   - 6-metric Telemetry Dashboard (Facilities, Filtered Capacity, Lines, Substations, Datacenters, Pipelines)
   - 6 Master Infrastructure Layer Switches
   - 6 Transmission Voltage (kV) Class Toggles (765/735kV, 500kV, 345kV, 230kV, 115-138kV, HVDC)
   - Fuel / Technology Matrix with live badge counts (Nuclear, Hydro, Gas, Storage, Wind, Solar, Other)
   - Capacity (MW) Slider & Quick Presets (All, >=50MW, >=250MW, >=500MW, >=1GW)
   - Jurisdiction Filters (Canada, US, and Provinces/Border States: QC, ON, AB, BC, NY, MI, MN, VT, ME, etc.)
   - Operating Status Filters (All, Operating, Planned)
4. Keyless Production Basemaps (Esri Dark Gray, Satellite Hybrid, OpenStreetMap Topo).
5. Pierre HUD Command Dock (7 macro-corridor viewports, search bar, vector snapshot export, lock button).
6. Security SHA-256 PIN Gate (passkey read from .env at build time, never embedded in HTML).
7. Emits single self-contained: cloudflare_deploy/index.html.
"""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CACHE_DIR = DATA_DIR / "cache"
CACHE_FILE = CACHE_DIR / "na_grid_enrichment.json"
ENBRIDGE_GEOJSON_PATH = DATA_DIR / "enbridge_corridors.geojson"
DEPLOY_DIR = BASE_DIR / "cloudflare_deploy"
OUTPUT_HTML = DEPLOY_DIR / "index.html"
ENV_PATH = BASE_DIR / ".env"


def _read_pin_from_env() -> str:
    """Reads POWER_SCRAPER_PIN from gitignored .env or environment without hardcoding it in source."""
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip() == "POWER_SCRAPER_PIN":
                return v.strip().strip('"').strip("'")
    pin = os.environ.get("POWER_SCRAPER_PIN", "").strip()
    if not pin:
        raise RuntimeError("POWER_SCRAPER_PIN missing in .env and environment.")
    return pin

# Curated Core Cross-Border Interties
CURATED_TRANSMISSION_CORRIDORS = [
    {
        "type": "Feature",
        "properties": {
            "name": "CHPE — Champlain Hudson Power Express",
            "voltage_kv": 400,
            "volt_class": "345",
            "is_hvdc": True,
            "type": "HVDC Underground & Submarine Cable",
            "capacity_mw": 1250,
            "operator": "Transmission Developers Inc. / Hydro-Québec",
            "status": "Under Construction / Commissioning",
            "description": "339-mile HVDC intertie delivering 1,250 MW of clean Canadian hydro from the Quebec-US border through Lake Champlain and the Hudson River into Astoria, Queens, NYC."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-73.3500, 45.0100], [-73.3600, 44.7500], [-73.4000, 44.4800],
                [-73.4500, 44.0500], [-73.6800, 43.3100], [-73.7500, 42.6500],
                [-73.8500, 42.2500], [-73.9500, 41.7000], [-73.9800, 41.2000],
                [-73.9100, 40.7700]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Hydro-Québec 735 kV Northern Bulk Spine (LG-2 to Montreal)",
            "voltage_kv": 735,
            "volt_class": "735",
            "is_hvdc": False,
            "type": "735 kV AC Bulk Transmission",
            "capacity_mw": 16000,
            "operator": "Hydro-Québec TransÉnergie",
            "status": "Operational",
            "description": "World's premier 735,000-volt bulk power backbone transmitting over 16,000 MW from James Bay hydro complexes (La Grande) south to Montreal and Quebec City load centers."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-77.7400, 53.7900], [-77.2000, 52.2000], [-76.5000, 50.1000],
                [-74.8000, 48.2000], [-73.6500, 46.5000], [-73.5800, 45.5000]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "NECEC — New England Clean Energy Connect",
            "voltage_kv": 320,
            "volt_class": "345",
            "is_hvdc": True,
            "type": "HVDC Transmission",
            "capacity_mw": 1200,
            "operator": "Avangrid / Central Maine Power / Hydro-Québec",
            "status": "Under Construction",
            "description": "145-mile transmission link bringing 1,200 MW of renewable power from Quebec through western Maine to Lewiston, supplying ISO-New England."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-70.6200, 45.4500], [-70.1800, 45.1500], [-69.8500, 44.8200], [-70.2100, 44.1000]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Bruce-to-Milton 500 kV Double Circuit",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Double Circuit",
            "capacity_mw": 6500,
            "operator": "Hydro One Networks",
            "status": "Operational",
            "description": "Crucial 180 km double-circuit transmission artery delivering 6,500 MW from Bruce Nuclear Generating Station directly into the Greater Toronto Area at Milton Switching Station."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-81.5900, 44.3200], [-81.1200, 44.0500], [-80.5500, 43.8500], [-79.9200, 43.5200]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Great Northern Transmission Line (MB ➔ MN)",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Cross-Border Intertie",
            "capacity_mw": 883,
            "operator": "Minnesota Power / Manitoba Hydro",
            "status": "Operational",
            "description": "224-mile 500 kV cross-border line delivering clean Manitoba hydro across the US border in Roseau County south to Grand Rapids, Minnesota."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-96.8500, 49.3500], [-96.0000, 49.0000], [-94.8500, 47.9500], [-93.5200, 47.2300]
            ]
        }
    }
]


def fetch_or_fallback(url: str, timeout: int = 6) -> str:
    """Fetch external web resource or return empty string on network failure."""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PierrePowerScraper/2.5"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[WARN] Failed to fetch {url}: {e}", file=sys.stderr)
        return ""


def load_enbridge_data() -> dict:
    """Load Enbridge pipeline & strategic hub corridors."""
    if ENBRIDGE_GEOJSON_PATH.is_file():
        try:
            with open(ENBRIDGE_GEOJSON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                print(f"[INFO] Loaded Enbridge corridors: {len(data.get('features', []))} features.")
                return data
        except Exception as e:
            print(f"[ERROR] Failed to read Enbridge GeoJSON: {e}", file=sys.stderr)
    return {"type": "FeatureCollection", "features": []}


def load_grid_enrichment() -> dict:
    """Load cached North American transmission lines, substations, and datacenters."""
    if CACHE_FILE.is_file():
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                lines_cnt = len(data.get("transmission_lines", []))
                subs_cnt = len(data.get("substations", []))
                dcs_cnt = len(data.get("datacenters", []))
                print(f"[INFO] Loaded NA grid enrichment cache: {lines_cnt} lines, {subs_cnt} substations, {dcs_cnt} datacenters.")
                return data
        except Exception as e:
            print(f"[WARN] Failed to read NA grid enrichment cache: {e}", file=sys.stderr)
    return {"transmission_lines": [], "substations": [], "datacenters": []}


def normalize_province_code(state_name: str) -> str:
    """Normalize Canadian province or US state name to standard 2-letter abbreviation."""
    if not state_name:
        return "OTHER"
    sn = state_name.strip()
    mapping = {
        "quebec": "QC", "québec": "QC", "qc": "QC",
        "ontario": "ON", "on": "ON",
        "alberta": "AB", "ab": "AB",
        "british columbia": "BC", "bc": "BC",
        "manitoba": "MB", "mb": "MB",
        "saskatchewan": "SK", "sk": "SK",
        "new brunswick": "NB", "nb": "NB",
        "nova scotia": "NS", "ns": "NS",
        "newfoundland and labrador": "NL", "newfoundland": "NL", "nl": "NL",
        "prince edward island": "PE", "pe": "PE"
    }
    return mapping.get(sn.lower(), sn.upper()[:2])


def ingest_all_raw_data() -> tuple[dict, dict, dict, dict]:
    """
    Ingests and deduplicates ALL layers:
    - data/raw/*.json & *.geojson
    - data/cache/na_grid_enrichment.json
    Returns (plants_fc, lines_fc, substations_fc, datacenters_fc).
    """
    raw_files = sorted(RAW_DIR.glob("*.json")) + sorted(RAW_DIR.glob("*.geojson"))
    print(f"[INFO] Scanning data/raw/ directory ({len(raw_files)} files found)...")

    plants_dict = {}
    lines_list = list(CURATED_TRANSMISSION_CORRIDORS)
    substations_list = []
    datacenters_list = []

    # 1. Ingest raw scraper outputs
    for fpath in raw_files:
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as e:
            print(f"[WARN] Could not parse {fpath.name}: {e}", file=sys.stderr)
            continue

        print(f"  • Reading {fpath.name}...")

        # Plants
        for p in raw.get("plants", []):
            coords = p.get("coordinates")
            if not coords or len(coords) != 2:
                continue
            props = p.get("properties", {})
            pid = p.get("id") or props.get("plant_marker_id") or p.get("name")
            if not pid or pid in plants_dict:
                continue

            cap = p.get("capacity_mw") or props.get("capacity_mw")
            try:
                cap_f = float(cap) if cap is not None else 0.0
            except ValueError:
                cap_f = 0.0

            raw_fuel = (props.get("tech_bucket") or p.get("fuel") or "other").lower()
            fuel = "other"
            if "nuclear" in raw_fuel: fuel = "nuclear"
            elif "hydro" in raw_fuel: fuel = "hydro"
            elif "gas" in raw_fuel or "thermal" in raw_fuel or "oil" in raw_fuel: fuel = "gas"
            elif "storage" in raw_fuel or "battery" in raw_fuel: fuel = "storage"
            elif "wind" in raw_fuel: fuel = "wind"
            elif "solar" in raw_fuel: fuel = "solar"

            status = (props.get("status_bucket") or p.get("status") or "operating").lower()
            operator = props.get("entity_name") or p.get("operator", "")
            raw_state = props.get("plant_state") or p.get("state", "")
            state_code = normalize_province_code(raw_state)
            country = "Canada"
            if state_code in ["NY", "MI", "MN", "VT", "ME", "ID", "OR", "WA", "IL", "OH", "PA", "IN", "WI", "ND", "MT", "TX", "VA", "CA", "AZ", "IA"]:
                country = "US"
            elif props.get("country"):
                country = props.get("country")

            plants_dict[pid] = {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": coords},
                "properties": {
                    "id": pid,
                    "name": p.get("name") or props.get("plant_name", "Power Facility"),
                    "capacity_mw": round(cap_f, 1),
                    "fuel": fuel,
                    "status": "operating" if "op" in status else "planned",
                    "operator": operator,
                    "state": state_code,
                    "state_name": raw_state or state_code,
                    "country": country
                }
            }

        # Rendered features (e.g. Points from map views)
        for rf in raw.get("rendered_features", []):
            geom_type = rf.get("geometryType")
            coords = rf.get("coordinates")
            props = rf.get("properties", {})
            if geom_type == "Point" and coords and len(coords) == 2:
                pid = props.get("plant_marker_id") or props.get("node_id") or props.get("plant_id")
                if pid and pid not in plants_dict:
                    cap = props.get("capacity_mw")
                    try:
                        cap_f = float(cap) if cap is not None else 0.0
                    except ValueError:
                        cap_f = 0.0

                    raw_fuel = (props.get("tech_bucket") or "other").lower()
                    fuel = "other"
                    if "nuclear" in raw_fuel: fuel = "nuclear"
                    elif "hydro" in raw_fuel: fuel = "hydro"
                    elif "gas" in raw_fuel or "thermal" in raw_fuel: fuel = "gas"
                    elif "storage" in raw_fuel or "battery" in raw_fuel: fuel = "storage"
                    elif "wind" in raw_fuel: fuel = "wind"
                    elif "solar" in raw_fuel: fuel = "solar"

                    raw_state = props.get("plant_state") or props.get("state", "")
                    state_code = normalize_province_code(raw_state)
                    country = "Canada"
                    if state_code in ["NY", "MI", "MN", "VT", "ME", "ID", "OR", "WA", "IL", "OH", "PA", "IN", "WI", "ND", "MT", "TX", "VA", "CA", "AZ", "IA"]:
                        country = "US"
                    elif props.get("country"):
                        country = props.get("country")

                    status = (props.get("status_bucket") or props.get("status") or "operating").lower()

                    plants_dict[pid] = {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": coords},
                        "properties": {
                            "id": pid,
                            "name": props.get("plant_name") or props.get("aeso_name_facility", "Power Facility"),
                            "capacity_mw": round(cap_f, 1),
                            "fuel": fuel,
                            "status": "operating" if "op" in status else "planned",
                            "operator": props.get("entity_name") or props.get("operator", ""),
                            "state": state_code,
                            "state_name": raw_state or state_code,
                            "country": country
                        }
                    }

    # 2. Ingest Grid Enrichment Cache (Lines, Substations, Datacenters)
    enrichment = load_grid_enrichment()

    seen_line_names = {l.get("properties", {}).get("name") for l in lines_list if l.get("properties", {}).get("name")}
    for l in enrichment.get("transmission_lines", []):
        name = l.get("properties", {}).get("name")
        if name and name not in seen_line_names:
            seen_line_names.add(name)
            lines_list.append(l)

    seen_subs = set()
    for s in enrichment.get("substations", []):
        name = s.get("properties", {}).get("name")
        if name and name not in seen_subs:
            seen_subs.add(name)
            substations_list.append(s)

    seen_dcs = set()
    for dc in enrichment.get("datacenters", []):
        name = dc.get("properties", {}).get("name")
        if name and name not in seen_dcs:
            seen_dcs.add(name)
            datacenters_list.append(dc)

    print(f"[OK] Ingestion complete:")
    print(f"  • Plants: {len(plants_dict)} facilities")
    print(f"  • Transmission Lines: {len(lines_list)} features")
    print(f"  • Substations: {len(substations_list)} nodes")
    print(f"  • Datacenters: {len(datacenters_list)} facilities")

    plants_fc = {"type": "FeatureCollection", "features": list(plants_dict.values())}
    lines_fc = {"type": "FeatureCollection", "features": lines_list}
    substations_fc = {"type": "FeatureCollection", "features": substations_list}
    datacenters_fc = {"type": "FeatureCollection", "features": datacenters_list}

    return plants_fc, lines_fc, substations_fc, datacenters_fc


def compile_cloudflare_viewer():
    """Generates cloudflare_deploy/index.html with full desktop filter parity, keyless basemaps, and SHA-256 PIN gate."""
    DEPLOY_DIR.mkdir(parents=True, exist_ok=True)
    pin_sha256 = hashlib.sha256(_read_pin_from_env().encode("utf-8")).hexdigest()

    print("\n[1/4] Ingesting all raw grid data, cached NA grid enrichment, and Enbridge assets...")
    plants_fc, lines_fc, substations_fc, datacenters_fc = ingest_all_raw_data()
    enbridge_fc = load_enbridge_data()

    plants_json = json.dumps(plants_fc, separators=(',', ':'))
    lines_json = json.dumps(lines_fc, separators=(',', ':'))
    substations_json = json.dumps(substations_fc, separators=(',', ':'))
    datacenters_json = json.dumps(datacenters_fc, separators=(',', ':'))
    enbridge_json = json.dumps(enbridge_fc, separators=(',', ':'))

    print("\n[2/4] Inlining Leaflet & Esri Leaflet mapping dependencies...")
    leaflet_js = fetch_or_fallback("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js")
    leaflet_css = fetch_or_fallback("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css")
    esri_leaflet_js = fetch_or_fallback("https://unpkg.com/esri-leaflet@3.0.12/dist/esri-leaflet.js")

    leaflet_head = ""
    if leaflet_css:
        leaflet_head = f"<style>\n{leaflet_css}\n</style>\n"
    else:
        leaflet_head = '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />\n'

    mapping_scripts = ""
    if leaflet_js:
        mapping_scripts += f"<script>\n{leaflet_js}\n</script>\n"
    else:
        mapping_scripts += '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>\n'

    if esri_leaflet_js:
        mapping_scripts += f"<script>\n{esri_leaflet_js}\n</script>\n"
    else:
        mapping_scripts += '<script src="https://unpkg.com/esri-leaflet@3.0.12/dist/esri-leaflet.js"></script>\n'

    print("\n[3/4] Building client interface with Desktop Filter Panel Parity, Grid Vectors & Pierre HUD...")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="color-scheme" content="dark">
  <title>Pierre's Power Scraper — Full Grid Telemetry &amp; Intelligence</title>
  <link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>⚡</text></svg>">
  
  {leaflet_head}

  <style>
    :root {{
      color-scheme: dark;
      --bg: oklch(0.12 0.02 245);
      --card-bg: oklch(0.16 0.03 245 / 0.94);
      --card-border: oklch(0.75 0.15 220 / 0.35);
      --cyan: oklch(0.78 0.16 215);
      --cyan-bright: oklch(0.75 0.18 200);
      --cyan-glow: oklch(0.78 0.16 215 / 0.35);
      --amber: oklch(0.75 0.17 65);
      --emerald: oklch(0.72 0.19 155);
      --purple: oklch(0.70 0.22 305);
      --pink: oklch(0.75 0.21 345);
      --rose: oklch(0.68 0.24 15);
      --lime: oklch(0.80 0.20 130);
      --teal: oklch(0.73 0.15 178);
      --yellow: oklch(0.82 0.18 90);
      --danger: oklch(0.65 0.23 25);
      --text: oklch(0.96 0.01 240);
      --text-muted: oklch(0.70 0.02 240);

      /* Transmission Voltage Tokens (Distinct Blue->Ice Ramp + Magenta HVDC) */
      --volt-765: #bae6fd;  /* 765/735kV Ice Cyan */
      --volt-500: #38bdf8;  /* 500kV Sky Blue */
      --volt-345: #60a5fa;  /* 345kV Cobalt Blue */
      --volt-230: #818cf8;  /* 230kV Periwinkle */
      --volt-115: #94a3b8;  /* 115-138kV Slate Blue */
      --volt-hvdc: #e879f9; /* HVDC Magenta Dashed */
      --pipe-teal: #10b981; /* Pipeline Corridor Emerald Dashed */
      --control-border: rgba(148, 163, 184, 0.45);
    }}

    .visually-hidden:where(:not(:focus-within, :active)) {{
      position: absolute !important;
      clip-path: inset(50%) !important;
      overflow: hidden !important;
      width: 1px !important;
      height: 1px !important;
      margin: -1px !important;
      padding: 0 !important;
      border: 0 !important;
      white-space: nowrap !important;
    }}
    .skip-link:focus-visible {{
      position: fixed;
      top: 12px;
      left: 12px;
      z-index: 10050;
      background: #0369a1;
      color: #ffffff;
      padding: 10px 14px;
      border-radius: 8px;
      text-decoration: none;
      font-size: 13px;
      font-weight: 700;
    }}
    :where(a:any-link, button, input, select, textarea):focus-visible {{
      outline: 3px solid #38bdf8;
      outline-offset: 2px;
    }}
    @media (prefers-reduced-motion: reduce) {{
      *, *::before, *::after {{
        animation: none !important;
        transition: none !important;
      }}
    }}
    @media (pointer: coarse) {{
      button, input, select, .leaflet-bar a {{
        min-block-size: 44px !important;
        min-inline-size: 44px !important;
      }}
    }}
    @media (forced-colors: active) {{
      .infra-toggle.active, .volt-pill.active, .fuel-chip.active,
      .region-pill.active, .bm-btn.active, .mw-preset-btn.active, .pierre-pill.active {{
        outline: 2px solid Highlight !important;
      }}
      .legend-swatch {{ forced-color-adjust: none; }}
    }}

    @media (prefers-contrast: more) {{
      :root {{
        --card-bg: oklch(0.08 0.01 245 / 0.98);
        --card-border: oklch(0.88 0.18 215 / 0.90);
        --text: #ffffff;
        --text-muted: #cbd5e1;
        --cyan-glow: rgba(56, 189, 248, 0.6);
      }}
      .kpi-card, .infra-toggle, .fuel-chip, .volt-pill, .pierre-pill, .pin-card {{
        border-width: 1.5px !important;
        border-color: rgba(255, 255, 255, 0.35) !important;
      }}
    }}

    .kpi-val,
    #mw-slider-val,
    .badge,
    .pill-tag,
    .tabular-nums {{
      font-variant-numeric: tabular-nums;
      font-feature-settings: "tnum" 1;
    }}

    * {{ box-sizing: border-box; margin: 0; padding: 0; }}

    html, body {{
      width: 100vw;
      height: 100vh;
      overflow: hidden;
      background: var(--bg);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      color: var(--text);
    }}

    #map-main {{
      width: 100vw;
      height: 100vh;
      position: relative;
    }}

    #map {{
      width: 100%;
      height: 100%;
      background: #090d16;
      z-index: 1;
    }}

    .map-pan-controls {{
      position: fixed;
      top: 90px;
      right: 10px;
      z-index: 8200;
      display: grid;
      grid-template-columns: repeat(2, 30px);
      gap: 4px;
      background: rgba(15, 23, 42, 0.9);
      padding: 5px;
      border-radius: 10px;
      border: 1px solid var(--control-border);
      backdrop-filter: blur(10px);
    }}
    .map-pan-btn {{
      min-block-size: 28px;
      min-inline-size: 28px;
      background: rgba(30, 41, 59, 0.9);
      border: 1px solid var(--control-border);
      color: #e2e8f0;
      border-radius: 6px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .map-pan-btn:hover {{
      border-color: var(--cyan);
      color: #fff;
      background: rgba(56, 189, 248, 0.2);
    }}

    .map-legend {{
      position: fixed;
      right: 14px;
      bottom: 86px;
      z-index: 8500;
      background: var(--card-bg);
      border: 1px solid var(--control-border);
      border-radius: 12px;
      padding: 8px 11px;
      max-width: 270px;
      backdrop-filter: blur(18px);
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.75);
      font-size: 12px;
      color: #e2e8f0;
    }}
    .legend-toggle-btn {{
      width: 100%;
      min-block-size: 28px;
      min-inline-size: 28px;
      background: rgba(30, 41, 59, 0.75);
      border: 1px solid var(--control-border);
      border-radius: 7px;
      color: #f8fafc;
      font-size: 12px;
      font-weight: 700;
      padding: 4px 10px;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}
    .legend-toggle-btn:hover {{ border-color: var(--cyan); }}
    .legend-body {{
      margin-top: 8px;
      display: grid;
      grid-template-columns: 1fr;
      gap: 5px;
    }}
    .legend-body[hidden] {{ display: none; }}
    .legend-group-title {{
      font-size: 11px;
      font-weight: 700;
      color: #94a3b8;
      text-transform: uppercase;
      letter-spacing: 0.4px;
      margin-top: 3px;
    }}
    .legend-row {{
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 11.5px;
      color: #e2e8f0;
      line-height: 1.3;
    }}
    .legend-swatch {{
      width: 22px;
      height: 12px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .legend-line {{
      width: 22px;
      height: 0;
      border-top-width: 3px;
      border-top-style: solid;
    }}
    .legend-dot {{
      width: 10px;
      height: 10px;
      border-radius: 50%;
      border: 1px solid rgba(255, 255, 255, 0.8);
    }}
    .legend-diamond {{
      width: 10px;
      height: 10px;
      transform: rotate(45deg);
      background: #38bdf8;
      border: 1.5px solid #ffffff;
      border-radius: 2px;
    }}

    /* Custom Leaflet Dark Popup */
    .leaflet-popup-content-wrapper {{
      background: rgba(15, 23, 42, 0.96) !important;
      color: #f1f5f9 !important;
      border: 1px solid rgba(56, 189, 248, 0.35) !important;
      border-radius: 12px !important;
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.85), 0 0 18px rgba(56, 189, 248, 0.22) !important;
      backdrop-filter: blur(14px) !important;
    }}
    .leaflet-popup-tip {{
      background: rgba(15, 23, 42, 0.96) !important;
      border: 1px solid rgba(56, 189, 248, 0.35) !important;
    }}
    .leaflet-popup-content {{
      margin: 14px 16px !important;
      line-height: 1.45 !important;
      font-size: 12px !important;
    }}
    .leaflet-container a.leaflet-popup-close-button {{
      color: #cbd5e1 !important;
      min-width: 28px !important;
      min-height: 28px !important;
      padding: 4px !important;
    }}
    .leaflet-container a.leaflet-popup-close-button:hover {{ color: var(--cyan) !important; }}

    /* Zoom Controls */
    .leaflet-bar a {{
      background-color: rgba(15, 23, 42, 0.9) !important;
      color: var(--cyan) !important;
      border-color: rgba(56, 189, 248, 0.35) !important;
      min-width: 30px !important;
      min-height: 30px !important;
      line-height: 30px !important;
    }}
    .leaflet-bar a:hover {{
      background-color: rgba(30, 41, 59, 0.95) !important;
      color: #fff !important;
    }}
    .leaflet-control-attribution {{
      background: rgba(12, 18, 34, 0.82) !important;
      color: #cbd5e1 !important;
      font-size: 11px !important;
    }}
    .leaflet-control-attribution a {{
      color: var(--cyan) !important;
      display: inline-block !important;
      min-height: 24px !important;
      line-height: 24px !important;
      padding: 0 3px !important;
    }}

    /* Substation Diamond Marker (>= 24x24 interactive wrapper) */
    .sub-diamond-wrap {{
      width: 24px;
      height: 24px;
      display: flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
    }}
    .sub-diamond-shape {{
      width: 12px;
      height: 12px;
      transform: rotate(45deg);
      border: 1.5px solid #ffffff;
      border-radius: 2px;
      pointer-events: none;
      transition: transform 0.15s ease;
    }}
    .sub-diamond-wrap:hover .sub-diamond-shape {{
      transform: rotate(45deg) scale(1.35);
    }}

    /* Datacenter Node Marker (>= 24x24 target) */
    .dc-node-box {{
      width: 26px;
      height: 26px;
      border-radius: 6px;
      background: rgba(15, 23, 42, 0.92);
      border: 1.5px solid #c084fc;
      box-shadow: 0 0 10px rgba(192, 132, 252, 0.6);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 13px;
      cursor: pointer;
      transition: transform 0.15s ease, box-shadow 0.15s ease;
    }}
    .dc-node-box:hover {{
      transform: scale(1.35);
      box-shadow: 0 0 16px rgba(192, 132, 252, 0.95);
      border-color: #f472b6;
    }}

    /* Fuel-Donut Plant Clusters (Pass 2) */
    .plant-cluster-icon {{
      cursor: pointer;
      transition: opacity 0.18s ease, transform 0.15s ease;
    }}
    .plant-cluster-wrap {{
      width: 100%;
      height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: transform 0.15s ease;
    }}
    .plant-cluster-icon:hover .plant-cluster-wrap {{
      transform: scale(1.1);
    }}

    /* Accessible 3-Tab Sidebar & Panel Container (Pass 2) */
    .drawer-tablist {{
      display: flex;
      gap: 4px;
      border-bottom: 1px solid var(--control-border);
      padding-bottom: 2px;
      flex-shrink: 0;
    }}
    .drawer-tab {{
      position: relative;
      flex: 1;
      min-block-size: 34px;
      min-inline-size: 28px;
      background: transparent;
      border: 0;
      color: #cbd5e1;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      padding: 6px 8px;
      text-align: center;
      border-radius: 6px 6px 0 0;
    }}
    .drawer-tab:hover {{
      color: #ffffff;
      background: rgba(56, 189, 248, 0.12);
    }}
    .drawer-tab[aria-selected="true"] {{
      color: var(--cyan);
    }}
    .drawer-tab[aria-selected="true"]::after {{
      content: "";
      position: absolute;
      inset: auto 6px 0;
      border-block-end: 3px solid var(--cyan);
    }}
    .drawer-tab-panels {{
      display: grid;
    }}
    .drawer-tab-panels > [role="tabpanel"] {{
      grid-area: 1 / 1;
      min-width: 0;
    }}
    .tab-panel-inner {{
      display: flex;
      flex-direction: column;
      gap: 14px;
    }}
    .region-summary {{
      font-size: 12px;
      color: var(--cyan);
      font-weight: 600;
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid var(--control-border);
      border-radius: 7px;
      padding: 6px 9px;
    }}

    /* =========================================================================
       PIN PASSKEY OVERLAY
       ========================================================================= */
    #pin-overlay {{
      position: fixed;
      inset: 0;
      width: 100vw;
      height: 100vh;
      max-width: none;
      max-height: none;
      border: none;
      padding: 0;
      margin: 0;
      background: transparent;
      display: flex;
      align-items: center;
      justify-content: center;
      opacity: 1;
      transform: scale(1);
      transition-property: opacity, transform, display, overlay;
      transition-duration: 0.35s;
      transition-timing-function: cubic-bezier(0.16, 1, 0.3, 1);
      transition-behavior: allow-discrete;
    }}

    #pin-overlay::backdrop {{
      background: radial-gradient(circle at center, rgba(15, 23, 42, 0.94) 0%, rgba(7, 11, 18, 0.98) 100%);
      backdrop-filter: blur(28px);
      -webkit-backdrop-filter: blur(28px);
      opacity: 1;
      transition-property: opacity, display, overlay;
      transition-duration: 0.35s;
      transition-timing-function: cubic-bezier(0.16, 1, 0.3, 1);
      transition-behavior: allow-discrete;
    }}

    #pin-overlay.unlocked,
    #pin-overlay:not([open]):not(.force-open) {{
      opacity: 0;
      transform: scale(0.95);
      pointer-events: none;
      display: none;
    }}

    #pin-overlay.unlocked::backdrop {{
      opacity: 0;
    }}

    @starting-style {{
      #pin-overlay[open] {{
        opacity: 0;
        transform: scale(0.94);
      }}
      #pin-overlay[open]::backdrop {{
        opacity: 0;
      }}
    }}

    .pin-card {{
      background: rgba(13, 20, 36, 0.9);
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 20px;
      padding: 32px 28px;
      width: 100%;
      max-width: 360px;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.9), 0 0 40px rgba(56, 189, 248, 0.25);
      text-align: center;
      position: relative;
    }}

    .pin-badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 12px;
      border-radius: 999px;
      background: rgba(56, 189, 248, 0.12);
      border: 1px solid rgba(56, 189, 248, 0.35);
      color: var(--cyan);
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.8px;
      text-transform: uppercase;
      margin-bottom: 14px;
    }}

    .pin-card h2 {{
      font-size: 22px;
      font-weight: 800;
      color: #fff;
      margin-bottom: 6px;
    }}

    .pin-card p {{
      font-size: 12.5px;
      color: var(--text-muted);
      line-height: 1.5;
      margin-bottom: 24px;
    }}

    .pin-dots {{
      display: flex;
      justify-content: center;
      gap: 12px;
      margin-bottom: 24px;
    }}

    .pin-dot {{
      width: 16px;
      height: 16px;
      border-radius: 50%;
      border: 2px solid rgba(56, 189, 248, 0.4);
      background: rgba(15, 23, 42, 0.6);
      transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    }}

    .pin-dot.filled {{
      background: var(--cyan);
      border-color: var(--cyan);
      box-shadow: 0 0 12px var(--cyan);
      transform: scale(1.15);
    }}

    .pin-dot.error {{
      background: var(--danger);
      border-color: var(--danger);
      box-shadow: 0 0 12px var(--danger);
    }}

    .pin-keypad {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
      max-width: 290px;
      margin: 0 auto 16px auto;
    }}

    .pin-btn {{
      height: 52px;
      border-radius: 12px;
      background: rgba(30, 41, 59, 0.7);
      border: 1px solid rgba(255, 255, 255, 0.08);
      color: #f8fafc;
      font-size: 19px;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      user-select: none;
      transition: all 0.15s ease;
    }}

    .pin-btn:hover {{
      background: rgba(56, 189, 248, 0.18);
      border-color: var(--cyan);
      color: #fff;
      transform: translateY(-1px);
    }}

    .pin-btn:active {{
      transform: translateY(1px);
      background: rgba(56, 189, 248, 0.35);
    }}

    .pin-btn.action-btn {{
      font-size: 13px;
      font-weight: 700;
      color: var(--text-muted);
    }}

    .pin-feedback {{
      height: 20px;
      font-size: 12px;
      font-weight: 600;
      color: var(--danger);
    }}

    @keyframes shake {{
      0%, 100% {{ transform: translateX(0); }}
      20%, 60% {{ transform: translateX(-8px); }}
      40%, 80% {{ transform: translateX(8px); }}
    }}
    .shake {{ animation: shake 0.4s ease-in-out; }}

    /* =========================================================================
       DESKTOP FILTER PANEL PARITY (NATIVE TOP LAYER POPOVER DRAWER)
       ========================================================================= */
    #filter-drawer {{
      position: fixed;
      top: 14px;
      left: 14px;
      bottom: 84px;
      width: 372px;
      max-width: calc(100vw - 28px);
      background: var(--card-bg);
      backdrop-filter: blur(24px) saturate(160%);
      -webkit-backdrop-filter: blur(24px) saturate(160%);
      border: 1px solid var(--control-border);
      border-radius: 16px;
      box-shadow: 0 16px 48px rgba(0, 0, 0, 0.8), 0 0 25px var(--cyan-glow);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      margin: 0;
      padding: 0;
      color: var(--text);
      transform: translateX(0);
      opacity: 1;
      transition-property: opacity, transform, display, overlay;
      transition-duration: 0.3s;
      transition-timing-function: cubic-bezier(0.16, 1, 0.3, 1);
      transition-behavior: allow-discrete;
    }}
    @media (max-width: 1440px) {{
      #filter-drawer {{ width: 344px; }}
    }}

    #filter-drawer.collapsed,
    #filter-drawer:not(:popover-open):not(.force-open) {{
      transform: translateX(-390px);
      opacity: 0;
      pointer-events: none;
    }}

    @starting-style {{
      #filter-drawer:popover-open {{
        transform: translateX(-390px);
        opacity: 0;
      }}
    }}

    .drawer-header {{
      padding: 14px 16px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
      display: flex;
      align-items: center;
      justify-content: space-between;
      background: rgba(15, 23, 42, 0.6);
    }}

    .drawer-title {{
      font-size: 13px;
      font-weight: 800;
      color: #fff;
      display: flex;
      align-items: center;
      gap: 7px;
    }}
    .drawer-title span.brand {{ color: var(--cyan); }}

    .drawer-close-btn {{
      background: transparent;
      border: 1px solid var(--control-border);
      color: #cbd5e1;
      border-radius: 6px;
      padding: 4px 10px;
      min-block-size: 28px;
      min-inline-size: 28px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .drawer-close-btn:hover {{
      color: #fff;
      border-color: var(--cyan);
      background: rgba(56, 189, 248, 0.15);
    }}

    .drawer-content {{
      flex: 1;
      overflow-y: auto;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      scrollbar-width: thin;
      scrollbar-color: var(--cyan-glow) transparent;
      container-type: inline-size;
      container-name: drawer;
    }}
    .drawer-content::-webkit-scrollbar {{ width: 5px; }}
    .drawer-content::-webkit-scrollbar-thumb {{
      background: var(--cyan-glow);
      border-radius: 999px;
    }}

    /* KPI Grid Header - 6 cards (3x2) with Subgrid & Container Queries */
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 6px;
    }}

    @container drawer (inline-size < 320px) {{
      .kpi-grid {{
        grid-template-columns: repeat(2, 1fr);
      }}
    }}

    .kpi-card {{
      background: rgba(30, 41, 59, 0.6);
      border: 1px solid rgba(255, 255, 255, 0.06);
      border-radius: 8px;
      padding: 7px 8px;
      display: grid;
      grid-template-rows: subgrid;
      grid-row: span 2;
      gap: 2px;
    }}

    @supports not (grid-template-rows: subgrid) {{
      .kpi-card {{
        display: flex;
        flex-direction: column;
        justify-content: center;
      }}
    }}

    .kpi-val {{
      font-size: 15px;
      font-weight: 800;
      color: #fff;
      line-height: 1.2;
      font-variant-numeric: tabular-nums;
      font-feature-settings: "tnum" 1;
    }}
    .kpi-val.cyan {{ color: var(--cyan); }}
    .kpi-val.emerald {{ color: var(--emerald); }}
    .kpi-lbl {{
      font-size: 11px;
      color: #cbd5e1;
      margin-top: 2px;
      text-transform: uppercase;
      letter-spacing: 0.3px;
      font-weight: 600;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    /* Filter Section */
    .filter-sec {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .filter-sec-title {{
      font-size: 12px;
      font-weight: 700;
      color: #e2e8f0;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .filter-sec-actions {{
      display: flex;
      gap: 6px;
      align-items: center;
    }}
    .sec-action-link {{
      font-size: 11.5px;
      color: var(--cyan);
      background: rgba(30, 41, 59, 0.5);
      border: 1px solid transparent;
      border-radius: 5px;
      cursor: pointer;
      padding: 2px 7px;
      min-block-size: 24px;
      min-inline-size: 24px;
      font-weight: 600;
    }}
    .sec-action-link:hover {{ text-decoration: underline; border-color: var(--control-border); }}

    /* Master Infrastructure Switches */
    .infra-switches {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
    }}
    .infra-toggle {{
      font: inherit;
      text-align: left;
      min-block-size: 30px;
      min-inline-size: 28px;
      background: rgba(30, 41, 59, 0.78);
      border: 1px solid var(--control-border);
      border-radius: 8px;
      padding: 6px 9px;
      font-size: 12px;
      font-weight: 600;
      color: #cbd5e1;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
      cursor: pointer;
      user-select: none;
      transition: all 0.15s;
    }}
    .infra-toggle.active {{
      background: rgba(56, 189, 248, 0.18);
      border-color: var(--cyan);
      color: #fff;
    }}

    /* Fuel Grid with Container Query */
    .fuel-matrix {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 6px;
    }}

    @container drawer (inline-size < 280px) {{
      .fuel-matrix {{
        grid-template-columns: 1fr;
      }}
    }}
    .fuel-chip {{
      font: inherit;
      text-align: left;
      min-block-size: 30px;
      min-inline-size: 28px;
      background: rgba(30, 41, 59, 0.78);
      border: 1px solid var(--control-border);
      border-radius: 8px;
      padding: 6px 9px;
      font-size: 12px;
      font-weight: 600;
      color: #cbd5e1;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
      cursor: pointer;
      user-select: none;
      transition: all 0.15s ease;
    }}
    .fuel-chip.active {{
      border-color: currentColor;
      background: rgba(30, 41, 59, 0.95);
      color: #fff;
    }}
    .fuel-chip.fuel-empty {{
      opacity: 0.58;
      border-style: dashed;
    }}
    .fuel-chip .badge {{
      font-size: 11.5px;
      padding: 1px 6px;
      border-radius: 4px;
      background: rgba(0, 0, 0, 0.48);
      font-weight: 700;
      white-space: nowrap;
    }}

    /* Capacity Slider & Presets */
    .mw-slider-box {{
      background: rgba(30, 41, 59, 0.55);
      border: 1px solid var(--control-border);
      border-radius: 10px;
      padding: 10px 12px;
    }}
    .slider-header {{
      display: flex;
      justify-content: space-between;
      font-size: 12px;
      color: #e2e8f0;
      margin-bottom: 6px;
    }}
    .slider-header strong {{ color: var(--cyan); }}
    .mw-range {{
      width: 100%;
      min-height: 24px;
      border-radius: 999px;
      background: transparent;
      accent-color: var(--cyan);
      cursor: pointer;
    }}
    .mw-presets {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 5px;
      margin-top: 8px;
    }}
    .mw-preset-btn {{
      min-block-size: 26px;
      min-inline-size: 26px;
      white-space: nowrap;
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid var(--control-border);
      border-radius: 5px;
      padding: 4px 6px;
      color: #cbd5e1;
      font-size: 11.5px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s;
      text-align: center;
    }}
    .mw-preset-btn:hover {{ color: #fff; background: rgba(56, 189, 248, 0.15); }}
    .mw-preset-btn.active {{
      background: rgba(56, 189, 248, 0.25);
      border-color: var(--cyan);
      color: #fff;
    }}

    /* Voltage Pills */
    .volt-pills {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 6px;
    }}
    .volt-pill {{
      font: inherit;
      min-block-size: 28px;
      min-inline-size: 28px;
      white-space: nowrap;
      background: rgba(30, 41, 59, 0.78);
      border: 1px solid var(--control-border);
      border-radius: 6px;
      padding: 5px 6px;
      font-size: 12px;
      font-weight: 700;
      color: #cbd5e1;
      text-align: center;
      cursor: pointer;
      transition: all 0.15s;
      user-select: none;
    }}
    .volt-pill.active {{
      background: rgba(56, 189, 248, 0.22);
      border-color: var(--cyan);
      color: #fff;
    }}

    /* Regional Chips */
    .region-pills {{
      display: flex;
      gap: 4px;
      flex-wrap: wrap;
      max-height: 210px;
      overflow-y: auto;
      padding-right: 2px;
    }}
    .region-pill[hidden] {{ display: none; }}
    .region-pill {{
      min-block-size: 24px;
      min-inline-size: 28px;
      background: rgba(30, 41, 59, 0.78);
      border: 1px solid var(--control-border);
      border-radius: 5px;
      padding: 3px 8px;
      font-size: 12px;
      font-weight: 600;
      color: #cbd5e1;
      cursor: pointer;
      transition: all 0.15s;
      user-select: none;
    }}
    .region-pill:hover {{ color: #fff; }}
    .region-pill.active {{
      background: rgba(56, 189, 248, 0.2);
      border-color: var(--cyan);
      color: #fff;
    }}

    /* Search & Basemap Box */
    .search-box-row {{
      position: relative;
    }}
    .search-input-field {{
      width: 100%;
      min-block-size: 36px;
      background: rgba(15, 23, 42, 0.88);
      border: 1px solid var(--control-border);
      border-radius: 8px;
      padding: 7px 10px 7px 30px;
      color: #fff;
      font-size: 12.5px;
      transition: all 0.2s ease;
    }}
    .search-input-field::placeholder {{ color: #94a3b8; opacity: 1; }}
    .search-input-field:focus {{
      border-color: var(--cyan);
      box-shadow: 0 0 10px rgba(56, 189, 248, 0.3);
    }}
    .search-input-icon {{
      position: absolute;
      left: 9px;
      top: 50%;
      transform: translateY(-50%);
      font-size: 12px;
      color: var(--cyan);
      pointer-events: none;
    }}

    .basemap-switcher-row {{
      display: flex;
      gap: 5px;
    }}
    .bm-btn {{
      flex: 1;
      min-block-size: 30px;
      min-inline-size: 28px;
      background: rgba(30, 41, 59, 0.85);
      border: 1px solid var(--control-border);
      border-radius: 6px;
      padding: 5px 6px;
      color: #e2e8f0;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      text-align: center;
      transition: all 0.15s;
    }}
    .bm-btn.active {{
      background: rgba(56, 189, 248, 0.25);
      border-color: var(--cyan);
      color: #fff;
    }}

    #drawer-search-results {{
      display: none;
      max-height: 180px;
      overflow-y: auto;
      background: rgba(15, 23, 42, 0.98);
      border: 1px solid var(--control-border);
      border-radius: 8px;
      margin-top: 4px;
    }}
    .search-item {{
      width: 100%;
      text-align: left;
      background: transparent;
      border: 0;
      color: inherit;
      font: inherit;
      min-block-size: 34px;
      padding: 7px 10px;
      font-size: 12px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      cursor: pointer;
      border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    }}
    .search-item:hover {{ background: rgba(56, 189, 248, 0.2); }}

    /* Float Drawer Toggle Button (When drawer is collapsed) */
    #drawer-toggle-btn {{
      position: fixed;
      top: 14px;
      left: 14px;
      z-index: 9998;
      background: var(--card-bg);
      backdrop-filter: blur(14px);
      border: 1px solid var(--control-border);
      border-radius: 10px;
      padding: 8px 12px;
      min-block-size: 36px;
      min-inline-size: 36px;
      color: #fff;
      font-size: 12.5px;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 7px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.7);
      transition: all 0.2s ease;
    }}
    #drawer-toggle-btn:hover {{
      background: rgba(30, 41, 59, 0.95);
      border-color: var(--cyan);
      transform: translateY(-1px);
    }}

    /* =========================================================================
       BOTTOM COMMAND DOCK (PIERRE HUD) & TACTILE MICRO-INTERACTIONS
       ========================================================================= */
    #pierre-floating-dock {{
      position: fixed;
      bottom: 18px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 9000;
      background: var(--card-bg);
      backdrop-filter: blur(24px) saturate(160%);
      -webkit-backdrop-filter: blur(24px) saturate(160%);
      border: 1px solid var(--control-border);
      border-radius: 16px;
      padding: 7px 14px;
      box-shadow: 0 16px 40px rgba(0, 0, 0, 0.8), 0 0 24px var(--cyan-glow);
      display: flex;
      align-items: center;
      gap: 10px;
      user-select: none;
      max-width: min(97vw, 1220px);
      transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), padding 0.2s ease, opacity 0.2s ease;
    }}

    #pierre-floating-dock.minimized {{
      padding: 6px 14px;
      width: auto !important;
      cursor: pointer;
    }}
    #pierre-floating-dock.minimized .pierre-full-dock-content {{ display: none !important; }}
    #pierre-floating-dock.minimized .pierre-mini-badge {{ display: flex !important; }}

    .pierre-mini-badge {{
      display: none;
      background: transparent;
      border: 0;
      font: inherit;
      min-block-size: 28px;
      min-inline-size: 28px;
      align-items: center;
      gap: 8px;
      font-size: 12.5px;
      font-weight: 700;
      color: var(--cyan);
      cursor: pointer;
    }}

    .pierre-dock-brand {{
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 12.5px;
      font-weight: 800;
      color: #fff;
      border-right: 1px solid rgba(255, 255, 255, 0.14);
      padding-right: 8px;
      white-space: nowrap;
      flex-shrink: 0;
    }}

    .dock-scroll-wrap {{
      flex: 1 1 auto;
      min-width: 0;
      display: flex;
      align-items: center;
      gap: 4px;
    }}
    .dock-arrow-btn {{
      flex-shrink: 0;
      min-block-size: 28px;
      min-inline-size: 26px;
      padding: 0 6px;
      border-radius: 7px;
      background: rgba(30, 41, 59, 0.85);
      border: 1px solid var(--control-border);
      color: #e2e8f0;
      font-size: 14px;
      font-weight: 700;
      cursor: pointer;
    }}
    .dock-arrow-btn:hover {{ border-color: var(--cyan); color: #fff; }}

    .pierre-pills-strip {{
      flex: 1 1 auto;
      min-width: 0;
      display: flex;
      align-items: center;
      gap: 6px;
      overflow-x: auto;
      scrollbar-width: none;
      -webkit-overflow-scrolling: touch;
      scroll-snap-type: x proximity;
      padding: 2px 4px;
      mask-image: linear-gradient(to right, transparent 0, #000 10px, #000 calc(100% - 10px), transparent 100%);
    }}
    .pierre-pills-strip::-webkit-scrollbar {{ display: none; }}

    .pierre-pill {{
      flex-shrink: 0;
      background: rgba(30, 41, 59, 0.82);
      border: 1px solid var(--control-border);
      border-radius: 7px;
      padding: 4px 9px;
      min-block-size: 28px;
      min-inline-size: 28px;
      font-size: 12px;
      font-weight: 600;
      color: #cbd5e1;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 5px;
      white-space: nowrap;
      scroll-snap-align: start;
      transition: all 0.15s ease;
    }}
    .pierre-pill:hover {{
      color: #fff;
      background: rgba(56, 189, 248, 0.15);
      border-color: rgba(56, 189, 248, 0.6);
    }}
    .pierre-pill.active {{
      background: rgba(56, 189, 248, 0.25);
      border-color: var(--cyan);
      color: #fff;
    }}
    .pierre-pill-enb {{
      border-color: rgba(245, 158, 11, 0.55) !important;
      color: #fde047 !important;
    }}

    .pill-tag {{
      font-size: 11px;
      padding: 1px 5px;
      border-radius: 3px;
      background: rgba(255, 255, 255, 0.1);
    }}

    .dock-pinned-actions {{
      flex-shrink: 0;
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    .dock-action-btn {{
      min-block-size: 28px;
      min-inline-size: 28px;
      background: rgba(30, 41, 59, 0.85);
      border: 1px solid var(--control-border);
      color: #e2e8f0;
      border-radius: 7px;
      padding: 4px 9px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
    }}
    .dock-action-btn:hover {{ border-color: var(--cyan); color: #fff; }}

    .pierre-export-btn {{
      background: linear-gradient(135deg, rgba(6, 182, 212, 0.25), rgba(56, 189, 248, 0.15));
      border: 1px solid var(--cyan);
      border-radius: 7px;
      padding: 4px 10px;
      min-block-size: 28px;
      min-inline-size: 28px;
      color: var(--cyan);
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 5px;
      white-space: nowrap;
      transition: all 0.15s ease;
    }}
    .pierre-export-btn:hover {{
      background: var(--cyan);
      color: #04101e;
      box-shadow: 0 0 12px rgba(56, 189, 248, 0.7);
    }}
    .pierre-export-btn.saved {{
      background: linear-gradient(135deg, #059669, #047857) !important;
      border-color: #34d399 !important;
    }}

    .pierre-status-dot {{
      width: 7px;
      height: 7px;
      background-color: var(--emerald);
      border-radius: 50%;
      box-shadow: 0 0 6px var(--emerald);
      animation: pierrePulse 2s infinite;
      display: inline-block;
    }}

    /* Tactile Micro-Interactions across Interactive Elements */
    .pin-btn:active,
    .pierre-pill:active,
    .infra-toggle:active,
    .fuel-chip:active,
    .volt-pill:active,
    .region-pill:active,
    .mw-preset-btn:active,
    .pierre-export-btn:active,
    #drawer-toggle-btn:active,
    .bm-btn:active,
    .drawer-close-btn:active {{
      transform: scale(0.96) !important;
      transition: transform 0.08s ease-out !important;
    }}
    @keyframes pierrePulse {{
      0%, 100% {{ opacity: 1; transform: scale(1); }}
      50% {{ opacity: 0.45; transform: scale(0.85); }}
    }}
  </style>
</head>
<body>
  <a href="#map-main" class="skip-link visually-hidden">Skip to interactive grid map</a>
  <div id="live-announcer" class="visually-hidden" aria-live="polite" aria-atomic="true"></div>

  <!-- Full-Screen Security PIN Lock Screen (Native Top-Layer Modal Dialog) -->
  <dialog id="pin-overlay" class="pin-dialog" aria-labelledby="pin-title">
    <div class="pin-card" id="pin-card">
      <div class="pin-badge">
        <span aria-hidden="true">🛡️</span>
        <span>Restricted Grid Telemetry // D1 Access</span>
      </div>
      <h2 id="pin-title">Pierre's Power Scraper</h2>
      <p>Enter 6-digit access passkey to decrypt 24/7 Canadian and US cross-border transmission, pipeline corridors, substations, and power asset layers.</p>

      <div class="pin-dots" aria-hidden="true">
        <div class="pin-dot" id="dot-0"></div>
        <div class="pin-dot" id="dot-1"></div>
        <div class="pin-dot" id="dot-2"></div>
        <div class="pin-dot" id="dot-3"></div>
        <div class="pin-dot" id="dot-4"></div>
        <div class="pin-dot" id="dot-5"></div>
      </div>

      <div class="pin-keypad">
        <button type="button" class="pin-btn" onclick="enterDigit('1')">1</button>
        <button type="button" class="pin-btn" onclick="enterDigit('2')">2</button>
        <button type="button" class="pin-btn" onclick="enterDigit('3')">3</button>
        <button type="button" class="pin-btn" onclick="enterDigit('4')">4</button>
        <button type="button" class="pin-btn" onclick="enterDigit('5')">5</button>
        <button type="button" class="pin-btn" onclick="enterDigit('6')">6</button>
        <button type="button" class="pin-btn" onclick="enterDigit('7')">7</button>
        <button type="button" class="pin-btn" onclick="enterDigit('8')">8</button>
        <button type="button" class="pin-btn" onclick="enterDigit('9')">9</button>
        <button type="button" class="pin-btn action-btn" onclick="clearPin()">CLEAR</button>
        <button type="button" class="pin-btn" onclick="enterDigit('0')">0</button>
        <button type="button" class="pin-btn action-btn" onclick="deleteDigit()" aria-label="Backspace">⌫</button>
      </div>

      <div class="pin-feedback" id="pin-feedback" role="status" aria-live="polite"></div>
    </div>
  </dialog>

  <!-- Interactive Map Landmark & Accessible Pan Controls -->
  <main id="map-main" tabindex="-1">
    <h1 class="visually-hidden">Pierre's Power Scraper — North American Grid Telemetry &amp; Intelligence</h1>
    <div id="map" role="region" aria-label="Interactive North American power grid map"></div>
    <div class="map-pan-controls" role="group" aria-label="Map pan controls">
      <button type="button" class="map-pan-btn" aria-label="Pan map up" onclick="panMapBy(0, -140)">&uarr;</button>
      <button type="button" class="map-pan-btn" aria-label="Pan map down" onclick="panMapBy(0, 140)">&darr;</button>
      <button type="button" class="map-pan-btn" aria-label="Pan map left" onclick="panMapBy(-180, 0)">&larr;</button>
      <button type="button" class="map-pan-btn" aria-label="Pan map right" onclick="panMapBy(180, 0)">&rarr;</button>
    </div>
    <section id="map-legend" class="map-legend" aria-label="Map legend">
      <button type="button" id="legend-toggle-btn" class="legend-toggle-btn" aria-expanded="true" aria-controls="legend-body" onclick="toggleLegend()">
        <span>Map Legend</span>
        <span id="legend-arrow" aria-hidden="true">&#9662;</span>
      </button>
      <div id="legend-body" class="legend-body">
        <div class="legend-group-title">Lines &amp; Corridors</div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-line" style="border-color:#bae6fd;"></span></span><span>765 / 735 kV Spine</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-line" style="border-color:#38bdf8;"></span></span><span>500 kV Backbone</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-line" style="border-color:#60a5fa;"></span></span><span>345 kV Intertie</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-line" style="border-color:#818cf8;"></span></span><span>230 kV Regional</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-line" style="border-color:#e879f9; border-top-style:dashed;"></span></span><span>HVDC Intertie</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-line" style="border-color:#10b981; border-top-style:dashed;"></span></span><span>Pipelines (Enbridge)</span></div>
        <div class="legend-group-title">Assets</div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-dot" style="background:#f97316;"></span></span><span>Gas Plant (Orange only)</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-dot" style="background:#06b6d4;"></span></span><span>Hydro / <span style="color:#c084fc;">Nuclear</span> Plant</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-diamond"></span></span><span>Bulk Substation</span></div>
        <div class="legend-row"><span class="legend-swatch" aria-hidden="true">🖥️</span><span>Hyperscale Datacenter</span></div>
        <div class="legend-row"><span class="legend-swatch"><span class="legend-dot" style="background:#0f172a; border:2px solid #38bdf8;"></span></span><span>Plant Cluster (click to zoom)</span></div>
      </div>
    </section>
  </main>

  <!-- Drawer Toggle Button (Visible when drawer is closed) -->
  <button type="button" id="drawer-toggle-btn" onclick="toggleFilterDrawer(true)" title="Open Multi-Dimensional Filter Drawer">
    <span style="color:var(--cyan);" aria-hidden="true">🎛️</span>
    <span>Grid Filters &amp; KPIs</span>
  </button>

  <!-- Desktop-Parity Glassmorphic Left Filter Drawer (Native Top-Layer Popover) -->
  <aside id="filter-drawer" popover="manual" aria-label="Pierre HUD Filters and Telemetry" class="force-open">
    <div class="drawer-header">
      <div class="drawer-title">
        <span aria-hidden="true">⚡</span>
        <span class="brand">Pierre HUD</span>
        <span style="color:#64748b;" aria-hidden="true">//</span>
        <span style="font-weight:600; color:#cbd5e1;">Filters &amp; Telemetry</span>
      </div>
      <button type="button" class="drawer-close-btn" onclick="toggleFilterDrawer(false)" title="Hide Filter Drawer">✕ Close</button>
    </div>

    <div class="drawer-content">
      <!-- 1. Real-Time Telemetry Dashboard (6 cards) -->
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-val cyan" id="kpi-plants">0</div>
          <div class="kpi-lbl">Facilities</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-val emerald" id="kpi-mw">0 MW</div>
          <div class="kpi-lbl">Capacity</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-val" id="kpi-lines">0</div>
          <div class="kpi-lbl">Active Spines</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-val" style="color:var(--lime);" id="kpi-subs">0</div>
          <div class="kpi-lbl">Substations</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-val" style="color:var(--purple);" id="kpi-dcs">0</div>
          <div class="kpi-lbl">Datacenters</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-val" id="kpi-enb">14</div>
          <div class="kpi-lbl">Pipelines</div>
        </div>
      </div>

      <!-- 2. Search & Basemap Switcher -->
      <div class="filter-sec">
        <div class="search-box-row">
          <label for="drawer-search" class="visually-hidden">Search facilities, substations, and transmission lines</label>
          <span class="search-input-icon" aria-hidden="true">🔍</span>
          <input type="text" id="drawer-search" class="search-input-field" placeholder="Search facilities, substations, lines..." oninput="handleSearch(this.value)">
        </div>
        <div id="drawer-search-results"></div>

        <div class="basemap-switcher-row" style="margin-top:6px;" role="group" aria-label="Basemap selection">
          <button type="button" class="bm-btn active" id="bm-dark" aria-pressed="true" onclick="switchBasemap('dark')">🌑 Esri Dark Grid</button>
          <button type="button" class="bm-btn" id="bm-sat" aria-pressed="false" onclick="switchBasemap('sat')">🛰️ Satellite Hybrid</button>
          <button type="button" class="bm-btn" id="bm-osm" aria-pressed="false" onclick="switchBasemap('osm')">🗺️ OSM Topo</button>
        </div>
      </div>

      <!-- Accessible 3-Tab Sidebar Controls (Layers · Filters · Regions) -->
      <div class="drawer-tablist" id="drawer-tablist" focusgroup="tablist nomemory" aria-label="Filter sections">
        <button type="button" role="tab" id="tab-layers" class="drawer-tab" aria-selected="true" tabindex="0" focusgroupstart>Layers</button>
        <button type="button" role="tab" id="tab-filters" class="drawer-tab" aria-selected="false" tabindex="-1">Filters</button>
        <button type="button" role="tab" id="tab-regions" class="drawer-tab" aria-selected="false" tabindex="-1">Regions</button>
      </div>

      <div class="drawer-tab-panels">
        <!-- TAB 1: LAYERS -->
        <div id="panel-layers" role="tabpanel" aria-labelledby="tab-layers">
          <div class="tab-panel-inner">
            <div class="filter-sec">
              <div class="filter-sec-title">
                <span>Infrastructure Layers</span>
              </div>
              <div class="infra-switches">
                <button type="button" class="infra-toggle active" id="sw-plants" aria-pressed="true" onclick="toggleMasterLayer('plants', this)">
                  <span>🏭 Power Plants</span>
                  <span style="font-size:11px;">ON</span>
                </button>
                <button type="button" class="infra-toggle active" id="sw-lines" aria-pressed="true" onclick="toggleMasterLayer('lines', this)">
                  <span>⚡ HV Lines</span>
                  <span style="font-size:11px;">ON</span>
                </button>
                <button type="button" class="infra-toggle active" id="sw-substations" aria-pressed="true" onclick="toggleMasterLayer('substations', this)">
                  <span>🔌 Substations</span>
                  <span style="font-size:11px;">ON</span>
                </button>
                <button type="button" class="infra-toggle active" id="sw-datacenters" aria-pressed="true" onclick="toggleMasterLayer('datacenters', this)">
                  <span>🖥️ Datacenters</span>
                  <span style="font-size:11px;">ON</span>
                </button>
                <button type="button" class="infra-toggle active" id="sw-enbridge" aria-pressed="true" onclick="toggleMasterLayer('enbridge', this)">
                  <span>🛢️ Pipelines</span>
                  <span style="font-size:11px;">ON</span>
                </button>
                <button type="button" class="infra-toggle" id="sw-live-hifld" aria-pressed="false" onclick="toggleLiveHifldSwitch(this)" title="Stream North American transmission lines dynamically from ArcGIS FeatureServer down to street level">
                  <span>🌐 Live ArcGIS Grid</span>
                  <span style="font-size:11px;">OFF</span>
                </button>
                <button type="button" class="infra-toggle active" id="sw-cluster" aria-pressed="true" style="grid-column: 1 / -1;" onclick="toggleClusterSwitch(this)" title="Group dense plants into fuel-donut clusters at regional zoom">
                  <span>🫧 Cluster Plants (Low Zoom)</span>
                  <span style="font-size:11px;">ON</span>
                </button>
              </div>
            </div>

            <div class="filter-sec">
              <div class="filter-sec-title">
                <span>Transmission Voltage (kV)</span>
                <div class="filter-sec-actions">
                  <button type="button" class="sec-action-link" onclick="setAllVoltages(true)">All</button>
                  <span style="color:#64748b;" aria-hidden="true">•</span>
                  <button type="button" class="sec-action-link" onclick="setAllVoltages(false)">None</button>
                </div>
              </div>
              <div class="volt-pills">
                <button type="button" class="volt-pill active" aria-pressed="true" onclick="toggleVoltage('735', this)" title="735kV / 765kV Bulk Spines">765/735kV</button>
                <button type="button" class="volt-pill active" aria-pressed="true" onclick="toggleVoltage('500', this)" title="500kV Major Backbones">500kV</button>
                <button type="button" class="volt-pill active" aria-pressed="true" onclick="toggleVoltage('345', this)" title="345kV / 400kV Bulk Interties">345kV</button>
                <button type="button" class="volt-pill active" aria-pressed="true" onclick="toggleVoltage('230', this)" title="230kV Regional Spines">230kV</button>
                <button type="button" class="volt-pill active" aria-pressed="true" onclick="toggleVoltage('115', this)" title="115kV - 138kV Transmission">115-138kV</button>
                <button type="button" class="volt-pill active" aria-pressed="true" onclick="toggleVoltage('hvdc', this)" title="High Voltage Direct Current Cables">⚡ HVDC</button>
              </div>
            </div>
          </div>
        </div>

        <!-- TAB 2: FILTERS -->
        <div id="panel-filters" role="tabpanel" aria-labelledby="tab-filters" hidden="until-found">
          <div class="tab-panel-inner">
            <div class="filter-sec">
              <div class="filter-sec-title">
                <span>Fuel / Technology Matrix</span>
                <div class="filter-sec-actions">
                  <button type="button" class="sec-action-link" onclick="setAllFuels(true)">All</button>
                  <span style="color:#64748b;" aria-hidden="true">•</span>
                  <button type="button" class="sec-action-link" onclick="setAllFuels(false)">None</button>
                </div>
              </div>
              <div class="fuel-matrix">
                <button type="button" class="fuel-chip active" aria-pressed="true" style="color:var(--purple);" onclick="toggleFuel('nuclear', this)">
                  <span>⚛ Nuclear</span>
                  <span class="badge" id="badge-nuclear">0</span>
                </button>
                <button type="button" class="fuel-chip active" aria-pressed="true" style="color:var(--cyan-bright);" onclick="toggleFuel('hydro', this)">
                  <span>💧 Hydro</span>
                  <span class="badge" id="badge-hydro">0</span>
                </button>
                <button type="button" class="fuel-chip active" aria-pressed="true" style="color:var(--amber);" onclick="toggleFuel('gas', this)">
                  <span>🔥 Gas</span>
                  <span class="badge" id="badge-gas">0</span>
                </button>
                <button type="button" class="fuel-chip active" aria-pressed="true" style="color:var(--emerald);" onclick="toggleFuel('storage', this)">
                  <span>🔋 Storage</span>
                  <span class="badge" id="badge-storage">0</span>
                </button>
                <button type="button" class="fuel-chip active" aria-pressed="true" style="color:var(--teal);" onclick="toggleFuel('wind', this)">
                  <span>💨 Wind</span>
                  <span class="badge" id="badge-wind">0</span>
                </button>
                <button type="button" class="fuel-chip active" aria-pressed="true" style="color:var(--yellow);" onclick="toggleFuel('solar', this)">
                  <span>☀️ Solar</span>
                  <span class="badge" id="badge-solar">0</span>
                </button>
                <button type="button" class="fuel-chip active" aria-pressed="true" style="color:var(--text-muted);" onclick="toggleFuel('other', this)">
                  <span>⚙️ Other</span>
                  <span class="badge" id="badge-other">0</span>
                </button>
              </div>
            </div>

            <div class="filter-sec">
              <div class="filter-sec-title">
                <span>Capacity (MW) Threshold</span>
              </div>
              <div class="mw-slider-box">
                <div class="slider-header">
                  <label for="mw-slider">Minimum Capacity:</label>
                  <strong id="mw-slider-val">≥ 0 MW (All)</strong>
                </div>
                <input type="range" id="mw-slider" class="mw-range" min="0" max="4000" step="50" value="0" oninput="handleMWSlider(this.value)">
                <div class="mw-presets">
                  <button type="button" class="mw-preset-btn active" aria-pressed="true" onclick="setMWPreset(0, this)">All</button>
                  <button type="button" class="mw-preset-btn" aria-pressed="false" onclick="setMWPreset(50, this)">≥50 MW</button>
                  <button type="button" class="mw-preset-btn" aria-pressed="false" onclick="setMWPreset(250, this)">≥250 MW</button>
                  <button type="button" class="mw-preset-btn" aria-pressed="false" onclick="setMWPreset(500, this)">≥500 MW</button>
                  <button type="button" class="mw-preset-btn" aria-pressed="false" onclick="setMWPreset(1000, this)">≥1 GW</button>
                </div>
              </div>
            </div>

            <div class="filter-sec">
              <div class="filter-sec-title">
                <span>Operating Status</span>
              </div>
              <div style="display:flex; gap:5px; flex-wrap:wrap;">
                <button type="button" class="region-pill active" aria-pressed="true" id="btn-status-all" onclick="setStatusFilter('ALL')">All</button>
                <button type="button" class="region-pill" aria-pressed="false" id="btn-status-op" onclick="setStatusFilter('operating')">● Operating</button>
                <button type="button" class="region-pill" aria-pressed="false" id="btn-status-plan" onclick="setStatusFilter('planned')">⚙ Planned</button>
              </div>
            </div>
          </div>
        </div>

        <!-- TAB 3: REGIONS -->
        <div id="panel-regions" role="tabpanel" aria-labelledby="tab-regions" hidden="until-found">
          <div class="tab-panel-inner">
            <div class="filter-sec">
              <div class="filter-sec-title">
                <span>Jurisdiction / Country</span>
              </div>
              <div style="display:flex; gap:5px; margin-bottom:4px;">
                <button type="button" class="region-pill active" aria-pressed="true" id="btn-country-all" onclick="setCountryFilter('ALL')">All</button>
                <button type="button" class="region-pill" aria-pressed="false" id="btn-country-ca" onclick="setCountryFilter('Canada')">🍁 Canada Only</button>
                <button type="button" class="region-pill" aria-pressed="false" id="btn-country-us" onclick="setCountryFilter('US')">🦅 US Only</button>
              </div>
            </div>

            <div class="filter-sec">
              <div id="region-summary" class="region-summary">Loading regions...</div>
              <div class="search-box-row">
                <label for="region-search" class="visually-hidden">Filter provinces and border states</label>
                <span class="search-input-icon" aria-hidden="true">🔍</span>
                <input type="search" id="region-search" class="search-input-field" placeholder="Filter states/provinces (QC, ON, NY...)" oninput="filterRegionPills(this.value)">
              </div>
              <div class="filter-sec-title" style="margin-top:2px;">
                <span style="font-size:11px; color:#cbd5e1;">Provinces &amp; Border States</span>
                <div class="filter-sec-actions">
                  <button type="button" class="sec-action-link" onclick="setAllRegions(true)">All</button>
                  <span style="color:#64748b;" aria-hidden="true">•</span>
                  <button type="button" class="sec-action-link" onclick="setAllRegions(false)">Clear</button>
                </div>
              </div>
              <div class="region-pills" id="region-pills-container">
                <!-- Populated dynamically -->
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Reset All -->
      <button type="button" onclick="resetViewAndFilters()" style="width:100%; min-block-size:34px; background:rgba(30,41,59,0.85); border:1px solid var(--control-border); color:#e2e8f0; border-radius:8px; padding:7px 10px; font-size:12px; font-weight:700; cursor:pointer; margin-top:4px;">
        ↺ Reset All Filters &amp; View
      </button>
    </div>
  </aside>

  <!-- Bottom Floating Command Dock (Pierre HUD) -->
  <nav id="pierre-floating-dock" aria-label="Corridor navigation and tools">
    <button type="button" class="pierre-mini-badge" id="pierre-mini-badge" title="Click to expand Pierre HUD">
      <span class="pierre-status-dot" aria-hidden="true"></span>
      <span>⚡ Pierre HUD [+]</span>
    </button>

    <div class="pierre-full-dock-content" style="display: flex; align-items: center; gap: 8px; width: 100%; min-width: 0;">
      <div class="pierre-dock-brand">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#06b6d4" stroke-width="2.5" aria-hidden="true">
          <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon>
        </svg>
        <span>⚡ Pierre HUD</span>
        <button type="button" class="pierre-toggle-btn" id="pierre-minimize-btn" aria-label="Minimize Pierre HUD" title="Minimize to tiny badge" style="background:transparent; border:1px solid var(--control-border); color:#cbd5e1; border-radius:4px; min-block-size:24px; min-inline-size:26px; padding:2px 6px; cursor:pointer;">[–]</button>
      </div>

      <div class="dock-scroll-wrap">
        <button type="button" class="dock-arrow-btn" id="dock-scroll-left" aria-label="Scroll corridors left" onclick="scrollCorridors(-180)">&lsaquo;</button>
        <div class="pierre-pills-strip" id="pierre-pills-strip">
          <button type="button" class="pierre-pill pierre-pill-enb" onclick="navigateCorridor(this, 'enb')" onmouseenter="applyCorridorSpotlight('enb')" onfocus="applyCorridorSpotlight('enb')" onmouseleave="clearCorridorSpotlight()" onblur="clearCorridorSpotlight()" title="Enbridge Core Network (Dawn/Line 5/Line 9/Mainline)">
            <span>🛢️ ENB Core</span>
            <span class="pill-tag" style="background: rgba(0,0,0,0.45); color: #fde047;">Dawn/L5/L9</span>
          </button>
          <button type="button" class="pierre-pill" onclick="navigateCorridor(this, 'qc_ny')" onmouseenter="applyCorridorSpotlight('qc_ny')" onfocus="applyCorridorSpotlight('qc_ny')" onmouseleave="clearCorridorSpotlight()" onblur="clearCorridorSpotlight()" title="Quebec ➔ NY / NE (CHPE 400kV HVDC)">
            <span>QC ➔ NY</span>
            <span class="pill-tag">CHPE</span>
          </button>
          <button type="button" class="pierre-pill" onclick="navigateCorridor(this, 'on_nyiso')" onmouseenter="applyCorridorSpotlight('on_nyiso')" onfocus="applyCorridorSpotlight('on_nyiso')" onmouseleave="clearCorridorSpotlight()" onblur="clearCorridorSpotlight()" title="Ontario ➔ NYISO / MISO (Nuclear &amp; 500kV)">
            <span>ON ➔ NYISO</span>
            <span class="pill-tag">Nuclear</span>
          </button>
          <button type="button" class="pierre-pill" onclick="navigateCorridor(this, 'midwest')" onmouseenter="applyCorridorSpotlight('midwest')" onfocus="applyCorridorSpotlight('midwest')" onmouseleave="clearCorridorSpotlight()" onblur="clearCorridorSpotlight()" title="Upper Midwest ➔ MISO (Great Northern Line)">
            <span>Midwest</span>
            <span class="pill-tag">MISO</span>
          </button>
          <button type="button" class="pierre-pill" onclick="navigateCorridor(this, 'west')" onmouseenter="applyCorridorSpotlight('west')" onfocus="applyCorridorSpotlight('west')" onmouseleave="clearCorridorSpotlight()" onblur="clearCorridorSpotlight()" title="Western Intertie (AB/BC ➔ PNW)">
            <span>West Intertie</span>
            <span class="pill-tag">AB/BC</span>
          </button>
          <button type="button" class="pierre-pill" onclick="navigateCorridor(this, 'atlantic')" onmouseenter="applyCorridorSpotlight('atlantic')" onfocus="applyCorridorSpotlight('atlantic')" onmouseleave="clearCorridorSpotlight()" onblur="clearCorridorSpotlight()" title="Atlantic Hub (Maritime Link &amp; Labrador Island)">
            <span>Atlantic</span>
            <span class="pill-tag">Maritime</span>
          </button>
          <button type="button" class="pierre-pill active" id="pill-macro" onclick="navigateCorridor(this, 'macro')" onmouseenter="clearCorridorSpotlight()" onfocus="clearCorridorSpotlight()" title="Full Cross-Border Macro CAN-US">
            <span>Macro</span>
            <span class="pill-tag">CAN-US</span>
          </button>
        </div>
        <button type="button" class="dock-arrow-btn" id="dock-scroll-right" aria-label="Scroll corridors right" onclick="scrollCorridors(180)">&rsaquo;</button>
      </div>

      <div class="dock-pinned-actions">
        <button type="button" id="pierre-reset-btn" class="dock-action-btn" onclick="resetViewAndFilters()" title="Reset map camera and all filters">↺ Reset</button>
        <button type="button" id="pierre-export-btn" class="pierre-export-btn" onclick="exportSnapshot()" title="Export Vector Snapshot to local JSON file">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
            <polyline points="7 10 12 15 17 10"></polyline>
            <line x1="12" y1="15" x2="12" y2="3"></line>
          </svg>
          <span>📥 Export</span>
        </button>
        <button type="button" class="dock-action-btn" onclick="lockHUD()" title="Lock Screen">🔒 Lock</button>
        <div style="display: flex; align-items: center; gap: 5px; font-size: 11px; color: var(--emerald); font-weight: 700; padding: 2px 4px; white-space: nowrap;">
          <span class="pierre-status-dot" aria-hidden="true"></span>
          <span>LIVE</span>
        </div>
      </div>
    </div>
  </nav>

  {mapping_scripts}

  <script>
    // =========================================================================
    // INGESTED DATASETS
    // =========================================================================
    const PLANTS_DATA = {plants_json};
    const LINES_DATA = {lines_json};
    const SUBSTATIONS_DATA = {substations_json};
    const DATACENTERS_DATA = {datacenters_json};
    const ENBRIDGE_DATA = {enbridge_json};
    const PIN_SHA256 = "{pin_sha256}";

    // =========================================================================
    // SECURITY SHA-256 PIN GATE
    // =========================================================================
    let enteredPin = "";
    const overlay = document.getElementById('pin-overlay');
    const feedback = document.getElementById('pin-feedback');
    const pinCard = document.getElementById('pin-card');

    async function sha256Hex(text) {{
      const buf = new TextEncoder().encode(text);
      const digest = await crypto.subtle.digest('SHA-256', buf);
      return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, '0')).join('');
    }}

    function updateDots() {{
      for (let i = 0; i < 6; i++) {{
        const dot = document.getElementById(`dot-${{i}}`);
        if (i < enteredPin.length) dot.classList.add('filled');
        else dot.classList.remove('filled', 'error');
      }}
    }}

    function enterDigit(d) {{
      if (enteredPin.length >= 6) return;
      enteredPin += d;
      updateDots();
      feedback.textContent = "";
      if (enteredPin.length === 6) verifyPin();
    }}

    function deleteDigit() {{
      if (enteredPin.length > 0) {{
        enteredPin = enteredPin.slice(0, -1);
        updateDots();
        feedback.textContent = "";
      }}
    }}

    function clearPin() {{
      enteredPin = "";
      updateDots();
      feedback.textContent = "";
    }}

    async function verifyPin() {{
      const hashed = await sha256Hex(enteredPin);
      if (hashed === PIN_SHA256) {{
        feedback.style.color = "var(--emerald)";
        feedback.textContent = "✓ ACCESS GRANTED • DECRYPTING TELEMETRY...";
        sessionStorage.setItem('pierre_auth_hash', PIN_SHA256);
        setTimeout(() => {{
          overlay.classList.add('unlocked');
          if (overlay.close) {{
            try {{ overlay.close(); }} catch(e) {{}}
          }}
          initMap();
        }}, 250);
      }} else {{
        pinCard.classList.add('shake');
        for (let i = 0; i < 6; i++) document.getElementById(`dot-${{i}}`).classList.add('error');
        feedback.style.color = "var(--danger)";
        feedback.textContent = "ACCESS DENIED — INVALID PIN";
        setTimeout(() => {{
          pinCard.classList.remove('shake');
          clearPin();
        }}, 800);
      }}
    }}

    function lockHUD() {{
      sessionStorage.removeItem('pierre_auth_hash');
      clearPin();
      overlay.classList.remove('unlocked');
      if (overlay.showModal && !overlay.open) {{
        try {{ overlay.showModal(); }} catch(e) {{}}
      }}
    }}

    window.addEventListener('keydown', (e) => {{
      if (overlay.classList.contains('unlocked') || !overlay.open) return;
      if (e.key >= '0' && e.key <= '9') enterDigit(e.key);
      else if (e.key === 'Backspace') deleteDigit();
      else if (e.key === 'Escape') clearPin();
    }});

    window.addEventListener('paste', (e) => {{
      if (overlay.classList.contains('unlocked') || !overlay.open) return;
      const pasted = (e.clipboardData || window.clipboardData).getData('text').replace(/\\D/g, '').slice(0, 6);
      if (!pasted) return;
      enteredPin = "";
      for (const ch of pasted) enterDigit(ch);
    }});

    if (sessionStorage.getItem('pierre_auth_hash') === PIN_SHA256) {{
      overlay.classList.add('unlocked');
      if (overlay.close) {{
        try {{ overlay.close(); }} catch(e) {{}}
      }}
      window.addEventListener('DOMContentLoaded', initMap);
    }} else {{
      if (overlay.showModal) {{
        try {{ overlay.showModal(); }} catch(e) {{}}
      }}
    }}

    // =========================================================================
    // MAP & FILTER STATE
    // =========================================================================
    let map = null;
    let basemapGroups = {{}};
    let activeBasemap = 'dark';
    let liveHifldLayer = null;

    let layers = {{
      plants: null,
      lines: null,
      substations: null,
      datacenters: null,
      enbridgeLines: null,
      enbridgeHubs: null
    }};

    // Master Filters State
    const filterState = {{
      master: {{ plants: true, lines: true, substations: true, datacenters: true, enbridge: true, liveHifld: false, clusterPlants: true }},
      fuels: {{ nuclear: true, hydro: true, gas: true, storage: true, wind: true, solar: true, other: true }},
      minMW: 0,
      voltages: {{ '735': true, '500': true, '345': true, '230': true, '115': true, 'hvdc': true }},
      country: 'ALL',
      status: 'ALL',
      regions: new Set()
    }};
    let activeSpotlight = null;
    let allRegionCodes = [];
    const CORRIDOR_SPOTLIGHTS = {{
      enb: {{ mode: 'enbridge' }},
      qc_ny: {{ mode: 'bbox', bounds: [[40.2, -76.5], [47.5, -70.0]] }},
      on_nyiso: {{ mode: 'bbox', bounds: [[41.5, -83.5], [46.5, -75.0]] }},
      midwest: {{ mode: 'bbox', bounds: [[41.5, -96.5], [50.0, -83.0]] }},
      west: {{ mode: 'bbox', bounds: [[45.0, -126.0], [56.0, -108.0]] }},
      atlantic: {{ mode: 'bbox', bounds: [[43.0, -69.5], [54.5, -52.0]] }}
    }};

    const CORRIDOR_PRESETS = {{
      enb: {{ lat: 46.5, lng: -85.0, zoom: 5.5 }},
      qc_ny: {{ lat: 44.8, lng: -74.2, zoom: 7.0 }},
      on_nyiso: {{ lat: 43.8, lng: -78.8, zoom: 7.0 }},
      midwest: {{ lat: 47.2, lng: -88.5, zoom: 6.2 }},
      west: {{ lat: 50.8, lng: -114.5, zoom: 6.5 }},
      atlantic: {{ lat: 45.2, lng: -66.5, zoom: 6.8 }},
      macro: {{ lat: 49.5, lng: -96.0, zoom: 4.2 }}
    }};

    function getFuelColor(fuel) {{
      const f = (fuel || '').toLowerCase();
      if (f.includes('nuclear')) return '#a855f7';
      if (f.includes('hydro')) return '#06b6d4';
      if (f.includes('gas') || f.includes('thermal') || f.includes('oil')) return '#f97316';
      if (f.includes('storage') || f.includes('battery')) return '#10b981';
      if (f.includes('solar')) return '#eab308';
      if (f.includes('wind')) return '#14b8a6';
      return '#94a3b8';
    }}

    let announceTimer = null;
    function announceStatus(msg) {{
      clearTimeout(announceTimer);
      announceTimer = setTimeout(() => {{
        const el = document.getElementById('live-announcer');
        if (el) el.textContent = msg;
      }}, 250);
    }}

    function animSec(sec) {{
      return (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) ? 0 : sec;
    }}

    function panMapBy(dx, dy) {{
      if (map) map.panBy([dx, dy], {{ animate: animSec(1) > 0 }});
    }}

    function scrollCorridors(dx) {{
      const strip = document.getElementById('pierre-pills-strip');
      if (strip) strip.scrollBy({{ left: dx, behavior: animSec(1) > 0 ? 'smooth' : 'auto' }});
    }}

    function toggleLegend(forceOpen = null) {{
      const body = document.getElementById('legend-body');
      const btn = document.getElementById('legend-toggle-btn');
      const arrow = document.getElementById('legend-arrow');
      if (!body || !btn) return;
      const open = forceOpen === null ? body.hidden : !!forceOpen;
      body.hidden = !open;
      btn.setAttribute('aria-expanded', String(open));
      if (arrow) arrow.innerHTML = open ? '&#9662;' : '&#9656;';
    }}

    function getVoltageStyle(kv, isHvdc = false) {{
      if (isHvdc) return {{ color: '#e879f9', weight: 3.8, dashArray: '8, 6' }};
      if (kv >= 700) return {{ color: '#bae6fd', weight: 4.5, dashArray: null }};
      if (kv >= 500) return {{ color: '#38bdf8', weight: 3.8, dashArray: null }};
      if (kv >= 345) return {{ color: '#60a5fa', weight: 3.2, dashArray: null }};
      if (kv >= 200) return {{ color: '#818cf8', weight: 2.6, dashArray: null }};
      return {{ color: '#94a3b8', weight: 2.0, dashArray: null }};
    }}

    function initMap() {{
      if (map) return;

      map = L.map('map', {{
        center: [49.5, -96.0],
        zoom: 4.2,
        minZoom: 3,
        maxZoom: 18,
        zoomControl: false
      }});

      const labelsPane = map.createPane('labelsPane');
      labelsPane.style.zIndex = 650;
      labelsPane.style.pointerEvents = 'none';

      L.control.zoom({{ position: 'topright' }}).addTo(map);

      // Basemaps (Keyless Production Standards with city/border labels above markers)
      basemapGroups['dark'] = L.layerGroup([
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
          maxZoom: 16, attribution: 'Esri, HERE, Garmin, © OpenStreetMap'
        }}),
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
          maxZoom: 16, pane: 'labelsPane', opacity: 0.9
        }})
      ]);

      basemapGroups['sat'] = L.layerGroup([
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
          maxZoom: 19, attribution: 'Esri, Maxar, Earthstar Geographics'
        }}),
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
          maxZoom: 19, pane: 'labelsPane', opacity: 0.92
        }})
      ]);

      basemapGroups['osm'] = L.layerGroup([
        L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
          maxZoom: 19, attribution: '© OpenStreetMap contributors'
        }})
      ]);

      basemapGroups['dark'].addTo(map);

      // Initialize Layer Groups
      layers.plants = L.layerGroup().addTo(map);
      layers.lines = L.layerGroup().addTo(map);
      layers.substations = L.layerGroup().addTo(map);
      layers.datacenters = L.layerGroup().addTo(map);
      layers.enbridgeLines = L.layerGroup().addTo(map);
      layers.enbridgeHubs = L.layerGroup().addTo(map);

      initRegionFilters();
      initDrawerTabs();
      updateBadgeCounts();
      renderAllLayers();
      initDrawer();

      let zoomTimer = null;
      map.on('zoomend', () => {{
        if (!filterState.master.plants || !filterState.master.clusterPlants) return;
        clearTimeout(zoomTimer);
        zoomTimer = setTimeout(() => {{
          renderPlants();
        }}, 90);
      }});
    }}

    function selectDrawerTab(tabEl, moveFocus = false) {{
      const tabs = Array.from(document.querySelectorAll('#drawer-tablist [role="tab"]'));
      const panels = Array.from(document.querySelectorAll('.drawer-tab-panels > [role="tabpanel"]'));
      if (!tabEl || !tabs.length) return;
      for (const t of tabs) {{
        const sel = t === tabEl;
        t.setAttribute('aria-selected', String(sel));
        t.tabIndex = sel ? 0 : -1;
        t.toggleAttribute('focusgroupstart', sel);
      }}
      for (const p of panels) {{
        const match = p.getAttribute('aria-labelledby') === tabEl.id;
        p.hidden = match ? false : 'until-found';
      }}
      if (moveFocus) tabEl.focus();
    }}

    function initDrawerTabs() {{
      const tablist = document.getElementById('drawer-tablist');
      if (!tablist) return;
      const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
      for (const t of tabs) {{
        t.addEventListener('click', () => selectDrawerTab(t, false));
      }}
      tablist.addEventListener('keydown', (e) => {{
        const idx = tabs.indexOf(document.activeElement);
        if (idx < 0) return;
        let nextIdx = -1;
        if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
        else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === 'Home') nextIdx = 0;
        else if (e.key === 'End') nextIdx = tabs.length - 1;
        if (nextIdx >= 0) {{
          e.preventDefault();
          selectDrawerTab(tabs[nextIdx], true);
        }}
      }});
      document.querySelectorAll('.drawer-tab-panels > [role="tabpanel"]').forEach(panel => {{
        panel.addEventListener('beforematch', () => {{
          const tabId = panel.getAttribute('aria-labelledby');
          const t = tabId ? document.getElementById(tabId) : null;
          if (t) selectDrawerTab(t, false);
        }});
      }});
    }}

    function switchBasemap(bmKey) {{
      if (activeBasemap === bmKey) return;
      map.removeLayer(basemapGroups[activeBasemap]);
      basemapGroups[bmKey].addTo(map);
      activeBasemap = bmKey;

      document.querySelectorAll('.bm-btn').forEach(b => {{
        const act = b.id === `bm-${{bmKey}}`;
        b.classList.toggle('active', act);
        b.setAttribute('aria-pressed', String(act));
      }});
      announceStatus(`Basemap switched to ${{bmKey}}`);
    }}

    function initDrawer() {{
      const drawer = document.getElementById('filter-drawer');
      const toggleBtn = document.getElementById('drawer-toggle-btn');
      if (!drawer) return;
      if (window.innerWidth > 1280) {{
        if (typeof drawer.showPopover === 'function') {{
          try {{ drawer.showPopover(); }} catch (e) {{}}
        }}
        drawer.classList.remove('collapsed');
        if (toggleBtn) toggleBtn.style.display = 'none';
        toggleLegend(true);
      }} else {{
        drawer.classList.add('collapsed');
        if (typeof drawer.hidePopover === 'function') {{
          try {{ drawer.hidePopover(); }} catch (e) {{}}
        }}
        if (toggleBtn) toggleBtn.style.display = 'flex';
        toggleLegend(false);
      }}
    }}

    function toggleFilterDrawer(open) {{
      const drawer = document.getElementById('filter-drawer');
      const toggleBtn = document.getElementById('drawer-toggle-btn');
      if (!drawer) return;
      if (open) {{
        if (typeof drawer.showPopover === 'function') {{
          try {{ drawer.showPopover(); }} catch (e) {{}}
        }}
        drawer.classList.remove('collapsed');
        if (toggleBtn) toggleBtn.style.display = 'none';
      }} else {{
        drawer.classList.add('collapsed');
        if (typeof drawer.hidePopover === 'function') {{
          try {{ drawer.hidePopover(); }} catch (e) {{}}
        }}
        if (toggleBtn) toggleBtn.style.display = 'flex';
      }}
    }}

    // =========================================================================
    // POPULATE REGIONAL FILTERS & BADGE COUNTS
    // =========================================================================
    function initRegionFilters() {{
      const container = document.getElementById('region-pills-container');
      const regionsSet = new Set();
      if (PLANTS_DATA && PLANTS_DATA.features) {{
        for (const f of PLANTS_DATA.features) {{
          const st = f.properties?.state;
          if (st) regionsSet.add(st);
        }}
      }}

      // Standard sorted priority list
      const priority = ['QC', 'ON', 'AB', 'BC', 'MB', 'SK', 'NB', 'NS', 'NL', 'NY', 'MI', 'MN', 'VT', 'ME', 'ID', 'WA', 'OR', 'TX', 'VA', 'OH', 'IA', 'CA', 'AZ'];
      const sorted = Array.from(regionsSet).sort((a, b) => {{
        const ia = priority.indexOf(a);
        const ib = priority.indexOf(b);
        if (ia !== -1 && ib !== -1) return ia - ib;
        if (ia !== -1) return -1;
        if (ib !== -1) return 1;
        return a.localeCompare(b);
      }});

      filterState.regions = new Set(sorted);
      allRegionCodes = sorted.slice();

      container.innerHTML = sorted.map(r => `
        <button type="button" class="region-pill active" aria-pressed="true" id="reg-${{r}}" onclick="toggleRegion('${{r}}', this)">${{r}}</button>
      `).join('');
      updateRegionSummary();
    }}

    function updateRegionSummary() {{
      const el = document.getElementById('region-summary');
      if (!el) return;
      const total = allRegionCodes.length;
      const sel = allRegionCodes.filter(r => filterState.regions.has(r));
      if (sel.length === total && total > 0) {{
        el.textContent = `Selected: All ${{total}} regions`;
      }} else if (sel.length === 0) {{
        el.textContent = 'Selected: 0 regions (none shown)';
      }} else if (sel.length <= 4) {{
        el.textContent = `Selected (${{sel.length}}): ${{sel.join(' · ')}}`;
      }} else {{
        el.textContent = `Selected (${{sel.length}}): ${{sel.slice(0, 3).join(' · ')}} +${{sel.length - 3}} more`;
      }}
    }}

    function filterRegionPills(query) {{
      const q = String(query || '').trim().toUpperCase();
      document.querySelectorAll('#region-pills-container .region-pill').forEach(p => {{
        const code = p.textContent.trim().toUpperCase();
        p.hidden = Boolean(q && !code.includes(q));
      }});
    }}

    function updateBadgeCounts() {{
      const counts = {{ nuclear: 0, hydro: 0, gas: 0, storage: 0, wind: 0, solar: 0, other: 0 }};
      if (PLANTS_DATA && PLANTS_DATA.features) {{
        for (const f of PLANTS_DATA.features) {{
          const fuel = f.properties?.fuel || 'other';
          if (counts[fuel] !== undefined) counts[fuel]++;
          else counts.other++;
        }}
      }}
      for (const [fuel, c] of Object.entries(counts)) {{
        const b = document.getElementById(`badge-${{fuel}}`);
        if (b) {{
          b.textContent = c === 0 ? '0 · none' : c.toLocaleString();
          const chip = b.closest('.fuel-chip');
          if (chip) chip.classList.toggle('fuel-empty', c === 0);
        }}
      }}
    }}

    // =========================================================================
    // COOPERATIVE SCHEDULER & LAYER RENDERING (SUB-50ms INP)
    // =========================================================================
    function yieldToMain() {{
      if ('scheduler' in window && 'yield' in window.scheduler) {{
        return window.scheduler.yield();
      }}
      return new Promise(resolve => {{
        setTimeout(resolve, 0);
      }});
    }}

    let plantRenderToken = 0;

    function renderAllLayers() {{
      renderPlants();
      renderTransmissionLines();
      renderSubstations();
      renderDatacenters();
      renderEnbridge();
      updateDynamicKPIs();
    }}

    function toggleClusterSwitch(el) {{
      filterState.master.clusterPlants = !filterState.master.clusterPlants;
      el.classList.toggle('active', filterState.master.clusterPlants);
      el.setAttribute('aria-pressed', String(filterState.master.clusterPlants));
      el.querySelector('span:last-child').textContent = filterState.master.clusterPlants ? 'ON' : 'OFF';
      renderPlants();
      announceStatus(`Plant clustering ${{filterState.master.clusterPlants ? 'enabled' : 'disabled'}}`);
    }}

    function buildClusterDonutSvg(fuelCounts, count, sizePx) {{
      const entries = Object.entries(fuelCounts).filter(([, v]) => v > 0);
      const r = (sizePx / 2) - 4;
      const circ = 2 * Math.PI * r;
      let offset = 0;
      const segs = [];
      for (const [fuel, cnt] of entries) {{
        const dash = (cnt / count) * circ;
        const col = getFuelColor(fuel);
        segs.push(
          `<circle cx="${{sizePx / 2}}" cy="${{sizePx / 2}}" r="${{r}}" fill="none" stroke="${{col}}" stroke-width="4.5" stroke-dasharray="${{dash.toFixed(2)}} ${{circ.toFixed(2)}}" stroke-dashoffset="-${{offset.toFixed(2)}}" transform="rotate(-90 ${{sizePx / 2}} ${{sizePx / 2}})" />`
        );
        offset += dash;
      }}
      const label = count >= 1000 ? `${{(count / 1000).toFixed(1)}}k` : String(count);
      return `<div class="plant-cluster-wrap">` +
        `<svg width="${{sizePx}}" height="${{sizePx}}" viewBox="0 0 ${{sizePx}} ${{sizePx}}" aria-hidden="true">` +
        `<circle cx="${{sizePx / 2}}" cy="${{sizePx / 2}}" r="${{r - 2}}" fill="rgba(11, 19, 37, 0.92)" />` +
        segs.join('') +
        `<text x="${{sizePx / 2}}" y="${{sizePx / 2}}" text-anchor="middle" dominant-baseline="central" fill="#ffffff" font-size="${{sizePx >= 42 ? 12.5 : 11}}" font-weight="800">${{label}}</text>` +
        `</svg></div>`;
    }}

    function bindPlantPopup(f, layer) {{
      const p = f.properties || {{}};
      const color = getFuelColor(p.fuel);
      layer.bindPopup(`
        <div style="font-family: inherit;">
          <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
            <span style="font-size:14px;">⚡</span>
            <strong style="font-size:13px; color:#fff;">${{p.name}}</strong>
          </div>
          <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
            <span style="color:#94a3b8;">Fuel Tech:</span>
            <span style="color:${{color}}; font-weight:700; text-transform:uppercase;">${{p.fuel}}</span>
            <span style="color:#94a3b8;">Capacity:</span>
            <span style="color:#38bdf8; font-weight:700;">${{p.capacity_mw ? p.capacity_mw.toLocaleString() + ' MW' : 'N/A'}}</span>
            <span style="color:#94a3b8;">Operator:</span>
            <span style="color:#f1f5f9; font-weight:600;">${{p.operator || 'Independent'}}</span>
            <span style="color:#94a3b8;">Jurisdiction:</span>
            <span>${{p.state ? p.state + ', ' : ''}}${{p.country || 'Canada'}}</span>
            <span style="color:#10b981; font-weight:700;">● ${{p.status || 'Operating'}}</span>
          </div>
        </div>
      `);
    }}

    async function renderPlants() {{
      layers.plants.clearLayers();
      if (!filterState.master.plants || !PLANTS_DATA || !PLANTS_DATA.features) return;

      const currentToken = ++plantRenderToken;

      const filtered = PLANTS_DATA.features.filter(f => {{
        const p = f.properties || {{}};
        if (!filterState.fuels[p.fuel]) return false;
        if ((p.capacity_mw || 0) < filterState.minMW) return false;
        if (filterState.country !== 'ALL' && p.country !== filterState.country) return false;
        if (filterState.status !== 'ALL' && p.status !== filterState.status) return false;
        if (!filterState.regions.has(p.state)) return false;
        return true;
      }}).sort((a, b) => (b.properties?.capacity_mw || 0) - (a.properties?.capacity_mw || 0));

      if (filterState.master.clusterPlants && map && map.getZoom() < 7) {{
        const CELL = 64;
        const bins = new Map();
        for (const f of filtered) {{
          const coords = f.geometry && f.geometry.coordinates;
          if (!coords) continue;
          const pt = map.latLngToLayerPoint([coords[1], coords[0]]);
          const key = `${{Math.floor(pt.x / CELL)}}:${{Math.floor(pt.y / CELL)}}`;
          if (!bins.has(key)) bins.set(key, []);
          bins.get(key).push(f);
        }}

        for (const items of bins.values()) {{
          if (currentToken !== plantRenderToken) return;
          if (items.length === 1) {{
            const f = items[0];
            const p = f.properties || {{}};
            const c = f.geometry.coordinates;
            const radius = Math.max(3.5, Math.min(11.5, Math.sqrt(p.capacity_mw || 0) * 0.30));
            const baseSt = {{
              radius: radius,
              fillColor: getFuelColor(p.fuel),
              color: 'rgba(255, 255, 255, 0.65)',
              weight: 0.9,
              opacity: 0.85,
              fillOpacity: 0.72
            }};
            const mk = L.circleMarker([c[1], c[0]], baseSt);
            mk._baseStyle = baseSt;
            bindPlantPopup(f, mk);
            mk.addTo(layers.plants);
          }} else {{
            let sumLat = 0, sumLng = 0, totalMw = 0;
            const fuelCounts = {{}};
            const bounds = L.latLngBounds();
            for (const f of items) {{
              const c = f.geometry.coordinates;
              const p = f.properties || {{}};
              sumLat += c[1];
              sumLng += c[0];
              totalMw += (p.capacity_mw || 0);
              const fk = p.fuel || 'other';
              fuelCounts[fk] = (fuelCounts[fk] || 0) + 1;
              bounds.extend([c[1], c[0]]);
            }}
            const n = items.length;
            const sz = n >= 40 ? 46 : (n >= 10 ? 40 : 34);
            const icon = L.divIcon({{
              className: 'plant-cluster-icon',
              html: buildClusterDonutSvg(fuelCounts, n, sz),
              iconSize: [sz, sz],
              iconAnchor: [sz / 2, sz / 2]
            }});
            const gwText = totalMw >= 1000 ? `${{(totalMw / 1000).toFixed(1)}} GW` : `${{Math.round(totalMw).toLocaleString()}} MW`;
            const mk = L.marker([sumLat / n, sumLng / n], {{
              icon: icon,
              alt: `Cluster of ${{n}} power plants totaling ${{gwText}}`
            }});
            mk.bindTooltip(`${{n}} plants • ${{gwText}} — Click to zoom`, {{ direction: 'top', offset: [0, -14] }});
            mk.on('click', () => {{
              if (map) {{
                const dur = animSec(0.8);
                map.fitBounds(bounds, {{ padding: [55, 55], maxZoom: 9, animate: dur > 0, duration: dur }});
                announceStatus(`Zoomed into cluster of ${{n}} power plants`);
              }}
            }});
            mk.addTo(layers.plants);
          }}
        }}
        if (activeSpotlight) applyCorridorSpotlight(activeSpotlight);
        return;
      }}

      const BATCH_SIZE = 350;
      for (let i = 0; i < filtered.length; i += BATCH_SIZE) {{
        if (currentToken !== plantRenderToken) return;
        const chunk = filtered.slice(i, i + BATCH_SIZE);

        L.geoJSON({{ type: 'FeatureCollection', features: chunk }}, {{
          pointToLayer: function(f, latlng) {{
            const p = f.properties || {{}};
            const mw = p.capacity_mw || 0;
            const color = getFuelColor(p.fuel);
            const radius = Math.max(3.5, Math.min(11.5, Math.sqrt(mw) * 0.30));
            const baseSt = {{
              radius: radius,
              fillColor: color,
              color: 'rgba(255, 255, 255, 0.65)',
              weight: 0.9,
              opacity: 0.85,
              fillOpacity: 0.72
            }};
            const marker = L.circleMarker(latlng, baseSt);
            marker._baseStyle = baseSt;
            f.markerRef = marker;
            return marker;
          }},
          onEachFeature: function(f, layer) {{
            bindPlantPopup(f, layer);
          }}
        }}).addTo(layers.plants);

        if (i + BATCH_SIZE < filtered.length) {{
          await yieldToMain();
        }}
      }}
      if (activeSpotlight) applyCorridorSpotlight(activeSpotlight);
    }}

    function renderTransmissionLines() {{
      layers.lines.clearLayers();
      if (!filterState.master.lines || !LINES_DATA || !LINES_DATA.features) return;

      const filtered = LINES_DATA.features.filter(f => {{
        const p = f.properties || {{}};
        if (p.is_hvdc) {{
          if (!filterState.voltages.hvdc) return false;
        }} else {{
          let vc = String(p.volt_class || '230');
          if (vc === '765') vc = '735';
          if (vc === '400') vc = '345';
          if (vc === '138') vc = '115';
          if (!filterState.voltages[vc]) return false;
        }}
        return true;
      }});

      L.geoJSON({{ type: 'FeatureCollection', features: filtered }}, {{
        style: function(f) {{
          const p = f.properties || {{}};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          return {{
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray,
            lineCap: 'round',
            lineJoin: 'round'
          }};
        }},
        onEachFeature: function(f, layer) {{
          const p = f.properties || {{}};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          layer._baseStyle = {{
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray
          }};
          layer.bindPopup(`
            <div style="font-family: inherit;">
              <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                <span style="font-size:14px;">⚡</span>
                <strong style="font-size:13px; color:#fff;">${{p.name}}</strong>
              </div>
              <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
                <span style="color:#94a3b8;">Voltage:</span><span style="color:#38bdf8; font-weight:700;">${{p.voltage_kv}} kV</span>
                <span style="color:#94a3b8;">Type:</span><span style="color:#f1f5f9; font-weight:600;">${{p.type || 'Bulk Transmission'}}</span>
                ${{p.capacity_mw ? `<span style="color:#94a3b8;">Capacity:</span><span style="color:#10b981; font-weight:700;">${{p.capacity_mw.toLocaleString()}} MW</span>` : ''}}
                <span style="color:#94a3b8;">Operator:</span><span style="color:#cbd5e1;">${{p.operator || 'Regional ISO'}}</span>
                <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${{p.status || 'Operating'}}</span>
              </div>
              ${{p.description ? `<p style="margin-top:8px; font-size:11px; color:#cbd5e1; line-height:1.35; border-top:1px solid rgba(255,255,255,0.08); padding-top:6px;">${{p.description}}</p>` : ''}}
            </div>
          `);
        }}
      }}).addTo(layers.lines);
    }}

    function renderSubstations() {{
      layers.substations.clearLayers();
      if (!filterState.master.substations || !SUBSTATIONS_DATA || !SUBSTATIONS_DATA.features) return;

      const filtered = SUBSTATIONS_DATA.features.filter(f => {{
        const p = f.properties || {{}};
        let vc = String(p.volt_class || '230');
        if (vc === '765') vc = '735';
        if (vc === '400') vc = '345';
        if (vc === '138') vc = '115';
        if (filterState.voltages[vc] === false) return false;
        if (filterState.country !== 'ALL' && p.country && p.country !== filterState.country) return false;
        return true;
      }});

      L.geoJSON({{ type: 'FeatureCollection', features: filtered }}, {{
        pointToLayer: function(f, latlng) {{
          const p = f.properties || {{}};
          const col = getVoltageStyle(parseInt(p.voltage_kv || 230), false).color;

          const icon = L.divIcon({{
            className: 'custom-sub-icon',
            html: `<div class="sub-diamond-wrap" title="${{p.name}} (${{p.voltage_kv}} kV)"><div class="sub-diamond-shape" style="background:${{col}}; box-shadow:0 0 8px ${{col}};"></div></div>`,
            iconSize: [24, 24],
            iconAnchor: [12, 12]
          }});

          return L.marker(latlng, {{ icon: icon }});
        }},
        onEachFeature: function(f, layer) {{
          const p = f.properties || {{}};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          layer._baseStyle = {{
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray
          }};
          layer.bindPopup(`
            <div style="font-family: inherit;">
              <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                <span style="font-size:14px;">🔌</span>
                <strong style="font-size:13px; color:#fff;">${{p.name}}</strong>
              </div>
              <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
                <span style="color:#94a3b8;">Voltage Class:</span><span style="color:#38bdf8; font-weight:700;">${{p.voltage_kv}} kV</span>
                <span style="color:#94a3b8;">Operator:</span><span style="color:#f1f5f9; font-weight:600;">${{p.operator || 'Regional Transmission'}}</span>
                <span style="color:#94a3b8;">Facility Type:</span><span style="color:#cbd5e1;">${{p.type || 'Bulk Substation'}}</span>
                <span style="color:#94a3b8;">Circuits / Bus:</span><span style="color:#cbd5e1;">${{p.circuits || 'Bulk Intertie'}}</span>
                <span style="color:#94a3b8;">Jurisdiction:</span><span>${{p.state ? p.state + ', ' : ''}}${{p.country || 'Canada'}}</span>
                <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${{p.status || 'Operational'}}</span>
              </div>
            </div>
          `);
        }}
      }}).addTo(layers.substations);
    }}

    function renderDatacenters() {{
      layers.datacenters.clearLayers();
      if (!filterState.master.datacenters || !DATACENTERS_DATA || !DATACENTERS_DATA.features) return;

      const filtered = DATACENTERS_DATA.features.filter(f => {{
        const p = f.properties || {{}};
        if (filterState.country !== 'ALL' && p.country && p.country !== filterState.country) return false;
        return true;
      }});

      L.geoJSON({{ type: 'FeatureCollection', features: filtered }}, {{
        pointToLayer: function(f, latlng) {{
          const p = f.properties || {{}};
          const mw = p.capacity_mw || 0;
          const icon = L.divIcon({{
            className: 'custom-dc-icon',
            html: `<div class="dc-node-box" title="${{p.name}} (${{mw}} MW)">🖥️</div>`,
            iconSize: [26, 26],
            iconAnchor: [13, 13]
          }});
          return L.marker(latlng, {{ icon: icon }});
        }},
        onEachFeature: function(f, layer) {{
          const p = f.properties || {{}};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          layer._baseStyle = {{
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray
          }};
          layer.bindPopup(`
            <div style="font-family: inherit;">
              <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                <span style="font-size:14px;">🖥️</span>
                <strong style="font-size:13px; color:#fff;">${{p.name}}</strong>
              </div>
              <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
                <span style="color:#94a3b8;">Operator:</span><span style="color:#c084fc; font-weight:700;">${{p.operator}}</span>
                <span style="color:#94a3b8;">Power Demand:</span><span style="color:#38bdf8; font-weight:700;">${{p.capacity_mw ? p.capacity_mw + ' MW' : 'High Density / Hyperscale'}}</span>
                <span style="color:#94a3b8;">Metro Hub:</span><span style="color:#f1f5f9;">${{p.metro || p.state}}</span>
                <span style="color:#94a3b8;">Type:</span><span style="color:#cbd5e1;">${{p.type || 'Cloud & AI Data Center'}}</span>
                <span style="color:#94a3b8;">Jurisdiction:</span><span>${{p.state ? p.state + ', ' : ''}}${{p.country || 'US'}}</span>
                <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${{p.status || 'Operational'}}</span>
              </div>
            </div>
          `);
        }}
      }}).addTo(layers.datacenters);
    }}

    function renderEnbridge() {{
      layers.enbridgeLines.clearLayers();
      layers.enbridgeHubs.clearLayers();
      if (!ENBRIDGE_DATA || !ENBRIDGE_DATA.features) return;

      if (filterState.master.enbridge) {{
        const lines = ENBRIDGE_DATA.features.filter(f => f.geometry.type !== 'Point');
        L.geoJSON({{ type: 'FeatureCollection', features: lines }}, {{
          style: function(f) {{
            const p = f.properties || {{}};
            return {{
              color: '#10b981',
              weight: p.stroke_width || 3.6,
              opacity: 0.9,
              dashArray: '10, 6',
              lineCap: 'round',
              lineJoin: 'round'
            }};
          }},
          onEachFeature: function(f, layer) {{
            const p = f.properties || {{}};
            layer._baseStyle = {{
              color: '#10b981',
              weight: p.stroke_width || 3.6,
              opacity: 0.9,
              dashArray: '10, 6'
            }};
            layer.bindPopup(`
              <div style="font-family: inherit;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                  <span style="font-size:14px;">🛢️</span>
                  <strong style="font-size:13px; color:#fff;">${{p.name}}</strong>
                </div>
                <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
                  <span style="color:#94a3b8;">System:</span><span style="color:#f1f5f9; font-weight:600;">${{p.system || 'Enbridge Core'}}</span>
                  <span style="color:#94a3b8;">Type:</span><span style="color:#fde047; font-weight:600;">${{p.type || p.commodity || 'Pipeline'}}</span>
                  <span style="color:#94a3b8;">Capacity:</span><span style="color:#38bdf8; font-weight:700;">${{p.capacity || 'Strategic Flow'}}</span>
                  <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● Operational</span>
                </div>
                ${{p.description ? `<p style="margin-top:8px; font-size:11px; color:#cbd5e1; line-height:1.35; border-top:1px solid rgba(255,255,255,0.08); padding-top:6px;">${{p.description}}</p>` : ''}}
              </div>
            `);
          }}
        }}).addTo(layers.enbridgeLines);

        const hubs = ENBRIDGE_DATA.features.filter(f => f.geometry.type === 'Point');
        L.geoJSON({{ type: 'FeatureCollection', features: hubs }}, {{
          pointToLayer: function(f, latlng) {{
            const p = f.properties || {{}};
            const baseSt = {{
              radius: p.marker_size === 'large' ? 8 : 6,
              fillColor: '#34d399',
              color: '#ffffff',
              weight: 1.5,
              opacity: 0.95,
              fillOpacity: 0.85
            }};
            const mk = L.circleMarker(latlng, baseSt);
            mk._baseStyle = baseSt;
            return mk;
          }},
          onEachFeature: function(f, layer) {{
            const p = f.properties || {{}};
            layer._baseStyle = {{
              color: '#10b981',
              weight: p.stroke_width || 3.6,
              opacity: 0.9,
              dashArray: '10, 6'
            }};
            layer.bindPopup(`
              <div style="font-family: inherit;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                  <span style="font-size:14px;">🏢</span>
                  <strong style="font-size:13px; color:#fff;">${{p.name}}</strong>
                </div>
                <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
                  <span style="color:#94a3b8;">Facility:</span><span style="color:#f1f5f9; font-weight:600;">${{p.facility || 'Strategic Terminal'}}</span>
                  <span style="color:#94a3b8;">Type:</span><span style="color:#fde047; font-weight:600;">${{p.type}}</span>
                  ${{p.capacity ? `<span style="color:#94a3b8;">Capacity:</span><span style="color:#38bdf8; font-weight:700;">${{p.capacity}}</span>` : ''}}
                  <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● Operational</span>
                </div>
              </div>
            `);
          }}
        }}).addTo(layers.enbridgeHubs);
      }}
    }}

    function toggleLiveHifldSwitch(el) {{
      filterState.master.liveHifld = !filterState.master.liveHifld;
      el.classList.toggle('active', filterState.master.liveHifld);
      el.setAttribute('aria-pressed', String(filterState.master.liveHifld));
      el.querySelector('span:last-child').textContent = filterState.master.liveHifld ? 'ON' : 'OFF';
      toggleLiveHifld(filterState.master.liveHifld);
      announceStatus(`Live ArcGIS Grid ${{filterState.master.liveHifld ? 'enabled' : 'disabled'}}`);
    }}

    function toggleLiveHifld(active) {{
      if (!map) return;
      if (active) {{
        if (!liveHifldLayer) {{
          if (typeof L.esri !== 'undefined' && L.esri.featureLayer) {{
            liveHifldLayer = L.esri.featureLayer({{
              url: 'https://services1.arcgis.com/Hp6G80Pky0om7QvQ/arcgis/rest/services/Electric_Power_Transmission_Lines/FeatureServer/0',
              minZoom: 8,
              style: function(f) {{
                const st = getVoltageStyle(parseInt(f.properties?.VOLTAGE || 0), false);
                return {{ color: st.color, weight: Math.max(2.0, st.weight - 0.8), opacity: 0.82 }};
              }}
            }});
            liveHifldLayer.bindPopup(function(layer) {{
              const p = layer.feature.properties || {{}};
              return `
                <div style="font-family: inherit;">
                  <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                    <span style="font-size:14px;">⚡</span>
                    <strong style="font-size:13px; color:#fff;">${{p.OWNER || 'Transmission Operator'}}: ${{p.SUB_1 || 'Bus 1'}} ➔ ${{p.SUB_2 || 'Bus 2'}}</strong>
                  </div>
                  <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
                    <span style="color:#94a3b8;">Voltage:</span><span style="color:#38bdf8; font-weight:700;">${{p.VOLTAGE || 'N/A'}} kV</span>
                    <span style="color:#94a3b8;">Type:</span><span style="color:#f1f5f9;">${{p.TYPE || 'AC Transmission'}}</span>
                    <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${{p.STATUS || 'In Service'}}</span>
                    <span style="color:#94a3b8;">Source:</span><span style="color:#a855f7;">HIFLD Live FeatureServer</span>
                  </div>
                </div>
              `;
            }});
          }}
        }}
        if (liveHifldLayer && !map.hasLayer(liveHifldLayer)) {{
          liveHifldLayer.addTo(map);
        }}
      }} else {{
        if (liveHifldLayer && map.hasLayer(liveHifldLayer)) {{
          map.removeLayer(liveHifldLayer);
        }}
      }}
    }}

    function updateDynamicKPIs() {{
      let visiblePlants = 0;
      let totalMW = 0;

      if (filterState.master.plants && PLANTS_DATA && PLANTS_DATA.features) {{
        for (const f of PLANTS_DATA.features) {{
          const p = f.properties || {{}};
          if (!filterState.fuels[p.fuel]) continue;
          if ((p.capacity_mw || 0) < filterState.minMW) continue;
          if (filterState.country !== 'ALL' && p.country !== filterState.country) continue;
          if (filterState.status !== 'ALL' && p.status !== filterState.status) continue;
          if (!filterState.regions.has(p.state)) continue;

          visiblePlants++;
          totalMW += (p.capacity_mw || 0);
        }}
      }}

      document.getElementById('kpi-plants').textContent = visiblePlants.toLocaleString();
      if (totalMW >= 1000) {{
        document.getElementById('kpi-mw').textContent = `${{(totalMW / 1000).toFixed(1)}} GW`;
      }} else {{
        document.getElementById('kpi-mw').textContent = `${{Math.round(totalMW).toLocaleString()}} MW`;
      }}

      let activeLines = 0;
      if (filterState.master.lines && LINES_DATA && LINES_DATA.features) {{
        activeLines = LINES_DATA.features.filter(f => {{
          const p = f.properties || {{}};
          if (p.is_hvdc) return !!filterState.voltages.hvdc;
          let vc = String(p.volt_class || '230');
          if (vc === '765') vc = '735';
          if (vc === '400') vc = '345';
          if (vc === '138') vc = '115';
          return !!filterState.voltages[vc];
        }}).length;
      }}
      document.getElementById('kpi-lines').textContent = `${{activeLines}}`;

      let activeSubs = 0;
      if (filterState.master.substations && SUBSTATIONS_DATA && SUBSTATIONS_DATA.features) {{
        activeSubs = SUBSTATIONS_DATA.features.filter(f => {{
          const p = f.properties || {{}};
          let vc = String(p.volt_class || '230');
          if (vc === '765') vc = '735';
          if (vc === '400') vc = '345';
          if (vc === '138') vc = '115';
          if (filterState.voltages[vc] === false) return false;
          if (filterState.country !== 'ALL' && p.country && p.country !== filterState.country) return false;
          return true;
        }}).length;
      }}
      document.getElementById('kpi-subs').textContent = `${{activeSubs}}`;

      let activeDcs = 0;
      if (filterState.master.datacenters && DATACENTERS_DATA && DATACENTERS_DATA.features) {{
        activeDcs = DATACENTERS_DATA.features.filter(f => {{
          const p = f.properties || {{}};
          if (filterState.country !== 'ALL' && p.country && p.country !== filterState.country) return false;
          return true;
        }}).length;
      }}
      document.getElementById('kpi-dcs').textContent = `${{activeDcs}}`;

      let activeEnb = 0;
      if (ENBRIDGE_DATA && ENBRIDGE_DATA.features) {{
        if (filterState.master.enbridge) activeEnb = ENBRIDGE_DATA.features.length;
      }}
      document.getElementById('kpi-enb').textContent = `${{activeEnb}}`;
    }}

    // =========================================================================
    // FILTER CONTROLLER ACTIONS
    // =========================================================================
    function toggleMasterLayer(layerKey, el) {{
      filterState.master[layerKey] = !filterState.master[layerKey];
      el.classList.toggle('active', filterState.master[layerKey]);
      el.setAttribute('aria-pressed', String(filterState.master[layerKey]));
      el.querySelector('span:last-child').textContent = filterState.master[layerKey] ? 'ON' : 'OFF';
      renderAllLayers();
      announceStatus(`Layer ${{layerKey}} ${{filterState.master[layerKey] ? 'shown' : 'hidden'}}`);
    }}

    function toggleFuel(fuelKey, el) {{
      filterState.fuels[fuelKey] = !filterState.fuels[fuelKey];
      el.classList.toggle('active', filterState.fuels[fuelKey]);
      el.setAttribute('aria-pressed', String(filterState.fuels[fuelKey]));
      renderPlants();
      updateDynamicKPIs();
      announceStatus(`Fuel filter ${{fuelKey}} ${{filterState.fuels[fuelKey] ? 'enabled' : 'disabled'}}`);
    }}

    function setAllFuels(enable) {{
      for (const k of Object.keys(filterState.fuels)) {{
        filterState.fuels[k] = enable;
      }}
      document.querySelectorAll('.fuel-chip').forEach(c => {{
        c.classList.toggle('active', enable);
        c.setAttribute('aria-pressed', String(enable));
      }});
      renderPlants();
      updateDynamicKPIs();
      announceStatus(enable ? 'All fuels enabled' : 'All fuels cleared');
    }}

    let mwRafId = null;
    function handleMWSlider(val) {{
      filterState.minMW = parseInt(val, 10);
      document.getElementById('mw-slider-val').textContent = val == 0 ? '≥ 0 MW (All)' : `≥ ${{parseInt(val).toLocaleString()}} MW`;
      document.querySelectorAll('.mw-preset-btn').forEach(b => {{
        b.classList.remove('active');
        b.setAttribute('aria-pressed', 'false');
      }});
      if (mwRafId) cancelAnimationFrame(mwRafId);
      mwRafId = requestAnimationFrame(() => {{
        renderPlants();
        updateDynamicKPIs();
        mwRafId = null;
      }});
    }}

    function setMWPreset(val, btn) {{
      filterState.minMW = val;
      document.getElementById('mw-slider').value = val;
      document.getElementById('mw-slider-val').textContent = val == 0 ? '≥ 0 MW (All)' : `≥ ${{val.toLocaleString()}} MW`;
      document.querySelectorAll('.mw-preset-btn').forEach(b => {{
        b.classList.remove('active');
        b.setAttribute('aria-pressed', 'false');
      }});
      if (btn) {{
        btn.classList.add('active');
        btn.setAttribute('aria-pressed', 'true');
      }}
      renderPlants();
      updateDynamicKPIs();
      announceStatus(`Minimum capacity set to ${{val}} MW`);
    }}

    function toggleVoltage(voltClass, el) {{
      filterState.voltages[voltClass] = !filterState.voltages[voltClass];
      el.classList.toggle('active', filterState.voltages[voltClass]);
      el.setAttribute('aria-pressed', String(filterState.voltages[voltClass]));
      renderTransmissionLines();
      renderSubstations();
      updateDynamicKPIs();
    }}

    function setAllVoltages(enable) {{
      for (const k of Object.keys(filterState.voltages)) {{
        filterState.voltages[k] = enable;
      }}
      document.querySelectorAll('.volt-pill').forEach(el => {{
        el.classList.toggle('active', enable);
        el.setAttribute('aria-pressed', String(enable));
      }});
      renderTransmissionLines();
      renderSubstations();
      updateDynamicKPIs();
    }}

    function setCountryFilter(country) {{
      filterState.country = country;
      const states = [['btn-country-all', country === 'ALL'], ['btn-country-ca', country === 'Canada'], ['btn-country-us', country === 'US']];
      for (const [id, act] of states) {{
        const el = document.getElementById(id);
        if (el) {{
          el.classList.toggle('active', act);
          el.setAttribute('aria-pressed', String(act));
        }}
      }}
      renderPlants();
      renderSubstations();
      renderDatacenters();
      updateDynamicKPIs();
      announceStatus(`Jurisdiction filter set to ${{country}}`);
    }}

    function setStatusFilter(status) {{
      filterState.status = status;
      const states = [['btn-status-all', status === 'ALL'], ['btn-status-op', status === 'operating'], ['btn-status-plan', status === 'planned']];
      for (const [id, act] of states) {{
        const el = document.getElementById(id);
        if (el) {{
          el.classList.toggle('active', act);
          el.setAttribute('aria-pressed', String(act));
        }}
      }}
      renderPlants();
      updateDynamicKPIs();
      announceStatus(`Operating status filter set to ${{status}}`);
    }}

    function toggleRegion(regionCode, el) {{
      if (filterState.regions.has(regionCode)) {{
        filterState.regions.delete(regionCode);
        el.classList.remove('active');
        el.setAttribute('aria-pressed', 'false');
      }} else {{
        filterState.regions.add(regionCode);
        el.classList.add('active');
        el.setAttribute('aria-pressed', 'true');
      }}
      renderPlants();
      updateDynamicKPIs();
      updateRegionSummary();
    }}

    function setAllRegions(enable) {{
      document.querySelectorAll('#region-pills-container .region-pill').forEach(p => {{
        const r = p.textContent.trim();
        if (enable) {{
          filterState.regions.add(r);
          p.classList.add('active');
          p.setAttribute('aria-pressed', 'true');
        }} else {{
          filterState.regions.delete(r);
          p.classList.remove('active');
          p.setAttribute('aria-pressed', 'false');
        }}
      }});
      renderPlants();
      updateDynamicKPIs();
      updateRegionSummary();
    }}

    function resetAllFilters() {{
      filterState.master = {{ plants: true, lines: true, substations: true, datacenters: true, enbridge: true, liveHifld: false, clusterPlants: true }};
      filterState.fuels = {{ nuclear: true, hydro: true, gas: true, storage: true, wind: true, solar: true, other: true }};
      filterState.minMW = 0;
      filterState.voltages = {{ '735': true, '500': true, '345': true, '230': true, '115': true, 'hvdc': true }};
      filterState.country = 'ALL';
      filterState.status = 'ALL';

      document.querySelectorAll('.infra-toggle').forEach(el => {{
        const on = el.id !== 'sw-live-hifld';
        el.classList.toggle('active', on);
        el.setAttribute('aria-pressed', String(on));
        el.querySelector('span:last-child').textContent = on ? 'ON' : 'OFF';
        if (el.id === 'sw-live-hifld' && !on) toggleLiveHifld(false);
      }});
      document.querySelectorAll('.fuel-chip').forEach(el => {{
        el.classList.add('active');
        el.setAttribute('aria-pressed', 'true');
      }});
      const ds = document.getElementById('drawer-search');
      if (ds) ds.value = '';
      const rs = document.getElementById('region-search');
      if (rs) rs.value = '';
      filterRegionPills('');
      const dsr = document.getElementById('drawer-search-results');
      if (dsr) {{ dsr.style.display = 'none'; dsr.innerHTML = ''; }}
      document.getElementById('mw-slider').value = 0;
      document.getElementById('mw-slider-val').textContent = '≥ 0 MW (All)';
      document.querySelectorAll('.mw-preset-btn').forEach((b, idx) => {{
        b.classList.toggle('active', idx === 0);
        b.setAttribute('aria-pressed', String(idx === 0));
      }});
      document.querySelectorAll('.volt-pill').forEach(el => {{
        el.classList.add('active');
        el.setAttribute('aria-pressed', 'true');
      }});
      setCountryFilter('ALL');
      setStatusFilter('ALL');
      setAllRegions(true);
      clearCorridorSpotlight();
      renderAllLayers();
    }}

    function _walkGroup(group, fn) {{
      if (!group || typeof group.eachLayer !== 'function') return;
      group.eachLayer(layer => {{
        if (typeof layer.eachLayer === 'function') layer.eachLayer(fn);
        else fn(layer);
      }});
    }}

    function _layerInBox(layer, box) {{
      if (typeof layer.getLatLng === 'function') return box.contains(layer.getLatLng());
      if (typeof layer.getBounds === 'function') return box.intersects(layer.getBounds());
      return false;
    }}

    function applyCorridorSpotlight(key) {{
      if (!map || !key || key === 'macro') {{
        clearCorridorSpotlight();
        return;
      }}
      const cfg = CORRIDOR_SPOTLIGHTS[key];
      if (!cfg) return;
      activeSpotlight = key;
      const isEnb = cfg.mode === 'enbridge';
      const box = cfg.bounds ? L.latLngBounds(cfg.bounds) : null;

      _walkGroup(layers.enbridgeLines, l => {{
        const st = l._baseStyle || {{ opacity: 0.9, weight: 3.6 }};
        if (l.setStyle) l.setStyle({{ opacity: isEnb ? 1 : 0.14, weight: isEnb ? st.weight + 1.4 : st.weight }});
      }});
      _walkGroup(layers.enbridgeHubs, l => {{
        const st = l._baseStyle || {{ opacity: 0.95, fillOpacity: 0.85 }};
        if (l.setStyle) l.setStyle({{ opacity: isEnb ? 1 : 0.14, fillOpacity: isEnb ? 0.95 : 0.14 }});
      }});
      _walkGroup(layers.lines, l => {{
        const st = l._baseStyle || {{ opacity: 0.88, weight: 3.2 }};
        const hit = !isEnb && box && _layerInBox(l, box);
        if (l.setStyle) l.setStyle({{ opacity: hit ? 1 : 0.12, weight: hit ? st.weight + 1.0 : st.weight }});
      }});
      _walkGroup(layers.plants, l => {{
        const hit = !isEnb && box && _layerInBox(l, box);
        if (l.setStyle) {{
          l.setStyle({{ opacity: hit ? 0.95 : 0.14, fillOpacity: hit ? 0.85 : 0.12 }});
        }} else if (l.setOpacity) {{
          l.setOpacity(hit ? 1 : 0.18);
        }}
      }});
      _walkGroup(layers.substations, l => {{
        const hit = !isEnb && box && _layerInBox(l, box);
        if (l.setOpacity) l.setOpacity(hit ? 1 : 0.18);
      }});
      _walkGroup(layers.datacenters, l => {{
        const hit = !isEnb && box && _layerInBox(l, box);
        if (l.setOpacity) l.setOpacity(hit ? 1 : 0.18);
      }});
    }}

    function clearCorridorSpotlight() {{
      if (!activeSpotlight && !map) return;
      activeSpotlight = null;
      _walkGroup(layers.enbridgeLines, l => {{
        const st = l._baseStyle || {{ opacity: 0.9, weight: 3.6 }};
        if (l.setStyle) l.setStyle({{ opacity: st.opacity, weight: st.weight }});
      }});
      _walkGroup(layers.enbridgeHubs, l => {{
        const st = l._baseStyle || {{ opacity: 0.95, fillOpacity: 0.85 }};
        if (l.setStyle) l.setStyle({{ opacity: st.opacity, fillOpacity: st.fillOpacity }});
      }});
      _walkGroup(layers.lines, l => {{
        const st = l._baseStyle || {{ opacity: 0.88, weight: 3.2 }};
        if (l.setStyle) l.setStyle({{ opacity: st.opacity, weight: st.weight }});
      }});
      _walkGroup(layers.plants, l => {{
        if (l.setStyle) {{
          const st = l._baseStyle || {{ opacity: 0.85, fillOpacity: 0.72 }};
          l.setStyle({{ opacity: st.opacity, fillOpacity: st.fillOpacity }});
        }} else if (l.setOpacity) {{
          l.setOpacity(1);
        }}
      }});
      _walkGroup(layers.substations, l => {{
        if (l.setOpacity) l.setOpacity(1);
      }});
      _walkGroup(layers.datacenters, l => {{
        if (l.setOpacity) l.setOpacity(1);
      }});
    }}

    function resetViewAndFilters() {{
      resetAllFilters();
      document.querySelectorAll('.pierre-pill').forEach(b => b.classList.remove('active'));
      const macroPill = document.getElementById('pill-macro');
      if (macroPill) macroPill.classList.add('active');
      if (map) {{
        const dur = animSec(1.1);
        map.flyTo([CORRIDOR_PRESETS.macro.lat, CORRIDOR_PRESETS.macro.lng], CORRIDOR_PRESETS.macro.zoom, {{
          animate: dur > 0,
          duration: dur
        }});
      }}
      announceStatus('All filters and map view reset to default North American macro view');
    }}

    // =========================================================================
    // SEARCH ENGINE (Plants, Substations, Datacenters, Lines, Pipelines)
    // =========================================================================
    function handleSearch(query) {{
      const panel = document.getElementById('drawer-search-results');
      const q = query.trim().toLowerCase();
      if (!q || q.length < 2) {{
        panel.style.display = 'none';
        panel.innerHTML = '';
        return;
      }}

      const matches = [];

      // 1. Search Plants
      if (PLANTS_DATA && PLANTS_DATA.features) {{
        for (const f of PLANTS_DATA.features) {{
          const p = f.properties || {{}};
          const name = (p.name || '').toLowerCase();
          const op = (p.operator || '').toLowerCase();
          if (name.includes(q) || op.includes(q)) {{
            matches.push({{
              name: p.name,
              detail: `${{p.capacity_mw ? p.capacity_mw + ' MW' : ''}} • ${{p.fuel}} • ${{p.operator || p.state}}`,
              latlng: [f.geometry.coordinates[1], f.geometry.coordinates[0]]
            }});
            if (matches.length >= 7) break;
          }}
        }}
      }}

      // 2. Search Substations
      if (matches.length < 7 && SUBSTATIONS_DATA && SUBSTATIONS_DATA.features) {{
        for (const f of SUBSTATIONS_DATA.features) {{
          const p = f.properties || {{}};
          if ((p.name || '').toLowerCase().includes(q) || (p.operator || '').toLowerCase().includes(q)) {{
            matches.push({{
              name: p.name,
              detail: `🔌 Substation • ${{p.voltage_kv}} kV • ${{p.operator || p.state}}`,
              latlng: [f.geometry.coordinates[1], f.geometry.coordinates[0]]
            }});
            if (matches.length >= 7) break;
          }}
        }}
      }}

      // 3. Search Datacenters
      if (matches.length < 7 && DATACENTERS_DATA && DATACENTERS_DATA.features) {{
        for (const f of DATACENTERS_DATA.features) {{
          const p = f.properties || {{}};
          if ((p.name || '').toLowerCase().includes(q) || (p.operator || '').toLowerCase().includes(q)) {{
            matches.push({{
              name: p.name,
              detail: `🖥️ Datacenter • ${{p.operator}} • ${{p.capacity_mw}} MW`,
              latlng: [f.geometry.coordinates[1], f.geometry.coordinates[0]]
            }});
            if (matches.length >= 7) break;
          }}
        }}
      }}

      // 4. Search Enbridge
      if (matches.length < 7 && ENBRIDGE_DATA && ENBRIDGE_DATA.features) {{
        for (const f of ENBRIDGE_DATA.features) {{
          const p = f.properties || {{}};
          if ((p.name || '').toLowerCase().includes(q)) {{
            const c = f.geometry.type === 'Point' ? f.geometry.coordinates : f.geometry.coordinates[0];
            matches.push({{
              name: p.name,
              detail: `🛢️ Enbridge • ${{p.type || p.facility}}`,
              latlng: [c[1], c[0]]
            }});
            if (matches.length >= 7) break;
          }}
        }}
      }}

      if (matches.length === 0) {{
        panel.style.display = 'block';
        panel.innerHTML = '<div style="padding:8px 10px; font-size:11px; color:#94a3b8;">No facilities or nodes found.</div>';
        return;
      }}

      panel.style.display = 'block';
      panel.innerHTML = matches.map(m => `
        <button type="button" class="search-item" onclick="zoomToFacility(${{m.latlng[0]}}, ${{m.latlng[1]}})">
          <span>
            <strong style="color:#fff; display:block;">${{m.name}}</strong>
            <span style="font-size:11px; color:#cbd5e1; display:block;">${{m.detail}}</span>
          </span>
          <span style="color:var(--cyan); font-size:12px;" aria-hidden="true">➔</span>
        </button>
      `).join('');
    }}

    function zoomToFacility(lat, lng) {{
      document.getElementById('drawer-search-results').style.display = 'none';
      if (map) {{
        const dur = animSec(1.2);
        map.flyTo([lat, lng], 11, {{ animate: dur > 0, duration: dur }});
      }}
    }}

    // =========================================================================
    // CORRIDOR JUMPS & EXPORT SNAPSHOT
    // =========================================================================
    function navigateCorridor(btnEl, corridorKey) {{
      document.querySelectorAll('.pierre-pill').forEach(b => b.classList.remove('active'));
      if (btnEl) btnEl.classList.add('active');

      const preset = CORRIDOR_PRESETS[corridorKey];
      if (preset && map) {{
        const dur = animSec(1.4);
        map.flyTo([preset.lat, preset.lng], preset.zoom, {{
          animate: dur > 0,
          duration: dur,
          easeLinearity: 0.25
        }});
      }}
    }}

    function exportSnapshot() {{
      const btn = document.getElementById('pierre-export-btn');
      const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
      const exportData = {{
        title: "Pierre's Power Scraper — Complete Vector Grid Snapshot",
        exported_at: new Date().toISOString(),
        viewport: map ? {{ center: map.getCenter(), zoom: map.getZoom() }} : {{}},
        active_filters: filterState,
        transmission_lines: LINES_DATA,
        substations: SUBSTATIONS_DATA,
        datacenters: DATACENTERS_DATA,
        power_plants: PLANTS_DATA,
        enbridge_corridors: ENBRIDGE_DATA
      }};

      const blob = new Blob([JSON.stringify(exportData, null, 2)], {{ type: 'application/json' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `pierre_grid_intel_${{timestamp}}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      btn.classList.add('saved');
      btn.innerHTML = `<span>✓ Saved!</span>`;
      setTimeout(() => {{
        btn.classList.remove('saved');
        btn.innerHTML = `
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
            <polyline points="7 10 12 15 17 10"></polyline>
            <line x1="12" y1="15" x2="12" y2="3"></line>
          </svg>
          <span>📥 Export</span>
        `;
      }}, 2500);
    }}

    // =========================================================================
    // PIERRE FLOATING COMMAND DOCK CONTROLLER
    // =========================================================================
    const dock = document.getElementById('pierre-floating-dock');
    const minimizeBtn = document.getElementById('pierre-minimize-btn');
    const miniBadge = document.getElementById('pierre-mini-badge');

    if (minimizeBtn) {{
      minimizeBtn.addEventListener('click', (e) => {{
        e.stopPropagation();
        if (dock) dock.classList.add('minimized');
      }});
    }}
    if (miniBadge) {{
      miniBadge.addEventListener('click', () => {{
        if (dock) dock.classList.remove('minimized');
      }});
    }}
  </script>
</body>
</html>
"""

    print("\n[4/4] Writing compiled assets to cloudflare_deploy/index.html...")
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(html)

    size_kb = OUTPUT_HTML.stat().st_size / 1024
    print(f"[SUCCESS] North American Grid & Telemetry bundle compiled successfully:")
    print(f"  • Target: {OUTPUT_HTML}")
    print(f"  • Bundle Size: {size_kb:.2f} KB ({OUTPUT_HTML.stat().st_size} bytes)")
    print(f"  • Basemaps: Esri World Dark Gray Canvas, Esri Satellite Hybrid, OpenStreetMap Topo")
    print(f"  • Facilities Ingested: {len(plants_fc['features'])} power plants")
    print(f"  • Transmission Corridors: {len(lines_fc['features'])} lines")
    print(f"  • Bulk Substations: {len(substations_fc['features'])} nodes")
    print(f"  • Hyperscale Datacenters: {len(datacenters_fc['features'])} facilities")
    print(f"  • Enbridge Corridors: {len(enbridge_fc['features'])} pipeline routes & terminals")
    print(f"  • Esri Leaflet Live HIFLD Streaming: Enabled")


if __name__ == "__main__":
    compile_cloudflare_viewer()
