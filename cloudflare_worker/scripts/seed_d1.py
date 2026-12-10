#!/usr/bin/env python3
"""Compact D1 seeder for Pierre's Power Scraper Cloudflare Worker."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

WORKER_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = WORKER_DIR.parent / "data"
RAW_SNAPSHOT = DATA_DIR / "raw" / "qc_to_ny_(chpe)_20261031_193549.json"
ENRICHMENT_JSON = DATA_DIR / "cache" / "na_grid_enrichment.json"
ENBRIDGE_GEOJSON = DATA_DIR / "enbridge_corridors.geojson"
SCHEMA_SQL = WORKER_DIR / "migrations" / "0001_init.sql"
SEED_SQL = Path(__file__).resolve().parent / "seed.sql"

MAX_STMT_BYTES = 45_000
GRID_CHUNK_CHARS = 32_000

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


def extract_plants(raw: dict) -> list[dict]:
    plants_dict: dict[str, dict] = {}

    for p in raw.get("plants", []):
        coords = p.get("coordinates")
        if not coords or len(coords) != 2:
            continue
        props = p.get("properties", {})
        pid = p.get("id") or props.get("plant_marker_id") or p.get("name")
        if not pid:
            continue
        pid_str = str(pid)
        if pid_str in plants_dict:
            continue

        cap_f = parse_mw(p.get("capacity_mw") if p.get("capacity_mw") is not None else props.get("capacity_mw"))
        fuel = normalize_fuel(props.get("tech_bucket") or p.get("fuel") or "other")
        raw_status = str(props.get("status_bucket") or p.get("status") or "operating").lower()
        status = "operating" if "op" in raw_status else "planned"
        operator = str(props.get("entity_name") or p.get("operator") or "").strip()
        region = normalize_region(props.get("plant_state") or p.get("state") or "")
        name = str(p.get("name") or props.get("plant_name") or "Power Facility").strip()

        plants_dict[pid_str] = {
            "id": pid_str,
            "name": name,
            "fuel": fuel,
            "mw": cap_f,
            "status": status,
            "operator": operator,
            "region": region,
            "lat": round(float(coords[1]), 5),
            "lon": round(float(coords[0]), 5),
            "corridor": derive_corridor(region),
        }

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
        pid_str = str(pid)
        if pid_str in plants_dict:
            continue

        cap_f = parse_mw(props.get("capacity_mw"))
        fuel = normalize_fuel(props.get("tech_bucket") or "other")
        raw_status = str(props.get("status_bucket") or props.get("status") or "operating").lower()
        status = "operating" if "op" in raw_status else "planned"
        operator = str(props.get("entity_name") or props.get("operator") or "").strip()
        region = normalize_region(props.get("plant_state") or props.get("state") or "")
        name = str(props.get("plant_name") or props.get("aeso_name_facility") or "Power Facility").strip()

        plants_dict[pid_str] = {
            "id": pid_str,
            "name": name,
            "fuel": fuel,
            "mw": cap_f,
            "status": status,
            "operator": operator,
            "region": region,
            "lat": round(float(coords[1]), 5),
            "lon": round(float(coords[0]), 5),
            "corridor": derive_corridor(region),
        }

    return list(plants_dict.values())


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
    plants = extract_plants(raw)

    enrichment_obj = json.loads(ENRICHMENT_JSON.read_text(encoding="utf-8"))
    enbridge_obj = json.loads(ENBRIDGE_GEOJSON.read_text(encoding="utf-8"))

    enrichment_min = json.dumps(enrichment_obj, separators=(",", ":"), ensure_ascii=False)
    enbridge_min = json.dumps(enbridge_obj, separators=(",", ":"), ensure_ascii=False)

    enrich_bytes = len(enrichment_min.encode("utf-8"))
    enb_bytes = len(enbridge_min.encode("utf-8"))
    assert enrich_bytes < 1_500_000, f"enrichment row too large: {enrich_bytes}"
    assert enb_bytes < 1_500_000, f"enbridge row too large: {enb_bytes}"

    statements: list[str] = []
    statements.append("DELETE FROM plants;")

    prefix = (
        "INSERT OR REPLACE INTO plants "
        "(id, name, fuel, mw, status, operator, region, lat, lon, corridor) VALUES "
    )
    batch: list[str] = []
    batch_bytes = len(prefix.encode("utf-8")) + 1

    for p in plants:
        tup = (
            f"({sql_str(p['id'])},{sql_str(p['name'])},{sql_str(p['fuel'])},"
            f"{p['mw']},{sql_str(p['status'])},{sql_str(p['operator'])},"
            f"{sql_str(p['region'])},{p['lat']},{p['lon']},{sql_str(p['corridor'])})"
        )
        tup_bytes = len(tup.encode("utf-8")) + 1
        if batch and batch_bytes + tup_bytes > MAX_STMT_BYTES:
            statements.append(prefix + ",".join(batch) + ";")
            batch = []
            batch_bytes = len(prefix.encode("utf-8")) + 1
        batch.append(tup)
        batch_bytes += tup_bytes

    if batch:
        statements.append(prefix + ",".join(batch) + ";")

    for layer_key, payload in (("enrichment", enrichment_min), ("enbridge", enbridge_min)):
        chunks = [payload[i : i + GRID_CHUNK_CHARS] for i in range(0, len(payload), GRID_CHUNK_CHARS)]
        statements.append(
            f"INSERT OR REPLACE INTO grid_layers (key, payload_json, updated_at) "
            f"VALUES ({sql_str(layer_key)}, {sql_str(chunks[0])}, {sql_str(now_iso)});"
        )
        for chunk in chunks[1:]:
            statements.append(
                f"UPDATE grid_layers SET payload_json = payload_json || {sql_str(chunk)} "
                f"WHERE key = {sql_str(layer_key)};"
            )

    max_stmt = max(len(s.encode("utf-8")) for s in statements)
    assert max_stmt < 50_000, f"Statement exceeded 50 KB cap: {max_stmt}"

    SEED_SQL.write_text("\n".join(statements) + "\n", encoding="utf-8")

    # Self-verify against in-memory SQLite using exact schema
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
    for stmt in split_sql_statements(SEED_SQL.read_text(encoding="utf-8")):
        conn.execute(stmt)
    conn.commit()

    p_cnt = conn.execute("SELECT COUNT(*) FROM plants").fetchone()[0]
    e_raw = conn.execute("SELECT payload_json FROM grid_layers WHERE key='enrichment'").fetchone()[0]
    b_raw = conn.execute("SELECT payload_json FROM grid_layers WHERE key='enbridge'").fetchone()[0]
    e_parsed = json.loads(e_raw)
    b_parsed = json.loads(b_raw)
    conn.close()

    assert p_cnt == len(plants) == 1876, f"Expected 1876 plants, got {p_cnt}"
    print(f"Seeded SQL: {SEED_SQL} ({len(statements)} statements, max_stmt={max_stmt} B)")
    print(f"Verified plants={p_cnt}, enrichment_bytes={enrich_bytes} (lines={len(e_parsed.get('transmission_lines', []))}, subs={len(e_parsed.get('substations', []))}, dcs={len(e_parsed.get('datacenters', []))})")
    print(f"Verified enbridge_bytes={enb_bytes} (features={len(b_parsed.get('features', []))})")


if __name__ == "__main__":
    main()
