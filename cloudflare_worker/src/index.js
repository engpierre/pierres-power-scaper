import {
  checkAuthRateLimit,
  clearSessionCookie,
  createSessionCookie,
  timingSafeEqualStrings,
  verifySessionCookie,
} from "./auth.js";
import { resolveGridBriefWithFallback } from "./brief.js";
import { fetchIesoTelemetry } from "./ieso.js";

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

async function loadSeededInfrastructureCounts(db) {
  const [plantCountRow, fuelRows, txRow, subRow, dcRow, gasRows] = await Promise.all([
    db.prepare("SELECT COUNT(*) AS cnt, ROUND(COALESCE(SUM(mw), 0), 1) AS total_mw FROM plants").first(),
    db.prepare("SELECT fuel, COUNT(*) AS cnt, ROUND(COALESCE(SUM(mw), 0), 1) AS mw FROM plants GROUP BY fuel ORDER BY cnt DESC").all(),
    db.prepare("SELECT COUNT(*) AS cnt, MAX(updated_at) AS upd FROM transmission_lines").first(),
    db.prepare("SELECT COUNT(*) AS cnt, MAX(updated_at) AS upd FROM substations").first(),
    db.prepare("SELECT COUNT(*) AS cnt, MAX(updated_at) AS upd FROM datacenters").first(),
    db.prepare("SELECT source, COUNT(*) AS cnt, MAX(updated_at) AS upd FROM gas_infrastructure GROUP BY source").all(),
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
    fuel_breakdown: fuelBreakdown,
    layers_updated_at: layersUpdatedAt,
  };
}

export async function runIngest(env, { trigger = "scheduled" } = {}) {
  const startedMs = Date.now();
  const startedIso = new Date(startedMs).toISOString();
  const runId = `ps-${startedIso.replace(/[:.]/g, "-")}`;

  const [{ feedsOk, feedsFailed, demand, interties }, infra] = await Promise.all([
    fetchIesoTelemetry(),
    loadSeededInfrastructureCounts(env.DB),
  ]);

  const obsDate = demand?.obs_date || interties?.doc_date || startedIso.slice(0, 10);
  const compactInterties = interties
    ? {
        doc_date: interties.doc_date,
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
        }
      : null,
  };

  if (demand || interties) {
    await env.DB.prepare(
      `INSERT INTO telemetry_daily (obs_date, ontario_demand_mw, peak_demand_mw, interties_json, raw_summary_json, created_at)
       VALUES (?, ?, ?, ?, ?, ?)
       ON CONFLICT(obs_date) DO UPDATE SET
         ontario_demand_mw=excluded.ontario_demand_mw,
         peak_demand_mw=excluded.peak_demand_mw,
         interties_json=excluded.interties_json,
         raw_summary_json=excluded.raw_summary_json,
         created_at=excluded.created_at`
    )
      .bind(
        obsDate,
        demand?.ontario_demand_mw ?? null,
        demand?.peak_demand_mw ?? null,
        JSON.stringify(compactInterties),
        JSON.stringify(rawSummary),
        startedIso
      )
      .run();
  }

  const digest = {
    generated_at_utc: startedIso,
    obs_date: obsDate,
    ieso_demand: demand || null,
    ieso_interties: rawSummary.interties_summary,
    corridor_infrastructure: {
      plants_count: infra.plants_count,
      total_capacity_mw: infra.total_capacity_mw,
      transmission_lines_count: infra.lines_count,
      substations_count: infra.substations_count,
      datacenters_count: infra.datacenters_count,
      enbridge_corridors_count: infra.enbridge_corridors_count,
      fuel_breakdown: infra.fuel_breakdown,
    },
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
    ai_status: aiResult.ai_status,
    obs_date: obsDate,
    ontario_demand_mw: demand?.ontario_demand_mw ?? null,
    peak_demand_mw: demand?.peak_demand_mw ?? null,
    interties_parsed: interties?.zones_parsed ?? 0,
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
        const [runRow, plantCountRow, telRow, briefRow, swarmCountRow] = await Promise.all([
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
        ]);

        let feedsOk = [];
        let feedsFailed = [];
        if (runRow) {
          try { feedsOk = JSON.parse(runRow.feeds_ok_json || "[]"); } catch {}
          try { feedsFailed = JSON.parse(runRow.feeds_failed_json || "[]"); } catch {}
        }

        return jsonResponse({
          ok: true,
          status: runRow ? "healthy" : "seeded_awaiting_first_ingest",
          plants_count: Number(plantCountRow?.cnt || 0),
          swarm_scores_count: Number(swarmCountRow?.cnt || 0),
          ai_status: runRow?.ai_status || null,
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

      if (request.method === "GET" && url.pathname === "/api/snapshot") {
        const hasSession = await verifySessionCookie(request, env.SESSION_SECRET);
        const hasBearer = hasSession ? false : await verifyBearerToken(request, env.ADMIN_REFRESH_TOKEN);
        if (!hasSession && !hasBearer) {
          return jsonResponse({ error: "auth_required" }, 401, { "Cache-Control": "no-store" });
        }

        const [plantsRes, txRes, subRes, dcRes, gasRes, telRow, briefRow, runRow, swarmRes] = await Promise.all([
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
            "SELECT obs_date, ontario_demand_mw, peak_demand_mw, interties_json, raw_summary_json, created_at FROM telemetry_daily ORDER BY created_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare(
            "SELECT brief_date, model_id, payload_json, created_at FROM daily_briefs ORDER BY created_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare(
            "SELECT run_id, started_at, ai_status FROM ingest_runs ORDER BY started_at DESC LIMIT 1"
          ).first(),
          env.DB.prepare("SELECT * FROM swarm_scores ORDER BY risk_score DESC").all(),
        ]);

        let layersUpdatedAt = null;
        const trackUpdated = (ts) => {
          if (ts && (!layersUpdatedAt || ts > layersUpdatedAt)) layersUpdatedAt = ts;
        };

        const toGeoJsonFeature = (row, extraProps) => {
          trackUpdated(row.updated_at);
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
        };

        const enrichment = {
          transmission_lines: (txRes.results || []).map((r) =>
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
            })
          ),
          substations: (subRes.results || []).map((r) =>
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
            })
          ),
          datacenters: (dcRes.results || []).map((r) =>
            toGeoJsonFeature(r, {
              id: r.id,
              name: r.name,
              operator: r.operator,
              capacity_mw: r.capacity_mw,
              metro: r.metro,
              state: r.region,
              country: r.country,
              type: r.dc_type,
            })
          ),
        };

        const enbridge = {
          type: "FeatureCollection",
          features: (gasRes.results || []).map((r) =>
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
            })
          ),
        };

        let telemetry = null;
        if (telRow) {
          let interties = null;
          let summary = null;
          try { interties = JSON.parse(telRow.interties_json || "{}"); } catch {}
          try { summary = JSON.parse(telRow.raw_summary_json || "{}"); } catch {}
          telemetry = {
            obs_date: telRow.obs_date,
            ontario_demand_mw: telRow.ontario_demand_mw,
            peak_demand_mw: telRow.peak_demand_mw,
            demand: summary?.demand || null,
            interties,
            created_at: telRow.created_at,
          };
        }

        let dailyBrief = null;
        if (briefRow?.payload_json) {
          try { dailyBrief = JSON.parse(briefRow.payload_json); } catch {}
        }

        const plants = plantsRes.results || [];
        const swarmScores = (swarmRes.results || []).map((row) => {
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
        });

        return jsonResponse(
          {
            updated_at: runRow?.started_at || telRow?.created_at || layersUpdatedAt || new Date().toISOString(),
            ai_status: runRow?.ai_status || null,
            counts: {
              plants: plants.length,
              transmission_lines: Array.isArray(enrichment?.transmission_lines) ? enrichment.transmission_lines.length : 0,
              substations: Array.isArray(enrichment?.substations) ? enrichment.substations.length : 0,
              datacenters: Array.isArray(enrichment?.datacenters) ? enrichment.datacenters.length : 0,
              enbridge_features: Array.isArray(enbridge?.features) ? enbridge.features.length : 0,
              gas_infrastructure: Array.isArray(enbridge?.features) ? enbridge.features.length : 0,
              swarm_scores: swarmScores.length,
            },
            plants,
            enrichment,
            enbridge,
            telemetry,
            daily_brief: dailyBrief,
            swarm_scores: swarmScores,
          },
          200,
          { "Cache-Control": "private, max-age=60" }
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
