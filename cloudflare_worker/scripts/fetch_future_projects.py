#!/usr/bin/env python3
"""Offline validator and D1 seeder for curated North American grid future_projects.

Covers four regulatory/demand buckets:
  1. CNSC Nuclear & Fuel Cycle
  2. CER & OEB Gas Expansions
  3. IESO LT1/LT2 & Major Transmission
  4. Hyperscale Datacenter Demand Shocks (>= 100 MW)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile

WORKER_DIR = Path(__file__).resolve().parent.parent
MIGRATIONS = [
    WORKER_DIR / "migrations" / "0001_init.sql",
    WORKER_DIR / "migrations" / "0002_swarm_scores.sql",
    WORKER_DIR / "migrations" / "0003_normalized_assets_and_gas.sql",
    WORKER_DIR / "migrations" / "0004_future_projects_and_fuel_mix.sql",
]

ALLOWED_CATEGORIES = {
    "nuclear",
    "gas_pipeline",
    "transmission",
    "generation_storage",
    "datacenter_load",
}

ALLOWED_STAGES = {
    "proposed",
    "impact_assessment",
    "licensed",
    "approved",
    "under_construction",
    "paused",
}

CURATED_PROJECTS: list[dict] = [
    # 1. CNSC Nuclear & Fuel Cycle
    {
        "id": "cnsc_darlington_smr_1_4",
        "name": "Darlington New Nuclear Project (4x GE-Hitachi BWRX-300 SMRs)",
        "category": "nuclear",
        "stage": "under_construction",
        "mw_delta": 1200.0,
        "capacity_note": "+1,200 MW total (4 x 300 MW BWRX-300 units)",
        "target_year": 2029,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-78.7197, 43.8728],
        "geometry_type": "Point",
        "proponent": "Ontario Power Generation / GE Vernova Hitachi",
        "owners": "Ontario Power Generation Inc. (Crown); GE Vernova Hitachi (OEM)",
        "tickers": "GEV",
        "source_url": "https://www.cnsc-ccsn.gc.ca/eng/reactors/power-plants/nuclear-facilities/darlington-new-nuclear-project/",
        "milestone_notes": "CNSC Licence to Construct reviewed for Unit 1; early site prep & civil excavation underway.",
    },
    {
        "id": "cnsc_bruce_c_expansion",
        "name": "Bruce C New Nuclear Project (Up to 4,800 MW)",
        "category": "nuclear",
        "stage": "impact_assessment",
        "mw_delta": 4800.0,
        "capacity_note": "Up to +4,800 MW baseload nuclear",
        "target_year": 2036,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-81.5920, 44.3260],
        "geometry_type": "Point",
        "proponent": "Bruce Power",
        "owners": "TC Energy (~48.4%), OMERS (~48.4%), Unions (~3.2%)",
        "tickers": "TRP.TO,TRP",
        "source_url": "https://iaac-aeic.gc.ca/050/evaluations/proj/88771",
        "milestone_notes": "Federal Impact Assessment underway alongside IESO transmission integration planning.",
    },
    {
        "id": "cnsc_wesleyville_nuclear",
        "name": "Wesleyville New Nuclear Generation Site (Up to 10,000 MW)",
        "category": "nuclear",
        "stage": "proposed",
        "mw_delta": 10000.0,
        "capacity_note": "Up to +10,000 MW greenfield Lake Ontario site",
        "target_year": 2038,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-78.4045, 43.9242],
        "geometry_type": "Point",
        "proponent": "Ontario Power Generation / Port Hope",
        "owners": "Ontario Power Generation Inc. (Crown)",
        "tickers": "",
        "source_url": "https://www.opg.com/projects-services/projects/nuclear/wesleyville/",
        "milestone_notes": "OPG-owned zoned lakeshore site undergoing early community & municipal feasibility discussions.",
    },
    {
        "id": "cnsc_pickering_b_refurb",
        "name": "Pickering B Refurbishment Program (Units 5-8)",
        "category": "nuclear",
        "stage": "approved",
        "mw_delta": 2100.0,
        "capacity_note": "+2,100 MW restored zero-emissions baseload for +30 years",
        "target_year": 2035,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-79.0649, 43.8108],
        "geometry_type": "Point",
        "proponent": "Ontario Power Generation",
        "owners": "Ontario Power Generation Inc. (Crown)",
        "tickers": "",
        "source_url": "https://www.opg.com/projects-services/projects/nuclear/pickering-refurbishment/",
        "milestone_notes": "Province-backed refurbishment initiation for Units 5-8; Pickering A (Units 1-4) permanently retired.",
    },
    {
        "id": "cnsc_chalk_river_mmr",
        "name": "Chalk River Micro Modular Reactor (MMR) Demonstration",
        "category": "nuclear",
        "stage": "paused",
        "mw_delta": 5.0,
        "capacity_note": "5 MWe / 15 MWth demonstrator (paused following GFP restructuring)",
        "target_year": 2030,
        "corridor": "ON-QC",
        "region": "ON",
        "coordinates": [-77.3610, 46.0505],
        "geometry_type": "Point",
        "proponent": "Global First Power / CNL",
        "owners": "Atomic Energy of Canada Ltd. (site) / USNC-GFP (restructured)",
        "tickers": "",
        "source_url": "https://www.cnsc-ccsn.gc.ca/eng/reactors/research-reactors/other-reactor-facilities/global-first-power/",
        "milestone_notes": "Licence to Prepare Site review paused following vendor bankruptcy/restructuring.",
    },
    {
        "id": "cnsc_cameco_port_hope",
        "name": "Cameco Port Hope Conversion Facility & UF6 Relicensing",
        "category": "nuclear",
        "stage": "licensed",
        "mw_delta": 0.0,
        "capacity_note": "Primary Western UF6 & UO2 CANDU/SMR nuclear fuel conversion hub",
        "target_year": 2027,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-78.2940, 43.9445],
        "geometry_type": "Point",
        "proponent": "Cameco Corporation",
        "owners": "Cameco Corporation (100%)",
        "tickers": "CCO.TO,CCJ",
        "source_url": "https://www.cnsc-ccsn.gc.ca/eng/uranium/processing-facilities/port-hope/",
        "milestone_notes": "CNSC operating licence & Vision in Motion remediation supporting North American SMR/CANDU fuel supply.",
    },
    # 2. CER & OEB Gas Expansions
    {
        "id": "cer_tc_mainline_eastern_triangle",
        "name": "TC Canadian Mainline Eastern Triangle Compression & Capacity Enhancement",
        "category": "gas_pipeline",
        "stage": "approved",
        "mw_delta": 0.0,
        "capacity_note": "+200-350 TJ/d Eastern Ontario & GTA gas peaking deliverability",
        "target_year": 2027,
        "corridor": "ON-QC",
        "region": "ON",
        "coordinates": [-76.8400, 44.1450],
        "geometry_type": "Point",
        "proponent": "TC Energy (TransCanada PipeLines Ltd.)",
        "owners": "TC Energy Corporation (100%)",
        "tickers": "TRP.TO,TRP",
        "source_url": "https://www.cer-rec.gc.ca/en/applications-hearings/view-applications-projects/",
        "milestone_notes": "CER-regulated compressor & station upgrades reinforcing Napanee/Lennox/GTA gas supply ahead of nuclear refurbs.",
    },
    {
        "id": "cer_tc_mainline_gta_maple_parkway",
        "name": "TC Canadian Mainline GTA Maple-Parkway Looping & Metering Upgrade",
        "category": "gas_pipeline",
        "stage": "under_construction",
        "mw_delta": 0.0,
        "capacity_note": "Upstream custody-transfer reliability for GTA/York/Halton gas turbines",
        "target_year": 2027,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-79.6150, 43.7520],
        "geometry_type": "Point",
        "proponent": "TC Energy (TransCanada PipeLines Ltd.)",
        "owners": "TC Energy Corporation (100%)",
        "tickers": "TRP.TO,TRP",
        "source_url": "https://www.cer-rec.gc.ca/en/data-analysis/facilities-we-regulate/pipeline-profiles/natural-gas/canadian-mainline/",
        "milestone_notes": "Enhances pressure integrity between Parkway West, Maple, and Vaughan compression.",
    },
    {
        "id": "oeb_enbridge_dawn_parkway",
        "name": "Enbridge Dawn-to-Parkway System Expansion & Compressor Reinforcement",
        "category": "gas_pipeline",
        "stage": "approved",
        "mw_delta": 0.0,
        "capacity_note": "+380-500 TJ/d incremental Dawn -> GTA transport capability",
        "target_year": 2027,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-80.1720, 43.3460],
        "geometry_type": "Point",
        "proponent": "Enbridge Gas Inc.",
        "owners": "Enbridge Inc. (100%)",
        "tickers": "ENB.TO,ENB",
        "source_url": "https://www.oeb.ca/industry/applications-oeb",
        "milestone_notes": "OEB Leave-to-Construct corridor upgrades supporting GTA growth and LT1/LT2 gas peakers.",
    },
    {
        "id": "oeb_enbridge_dawn_hub_storage",
        "name": "Enbridge Dawn Hub Storage & Compression Deliverability Expansion",
        "category": "gas_pipeline",
        "stage": "proposed",
        "mw_delta": 0.0,
        "capacity_note": "+20 Bcf peaking withdrawal deliverability at Dawn Hub",
        "target_year": 2028,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-82.1380, 42.7350],
        "geometry_type": "Point",
        "proponent": "Enbridge Gas Inc.",
        "owners": "Enbridge Inc. (100%)",
        "tickers": "ENB.TO,ENB",
        "source_url": "https://www.enbridgegas.com/storage-transportation",
        "milestone_notes": "Supports winter multi-day nuclear outage & gas peaker swing demand.",
    },
    # 3. IESO LT1/LT2 & Major Transmission
    {
        "id": "ieso_lt1_oneida_bess",
        "name": "Oneida Energy Storage Project (250 MW / 1,000 MWh BESS)",
        "category": "generation_storage",
        "stage": "under_construction",
        "mw_delta": 250.0,
        "capacity_note": "+250 MW / 1,000 MWh grid-scale battery storage (IESO LT1)",
        "target_year": 2026,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-79.9980, 43.0050],
        "geometry_type": "Point",
        "proponent": "Northland Power / NRStor / Six Nations",
        "owners": "Northland Power Inc. (72%), NRStor, Six Nations Development Corp.",
        "tickers": "NPI.TO",
        "source_url": "https://www.ieso.ca/en/Sector-Participants/Resource-Acquisition-and-Contracts/Long-Term-RFP",
        "milestone_notes": "Canada's largest battery storage project connecting into Hydro One Jarvis 230 kV.",
    },
    {
        "id": "ieso_lt1_cpx_upgrades",
        "name": "Capital Power Goreway & York Energy LT1 Peaking & Efficiency Upgrades",
        "category": "generation_storage",
        "stage": "under_construction",
        "mw_delta": 127.0,
        "capacity_note": "+127 MW dispatchable capacity expansion (Goreway + York LT1)",
        "target_year": 2026,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-79.6800, 43.7380],
        "geometry_type": "Point",
        "proponent": "Capital Power Corp.",
        "owners": "Capital Power Corporation (100%)",
        "tickers": "CPX.TO",
        "source_url": "https://www.capitalpower.com/operations/ontario-growth/",
        "milestone_notes": "Selected under IESO Expedited/LT1 procurement to bolster GTA peak reliability.",
    },
    {
        "id": "ieso_lt2_dispatchable_portfolio",
        "name": "IESO LT2 Dispatchable Generation & Long-Duration Storage Window (2,000+ MW Target)",
        "category": "generation_storage",
        "stage": "proposed",
        "mw_delta": 2000.0,
        "capacity_note": "+2,000 MW dispatchable & non-emitting energy/capacity procurement",
        "target_year": 2030,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-79.3832, 43.6532],
        "geometry_type": "Point",
        "proponent": "IESO / Merchant IPPs (Capital Power, TransAlta, Northland)",
        "owners": "Contracted IPP Portfolio (CPX.TO / TA.TO / NPI.TO)",
        "tickers": "CPX.TO,TA.TO,NPI.TO",
        "source_url": "https://www.ieso.ca/en/Sector-Participants/Resource-Acquisition-and-Contracts/Long-Term-2-RFP",
        "milestone_notes": "Covers new dispatchable peaking, hydro uprates, and long-duration storage.",
    },
    {
        "id": "tx_hydro_one_waasigan",
        "name": "Hydro One Waasigan Transmission Line (230 kV Lakehead - Mackenzie - Dryden)",
        "category": "transmission",
        "stage": "under_construction",
        "mw_delta": 350.0,
        "capacity_note": "+350 MW transfer capability into Northwestern Ontario mining/grid",
        "target_year": 2027,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [[-89.380, 48.460], [-91.610, 48.760], [-92.837, 49.780]],
        "geometry_type": "LineString",
        "proponent": "Hydro One Networks Inc. / First Nations Partners",
        "owners": "Hydro One Ltd. / Gwayakocchigewin LP",
        "tickers": "H.TO",
        "source_url": "https://www.hydroone.com/about/corporate-information/major-projects/waasigan",
        "milestone_notes": "OEB Section 92 approved; double-circuit 230 kV line under active construction.",
    },
    {
        "id": "tx_hydro_one_sw_ontario",
        "name": "Hydro One Chatham-Lakeshore & St. Clair 230/500 kV Southwest Reinforcement",
        "category": "transmission",
        "stage": "under_construction",
        "mw_delta": 400.0,
        "capacity_note": "+400 MW bulk supply for Windsor-Essex EV/industrial/greenhouse growth",
        "target_year": 2028,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [[-82.890, 42.260], [-82.180, 42.405], [-81.840, 42.840]],
        "geometry_type": "LineString",
        "proponent": "Hydro One Networks Inc.",
        "owners": "Hydro One Ltd. (100%)",
        "tickers": "H.TO",
        "source_url": "https://www.hydroone.com/about/corporate-information/major-projects/chatham-to-lakeshore",
        "milestone_notes": "Pairs Chatham-Lakeshore 230 kV with St. Clair & Longwood-Lakeshore 500 kV corridor builds.",
    },
    {
        "id": "tx_hydro_one_eastern_gta_500kv",
        "name": "Hydro One Bowmanville-GTA & Eastern Ontario 500 kV Bulk Reinforcement",
        "category": "transmission",
        "stage": "approved",
        "mw_delta": 1500.0,
        "capacity_note": "Unlock +1,500 MW Eastern -> GTA nuclear/SMR & QC import transfer",
        "target_year": 2030,
        "corridor": "ON-QC",
        "region": "ON",
        "coordinates": [[-78.710, 43.920], [-77.380, 44.200], [-75.690, 45.280]],
        "geometry_type": "LineString",
        "proponent": "Hydro One Networks Inc.",
        "owners": "Hydro One Ltd. (100%)",
        "tickers": "H.TO",
        "source_url": "https://www.hydroone.com/about/corporate-information/major-projects",
        "milestone_notes": "Priority IESO bulk transmission build relieving Pickering/Darlington -> GTA corridors.",
    },
    # 4. Hyperscale Datacenter Demand Shocks (>= 100 MW)
    {
        "id": "dc_load_gta_west_ai",
        "name": "GTA West / Brampton-Mississauga Hyperscale AI Cluster Queue",
        "category": "datacenter_load",
        "stage": "proposed",
        "mw_delta": -320.0,
        "capacity_note": "-320 MW net AI/cloud load shock queued in GTA West",
        "target_year": 2028,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-79.6850, 43.6850],
        "geometry_type": "Point",
        "proponent": "Hyperscale Cloud & Colo Developers (Equinix / Digital Realty / Microsoft)",
        "owners": "Microsoft Corp. / Equinix / Digital Realty",
        "tickers": "MSFT,EQIX,DLR,H.TO",
        "source_url": "https://www.ieso.ca/en/Sector-Participants/Planning-and-Forecasting/Annual-Planning-Outlook",
        "milestone_notes": "Requires Parkway-area substation bay expansion and firm IESO resource adequacy.",
    },
    {
        "id": "dc_load_ottawa_kanata_ai",
        "name": "Ottawa / Kanata North Sovereign Cloud & AI Campus Expansion",
        "category": "datacenter_load",
        "stage": "approved",
        "mw_delta": -150.0,
        "capacity_note": "-150 MW high-density AI/cloud load near Hawthorne 230/500 kV",
        "target_year": 2027,
        "corridor": "ON-QC",
        "region": "ON",
        "coordinates": [-75.9100, 45.3450],
        "geometry_type": "Point",
        "proponent": "Cloud & Sovereign Compute Consortium (AWS / Microsoft / Hydro Ottawa)",
        "owners": "Amazon.com Inc. / Microsoft Corp.",
        "tickers": "AMZN,MSFT,H.TO",
        "source_url": "https://www.ieso.ca/en/Powering-Tomorrow/Planning/Eastern-Ontario",
        "milestone_notes": "Directly leverages Ottawa-Quebec HVDC/AC import corridor via Hawthorne TS.",
    },
    {
        "id": "dc_load_montreal_south_shore",
        "name": "Montreal / Beauharnois-Varennes Hyperscale AI Load Block",
        "category": "datacenter_load",
        "stage": "impact_assessment",
        "mw_delta": -450.0,
        "capacity_note": "-450 MW queued Hydro-Québec 120 kV+ AI/cloud load allocations",
        "target_year": 2028,
        "corridor": "QC-NY",
        "region": "QC",
        "coordinates": [-73.5800, 45.4150],
        "geometry_type": "Point",
        "proponent": "Hyperscale AI Operators / Hydro-Québec Industrial Allocation",
        "owners": "Amazon.com Inc. / Alphabet Inc. / Digital Realty",
        "tickers": "AMZN,GOOGL,DLR",
        "source_url": "https://www.hydroquebec.com/business/energy-allocations/",
        "milestone_notes": "Large industrial blocks competing directly for winter Hydro-Québec peaking exports to NY/NE/ON.",
    },
    {
        "id": "dc_load_niagara_sw_industrial",
        "name": "SW Ontario / Niagara-Nanticoke Compute & Battery-Industrial Load Shock",
        "category": "datacenter_load",
        "stage": "proposed",
        "mw_delta": -500.0,
        "capacity_note": "-500 MW queued hyperscale/industrial transmission load",
        "target_year": 2029,
        "corridor": "ON-MI",
        "region": "ON",
        "coordinates": [-80.0500, 42.8150],
        "geometry_type": "Point",
        "proponent": "Hyperscale & Industrial Load Applicants",
        "owners": "Hydro One Transmission Interconnection Queue",
        "tickers": "H.TO",
        "source_url": "https://www.ieso.ca/en/Sector-Participants/Connection-Process",
        "milestone_notes": "Taps former Nanticoke 500 kV collector infrastructure to avoid GTA congestion.",
    },
]


def sql_str(val: object) -> str:
    if val is None:
        return "NULL"
    return "'" + str(val).replace("\x00", "").replace("'", "''") + "'"


def validate_and_normalize_projects(now_iso: str) -> list[dict]:
    normalized: list[dict] = []
    for p in CURATED_PROJECTS:
        cat = p["category"]
        stage = p["stage"]
        assert cat in ALLOWED_CATEGORIES, f"Invalid category: {cat}"
        assert stage in ALLOWED_STAGES, f"Invalid stage: {stage}"
        assert str(p["source_url"]).startswith("https://"), f"Invalid source_url: {p['id']}"

        gtype = p["geometry_type"]
        coords = p["coordinates"]
        if gtype == "Point":
            assert len(coords) == 2, f"Bad Point coords: {p['id']}"
            lon, lat = float(coords[0]), float(coords[1])
            geom = {"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]}
        elif gtype == "LineString":
            assert len(coords) >= 2, f"Bad LineString coords: {p['id']}"
            lat = sum(float(pt[1]) for pt in coords) / len(coords)
            lon = sum(float(pt[0]) for pt in coords) / len(coords)
            geom = {"type": "LineString", "coordinates": [[round(float(x[0]), 5), round(float(x[1]), 5)] for x in coords]}
        else:
            raise ValueError(f"Unsupported geometry_type {gtype}")

        normalized.append(
            {
                "id": p["id"],
                "name": p["name"],
                "category": cat,
                "stage": stage,
                "mw_delta": round(float(p["mw_delta"]), 1),
                "capacity_note": p["capacity_note"],
                "target_year": int(p["target_year"]),
                "corridor": p["corridor"],
                "region": p["region"],
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "geometry_json": json.dumps(geom, separators=(",", ":"), ensure_ascii=False),
                "proponent": p["proponent"],
                "owners": p["owners"],
                "tickers": p["tickers"],
                "source_url": p["source_url"],
                "milestone_notes": p["milestone_notes"],
                "updated_at": now_iso,
            }
        )

    all_tickers = ",".join(r["tickers"] for r in normalized)
    for req_ticker in ("TRP.TO", "ENB.TO", "H.TO", "CCO.TO", "GEV", "CPX.TO"):
        assert req_ticker in all_tickers, f"Missing required ticker: {req_ticker}"

    return normalized


def build_sql(projects: list[dict]) -> str:
    cols = [
        "id", "name", "category", "stage", "mw_delta", "capacity_note", "target_year",
        "corridor", "region", "lat", "lon", "geometry_json", "proponent", "owners",
        "tickers", "source_url", "milestone_notes", "updated_at",
    ]
    stmts = ["DELETE FROM future_projects;"]
    prefix = f"INSERT OR REPLACE INTO future_projects ({', '.join(cols)}) VALUES "
    batch: list[str] = []
    batch_bytes = len(prefix.encode("utf-8")) + 1

    for r in projects:
        tup = (
            f"({sql_str(r['id'])},{sql_str(r['name'])},{sql_str(r['category'])},{sql_str(r['stage'])},"
            f"{r['mw_delta']},{sql_str(r['capacity_note'])},{r['target_year']},{sql_str(r['corridor'])},"
            f"{sql_str(r['region'])},{r['lat']},{r['lon']},{sql_str(r['geometry_json'])},"
            f"{sql_str(r['proponent'])},{sql_str(r['owners'])},{sql_str(r['tickers'])},"
            f"{sql_str(r['source_url'])},{sql_str(r['milestone_notes'])},{sql_str(r['updated_at'])})"
        )
        tup_bytes = len(tup.encode("utf-8")) + 1
        if batch and batch_bytes + tup_bytes > 42_000:
            stmts.append(prefix + ",".join(batch) + ";")
            batch = []
            batch_bytes = len(prefix.encode("utf-8")) + 1
        batch.append(tup)
        batch_bytes += tup_bytes

    if batch:
        stmts.append(prefix + ",".join(batch) + ";")
    return "\n".join(stmts) + "\n"


def self_verify_sqlite(sql_text: str) -> dict[str, int]:
    conn = sqlite3.connect(":memory:")
    for mig in MIGRATIONS:
        conn.executescript(mig.read_text(encoding="utf-8"))
    conn.executescript(sql_text)
    rows = conn.execute("SELECT category, COUNT(*) FROM future_projects GROUP BY category ORDER BY category").fetchall()
    conn.close()
    counts = {cat: cnt for cat, cnt in rows}
    assert counts.get("nuclear", 0) >= 6
    assert counts.get("gas_pipeline", 0) >= 4
    assert counts.get("generation_storage", 0) + counts.get("transmission", 0) >= 5
    assert counts.get("datacenter_load", 0) >= 4
    return counts


def execute_wrangler_sql(sql_file: Path, remote: bool) -> None:
    npx = shutil.which("npx") or "npx"
    cmd = [npx, "wrangler", "d1", "execute", "power-scraper-db"]
    cmd.append("--remote" if remote else "--local")
    cmd.extend(["--file", str(sql_file)])
    res = subprocess.run(cmd, cwd=str(WORKER_DIR), check=True, capture_output=True, text=True)
    print(f"Wrangler D1 ({'remote' if remote else 'local'}) OK ({len(res.stdout)} chars)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and seed curated future_projects into D1.")
    parser.add_argument("--apply-local", action="store_true", help="Apply to local D1 via wrangler")
    parser.add_argument("--apply-remote", action="store_true", help="Apply to remote D1 via wrangler")
    args = parser.parse_args()

    now_iso = datetime.now(timezone.utc).isoformat()
    projects = validate_and_normalize_projects(now_iso)
    sql_text = build_sql(projects)
    counts = self_verify_sqlite(sql_text)
    print(f"Validated {len(projects)} future_projects across categories={counts}")

    if args.apply_local or args.apply_remote:
        with tempfile.TemporaryDirectory() as td:
            tmp_sql = Path(td) / "seed_future_projects.sql"
            tmp_sql.write_text(sql_text, encoding="utf-8")
            if args.apply_local:
                execute_wrangler_sql(tmp_sql, remote=False)
            if args.apply_remote:
                execute_wrangler_sql(tmp_sql, remote=True)


if __name__ == "__main__":
    main()
