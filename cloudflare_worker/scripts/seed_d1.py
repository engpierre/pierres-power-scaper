#!/usr/bin/env python3
"""Compact D1 seeder for Pierre's Power Scraper Cloudflare Worker.

Fixes multi-unit station aggregation, attaches equity owners/tickers separate from operator,
unpacks grid_layers blobs into indexed normalized tables, and ingests TC Canadian Mainline
upstream gas corridors alongside Enbridge distribution corridors.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3

WORKER_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = WORKER_DIR.parent / "data"
RAW_SNAPSHOT = DATA_DIR / "raw" / "qc_to_ny_(chpe)_20261031_193549.json"
ENRICHMENT_JSON = DATA_DIR / "cache" / "na_grid_enrichment.json"
ENBRIDGE_GEOJSON = DATA_DIR / "enbridge_corridors.geojson"
TC_MAINLINE_GEOJSON = Path(__file__).resolve().parent / "tc_mainline.geojson"

MIGRATIONS = [
    WORKER_DIR / "migrations" / "0001_init.sql",
    WORKER_DIR / "migrations" / "0002_swarm_scores.sql",
    WORKER_DIR / "migrations" / "0003_normalized_assets_and_gas.sql",
]
SEED_SQL = Path(__file__).resolve().parent / "seed.sql"

MAX_STMT_BYTES = 44_000

PROVINCE_MAP = {
    "quebec": "QC", "québec": "QC", "qc": "QC",
    "ontario": "ON", "on": "ON",
    "alberta": "AB", "ab": "AB",
    "british columbia": "BC", "bc": "BC",
    "manitoba": "MB", "mb": "MB",
    "saskatchewan": "SK", "sk": "SK",
    "new brunswick": "NB", "nb": "NB",
    "nova scotia": "NS", "ns": "NS",
    "newfoundland and labrador": "NL", "newfoundland": "NL", "nl": "NL",
    "prince edward island": "PE", "pe": "PE",
}

# (substring_regex, display_owner, ticker_csv)
EQUITY_PATTERNS: list[tuple[str, str, str]] = [
    (r"\btc energy\b|\btranscanada\b", "TC Energy Corp.", "TRP.TO,TRP"),
    (r"\benbridge\b", "Enbridge Inc.", "ENB.TO,ENB"),
    (r"\bcapital power\b", "Capital Power Corp.", "CPX.TO"),
    (r"\btransalta\b", "TransAlta Corp.", "TA.TO,TAC"),
    (r"\bhydro one\b", "Hydro One Ltd.", "H.TO"),
    (r"\bbrookfield renewable\b|\bbrp\b", "Brookfield Renewable Partners L.P.", "BEP-UN.TO,BEP"),
    (r"\bboralex\b", "Boralex Inc.", "BLX.TO"),
    (r"\binnergex\b", "Innergex Renewable Energy Inc.", "INE.TO"),
    (r"\bnorthland power\b", "Northland Power Inc.", "NPI.TO"),
    (r"\bemera\b|\bnova scotia power\b", "Emera Inc.", "EMA.TO"),
    (r"\bfortis\b|\bnewfoundland power\b|\bfortisbc\b|\bfortisontario\b|\bfortisalberta\b", "Fortis Inc.", "FTS.TO,FTS"),
    (r"\balgonquin\b|\bliberty utilities\b", "Algonquin Power & Utilities Corp.", "AQN.TO,AQN"),
    (r"\bcu inc\b|\batco\b|\bcanadian utilities\b", "Canadian Utilities Ltd. / ATCO", "CU.TO,ACO-X.TO"),
    (r"\bconstellation\b", "Constellation Energy Corp.", "CEG"),
    (r"\bvistra\b", "Vistra Corp.", "VST"),
    (r"\bnextera\b|\bflorida power\b", "NextEra Energy Inc.", "NEE"),
    (r"\bduke energy\b", "Duke Energy Corp.", "DUK"),
    (r"\bdominion energy\b", "Dominion Energy Inc.", "D"),
    (r"\bconsolidated edison\b|\bcon ed\b|\bconed\b", "Consolidated Edison Inc.", "ED"),
    (r"\bnational grid\b|\bniagara mohawk\b", "National Grid plc", "NGG"),
    (r"\beversource\b", "Eversource Energy", "ES"),
    (r"\bpseg\b|\bpublic service enterprise\b", "Public Service Enterprise Group Inc.", "PEG"),
    (r"\bnrg energy\b", "NRG Energy Inc.", "NRG"),
    (r"\bentergy\b", "Entergy Corp.", "ETR"),
    (r"\bexelon\b|\bcomed\b|\bpeco\b", "Exelon Corp.", "EXC"),
    (r"\bamerican electric power\b|\baep\b", "American Electric Power Co.", "AEP"),
    (r"\bdte\b", "DTE Energy Co.", "DTE"),
    (r"\bcms energy\b|\bconsumers energy\b", "CMS Energy Corp.", "CMS"),
    (r"\bxcel energy\b", "Xcel Energy Inc.", "XEL"),
    (r"\bwec energy\b|\bwisconsin electric\b", "WEC Energy Group Inc.", "WEC"),
    (r"\bsouthern company\b|\bgeorgia power\b", "The Southern Company", "SO"),
    (r"\bppl\b", "PPL Corp.", "PPL"),
    (r"\bwilliams\b", "The Williams Companies Inc.", "WMB"),
    (r"\bnational fuel\b|\bempire pipeline\b", "National Fuel Gas Co.", "NFG"),
    (r"\bberkshire hathaway\b|\bmidamerican\b|\bpacificorp\b", "Berkshire Hathaway Energy", "BRK-B"),
    (r"\bavangrid\b|\biberdrola\b", "Iberdrola S.A.", "IBE.MC"),
    (r"\binvenergy\b", "Invenergy / Blackstone Infrastructure", ""),
    (r"\bmitsui\b", "Mitsui & Co. Ltd.", "8031.T"),
    (r"\bamazon\b|\baws\b", "Amazon.com Inc.", "AMZN"),
    (r"\bmicrosoft\b|\bazure\b", "Microsoft Corp.", "MSFT"),
    (r"\bgoogle\b|\balphabet\b", "Alphabet Inc.", "GOOGL"),
    (r"\bmeta\b|\bfacebook\b", "Meta Platforms Inc.", "META"),
    (r"\bequinix\b", "Equinix Inc.", "EQIX"),
    (r"\bdigital realty\b", "Digital Realty Trust Inc.", "DLR"),
    (r"\boracle\b", "Oracle Corp.", "ORCL"),
    (r"\bhydro[- ]?qu[eé]bec\b", "Hydro-Québec (Crown)", ""),
    (r"\bontario power generation\b|\batura power\b", "Ontario Power Generation Inc. (Crown)", ""),
    (r"\bmanitoba hydro\b", "Manitoba Hydro (Crown)", ""),
    (r"\bsaskatchewan power\b|\bsaskpower\b", "SaskPower (Crown)", ""),
    (r"\bbc hydro\b", "BC Hydro (Crown)", ""),
    (r"\bnb power\b|\bnew brunswick power\b", "NB Power (Crown)", ""),
    (r"\bnew york power authority\b|\bnypa\b", "New York Power Authority (Public)", ""),
]

# Explicit multi-unit station capability & JV equity overrides
STATION_OVERRIDES: dict[tuple[str, str], dict] = {
    ("bruce nuclear power plant", "ON"): {
        "mw": 6550.0,
        "unit_count": 8,
        "status": "operating",
        "owners": "TC Energy (~48.4%), OMERS (~48.4%), Power Workers' Union & Society of United Professionals (~3.2%)",
        "tickers": "TRP.TO,TRP",
        "notes": "8 CANDU reactors (Bruce A & B) · ~30% of Ontario electricity supply · MCR life-extension program active (~6,550 MW peak site capability)",
    },
    ("darlington nuclear power plant", "ON"): {
        "unit_count": 4,
        "owners": "Ontario Power Generation Inc. (Crown, 100%)",
        "tickers": "",
        "notes": "4 CANDU units (~20% of Ontario electricity) back in service following Unit 4's March 2026 return (3,736 MW gross / ~3,512 MW net)",
    },
    ("pickering nuclear power plant", "ON"): {
        "mw": 2064.0,
        "unit_count": 4,
        "status": "refurbishment",
        "owners": "Ontario Power Generation Inc. (Crown, 100%)",
        "tickers": "",
        "notes": "Pickering A (Units 1–4) permanently retired in safe storage; Pickering B (Units 5–8, 2,064 MW) offline since September 2026 for refurbishment",
    },
    ("goreway power station", "ON"): {
        "owners": "Capital Power Corp. (100%)",
        "tickers": "CPX.TO",
        "notes": "915 MW combined-cycle gas plant. Fed via TC Mainline / Dawn–Parkway System (225 km backbone) → Parkway & Maple Gate Stations → Enbridge GTA Distribution (TRP.TO, ENB.TO).",
    },
    ("halton hills power station", "ON"): {
        "owners": "Atura Power / Ontario Power Generation Inc. (Crown, 100%)",
        "tickers": "",
        "notes": "683–711 MW combined-cycle gas plant. Fed via TC Mainline / Dawn–Parkway System (225 km backbone) → Parkway & Maple Gate Stations → Enbridge GTA Distribution (TRP.TO, ENB.TO).",
    },
    ("york energy centre", "ON"): {
        "owners": "Capital Power Corp. / JV Partners",
        "tickers": "CPX.TO",
        "notes": "~500 MW peaking gas station. Fed via TC Mainline / Dawn–Parkway System (225 km backbone) → Parkway & Maple Gate Stations → Enbridge GTA Distribution (TRP.TO, ENB.TO).",
    },
    ("portlands energy centre", "ON"): {
        "owners": "Atura Power / Ontario Power Generation Inc. (Crown, 100%)",
        "tickers": "",
        "notes": "550 MW combined-cycle gas plant. Fed via TC Mainline & Parkway Gate → Enbridge Toronto Corridor (TRP.TO, ENB.TO).",
    },
    ("napanee generating station", "ON"): {
        "owners": "Atura Power / Ontario Power Generation Inc. (Crown, 100%)",
        "tickers": "",
        "notes": "900 MW combined-cycle gas plant. Fed via TC Canadian Mainline Eastern Triangle (Parkway–Iroquois trunk) → Enbridge Eastern Delivery (TRP.TO, ENB.TO).",
    },
    ("lennox generating station", "ON"): {
        "owners": "Ontario Power Generation Inc. (Crown, 100%)",
        "tickers": "",
        "notes": "2,100 MW dual-fuel (oil/natural gas) peaking station (4 units). Fed via TC Canadian Mainline Eastern Triangle (Parkway–Iroquois trunk) → Enbridge Eastern Delivery (TRP.TO, ENB.TO).",
    },
    ("greenfield energy centre", "ON"): {
        "owners": "Mitsui & Co. (50%), Calpine Corp. (50%)",
        "tickers": "8031.T",
        "notes": "1,038 MW combined-cycle gas plant. Fed via Enbridge Dawn Storage Hub & TC Mainline / Great Lakes / US Interconnects (ENB.TO, TRP.TO).",
    },
    ("st. clair energy centre", "ON"): {
        "owners": "Invenergy Services / JV Partners",
        "tickers": "",
        "notes": "584 MW combined-cycle gas plant (2 units). Fed via Enbridge Dawn Storage Hub & TC Mainline / Great Lakes / US Interconnects (ENB.TO, TRP.TO).",
    },
    ("brighton beach generating station", "ON"): {
        "owners": "Atura Power / Ontario Power Generation Inc. (Crown, 100%)",
        "tickers": "",
        "notes": "580–607 MW combined-cycle gas plant. Fed via Enbridge Dawn Storage Hub & TC Mainline / Great Lakes / US Interconnects (ENB.TO, TRP.TO).",
    },
}

DOWNSTREAM_GAS_LINKS: dict[str, tuple[list[str], str]] = {
    "enb_13368387723b": (
        ["Goreway (915 MW, CPX.TO)", "Halton Hills (683-711 MW)", "York Energy Centre (~500 MW, CPX.TO)", "Portlands Energy Centre (550 MW)"],
        "Dawn-Parkway 225 km backbone -> Parkway & Maple Gates -> Enbridge GTA/Toronto gas generators",
    ),
    "enb_adab5d03398f": (
        ["Goreway (915 MW, CPX.TO)", "Halton Hills (683-711 MW)", "York Energy Centre (~500 MW, CPX.TO)", "Portlands Energy Centre (550 MW)"],
        "Parkway Gate -> Enbridge GTA & Toronto Waterfront dispatchable gas plants",
    ),
    "tc_node_parkway": (
        ["Goreway (915 MW, CPX.TO)", "Halton Hills (683-711 MW)", "York Energy Centre (~500 MW, CPX.TO)", "Portlands Energy Centre (550 MW)"],
        "TC Mainline / Dawn-Parkway Parkway custody gate -> GTA West & Toronto Waterfront gas fleet",
    ),
    "tc_node_maple": (
        ["Goreway (915 MW, CPX.TO)", "Halton Hills (683-711 MW)", "York Energy Centre (~500 MW, CPX.TO)"],
        "TC Mainline Maple Gate -> Enbridge GTA Distribution -> Peel-Halton & York peakers",
    ),
    "tc_node_kirkwall": (
        ["Goreway (915 MW, CPX.TO)", "Halton Hills (683-711 MW)", "York Energy Centre (~500 MW, CPX.TO)"],
        "TC Mainline Kirkwall interconnect feeding Dawn-Parkway & GTA West peaking gas units",
    ),
    "tc_mainline_eastern_triangle": (
        ["Napanee Generating Station (900 MW)", "Lennox Generating Station (2,100 MW)"],
        "TC Mainline Eastern Triangle (Parkway-Iroquois trunk) -> Enbridge Eastern Delivery -> Napanee & Lennox",
    ),
    "tc_node_iroquois": (
        ["Napanee Generating Station (900 MW)", "Lennox Generating Station (2,100 MW)"],
        "Iroquois eastern custody hub anchoring Eastern Ontario gas/dual-fuel peakers",
    ),
    "enb_34d0c7ea2b92": (
        ["Greenfield Energy Centre (1,038 MW, 8031.T)", "St. Clair Energy Centre (584 MW)", "Brighton Beach Generating Station (580-607 MW)"],
        "Enbridge Dawn Storage Hub & Great Lakes interconnects -> Southwestern Ontario CCGT fleet",
    ),
    "tc_node_dawn_hub": (
        ["Greenfield Energy Centre (1,038 MW, 8031.T)", "St. Clair Energy Centre (584 MW)", "Brighton Beach Generating Station (580-607 MW)"],
        "TC Mainline / Dawn Storage interconnect -> Southwestern Ontario gas generation",
    ),
    "tc_mainline_dawn_niagara_export": (
        ["Greenfield Energy Centre (1,038 MW, 8031.T)", "St. Clair Energy Centre (584 MW)", "Brighton Beach Generating Station (580-607 MW)"],
        "Dawn-Kirkwall-Niagara corridor linking Southwestern Ontario CCGTs & US border flows",
    ),
}


def attach_downstream_gas_links(row_id: str, props: dict) -> dict:
    link = DOWNSTREAM_GAS_LINKS.get(row_id)
    if link:
        props["downstream_power_plants"] = link[0]
        props["gas_electric_links"] = link[1]
    return props


def normalize_region(state_name: str) -> str:
    if not state_name:
        return "OTHER"
    sn = str(state_name).strip()
    if not sn:
        return "OTHER"
    return PROVINCE_MAP.get(sn.lower(), sn.upper()[:2])


def normalize_fuel(raw_fuel: str) -> str:
    rf = str(raw_fuel or "other").lower()
    if "nuclear" in rf:
        return "nuclear"
    if "hydro" in rf:
        return "hydro"
    if "gas" in rf or "thermal" in rf or "oil" in rf:
        return "gas"
    if "storage" in rf or "battery" in rf:
        return "storage"
    if "wind" in rf:
        return "wind"
    if "solar" in rf:
        return "solar"
    return "other"


def derive_corridor(region: str) -> str:
    if region in {"QC", "NY", "VT", "ME", "NH", "MA"}:
        return "QC-NY"
    if region in {"ON", "MI", "OH", "PA"}:
        return "ON-MI"
    if region in {"MB", "MN", "SK", "ND"}:
        return "MB-MN"
    if region in {"AB", "BC", "WA", "OR", "ID", "MT"}:
        return "AB-BC"
    if region in {"NB", "NS", "NL", "PE"}:
        return "ATLANTIC"
    return "NA-GRID"


def clean_owner_text(raw: str) -> str:
    s = re.sub(r"\s+", " ", str(raw or "")).strip()
    if s.endswith("[100%]"):
        s = s[:-6].strip()
    return s


def infer_owners_and_tickers(*texts: str, existing_ticker: str = "") -> tuple[str, str]:
    combined = " ".join(clean_owner_text(t) for t in texts if t).strip()
    lower = combined.lower()
    matched_owners: list[str] = []
    matched_tickers: list[str] = []

    if existing_ticker:
        for t in str(existing_ticker).split(","):
            t = t.strip().upper()
            if t and t not in matched_tickers:
                matched_tickers.append(t)

    for pattern, owner_label, ticker_csv in EQUITY_PATTERNS:
        if re.search(pattern, lower):
            if owner_label not in matched_owners:
                matched_owners.append(owner_label)
            for t in ticker_csv.split(","):
                t = t.strip().upper()
                if t and t not in matched_tickers:
                    matched_tickers.append(t)

    owners_out = "; ".join(matched_owners) if matched_owners else clean_owner_text(texts[0] if texts else "")
    tickers_out = ",".join(matched_tickers)
    return owners_out, tickers_out


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def normalize_station_stem(name: str) -> str:
    s = re.sub(r"\s+", " ", str(name or "").strip())
    # Collapse explicit multi-unit suffixes like "Crossfield Energy Centre #1 (CRS1)" -> "Crossfield Energy Centre"
    s = re.sub(r"\s+#\d+\^?(?:\s*\([A-Z0-9]+\))?$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+\bUnit\s+[A-Z0-9]+$", "", s, flags=re.IGNORECASE)
    return s.strip()


def sql_str(val: object) -> str:
    if val is None:
        return "NULL"
    s = str(val).replace("\x00", "")
    return "'" + s.replace("'", "''") + "'"


def parse_mw(val: object) -> float:
    try:
        return round(float(val), 1) if val is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


RETIRED_STATUS_KEYWORDS = (
    "retired",
    "decommissioned",
    "cancelled",
    "canceled",
    "mothballed",
    "shelved",
    "closed",
)


def is_retired_status(raw_status: str) -> bool:
    rs = str(raw_status or "").lower()
    return any(kw in rs for kw in RETIRED_STATUS_KEYWORDS)


def extract_and_consolidate_plants(raw: dict, now_iso: str) -> tuple[list[dict], int]:
    """Deduplicate raw generator IDs, then aggregate non-retired co-located units into station MW."""
    units_by_id: dict[str, dict] = {}
    retired_skipped = 0

    def ingest_row(pid_str: str, name: str, fuel: str, mw: float, raw_status: str, operator: str, raw_owner: str, region: str, lat: float, lon: float, source_ds: str) -> None:
        nonlocal retired_skipped
        if pid_str in units_by_id:
            return
        if is_retired_status(raw_status):
            retired_skipped += 1
            return
        status = "operating" if "op" in raw_status.lower() else ("refurbishment" if "refurb" in raw_status.lower() else "planned")
        units_by_id[pid_str] = {
            "id": pid_str,
            "name": name,
            "stem": normalize_station_stem(name),
            "fuel": fuel,
            "mw": mw,
            "status": status,
            "operator": clean_owner_text(operator),
            "raw_owner": clean_owner_text(raw_owner),
            "region": region,
            "lat": lat,
            "lon": lon,
            "corridor": derive_corridor(region),
            "source": source_ds or "gem_snapshot",
        }

    for p in raw.get("plants", []):
        coords = p.get("coordinates")
        if not coords or len(coords) != 2:
            continue
        props = p.get("properties", {})
        pid = p.get("id") or props.get("plant_marker_id") or p.get("name")
        if not pid:
            continue
        raw_status = f"{props.get('status_bucket') or ''} {props.get('status') or ''} {p.get('status') or ''}"
        ingest_row(
            pid_str=str(pid),
            name=str(p.get("name") or props.get("plant_name") or "Power Facility").strip(),
            fuel=normalize_fuel(props.get("tech_bucket") or p.get("fuel") or "other"),
            mw=parse_mw(p.get("capacity_mw") if p.get("capacity_mw") is not None else props.get("capacity_mw")),
            raw_status=raw_status,
            operator=str(props.get("entity_name") or p.get("operator") or ""),
            raw_owner=str(props.get("owner") or ""),
            region=normalize_region(props.get("plant_state") or p.get("state") or ""),
            lat=round(float(coords[1]), 5),
            lon=round(float(coords[0]), 5),
            source_ds=str(props.get("source_dataset") or "gem_snapshot"),
        )

    for rf in raw.get("rendered_features", []):
        if rf.get("geometryType") != "Point":
            continue
        coords = rf.get("coordinates")
        if not coords or len(coords) != 2:
            continue
        props = rf.get("properties", {})
        pid = props.get("plant_marker_id") or props.get("node_id") or props.get("plant_id")
        if not pid:
            continue
        raw_status = f"{props.get('status_bucket') or ''} {props.get('status') or ''}"
        ingest_row(
            pid_str=str(pid),
            name=str(props.get("plant_name") or props.get("aeso_name_facility") or "Power Facility").strip(),
            fuel=normalize_fuel(props.get("tech_bucket") or "other"),
            mw=parse_mw(props.get("capacity_mw")),
            raw_status=raw_status,
            operator=str(props.get("entity_name") or props.get("operator") or ""),
            raw_owner=str(props.get("owner") or ""),
            region=normalize_region(props.get("plant_state") or props.get("state") or ""),
            lat=round(float(coords[1]), 5),
            lon=round(float(coords[0]), 5),
            source_ds=str(props.get("source_dataset") or "gem_snapshot"),
        )

    raw_unit_count = len(units_by_id)

    # Cluster by (stem.lower(), fuel, region) with <= 5 km proximity check
    buckets: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for u in units_by_id.values():
        buckets[(u["stem"].lower(), u["fuel"], u["region"])].append(u)

    stations: list[dict] = []
    for (_stem_l, _fuel, _reg), grp in buckets.items():
        subclusters: list[list[dict]] = []
        for u in grp:
            placed = False
            for sc in subclusters:
                if haversine_km(sc[0]["lat"], sc[0]["lon"], u["lat"], u["lon"]) <= 5.0:
                    sc.append(u)
                    placed = True
                    break
            if not placed:
                subclusters.append([u])

        for sc in subclusters:
            sc_sorted = sorted(sc, key=lambda x: (-x["mw"], x["id"]))
            primary = sc_sorted[0]
            total_mw = round(sum(x["mw"] for x in sc), 1)
            unit_count = len(sc)
            avg_lat = round(sum(x["lat"] for x in sc) / unit_count, 5)
            avg_lon = round(sum(x["lon"] for x in sc) / unit_count, 5)
            station_name = primary["stem"] if unit_count > 1 else primary["name"]

            op_texts = [x["operator"] for x in sc if x["operator"]]
            own_texts = [x["raw_owner"] for x in sc if x["raw_owner"]]
            operator = op_texts[0] if op_texts else ""
            raw_owner_str = own_texts[0] if own_texts else ""

            owners, tickers = infer_owners_and_tickers(raw_owner_str, operator, station_name)
            notes = f"{unit_count} generating units consolidated" if unit_count > 1 else ""
            status = "operating" if any(x["status"] == "operating" for x in sc) else primary["status"]

            ov = STATION_OVERRIDES.get((station_name.lower(), primary["region"]))
            if ov:
                if "mw" in ov:
                    total_mw = float(ov["mw"])
                if "unit_count" in ov:
                    unit_count = int(ov["unit_count"])
                if "status" in ov:
                    status = ov["status"]
                if "owners" in ov:
                    owners = ov["owners"]
                if "tickers" in ov:
                    tickers = ov["tickers"]
                if "notes" in ov:
                    notes = ov["notes"]

            stations.append(
                {
                    "id": primary["id"],
                    "name": station_name,
                    "fuel": primary["fuel"],
                    "mw": total_mw,
                    "unit_count": unit_count,
                    "status": status,
                    "operator": operator,
                    "owners": owners,
                    "tickers": tickers,
                    "notes": notes,
                    "region": primary["region"],
                    "lat": avg_lat,
                    "lon": avg_lon,
                    "corridor": primary["corridor"],
                    "source": primary["source"],
                    "updated_at": now_iso,
                }
            )

    return stations, raw_unit_count


def stable_id(prefix: str, *parts: object) -> str:
    raw = "|".join(str(p or "") for p in parts)
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def build_tx_lines(enrichment_obj: dict, now_iso: str) -> list[dict]:
    rows: list[dict] = []
    for idx, feat in enumerate(enrichment_obj.get("transmission_lines", [])):
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry") or {}
        name = str(props.get("name") or f"Transmission Line {idx + 1}").strip()
        operator = str(props.get("operator") or "").strip()
        owners, tickers = infer_owners_and_tickers(operator, name, existing_ticker=str(props.get("ticker") or ""))
        rows.append(
            {
                "id": str(props.get("id") or stable_id("tx", idx, name)),
                "name": name,
                "voltage_kv": float(props.get("voltage_kv") or 0),
                "volt_class": str(props.get("volt_class") or ""),
                "is_hvdc": 1 if props.get("is_hvdc") else 0,
                "line_type": str(props.get("type") or ""),
                "capacity_mw": float(props.get("capacity_mw") or 0),
                "operator": operator,
                "owners": owners,
                "tickers": tickers,
                "status": str(props.get("status") or "Operational"),
                "description": str(props.get("description") or ""),
                "geometry_json": json.dumps(geom, separators=(",", ":"), ensure_ascii=False),
                "properties_json": json.dumps(props, separators=(",", ":"), ensure_ascii=False),
                "source": "na_grid_enrichment",
                "updated_at": now_iso,
            }
        )
    return rows


def build_substations(enrichment_obj: dict, now_iso: str) -> list[dict]:
    rows: list[dict] = []
    for idx, feat in enumerate(enrichment_obj.get("substations", [])):
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or [0.0, 0.0]
        name = str(props.get("name") or f"Substation {idx + 1}").strip()
        operator = str(props.get("operator") or "").strip()
        owners, tickers = infer_owners_and_tickers(operator, name, existing_ticker=str(props.get("ticker") or ""))
        rows.append(
            {
                "id": str(props.get("id") or stable_id("sub", idx, name)),
                "name": name,
                "voltage_kv": float(props.get("voltage_kv") or 0),
                "volt_class": str(props.get("volt_class") or ""),
                "operator": operator,
                "owners": owners,
                "tickers": tickers,
                "substation_type": str(props.get("type") or ""),
                "circuits": int(props.get("circuits") or 0),
                "region": str(props.get("state") or props.get("region") or "").upper(),
                "country": str(props.get("country") or ""),
                "lat": round(float(coords[1]), 5),
                "lon": round(float(coords[0]), 5),
                "status": str(props.get("status") or "Operational"),
                "geometry_json": json.dumps(geom, separators=(",", ":"), ensure_ascii=False),
                "properties_json": json.dumps(props, separators=(",", ":"), ensure_ascii=False),
                "source": "na_grid_enrichment",
                "updated_at": now_iso,
            }
        )
    return rows


def build_datacenters(enrichment_obj: dict, now_iso: str) -> list[dict]:
    rows: list[dict] = []
    for idx, feat in enumerate(enrichment_obj.get("datacenters", [])):
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or [0.0, 0.0]
        name = str(props.get("name") or f"Datacenter {idx + 1}").strip()
        operator = str(props.get("operator") or "").strip()
        owners, tickers = infer_owners_and_tickers(operator, name, existing_ticker=str(props.get("ticker") or ""))
        rows.append(
            {
                "id": str(props.get("id") or stable_id("dc", idx, name)),
                "name": name,
                "operator": operator,
                "owners": owners,
                "tickers": tickers,
                "capacity_mw": float(props.get("capacity_mw") or 0),
                "metro": str(props.get("metro") or ""),
                "region": str(props.get("state") or props.get("region") or "").upper(),
                "country": str(props.get("country") or ""),
                "dc_type": str(props.get("type") or ""),
                "lat": round(float(coords[1]), 5),
                "lon": round(float(coords[0]), 5),
                "status": str(props.get("status") or "Operational"),
                "geometry_json": json.dumps(geom, separators=(",", ":"), ensure_ascii=False),
                "properties_json": json.dumps(props, separators=(",", ":"), ensure_ascii=False),
                "source": "na_grid_enrichment",
                "updated_at": now_iso,
            }
        )
    return rows


def build_gas_infrastructure(enbridge_obj: dict, tc_obj: dict, now_iso: str) -> list[dict]:
    rows: list[dict] = []

    for idx, feat in enumerate(enbridge_obj.get("features", [])):
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry") or {}
        name = str(props.get("name") or f"Enbridge Corridor {idx + 1}").strip()
        operator = str(props.get("operator") or "Enbridge Inc.").strip()
        owners, tickers = infer_owners_and_tickers(
            str(props.get("owners") or ""),
            operator,
            name,
            existing_ticker=str(props.get("ticker") or "ENB"),
        )
        row_id = str(props.get("id") or stable_id("enb", idx, name))
        props = attach_downstream_gas_links(row_id, props)
        kind = "hub" if geom.get("type") == "Point" else "pipeline"
        rows.append(
            {
                "id": row_id,
                "name": name,
                "system": str(props.get("system") or "Enbridge Core Network"),
                "asset_kind": kind,
                "operator": operator,
                "owners": owners,
                "tickers": tickers,
                "commodity": str(props.get("commodity") or "Natural Gas"),
                "capacity": str(props.get("capacity") or ""),
                "length_km": float(props.get("length_km") or 0),
                "region": str(props.get("region") or "ON-GREAT_LAKES"),
                "status": str(props.get("status") or "Operational"),
                "stroke": str(props.get("stroke") or "#10b981"),
                "stroke_width": float(props.get("stroke_width") or 3.4),
                "description": str(props.get("description") or ""),
                "geometry_json": json.dumps(geom, separators=(",", ":"), ensure_ascii=False),
                "properties_json": json.dumps(props, separators=(",", ":"), ensure_ascii=False),
                "source": "enbridge_corridors",
                "updated_at": now_iso,
            }
        )

    for idx, feat in enumerate(tc_obj.get("features", [])):
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry") or {}
        name = str(props.get("name") or f"TC Mainline {idx + 1}").strip()
        operator = str(props.get("operator") or "TC Energy").strip()
        owners, tickers = infer_owners_and_tickers(
            str(props.get("owners") or ""),
            operator,
            existing_ticker=str(props.get("tickers") or "TRP.TO,TRP"),
        )
        row_id = str(props.get("id") or stable_id("tc", idx, name))
        props = attach_downstream_gas_links(row_id, props)
        rows.append(
            {
                "id": row_id,
                "name": name,
                "system": str(props.get("system") or "TC Canadian Mainline"),
                "asset_kind": str(props.get("asset_kind") or ("interconnect" if geom.get("type") == "Point" else "pipeline")),
                "operator": operator,
                "owners": owners,
                "tickers": tickers,
                "commodity": str(props.get("commodity") or "Natural Gas"),
                "capacity": str(props.get("capacity") or ""),
                "length_km": float(props.get("length_km") or 0),
                "region": str(props.get("region") or "CA"),
                "status": str(props.get("status") or "Operational"),
                "stroke": str(props.get("stroke") or "#f59e0b"),
                "stroke_width": float(props.get("stroke_width") or 3.2),
                "description": str(props.get("description") or ""),
                "geometry_json": json.dumps(geom, separators=(",", ":"), ensure_ascii=False),
                "properties_json": json.dumps(props, separators=(",", ":"), ensure_ascii=False),
                "source": str(props.get("source") or "CER / Open Government Canada"),
                "updated_at": now_iso,
            }
        )

    return rows


def emit_batched_inserts(
    table: str,
    cols: list[str],
    tuples_sql: list[str],
    rows: list[dict] | None = None,
) -> list[str]:
    stmts: list[str] = [f"DELETE FROM {table};"]
    prefix = f"INSERT OR REPLACE INTO {table} ({', '.join(cols)}) VALUES "
    batch: list[str] = []
    batch_bytes = len(prefix.encode("utf-8")) + 1
    post_updates: list[str] = []

    for idx, tup in enumerate(tuples_sql):
        tup_bytes = len(tup.encode("utf-8")) + 1
        if rows is not None and tup_bytes > MAX_STMT_BYTES - len(prefix.encode("utf-8")) - 64:
            # Flush existing batch first
            if batch:
                stmts.append(prefix + ",".join(batch) + ";")
                batch = []
                batch_bytes = len(prefix.encode("utf-8")) + 1
            r = dict(rows[idx])
            full_geom = str(r.get("geometry_json") or "")
            chunks = [full_geom[i : i + 32_000] for i in range(0, len(full_geom), 32_000)] or [""]
            r["geometry_json"] = chunks[0]
            small_vals = []
            for c in cols:
                v = r[c]
                small_vals.append(str(v) if isinstance(v, (int, float)) else sql_str(v))
            stmts.append(prefix + f"({','.join(small_vals)});")
            for ch in chunks[1:]:
                post_updates.append(
                    f"UPDATE {table} SET geometry_json = geometry_json || {sql_str(ch)} WHERE id = {sql_str(r['id'])};"
                )
            continue

        if batch and batch_bytes + tup_bytes > MAX_STMT_BYTES:
            stmts.append(prefix + ",".join(batch) + ";")
            batch = []
            batch_bytes = len(prefix.encode("utf-8")) + 1
        batch.append(tup)
        batch_bytes += tup_bytes

    if batch:
        stmts.append(prefix + ",".join(batch) + ";")
    stmts.extend(post_updates)
    return stmts


def split_sql_statements(sql_text: str) -> list[str]:
    stmts: list[str] = []
    cur: list[str] = []
    in_str = False
    i = 0
    n = len(sql_text)
    while i < n:
        ch = sql_text[i]
        cur.append(ch)
        if ch == "'":
            if in_str and i + 1 < n and sql_text[i + 1] == "'":
                cur.append("'")
                i += 2
                continue
            in_str = not in_str
        elif ch == ";" and not in_str:
            s = "".join(cur).strip()
            if s:
                stmts.append(s)
            cur = []
        i += 1
    rem = "".join(cur).strip()
    if rem:
        stmts.append(rem)
    return stmts


def main() -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    raw = json.loads(RAW_SNAPSHOT.read_text(encoding="utf-8"))
    enrichment_obj = json.loads(ENRICHMENT_JSON.read_text(encoding="utf-8"))
    enbridge_obj = json.loads(ENBRIDGE_GEOJSON.read_text(encoding="utf-8"))
    tc_obj = json.loads(TC_MAINLINE_GEOJSON.read_text(encoding="utf-8"))

    plants, raw_unit_count = extract_and_consolidate_plants(raw, now_iso)
    tx_lines = build_tx_lines(enrichment_obj, now_iso)
    subs = build_substations(enrichment_obj, now_iso)
    dcs = build_datacenters(enrichment_obj, now_iso)
    gas_rows = build_gas_infrastructure(enbridge_obj, tc_obj, now_iso)

    statements: list[str] = []

    statements.extend(
        emit_batched_inserts(
            "plants",
            [
                "id", "name", "fuel", "mw", "unit_count", "status", "operator",
                "owners", "tickers", "notes", "region", "lat", "lon", "corridor",
                "source", "updated_at",
            ],
            [
                f"({sql_str(p['id'])},{sql_str(p['name'])},{sql_str(p['fuel'])},"
                f"{p['mw']},{p['unit_count']},{sql_str(p['status'])},{sql_str(p['operator'])},"
                f"{sql_str(p['owners'])},{sql_str(p['tickers'])},{sql_str(p['notes'])},"
                f"{sql_str(p['region'])},{p['lat']},{p['lon']},{sql_str(p['corridor'])},"
                f"{sql_str(p['source'])},{sql_str(p['updated_at'])})"
                for p in plants
            ],
        )
    )

    statements.extend(
        emit_batched_inserts(
            "transmission_lines",
            [
                "id", "name", "voltage_kv", "volt_class", "is_hvdc", "line_type",
                "capacity_mw", "operator", "owners", "tickers", "status", "description",
                "geometry_json", "properties_json", "source", "updated_at",
            ],
            [
                f"({sql_str(r['id'])},{sql_str(r['name'])},{r['voltage_kv']},{sql_str(r['volt_class'])},"
                f"{r['is_hvdc']},{sql_str(r['line_type'])},{r['capacity_mw']},{sql_str(r['operator'])},"
                f"{sql_str(r['owners'])},{sql_str(r['tickers'])},{sql_str(r['status'])},{sql_str(r['description'])},"
                f"{sql_str(r['geometry_json'])},{sql_str(r['properties_json'])},{sql_str(r['source'])},{sql_str(r['updated_at'])})"
                for r in tx_lines
            ],
            rows=tx_lines,
        )
    )

    statements.extend(
        emit_batched_inserts(
            "substations",
            [
                "id", "name", "voltage_kv", "volt_class", "operator", "owners", "tickers",
                "substation_type", "circuits", "region", "country", "lat", "lon",
                "status", "geometry_json", "properties_json", "source", "updated_at",
            ],
            [
                f"({sql_str(r['id'])},{sql_str(r['name'])},{r['voltage_kv']},{sql_str(r['volt_class'])},"
                f"{sql_str(r['operator'])},{sql_str(r['owners'])},{sql_str(r['tickers'])},"
                f"{sql_str(r['substation_type'])},{r['circuits']},{sql_str(r['region'])},{sql_str(r['country'])},"
                f"{r['lat']},{r['lon']},{sql_str(r['status'])},{sql_str(r['geometry_json'])},"
                f"{sql_str(r['properties_json'])},{sql_str(r['source'])},{sql_str(r['updated_at'])})"
                for r in subs
            ],
        )
    )

    statements.extend(
        emit_batched_inserts(
            "datacenters",
            [
                "id", "name", "operator", "owners", "tickers", "capacity_mw", "metro",
                "region", "country", "dc_type", "lat", "lon", "status",
                "geometry_json", "properties_json", "source", "updated_at",
            ],
            [
                f"({sql_str(r['id'])},{sql_str(r['name'])},{sql_str(r['operator'])},{sql_str(r['owners'])},"
                f"{sql_str(r['tickers'])},{r['capacity_mw']},{sql_str(r['metro'])},{sql_str(r['region'])},"
                f"{sql_str(r['country'])},{sql_str(r['dc_type'])},{r['lat']},{r['lon']},{sql_str(r['status'])},"
                f"{sql_str(r['geometry_json'])},{sql_str(r['properties_json'])},{sql_str(r['source'])},{sql_str(r['updated_at'])})"
                for r in dcs
            ],
        )
    )

    statements.extend(
        emit_batched_inserts(
            "gas_infrastructure",
            [
                "id", "name", "system", "asset_kind", "operator", "owners", "tickers",
                "commodity", "capacity", "length_km", "region", "status", "stroke",
                "stroke_width", "description", "geometry_json", "properties_json", "source", "updated_at",
            ],
            [
                f"({sql_str(r['id'])},{sql_str(r['name'])},{sql_str(r['system'])},{sql_str(r['asset_kind'])},"
                f"{sql_str(r['operator'])},{sql_str(r['owners'])},{sql_str(r['tickers'])},"
                f"{sql_str(r['commodity'])},{sql_str(r['capacity'])},{r['length_km']},{sql_str(r['region'])},"
                f"{sql_str(r['status'])},{sql_str(r['stroke'])},{r['stroke_width']},{sql_str(r['description'])},"
                f"{sql_str(r['geometry_json'])},{sql_str(r['properties_json'])},{sql_str(r['source'])},{sql_str(r['updated_at'])})"
                for r in gas_rows
            ],
        )
    )

    # Retire legacy JSON blobs now that normalized tables hold everything
    statements.append("DELETE FROM grid_layers;")

    max_stmt = max(len(s.encode("utf-8")) for s in statements)
    assert max_stmt < 50_000, f"Statement exceeded 50 KB cap: {max_stmt}"

    SEED_SQL.write_text("\n".join(statements) + "\n", encoding="utf-8")

    # Self-verify against in-memory SQLite using migrations 0001 -> 0003
    conn = sqlite3.connect(":memory:")
    for mig in MIGRATIONS:
        conn.executescript(mig.read_text(encoding="utf-8"))
    for stmt in split_sql_statements(SEED_SQL.read_text(encoding="utf-8")):
        conn.execute(stmt)
    conn.commit()

    p_cnt = conn.execute("SELECT COUNT(*) FROM plants").fetchone()[0]
    tx_cnt = conn.execute("SELECT COUNT(*) FROM transmission_lines").fetchone()[0]
    sub_cnt = conn.execute("SELECT COUNT(*) FROM substations").fetchone()[0]
    dc_cnt = conn.execute("SELECT COUNT(*) FROM datacenters").fetchone()[0]
    gas_cnt = conn.execute("SELECT COUNT(*) FROM gas_infrastructure").fetchone()[0]
    enb_cnt = conn.execute("SELECT COUNT(*) FROM gas_infrastructure WHERE source='enbridge_corridors'").fetchone()[0]
    tc_cnt = conn.execute("SELECT COUNT(*) FROM gas_infrastructure WHERE system='TC Canadian Mainline'").fetchone()[0]
    gl_cnt = conn.execute("SELECT COUNT(*) FROM grid_layers").fetchone()[0]

    bruce = conn.execute(
        "SELECT name, mw, unit_count, status, operator, owners, tickers, notes FROM plants WHERE name LIKE 'Bruce nuclear%'"
    ).fetchone()
    darlington = conn.execute(
        "SELECT name, mw, unit_count, status, notes FROM plants WHERE name LIKE 'Darlington nuclear%'"
    ).fetchone()
    pickering = conn.execute(
        "SELECT name, mw, unit_count, status, owners, tickers, notes FROM plants WHERE name LIKE 'Pickering nuclear%'"
    ).fetchone()
    on_gas_rows = conn.execute(
        """SELECT name, mw, tickers, notes FROM plants WHERE region='ON' AND (
            name LIKE 'Goreway%' OR name LIKE 'Halton Hills%' OR name LIKE 'York Energy%' OR
            name LIKE 'Portlands%' OR name LIKE 'Napanee%' OR name LIKE 'Lennox%' OR
            name LIKE 'Greenfield%' OR name LIKE 'St. Clair%' OR name LIKE 'Brighton Beach%'
        ) ORDER BY mw DESC"""
    ).fetchall()
    gas_links_cnt = conn.execute(
        "SELECT COUNT(*) FROM gas_infrastructure WHERE properties_json LIKE '%downstream_power_plants%'"
    ).fetchone()[0]
    top_on = conn.execute(
        "SELECT name, fuel, mw, unit_count, status, tickers FROM plants WHERE region='ON' ORDER BY mw DESC LIMIT 12"
    ).fetchall()
    conn.close()

    assert tx_cnt == 190, f"Expected 190 tx lines, got {tx_cnt}"
    assert sub_cnt == 43, f"Expected 43 subs, got {sub_cnt}"
    assert dc_cnt == 30, f"Expected 30 datacenters, got {dc_cnt}"
    assert enb_cnt == 14, f"Expected 14 Enbridge corridors, got {enb_cnt}"
    assert tc_cnt == 16, f"Expected 16 TC Mainline segments/nodes, got {tc_cnt}"
    assert gl_cnt == 0, f"Expected grid_layers cleared, got {gl_cnt}"
    assert bruce and bruce[2] == 8 and 6232 <= bruce[1] <= 6550 and "TRP.TO" in (bruce[6] or "") and "~30% of Ontario electricity" in (bruce[7] or ""), f"Bruce check failed: {bruce}"
    assert darlington and darlington[2] == 4 and "March 2026" in (darlington[4] or ""), f"Darlington check failed: {darlington}"
    assert pickering and pickering[2] == 4 and 2064 <= pickering[1] <= 2100 and pickering[3] == "refurbishment" and "September 2026" in (pickering[6] or ""), f"Pickering check failed: {pickering}"
    assert len(on_gas_rows) == 9 and all(("TC Mainline" in (r[3] or "") or "TC Canadian Mainline" in (r[3] or "")) and "Enbridge" in (r[3] or "") for r in on_gas_rows), f"Ontario gas dependency check failed: {on_gas_rows}"
    assert gas_links_cnt == 10, f"Expected 10 gas_infrastructure downstream links, got {gas_links_cnt}"

    print(f"Seeded SQL: {SEED_SQL.name} ({len(statements)} stmts, max_stmt={max_stmt} B)")
    print(f"Counts: raw_units={raw_unit_count} -> stations={p_cnt}, tx={tx_cnt}, subs={sub_cnt}, dcs={dc_cnt}, gas={gas_cnt} (enbridge={enb_cnt}, tc_mainline={tc_cnt}, downstream_links={gas_links_cnt}), grid_layers={gl_cnt}")
    print("Bruce audit:", bruce)
    print("Darlington audit:", darlington)
    print("Pickering audit:", pickering)
    print(f"ON gas plants audited: {len(on_gas_rows)}")


if __name__ == "__main__":
    main()
