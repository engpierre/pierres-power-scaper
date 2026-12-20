import {
  checkAuthRateLimit,
  clearSessionCookie,
  createSessionCookie,
  timingSafeEqualStrings,
  verifySessionCookie,
} from "./auth.js";
import { answerGridQuery, generateAreaBluf, isWithinFreshnessWindow, resolveGridBriefWithFallback } from "./brief.js";
import { handleHifldHvLines } from "./gis.js";
import { fetchIesoTelemetry, mergeLastKnownGoodTelemetry } from "./ieso.js";
import { loadMarketSignalsFromDb } from "./signals.js";

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Authorization, Content-Type",
};

const ALLOWED_STANCES = new Set(["bullish", "watch", "neutral", "caution"]);
const MAX_INGEST_BYTES = 200 * 1024;

function normalizeSwarmScoreRow(rawScore, index) {
  if (!rawScore || typeof rawScore !== "object" || Array.isArray(rawScore)) {
    throw new Error(`scores[${index}] must be an object`);
  }
  const corridorId = typeof rawScore.corridor_id === "string" ? rawScore.corridor_id.trim().toLowerCase() : "";
  if (!corridorId || corridorId.length > 80) {
    throw new Error(`scores[${index}].corridor_id invalid`);
  }
  const corridorName = typeof rawScore.corridor_name === "string" ? rawScore.corridor_name.trim() : "";
  if (!corridorName || corridorName.length > 160) {
    throw new Error(`scores[${index}].corridor_name invalid`);
  }
  const riskScore = Number(rawScore.risk_score);
  const oppScore = Number(rawScore.opportunity_score);
  if (!Number.isFinite(riskScore) || riskScore < 0 || riskScore > 100) {
    throw new Error(`scores[${index}].risk_score must be 0-100`);
  }
  if (!Number.isFinite(oppScore) || oppScore < 0 || oppScore > 100) {
    throw new Error(`scores[${index}].opportunity_score must be 0-100`);
  }
  const stance = typeof rawScore.stance === "string" ? rawScore.stance.trim().toLowerCase() : "";
  if (!ALLOWED_STANCES.has(stance)) {
    throw new Error(`scores[${index}].stance invalid`);
  }
  const summary = typeof rawScore.summary === "string" ? rawScore.summary.replace(/\s+/g, " ").trim() : "";
  if (!summary || summary.length > 400) {
    throw new Error(`scores[${index}].summary must be 1-400 chars`);
  }
  const rawDrivers = rawScore.drivers === undefined ? [] : rawScore.drivers;
  if (!Array.isArray(rawDrivers)) {
    throw new Error(`scores[${index}].drivers must be an array`);
  }
  const drivers = [];
  for (const d of rawDrivers.slice(0, 5)) {
    const s = typeof d === "string" ? d.replace(/\s+/g, " ").trim() : "";
    if (!s) continue;
    drivers.push(s.slice(0, 160));
  }
  return {
    corridor_id: corridorId,
    corridor_name: corridorName,
    risk_score: Math.round(riskScore * 10) / 10,
    opportunity_score: Math.round(oppScore * 10) / 10,
    stance,
    summary,
    drivers_json: JSON.stringify(drivers),
  };
}

function jsonResponse(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...CORS_HEADERS,
      ...extraHeaders,
    },
  });
}

async function verifyBearerToken(request, expectedToken) {
  if (!expectedToken) return false;
  const auth = request.headers.get("Authorization") || "";
  if (!auth.startsWith("Bearer ")) return false;
  const provided = auth.slice(7).trim();
  if (!provided) return false;
  return timingSafeEqualStrings(provided, expectedToken);
}

async function isAuthenticated(request, env) {
  const hasSession = await verifySessionCookie(request, env.SESSION_SECRET);
  if (hasSession) return true;
  return verifyBearerToken(request, env.ADMIN_REFRESH_TOKEN);
}

async function sha256ShortHex(input) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(String(input || "")));
  const bytes = new Uint8Array(digest);
  let hex = "";
  for (let i = 0; i < 12; i += 1) {
    hex += bytes[i].toString(16).padStart(2, "0");
  }
  return hex;
}

function etagMatches(ifNoneMatchHeader, etag) {
  if (!ifNoneMatchHeader || !etag) return false;
  const cleanTarget = etag.replace(/^W\//i, "").replace(/"/g, "").trim();
  for (const part of String(ifNoneMatchHeader).split(",")) {
    const token = part.trim();
    if (token === "*") return true;
    const cleanToken = token.replace(/^W\//i, "").replace(/"/g, "").trim();
    if (cleanToken && cleanToken === cleanTarget) return true;
  }
  return false;
}

function toGeoJsonFeature(row, extraProps) {
  let props = {};
  let geometry = null;
  try { props = JSON.parse(row.properties_json || "{}"); } catch {}
  try { geometry = JSON.parse(row.geometry_json || "null"); } catch {}
  return {
    type: "Feature",
    properties: {
      ...props,
      ...extraProps,
      owners: row.owners || props.owners || "",
      tickers: row.tickers || props.tickers || props.ticker || "",
      status: row.status || props.status || "Operational",
      source: row.source || props.source || "",
      updated_at: row.updated_at || null,
    },
    geometry,
  };
}

const mapTxFeature = (r) =>
  toGeoJsonFeature(r, {
    id: r.id,
    name: r.name,
    voltage_kv: r.voltage_kv,
    volt_class: r.volt_class,
    is_hvdc: Boolean(r.is_hvdc),
    type: r.line_type,
    capacity_mw: r.capacity_mw,
    operator: r.operator,
    description: r.description,
  });

const mapSubFeature = (r) =>
  toGeoJsonFeature(r, {
    id: r.id,
    name: r.name,
    voltage_kv: r.voltage_kv,
    volt_class: r.volt_class,
    operator: r.operator,
    type: r.substation_type,
    circuits: r.circuits,
    state: r.region,
    country: r.country,
  });

const mapDcFeature = (r) =>
  toGeoJsonFeature(r, {
    id: r.id,
    name: r.name,
    operator: r.operator,
    capacity_mw: r.capacity_mw,
    metro: r.metro,
    state: r.region,
    country: r.country,
    type: r.dc_type,
  });

const mapGasFeature = (r) =>
  toGeoJsonFeature(r, {
    id: r.id,
    name: r.name,
    system: r.system,
    asset_kind: r.asset_kind,
    operator: r.operator,
    commodity: r.commodity,
    capacity: r.capacity,
    length_km: r.length_km,
    region: r.region,
    stroke: r.stroke,
    stroke_width: r.stroke_width,
    description: r.description,
  });

const mapFutureProjectFeature = (r) => {
  let geometry = null;
  try { geometry = JSON.parse(r.geometry_json || "null"); } catch {}
  return {
    type: "Feature",
    properties: {
      id: r.id,
      name: r.name,
      category: r.category,
      stage: r.stage,
      statutory_status: r.statutory_status || "",
      regulator_name: r.regulator_name || "",
      mw_delta: r.mw_delta,
      capacity_note: r.capacity_note,
      target_year: r.target_year,
      corridor: r.corridor,
      region: r.region,
      lat: r.lat,
      lon: r.lon,
      proponent: r.proponent,
      owners: r.owners || "",
      tickers: r.tickers || "",
      source_url: r.source_url,
      milestone_notes: r.milestone_notes || "",
      updated_at: r.updated_at || null,
    },
    geometry,
  };
};

function parseTelemetryRow(telRow, nowMs = Date.now()) {
  if (!telRow) return null;
  let interties = null;
  let summary = null;
  let fuelMix = null;
  try { interties = JSON.parse(telRow.interties_json || "{}"); } catch {}
  try { summary = JSON.parse(telRow.raw_summary_json || "{}"); } catch {}
  try {
    if (telRow.fuel_mix_json) fuelMix = JSON.parse(telRow.fuel_mix_json);
    else if (summary?.fuel_mix) fuelMix = summary.fuel_mix;
  } catch {}
  return {
    obs_date: telRow.obs_date,
    ontario_demand_mw: telRow.ontario_demand_mw,
    peak_demand_mw: telRow.peak_demand_mw,
    demand: summary?.demand || null,
    interties,
    fuel_mix: fuelMix,
    carried_forward_feeds: Array.isArray(summary?.carried_forward_feeds) ? summary.carried_forward_feeds : [],
    stale: !isWithinFreshnessWindow(telRow.created_at, nowMs),
    created_at: telRow.created_at,
  };
}

function parseBriefRow(briefRow, nowMs = Date.now()) {
  if (!briefRow?.payload_json) return null;
  try {
    const parsed = JSON.parse(briefRow.payload_json);
    const refTs = briefRow.created_at || parsed.generated_at_utc;
    const within120h = isWithinFreshnessWindow(refTs, nowMs);
    const computedStale = !within120h || Boolean(parsed.used_fallback);
    return {
      ...parsed,
      brief_date: briefRow.brief_date || parsed.brief_date,
      stale: computedStale,
    };
  } catch {
    return null;
  }
}

function mapSwarmScoreRow(row) {
  let drivers = [];
  try {
    const parsed = JSON.parse(row.drivers_json || "[]");
    if (Array.isArray(parsed)) drivers = parsed;
  } catch {}
  return {
    corridor_id: row.corridor_id,
    corridor_name: row.corridor_name,
    risk_score: Number(row.risk_score || 0),
    opportunity_score: Number(row.opportunity_score || 0),
    stance: row.stance,
    summary: row.summary,
    drivers,
    drivers_json: row.drivers_json,
    agent_run_id: row.agent_run_id,
    updated_at: row.updated_at,
  };
}

async function loadTopologyFingerprint(db) {
  const row = await db
    .prepare(
      `SELECT
        (SELECT COUNT(*) FROM plants) AS p_cnt,
        (SELECT MAX(updated_at) FROM plants) AS p_upd,
        (SELECT COUNT(*) FROM transmission_lines) AS tx_cnt,
        (SELECT MAX(updated_at) FROM transmission_lines) AS tx_upd,
        (SELECT COUNT(*) FROM substations) AS sub_cnt,
        (SELECT MAX(updated_at) FROM substations) AS sub_upd,
        (SELECT COUNT(*) FROM datacenters) AS dc_cnt,
        (SELECT MAX(updated_at) FROM datacenters) AS dc_upd,
        (SELECT COUNT(*) FROM gas_infrastructure WHERE source='enbridge_corridors') AS enb_cnt,
        (SELECT COUNT(*) FROM gas_infrastructure WHERE system='TC Canadian Mainline') AS tc_cnt,
        (SELECT MAX(updated_at) FROM gas_infrastructure) AS gas_upd,
        (SELECT COUNT(*) FROM future_projects) AS fp_cnt,
        (SELECT MAX(updated_at) FROM future_projects) AS fp_upd`
    )
    .first();

  const rawKey = [
    row?.p_cnt || 0, row?.p_upd || "",
    row?.tx_cnt || 0, row?.tx_upd || "",
    row?.sub_cnt || 0, row?.sub_upd || "",
    row?.dc_cnt || 0, row?.dc_upd || "",
    row?.enb_cnt || 0, row?.tc_cnt || 0, row?.gas_upd || "",
    row?.fp_cnt || 0, row?.fp_upd || "",
  ].join("|");

  const shortHex = await sha256ShortHex(rawKey);
  const maxUpd = [row?.p_upd, row?.tx_upd, row?.sub_upd, row?.dc_upd, row?.gas_upd, row?.fp_upd]
    .filter(Boolean)
    .sort()
    .pop() || new Date().toISOString();

  return {
    etag: `"topo-${shortHex}"`,
    maxUpdatedAt: maxUpd,
    counts: {
      plants: Number(row?.p_cnt || 0),
      transmission_lines: Number(row?.tx_cnt || 0),
      substations: Number(row?.sub_cnt || 0),
      datacenters: Number(row?.dc_cnt || 0),
      enbridge: Number(row?.enb_cnt || 0),
      tc_mainline: Number(row?.tc_cnt || 0),
      future_projects: Number(row?.fp_cnt || 0),
    },
  };
}

async function loadSeededInfrastructureCounts(db) {
  const [plantCountRow, fuelRows, txRow, subRow, dcRow, gasRows, fpRows] = await Promise.all([
    db.prepare("SELECT COUNT(*) AS cnt, ROUND(COALESCE(SUM(mw), 0), 1) AS total_mw FROM plants").first(),
    db.prepare("SELECT fuel, COUNT(*) AS cnt, ROUND(COALESCE(SUM(mw), 0), 1) AS mw FROM plants GROUP BY fuel ORDER BY cnt DESC").all(),
    db.prepare("SELECT COUNT(*) AS cnt, MAX(updated_at) AS upd FROM transmission_lines").first(),
    db.prepare("SELECT COUNT(*) AS cnt, MAX(updated_at) AS upd FROM substations").first(),
    db.prepare("SELECT COUNT(*) AS cnt, MAX(updated_at) AS upd FROM datacenters").first(),
    db.prepare("SELECT source, COUNT(*) AS cnt, MAX(updated_at) AS upd FROM gas_infrastructure GROUP BY source").all(),
    db.prepare("SELECT id, name, category, stage, statutory_status, regulator_name, mw_delta, corridor FROM future_projects ORDER BY ABS(COALESCE(mw_delta, 0)) DESC LIMIT 8").all(),
  ]);

  let gasTotalCount = 0;
  let enbridgeCorridorsCount = 0;
  let layersUpdatedAt = null;
  for (const cand of [txRow?.upd, subRow?.upd, dcRow?.upd]) {
    if (cand && (!layersUpdatedAt || cand > layersUpdatedAt)) layersUpdatedAt = cand;
  }
  for (const r of gasRows.results || []) {
    const cnt = Number(r.cnt || 0);
    gasTotalCount += cnt;
    if (r.source === "enbridge_corridors") enbridgeCorridorsCount += cnt;
    if (r.upd && (!layersUpdatedAt || r.upd > layersUpdatedAt)) layersUpdatedAt = r.upd;
  }

  const fuelBreakdown = {};
  for (const r of fuelRows.results || []) {
    fuelBreakdown[r.fuel || "other"] = {
      count: Number(r.cnt || 0),
      mw: Number(r.mw || 0),
    };
  }

  return {
    plants_count: Number(plantCountRow?.cnt || 0),
    total_capacity_mw: Number(plantCountRow?.total_mw || 0),
    lines_count: Number(txRow?.cnt || 0),
    substations_count: Number(subRow?.cnt || 0),
    datacenters_count: Number(dcRow?.cnt || 0),
    enbridge_corridors_count: enbridgeCorridorsCount || gasTotalCount,
    gas_infrastructure_count: gasTotalCount,
    future_projects_summary: (fpRows.results || []).map((r) => ({
      name: r.name,
      category: r.category,
      stage: r.stage,
      statutory_status: r.statutory_status || "",
      regulator_name: r.regulator_name || "",
      mw_delta: r.mw_delta,
      corridor: r.corridor,
    })),
    fuel_breakdown: fuelBreakdown,
    layers_updated_at: layersUpdatedAt,
  };
}

export async function runIngest(env, { trigger = "scheduled" } = {}) {
  const startedMs = Date.now();
  const startedIso = new Date(startedMs).toISOString();
  const runId = `ps-${startedIso.replace(/[:.]/g, "-")}`;

  const [fresh, infra, prevTelRow] = await Promise.all([
    fetchIesoTelemetry(),
    loadSeededInfrastructureCounts(env.DB),
    env.DB.prepare(
      "SELECT obs_date, ontario_demand_mw, peak_demand_mw, interties_json, raw_summary_json, fuel_mix_json, created_at FROM telemetry_daily ORDER BY created_at DESC LIMIT 1"
    ).first(),
  ]);

  const { feedsOk, feedsFailed } = fresh;
  const previousParsed = parseTelemetryRow(prevTelRow, startedMs);
  const merged = mergeLastKnownGoodTelemetry(fresh, previousParsed, startedIso.slice(0, 10));
  const { obsDate, demand, interties, fuelMix, carriedForwardFeeds } = merged;

  const compactInterties = interties
    ? {
        doc_date: interties.doc_date,
        as_of: interties.as_of || interties.doc_date,
        carried_forward: Boolean(interties.carried_forward),
        latest_hour: interties.latest_hour,
        latest_interval: interties.latest_interval,
        zones_parsed: interties.zones_parsed,
        quebec_zones_count: interties.quebec_zones_count,
        quebec_mw: interties.quebec_mw,
        new_york_mw: interties.new_york_mw,
        michigan_mw: interties.michigan_mw,
        manitoba_mw: interties.manitoba_mw,
        minnesota_mw: interties.minnesota_mw,
        total_net_mw: interties.total_net_mw,
        zones: interties.zones,
      }
    : {};

  const rawSummary = {
    trigger,
    obs_date: obsDate,
    demand: demand || null,
    carried_forward_feeds: carriedForwardFeeds,
    interties_summary: interties
      ? {
          quebec_mw: interties.quebec_mw,
          new_york_mw: interties.new_york_mw,
          michigan_mw: interties.michigan_mw,
          manitoba_mw: interties.manitoba_mw,
          minnesota_mw: interties.minnesota_mw,
          total_net_mw: interties.total_net_mw,
          zones_parsed: interties.zones_parsed,
          latest_hour: interties.latest_hour,
          latest_interval: interties.latest_interval,
          as_of: interties.as_of || interties.doc_date,
          carried_forward: Boolean(interties.carried_forward),
        }
      : null,
  };

  if (demand || interties || fuelMix) {
    await env.DB.prepare(
      `INSERT INTO telemetry_daily (obs_date, ontario_demand_mw, peak_demand_mw, interties_json, raw_summary_json, fuel_mix_json, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?)
       ON CONFLICT(obs_date) DO UPDATE SET
         ontario_demand_mw=excluded.ontario_demand_mw,
         peak_demand_mw=excluded.peak_demand_mw,
         interties_json=excluded.interties_json,
         raw_summary_json=excluded.raw_summary_json,
         fuel_mix_json=excluded.fuel_mix_json,
         created_at=excluded.created_at`
    )
      .bind(
        obsDate,
        demand?.ontario_demand_mw ?? null,
        demand?.peak_demand_mw ?? null,
        JSON.stringify(compactInterties),
        JSON.stringify(rawSummary),
        fuelMix ? JSON.stringify(fuelMix) : null,
        startedIso
      )
      .run();
  }

  const digest = {
    generated_at_utc: startedIso,
    obs_date: obsDate,
    ieso_demand: demand || null,
    ieso_interties: rawSummary.interties_summary,
    ieso_fuel_mix: fuelMix
      ? {
          obs_date: fuelMix.obs_date || fuelMix.as_of,
          carried_forward: Boolean(fuelMix.carried_forward),
          total_avg_mw: fuelMix.total_avg_mw,
          share_pct: fuelMix.share_pct,
          nuclear_share_pct: fuelMix.share_pct?.nuclear ?? null,
          gas_share_pct: fuelMix.share_pct?.gas ?? null,
          avg_24h_mw: fuelMix.avg_24h_mw,
        }
      : null,
    corridor_infrastructure: {
      plants_count: infra.plants_count,
      total_capacity_mw: infra.total_capacity_mw,
      transmission_lines_count: infra.lines_count,
      substations_count: infra.substations_count,
      datacenters_count: infra.datacenters_count,
      enbridge_corridors_count: infra.enbridge_corridors_count,
      fuel_breakdown: infra.fuel_breakdown,
    },
    nuclear_refurbishment_context: [
      "Pickering NGS Units 5-8 (~2,064 MW) offline since September 2026; PROL renewal & refurbishment hearings concluded October 2026 with CNSC Commission Record of Decision pending.",
      "Bruce Unit 5 Major Component Replacement (MCR) refurbishment outage initiated November 2026 alongside ongoing MCR program.",
    ],
    future_projects_summary: infra.future_projects_summary,
  };

  const aiResult = await resolveGridBriefWithFallback(env, digest, startedIso);
  const durationMs = Date.now() - startedMs;

  await env.DB.prepare(
    `INSERT INTO ingest_runs (run_id, started_at, duration_ms, feeds_ok_json, feeds_failed_json, ai_status)
     VALUES (?, ?, ?, ?, ?, ?)`
  )
    .bind(
      runId,
      startedIso,
      durationMs,
      JSON.stringify(feedsOk),
      JSON.stringify(feedsFailed),
      aiResult.ai_status
    )
    .run();

  return {
    run_id: runId,
    started_at: startedIso,
    duration_ms: durationMs,
    feeds_ok: feedsOk,
    feeds_failed: feedsFailed,
    feeds_ok_count: feedsOk.length,
    carried_forward_feeds: carriedForwardFeeds,
    ai_status: aiResult.ai_status,
    obs_date: obsDate,
    ontario_demand_mw: demand?.ontario_demand_mw ?? null,
    peak_demand_mw: demand?.peak_demand_mw ?? null,
    interties_parsed: interties?.zones_parsed ?? 0,
    fuel_mix_share_pct: fuelMix?.share_pct || null,
    plants_count: infra.plants_count,
    brief_headline: aiResult.daily_brief?.headline || null,
  };
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    const url = new URL(request.url);
    try {
      if (request.method === "GET" && url.pathname === "/api/health") {
        const nowMs = Date.now();
        const [runRow, plantCountRow, telRow, briefRow, swarmCountRow, fpCountRow] = await Promise.all([
          env.DB.prepare(
            "SELECT run_id, started_at, duration_ms, feeds_ok_json, feeds_failed_json, ai_status FROM ingest_runs ORDER BY started_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare("SELECT COUNT(*) AS cnt FROM plants").first(),
          env.DB.prepare(
            "SELECT obs_date, ontario_demand_mw, peak_demand_mw, created_at FROM telemetry_daily ORDER BY created_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare(
            "SELECT brief_date, model_id, created_at FROM daily_briefs ORDER BY created_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare("SELECT COUNT(*) AS cnt FROM swarm_scores").first(),
          env.DB.prepare("SELECT COUNT(*) AS cnt FROM future_projects").first(),
        ]);

        let feedsOk = [];
        let feedsFailed = [];
        if (runRow) {
          try { feedsOk = JSON.parse(runRow.feeds_ok_json || "[]"); } catch {}
          try { feedsFailed = JSON.parse(runRow.feeds_failed_json || "[]"); } catch {}
        }

        const plantsCount = Number(plantCountRow?.cnt || 0);
        const swarmScoresCount = Number(swarmCountRow?.cnt || 0);
        const futureProjectsCount = Number(fpCountRow?.cnt || 0);
        const briefFresh = briefRow?.created_at ? isWithinFreshnessWindow(briefRow.created_at, nowMs) : false;
        const telemetryFresh = telRow?.created_at ? isWithinFreshnessWindow(telRow.created_at, nowMs) : false;

        return jsonResponse({
          ok: true,
          status: runRow ? "healthy" : "seeded_awaiting_first_ingest",
          plants_count: plantsCount,
          future_projects_count: futureProjectsCount,
          swarm_scores_count: swarmScoresCount,
          counts: {
            plants: plantsCount,
            future_projects: futureProjectsCount,
            swarm_scores: swarmScoresCount,
          },
          ai_status: runRow?.ai_status || null,
          freshness_window_hours: 120,
          within_120h_window: {
            telemetry: telemetryFresh,
            daily_brief: briefFresh,
          },
          feeds_ok_count: feedsOk.length,
          feeds_total_count: feedsOk.length + feedsFailed.length,
          latest_telemetry: telRow || null,
          latest_brief: briefRow || null,
          latest_run: runRow
            ? {
                run_id: runRow.run_id,
                started_at: runRow.started_at,
                duration_ms: runRow.duration_ms,
                feeds_ok: feedsOk,
                feeds_failed: feedsFailed,
                ai_status: runRow.ai_status,
              }
            : null,
        });
      }

      if (request.method === "POST" && url.pathname === "/api/auth") {
        const rl = await checkAuthRateLimit(request, env);
        if (!rl.allowed) {
          return jsonResponse(
            { ok: false, error: "rate_limited" },
            429,
            { "Cache-Control": "no-store", "Retry-After": String(rl.retryAfter) }
          );
        }
        if (!env.POWER_SCRAPER_PIN || !env.SESSION_SECRET) {
          return jsonResponse({ ok: false, error: "auth_not_configured" }, 503, { "Cache-Control": "no-store" });
        }
        let body = null;
        try {
          body = await request.json();
        } catch {
          return jsonResponse({ ok: false, error: "invalid_json" }, 400, { "Cache-Control": "no-store" });
        }
        const pin = typeof body?.pin === "string" ? body.pin.trim() : "";
        const valid = Boolean(pin) && (await timingSafeEqualStrings(pin, env.POWER_SCRAPER_PIN));
        if (!valid) {
          return jsonResponse({ ok: false, error: "invalid_pin" }, 401, { "Cache-Control": "no-store" });
        }
        const cookie = await createSessionCookie(env.SESSION_SECRET, 86400);
        return jsonResponse({ ok: true }, 200, {
          "Set-Cookie": cookie,
          "Cache-Control": "no-store",
        });
      }

      if (request.method === "POST" && url.pathname === "/api/logout") {
        return jsonResponse({ ok: true }, 200, {
          "Set-Cookie": clearSessionCookie(),
          "Cache-Control": "no-store",
        });
      }

      if (request.method === "GET" && url.pathname === "/api/topology") {
        if (!(await isAuthenticated(request, env))) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }

        const fp = await loadTopologyFingerprint(env.DB);
        const topoHeaders = {
          ETag: fp.etag,
          "Cache-Control": "private, max-age=86400, must-revalidate",
          Vary: "Cookie, Authorization",
        };
        if (etagMatches(request.headers.get("If-None-Match"), fp.etag)) {
          return new Response(null, {
            status: 304,
            headers: {
              ...CORS_HEADERS,
              ...topoHeaders,
            },
          });
        }

        const [plantsRes, txRes, subRes, dcRes, gasRes, fpRes] = await Promise.all([
          env.DB.prepare(
            "SELECT id, name, fuel, mw, unit_count, status, operator, owners, tickers, notes, region, lat, lon, corridor, source, updated_at FROM plants"
          ).all(),
          env.DB.prepare(
            "SELECT id, name, voltage_kv, volt_class, is_hvdc, line_type, capacity_mw, operator, owners, tickers, status, description, geometry_json, properties_json, source, updated_at FROM transmission_lines"
          ).all(),
          env.DB.prepare(
            "SELECT id, name, voltage_kv, volt_class, operator, owners, tickers, substation_type, circuits, region, country, status, geometry_json, properties_json, source, updated_at FROM substations"
          ).all(),
          env.DB.prepare(
            "SELECT id, name, operator, owners, tickers, capacity_mw, metro, region, country, dc_type, status, geometry_json, properties_json, source, updated_at FROM datacenters"
          ).all(),
          env.DB.prepare(
            "SELECT id, name, system, asset_kind, operator, owners, tickers, commodity, capacity, length_km, region, status, stroke, stroke_width, description, geometry_json, properties_json, source, updated_at FROM gas_infrastructure"
          ).all(),
          env.DB.prepare(
            "SELECT id, name, category, stage, statutory_status, regulator_name, mw_delta, capacity_note, target_year, corridor, region, lat, lon, geometry_json, proponent, owners, tickers, source_url, milestone_notes, updated_at FROM future_projects"
          ).all(),
        ]);

        const plants = plantsRes.results || [];
        const transmission_lines = (txRes.results || []).map(mapTxFeature);
        const substations = (subRes.results || []).map(mapSubFeature);
        const datacenters = (dcRes.results || []).map(mapDcFeature);
        const futureProjectsFeatures = (fpRes.results || []).map(mapFutureProjectFeature);

        const enbridgeFeatures = [];
        const tcMainlineFeatures = [];
        for (const r of gasRes.results || []) {
          const feat = mapGasFeature(r);
          if (r.system === "TC Canadian Mainline") {
            tcMainlineFeatures.push(feat);
          } else {
            enbridgeFeatures.push(feat);
          }
        }

        return jsonResponse(
          {
            generated_at: fp.maxUpdatedAt,
            counts: {
              plants: plants.length,
              transmission_lines: transmission_lines.length,
              substations: substations.length,
              datacenters: datacenters.length,
              enbridge: enbridgeFeatures.length,
              tc_mainline: tcMainlineFeatures.length,
              future_projects: futureProjectsFeatures.length,
            },
            plants,
            transmission_lines,
            substations,
            datacenters,
            enbridge: { type: "FeatureCollection", features: enbridgeFeatures },
            tc_mainline: { type: "FeatureCollection", features: tcMainlineFeatures },
            future_projects: { type: "FeatureCollection", features: futureProjectsFeatures },
          },
          200,
          topoHeaders
        );
      }

      if (request.method === "GET" && url.pathname === "/api/live") {
        if (!(await isAuthenticated(request, env))) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }

        const nowMs = Date.now();
        const [telRow, briefRow, runRow, swarmRes, metaCounts] = await Promise.all([
          env.DB.prepare(
            "SELECT obs_date, ontario_demand_mw, peak_demand_mw, interties_json, raw_summary_json, fuel_mix_json, created_at FROM telemetry_daily ORDER BY created_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare(
            "SELECT brief_date, model_id, payload_json, created_at FROM daily_briefs ORDER BY created_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare(
            "SELECT run_id, started_at, ai_status FROM ingest_runs ORDER BY started_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare("SELECT * FROM swarm_scores ORDER BY risk_score DESC").all(),
          env.DB.prepare(
            `SELECT
              (SELECT COUNT(*) FROM plants) AS plants_cnt,
              (SELECT COUNT(*) FROM transmission_lines) AS tx_cnt,
              (SELECT COUNT(*) FROM substations) AS sub_cnt,
              (SELECT COUNT(*) FROM datacenters) AS dc_cnt,
              (SELECT COUNT(*) FROM gas_infrastructure WHERE source='enbridge_corridors') AS enb_cnt,
              (SELECT COUNT(*) FROM gas_infrastructure WHERE system='TC Canadian Mainline') AS tc_cnt,
              (SELECT COUNT(*) FROM future_projects) AS fp_cnt`
          ).first(),
        ]);

        const telemetry = parseTelemetryRow(telRow, nowMs);
        const dailyBrief = parseBriefRow(briefRow, nowMs);
        const swarmScores = (swarmRes.results || []).map(mapSwarmScoreRow);

        return jsonResponse(
          {
            generated_at: runRow?.started_at || telRow?.created_at || new Date(nowMs).toISOString(),
            ai_status: runRow?.ai_status || null,
            counts: {
              plants: Number(metaCounts?.plants_cnt || 0),
              transmission_lines: Number(metaCounts?.tx_cnt || 0),
              substations: Number(metaCounts?.sub_cnt || 0),
              datacenters: Number(metaCounts?.dc_cnt || 0),
              enbridge: Number(metaCounts?.enb_cnt || 0),
              tc_mainline: Number(metaCounts?.tc_cnt || 0),
              future_projects: Number(metaCounts?.fp_cnt || 0),
              swarm_scores: swarmScores.length,
            },
            telemetry,
            daily_brief: dailyBrief,
            swarm_scores: swarmScores,
          },
          200,
          {
            "Cache-Control": "private, max-age=60",
            Vary: "Cookie, Authorization",
          }
        );
      }

      if (request.method === "GET" && url.pathname === "/api/gis/hv-lines") {
        if (!(await isAuthenticated(request, env))) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }
        return handleHifldHvLines(request, CORS_HEADERS);
      }

      if (request.method === "GET" && url.pathname === "/api/market-signals") {
        if (!(await isAuthenticated(request, env))) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }
        const payload = await loadMarketSignalsFromDb(env.DB, Date.now());
        return jsonResponse(payload, 200, {
          "Cache-Control": "private, max-age=300",
          Vary: "Cookie, Authorization",
        });
      }

      if (request.method === "POST" && url.pathname === "/api/ask") {
        if (!(await isAuthenticated(request, env))) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }
        let body = null;
        try {
          body = await request.json();
        } catch {
          return jsonResponse({ ok: false, error: "invalid_json" }, 400, { "Cache-Control": "no-store" });
        }
        const focusAsset =
          body?.focus_asset && typeof body.focus_asset === "object" && !Array.isArray(body.focus_asset)
            ? body.focus_asset
            : null;
        let query = typeof body?.query === "string" ? body.query.replace(/\s+/g, " ").trim() : "";
        if (!query && focusAsset?.name) {
          query = `Provide a full threat, dependency, and outage-impact brief for ${String(focusAsset.name).slice(0, 120)}`;
        }
        if (!query || query.length > 300) {
          return jsonResponse({ ok: false, error: "query_must_be_1_to_300_chars" }, 400, { "Cache-Control": "no-store" });
        }
        try {
          const result = await answerGridQuery(env, query, focusAsset);
          return jsonResponse(result, 200, { "Cache-Control": "no-store" });
        } catch (err) {
          const msg = err instanceof Error ? err.message : String(err);
          console.error(JSON.stringify({ event: "ask_grid_error", error: msg }));
          return jsonResponse({ ok: false, error: "ai_query_failed", detail: msg }, 502, {
            "Cache-Control": "no-store",
          });
        }
      }

      if (request.method === "POST" && url.pathname === "/api/area-bluf") {
        if (!(await isAuthenticated(request, env))) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }
        let body = null;
        try {
          body = await request.json();
        } catch {
          return jsonResponse({ ok: false, error: "invalid_json" }, 400, { "Cache-Control": "no-store" });
        }
        const capability = typeof body?.capability === "string" ? body.capability.trim().toLowerCase() : "all";
        const allowedCaps = new Set(["all", "nuclear", "gas", "hydro", "grid", "datacenters", "future"]);
        if (!allowedCaps.has(capability)) {
          return jsonResponse({ ok: false, error: "invalid_capability" }, 400, { "Cache-Control": "no-store" });
        }
        try {
          const result = await generateAreaBluf(env, body?.bounds, capability);
          return jsonResponse(result, 200, { "Cache-Control": "no-store" });
        } catch (err) {
          const msg = err instanceof Error ? err.message : String(err);
          console.error(JSON.stringify({ event: "area_bluf_error", error: msg }));
          return jsonResponse({ ok: false, error: "area_bluf_failed", detail: msg }, 400, {
            "Cache-Control": "no-store",
          });
        }
      }

      if (request.method === "GET" && url.pathname === "/api/snapshot") {
        if (!(await isAuthenticated(request, env))) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }
        return jsonResponse(
          {
            error: "endpoint_retired",
            status: 410,
            message: "/api/snapshot has been retired. Use /api/topology, /api/live, and /api/market-signals instead.",
            replacements: {
              topology: "/api/topology",
              live: "/api/live",
              market_signals: "/api/market-signals",
            },
          },
          410,
          { "Cache-Control": "no-store" }
        );
      }

      if (request.method === "POST" && url.pathname === "/api/admin/ingest") {
        if (!env.ADMIN_REFRESH_TOKEN) {
          return jsonResponse({ ok: false, error: "ADMIN_REFRESH_TOKEN not configured" }, 503, { "Cache-Control": "no-store" });
        }
        const authorized = await verifyBearerToken(request, env.ADMIN_REFRESH_TOKEN);
        if (!authorized) {
          return jsonResponse({ ok: false, error: "Unauthorized" }, 401, { "Cache-Control": "no-store" });
        }

        const contentLen = Number.parseInt(request.headers.get("Content-Length") || "0", 10);
        if (Number.isFinite(contentLen) && contentLen > MAX_INGEST_BYTES) {
          return jsonResponse({ ok: false, error: "payload_too_large" }, 413, { "Cache-Control": "no-store" });
        }

        const rawText = await request.text();
        if (new TextEncoder().encode(rawText).byteLength > MAX_INGEST_BYTES) {
          return jsonResponse({ ok: false, error: "payload_too_large" }, 413, { "Cache-Control": "no-store" });
        }

        let body = null;
        try {
          body = JSON.parse(rawText);
        } catch {
          return jsonResponse({ ok: false, error: "invalid_json" }, 400, { "Cache-Control": "no-store" });
        }

        const agentRunId = typeof body?.agent_run_id === "string" ? body.agent_run_id.trim() : "";
        if (!agentRunId || agentRunId.length > 120) {
          return jsonResponse({ ok: false, error: "missing_or_invalid_agent_run_id" }, 400, { "Cache-Control": "no-store" });
        }
        if (!Array.isArray(body?.scores) || body.scores.length === 0) {
          return jsonResponse({ ok: false, error: "scores must be a non-empty array" }, 400, { "Cache-Control": "no-store" });
        }

        let normalizedRows;
        try {
          normalizedRows = body.scores.map((s, idx) => normalizeSwarmScoreRow(s, idx));
        } catch (valErr) {
          return jsonResponse(
            { ok: false, error: valErr instanceof Error ? valErr.message : String(valErr) },
            400,
            { "Cache-Control": "no-store" }
          );
        }

        const nowIso = new Date().toISOString();
        const upsertSql = `INSERT INTO swarm_scores (
            corridor_id, corridor_name, risk_score, opportunity_score,
            stance, summary, drivers_json, agent_run_id, updated_at
          ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
          ON CONFLICT(corridor_id) DO UPDATE SET
            corridor_name=excluded.corridor_name,
            risk_score=excluded.risk_score,
            opportunity_score=excluded.opportunity_score,
            stance=excluded.stance,
            summary=excluded.summary,
            drivers_json=excluded.drivers_json,
            agent_run_id=excluded.agent_run_id,
            updated_at=excluded.updated_at`;

        const stmts = normalizedRows.map((r) =>
          env.DB.prepare(upsertSql).bind(
            r.corridor_id,
            r.corridor_name,
            r.risk_score,
            r.opportunity_score,
            r.stance,
            r.summary,
            r.drivers_json,
            agentRunId,
            nowIso
          )
        );
        await env.DB.batch(stmts);

        return jsonResponse(
          { ok: true, upserted: stmts.length, updated_at: nowIso },
          200,
          { "Cache-Control": "no-store" }
        );
      }

      if (request.method === "POST" && url.pathname === "/api/admin/refresh") {
        if (!env.ADMIN_REFRESH_TOKEN) {
          return jsonResponse({ ok: false, error: "ADMIN_REFRESH_TOKEN not configured" }, 503);
        }
        const authorized = await verifyBearerToken(request, env.ADMIN_REFRESH_TOKEN);
        if (!authorized) {
          return jsonResponse({ ok: false, error: "Unauthorized" }, 401);
        }
        const summary = await runIngest(env, { trigger: "admin_refresh" });
        return jsonResponse({ ok: true, ...summary });
      }

      if (!url.pathname.startsWith("/api/") && env.ASSETS) {
        return env.ASSETS.fetch(request);
      }

      return jsonResponse({ ok: false, error: "Not found", path: url.pathname }, 404);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      console.error(JSON.stringify({ event: "fetch_error", path: url.pathname, error: message }));
      return jsonResponse({ ok: false, error: "Internal server error" }, 500);
    }
  },

  async scheduled(controller, env, ctx) {
    ctx.waitUntil(
      runIngest(env, { trigger: controller.cron || "scheduled" }).catch((err) => {
        console.error(
          JSON.stringify({
            event: "scheduled_error",
            cron: controller.cron,
            error: err instanceof Error ? err.message : String(err),
          })
        );
        throw err;
      })
    );
  },
};
