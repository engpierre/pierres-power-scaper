export const PRIMARY_MODEL = "@cf/zai-org/glm-4.7-flash";
export const FALLBACK_MODEL = "@cf/openai/gpt-oss-20b";
export const FRESHNESS_WINDOW_MS = 120 * 60 * 60 * 1000; // 120 hours (5 days across weekends & 3-day holidays)

const SYSTEM_PROMPT =
  "You are a neutral North American power grid operations and regulatory analyst. Use ONLY the provided JSON digest (today's IESO demand, Nuclear-vs-Gas and renewable fuel-mix shares, intertie telemetry, nuclear_refurbishment_context including Pickering Units 5-8 shut down September 2026 and Bruce Unit 5 MCR outage initiated November 2026, corridor gas/transmission infrastructure, and future_projects statutory statuses). Ground the summary on Nuclear-vs-Gas share, nuclear refurbishment outages, and upstream gas/corridor dependencies using neutral operational and infrastructure-governance language. Strictly avoid financial, investment, or trading terms (never use bullish, bearish, upside, downside, stock, stocks, equity, buy, sell, or ticker symbols). Never invent MW figures, dates, licences, or Commission decisions.";

const FORBIDDEN_FINANCE_RE =
  /\b(?:bullish|bearish|upside|downside|stock|stocks|equities|buy\s+rating|sell\s+rating|outperform|underperform|TRP|ENB|CPX|FTS|CCO|GEV|CEG|VST|CCJ|TA|BEP)(?:\.TO)?\b/i;

const BRIEF_JSON_SCHEMA = {
  type: "object",
  properties: {
    headline: { type: "string" },
    demand_signal: { type: "string" },
    intertie_corridor_watch: { type: "string" },
    infrastructure_note: { type: "string" },
  },
  required: ["headline", "demand_signal", "intertie_corridor_watch", "infrastructure_note"],
  additionalProperties: false,
};

export function isWithinFreshnessWindow(isoTs, nowMs = Date.now(), windowMs = FRESHNESS_WINDOW_MS) {
  if (!isoTs) return false;
  const parsedMs = Date.parse(isoTs);
  if (Number.isNaN(parsedMs)) return false;
  const ageMs = nowMs - parsedMs;
  return ageMs <= windowMs;
}

function clampHeadline(text, maxLen = 110) {
  const s = String(text || "").replace(/\s+/g, " ").trim();
  if (s.length <= maxLen) return s;
  const trimmed = s.slice(0, maxLen - 1).replace(/\s+\S*$/, "").replace(/[,;:\s-]+$/, "");
  return `${trimmed || s.slice(0, maxLen - 1)}…`;
}

export function validateBriefPayload(rawObj) {
  if (!rawObj || typeof rawObj !== "object" || Array.isArray(rawObj)) {
    throw new Error("brief_not_object");
  }
  const required = ["headline", "demand_signal", "intertie_corridor_watch", "infrastructure_note"];
  const clean = {};
  for (const key of required) {
    const val = typeof rawObj[key] === "string" ? rawObj[key].replace(/\s+/g, " ").trim() : "";
    if (!val) throw new Error(`missing_or_empty_${key}`);
    if (FORBIDDEN_FINANCE_RE.test(val)) {
      throw new Error(`forbidden_financial_language_${key}`);
    }
    clean[key] = key === "headline" ? clampHeadline(val, 110) : val;
  }
  return clean;
}

function extractAiJsonObject(res) {
  if (!res) throw new Error("empty_ai_response");

  const parsedCandidate = res?.choices?.[0]?.message?.parsed;
  if (parsedCandidate && typeof parsedCandidate === "object") {
    return parsedCandidate;
  }
  if (res?.response && typeof res.response === "object" && !Array.isArray(res.response)) {
    return res.response;
  }

  const textCandidate =
    res?.choices?.[0]?.message?.content ??
    (typeof res?.response === "string" ? res.response : null) ??
    res?.output_text ??
    null;

  if (typeof textCandidate !== "string" || !textCandidate.trim()) {
    if (res?.choices?.[0]?.finish_reason === "length") {
      throw new Error("reasoning_token_limit");
    }
    throw new Error("missing_ai_content");
  }

  let s = textCandidate.trim();
  s = s.replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/i, "").trim();
  try {
    return JSON.parse(s);
  } catch {
    const firstBrace = s.indexOf("{");
    const lastBrace = s.lastIndexOf("}");
    if (firstBrace !== -1 && lastBrace > firstBrace) {
      return JSON.parse(s.slice(firstBrace, lastBrace + 1));
    }
    throw new Error("invalid_ai_json");
  }
}

function isModelUnavailableError(err) {
  const msg = String(err instanceof Error ? err.message : err).toLowerCase();
  return (
    msg.includes("not found") ||
    msg.includes("unavailable") ||
    msg.includes("no such model") ||
    msg.includes("does not exist") ||
    msg.includes("unknown model") ||
    msg.includes("model not enabled") ||
    msg.includes("404")
  );
}

export async function generateGridBrief(env, digest) {
  if (!env?.AI || typeof env.AI.run !== "function") {
    throw new Error("ai_binding_missing");
  }

  const userContent =
    "Summarize this grounded North American power grid digest strictly in the required JSON schema using neutral operational and regulatory prose (zero financial/trading jargon or ticker symbols). Explicitly address Ontario Nuclear-vs-Gas share, active nuclear refurbishment outages (Pickering Units 5-8 & Bruce Unit 5 MCR), and upstream gas/corridor dependencies from future_projects_summary.\n\n" +
    JSON.stringify(digest);

  const baseInput = {
    messages: [
      { role: "system", content: SYSTEM_PROMPT },
      { role: "user", content: userContent },
    ],
    temperature: 0.1,
    max_tokens: 550,
    response_format: {
      type: "json_schema",
      json_schema: BRIEF_JSON_SCHEMA,
    },
  };

  let modelUsed = PRIMARY_MODEL;
  let res;
  try {
    res = await env.AI.run(PRIMARY_MODEL, {
      ...baseInput,
      chat_template_kwargs: { enable_thinking: false },
    });
  } catch (err) {
    if (!isModelUnavailableError(err)) throw err;
    modelUsed = FALLBACK_MODEL;
    res = await env.AI.run(FALLBACK_MODEL, baseInput);
  }

  const rawObj = extractAiJsonObject(res);
  const payload = validateBriefPayload(rawObj);
  const usage = {
    prompt_tokens: Number(res?.usage?.prompt_tokens || 0),
    completion_tokens: Number(res?.usage?.completion_tokens || 0),
    total_tokens: Number(res?.usage?.total_tokens || 0),
    neurons: res?.usage?.neurons != null ? Math.round(Number(res.usage.neurons) * 100) / 100 : null,
  };
  return { model_id: modelUsed, payload, usage };
}

function sanitizeShortReason(err) {
  const raw = err instanceof Error ? err.message : String(err || "unknown");
  const slug = raw
    .toLowerCase()
    .replace(/[^a-z0-9_.:-]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 52);
  return slug || "ai_error";
}

export async function resolveGridBriefWithFallback(env, digest, nowIso) {
  const briefDate = String(nowIso).slice(0, 10);
  const nowMs = Date.parse(nowIso) || Date.now();
  try {
    const { model_id, payload, usage } = await generateGridBrief(env, digest);
    const fullBrief = {
      ...payload,
      brief_date: briefDate,
      model_id,
      generated_at_utc: nowIso,
      stale: false,
      used_fallback: false,
      usage,
    };

    if (env?.DB) {
      await env.DB.prepare(
        `INSERT INTO daily_briefs (brief_date, model_id, payload_json, created_at)
         VALUES (?, ?, ?, ?)
         ON CONFLICT(brief_date) DO UPDATE SET
           model_id=excluded.model_id,
           payload_json=excluded.payload_json,
           created_at=excluded.created_at`
      )
        .bind(briefDate, model_id, JSON.stringify(fullBrief), nowIso)
        .run();
    }

    return {
      ai_status: "ok",
      model_id,
      usage,
      daily_brief: fullBrief,
    };
  } catch (err) {
    const reason = sanitizeShortReason(err);
    const aiStatus = `fallback:${reason}`;
    console.error(JSON.stringify({ event: "grid_brief_fallback", ai_status: aiStatus, error: String(err) }));

    let fallbackBrief = null;
    try {
      if (env?.DB) {
        const cached = await env.DB.prepare(
          "SELECT brief_date, model_id, payload_json, created_at FROM daily_briefs ORDER BY created_at DESC LIMIT 1"
        ).first();
        if (cached?.payload_json && cached?.created_at && isWithinFreshnessWindow(cached.created_at, nowMs)) {
          const parsed = JSON.parse(cached.payload_json);
          fallbackBrief = {
            ...parsed,
            brief_date: cached.brief_date || parsed.brief_date,
            stale: true,
            used_fallback: true,
          };
        }
      }
    } catch {
      fallbackBrief = null;
    }

    return {
      ai_status: aiStatus,
      model_id: fallbackBrief?.model_id || null,
      usage: null,
      daily_brief: fallbackBrief,
    };
  }
}

const ASK_JSON_SCHEMA = {
  type: "object",
  properties: {
    answer: { type: "string" },
    cited_ids: { type: "array", items: { type: "string" } },
    location_brief: {
      type: "object",
      properties: {
        risk_score: { type: "number" },
        risk_level: { type: "string" },
        risk_rationale: { type: "string" },
        dependencies: { type: "array", items: { type: "string" } },
        outage_impact: {
          type: "object",
          properties: {
            communities_and_grid: { type: "string" },
            companies_and_load: { type: "string" },
          },
          required: ["communities_and_grid", "companies_and_load"],
          additionalProperties: false,
        },
        protection_posture: { type: "string" },
      },
      required: ["risk_score", "risk_level", "risk_rationale", "dependencies", "outage_impact", "protection_posture"],
      additionalProperties: false,
    },
    suggested_filters: {
      type: "object",
      properties: {
        preset: { type: "string" },
        search: { type: "string" },
        fuel: { type: "string" },
        corridor: { type: "string" },
      },
      additionalProperties: false,
    },
  },
  required: ["answer", "cited_ids"],
  additionalProperties: false,
};

function haversineKm(lat1, lon1, lat2, lon2) {
  if (![lat1, lon1, lat2, lon2].every(Number.isFinite)) return Infinity;
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) *
      Math.sin(dLon / 2);
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function extractFirstLatLon(geometryJson) {
  if (!geometryJson) return [null, null];
  try {
    const geom = typeof geometryJson === "string" ? JSON.parse(geometryJson) : geometryJson;
    if (geom?.type === "Point" && Array.isArray(geom.coordinates)) {
      return [Number(geom.coordinates[1]), Number(geom.coordinates[0])];
    }
    if (geom?.type === "LineString" && Array.isArray(geom.coordinates) && geom.coordinates.length) {
      const mid = geom.coordinates[Math.floor(geom.coordinates.length / 2)];
      return [Number(mid[1]), Number(mid[0])];
    }
    if (geom?.type === "MultiLineString" && Array.isArray(geom.coordinates) && geom.coordinates[0]?.length) {
      const mid = geom.coordinates[0][Math.floor(geom.coordinates[0].length / 2)];
      return [Number(mid[1]), Number(mid[0])];
    }
  } catch {
    // ignore
  }
  return [null, null];
}

export async function answerGridQuery(env, query, focusAsset = null) {
  if (!env?.AI || typeof env.AI.run !== "function") {
    throw new Error("ai_binding_missing");
  }
  if (!env?.DB) {
    throw new Error("db_binding_missing");
  }

  const [plantsRes, subsRes, dcRes, txRes, fpRes, gasRes, telRow, swarmRes] = await Promise.all([
    env.DB.prepare(
      "SELECT id, name, fuel, mw, status, operator, region, corridor, lat, lon, unit_count, owners, tickers, source, updated_at FROM plants"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, voltage_kv, volt_class, operator, owners, tickers, substation_type, circuits, region, country, lat, lon, status, source, updated_at FROM substations"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, operator, owners, tickers, capacity_mw, metro, region, country, dc_type, lat, lon, status, source, updated_at FROM datacenters"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, voltage_kv, volt_class, is_hvdc, line_type, capacity_mw, operator, owners, tickers, status, geometry_json, source, updated_at FROM transmission_lines"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, category, stage, mw_delta, capacity_note, target_year, corridor, region, lat, lon, proponent, owners, tickers, statutory_status, regulator_name, updated_at FROM future_projects"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, system, asset_kind, operator, owners, tickers, capacity, length_km, region, status, geometry_json, source, updated_at FROM gas_infrastructure"
    ).all(),
    env.DB.prepare(
      "SELECT obs_date, ontario_demand_mw, peak_demand_mw, fuel_mix_json FROM telemetry_daily ORDER BY created_at DESC LIMIT 1"
    ).first(),
    env.DB.prepare(
      "SELECT corridor_id, corridor_name, risk_score, opportunity_score, stance, summary FROM swarm_scores"
    ).all(),
  ]);

  const candidates = [];
  for (const r of subsRes.results || []) {
    candidates.push({
      id: r.id,
      kind: "sub",
      name: r.name,
      voltage_kv: r.voltage_kv,
      volt_class: r.volt_class,
      substation_type: r.substation_type,
      circuits: r.circuits,
      operator: r.operator,
      owners: r.owners,
      tickers: r.tickers,
      region: r.region,
      country: r.country,
      status: r.status,
      source: r.source || "na_grid_enrichment",
      updated_at: r.updated_at || null,
      lat: Number(r.lat),
      lon: Number(r.lon),
      subtitle: `${r.voltage_kv ? r.voltage_kv + " kV" : r.volt_class || "Substation"} • ${r.operator || r.region || ""}`.trim(),
    });
  }
  for (const r of dcRes.results || []) {
    candidates.push({
      id: r.id,
      kind: "dc",
      name: r.name,
      category: r.dc_type || "Datacenter",
      mw: r.capacity_mw,
      metro: r.metro,
      region: r.region,
      country: r.country,
      operator: r.operator,
      owners: r.owners,
      tickers: r.tickers,
      status: r.status,
      source: r.source || "na_grid_enrichment",
      updated_at: r.updated_at || null,
      lat: Number(r.lat),
      lon: Number(r.lon),
      subtitle: `Datacenter${r.capacity_mw ? " • " + r.capacity_mw + " MW" : ""} • ${r.metro || r.region || ""}`.trim(),
    });
  }
  for (const r of txRes.results || []) {
    const [tlat, tlon] = extractFirstLatLon(r.geometry_json);
    candidates.push({
      id: r.id,
      kind: "line",
      name: r.name,
      voltage_kv: r.voltage_kv,
      volt_class: r.volt_class,
      is_hvdc: Boolean(r.is_hvdc),
      category: r.line_type || "Transmission",
      mw: r.capacity_mw,
      operator: r.operator,
      owners: r.owners,
      tickers: r.tickers,
      status: r.status,
      source: r.source || "na_grid_enrichment",
      updated_at: r.updated_at || null,
      lat: tlat,
      lon: tlon,
      subtitle: `${r.voltage_kv ? r.voltage_kv + " kV " : ""}${r.is_hvdc ? "HVDC " : "Line "}• ${r.operator || ""}`.trim(),
    });
  }
  for (const r of fpRes.results || []) {
    candidates.push({
      id: r.id,
      kind: "future",
      name: r.name,
      category: r.category,
      stage: r.stage,
      mw: r.mw_delta,
      capacity_note: r.capacity_note,
      target_year: r.target_year,
      corridor: r.corridor,
      region: r.region,
      operator: r.proponent,
      owners: r.owners,
      tickers: r.tickers,
      statutory_status: r.statutory_status,
      regulator_name: r.regulator_name,
      source: r.regulator_name || "future_projects",
      updated_at: r.updated_at || null,
      lat: Number(r.lat),
      lon: Number(r.lon),
      subtitle: `${r.regulator_name || r.stage} • ${r.capacity_note || ""}`,
    });
  }
  for (const r of gasRes.results || []) {
    const [glat, glon] = extractFirstLatLon(r.geometry_json);
    candidates.push({
      id: r.id,
      kind: r.system === "TC Canadian Mainline" ? "tc" : "enbridge",
      name: r.name,
      category: r.asset_kind,
      system: r.system,
      status: r.status,
      capacity: r.capacity,
      length_km: r.length_km,
      region: r.region,
      operator: r.operator,
      owners: r.owners,
      tickers: r.tickers,
      source: r.source || "gas_infrastructure",
      updated_at: r.updated_at || null,
      lat: glat,
      lon: glon,
      subtitle: `${r.system} • ${r.capacity || r.asset_kind}`,
    });
  }
  for (const r of plantsRes.results || []) {
    candidates.push({
      id: r.id,
      kind: "plant",
      name: r.name,
      fuel: r.fuel,
      mw: r.mw,
      unit_count: r.unit_count,
      status: r.status,
      operator: r.operator,
      owners: r.owners,
      tickers: r.tickers,
      region: r.region,
      corridor: r.corridor,
      source: r.source || "gem_snapshot",
      updated_at: r.updated_at || null,
      lat: Number(r.lat),
      lon: Number(r.lon),
      subtitle: `${r.mw ? r.mw + " MW " : ""}${r.fuel || ""} • ${r.region || ""}`.trim(),
    });
  }

  const byId = new Map(candidates.map((c) => [c.id, c]));

  let targetRec = null;
  if (focusAsset && typeof focusAsset === "object") {
    if (focusAsset.id && byId.has(focusAsset.id)) {
      targetRec = byId.get(focusAsset.id);
    } else if (focusAsset.name) {
      const nameLower = String(focusAsset.name).trim().toLowerCase();
      targetRec = candidates.find((c) => String(c.name || "").toLowerCase() === nameLower) || null;
    }
  }
  const focusLat = Number.isFinite(Number(focusAsset?.lat)) ? Number(focusAsset.lat) : targetRec?.lat;
  const focusLon = Number.isFinite(Number(focusAsset?.lon)) ? Number(focusAsset.lon) : targetRec?.lon;
  const hasLocationFocus = Boolean(focusAsset && (targetRec || (Number.isFinite(focusLat) && Number.isFinite(focusLon))));

  const tokens = String(query || "")
    .toLowerCase()
    .split(/[^a-z0-9._-]+/)
    .filter((w) => w.length >= 2);

  let selected = [];
  let deterministicRisk = null;

  if (hasLocationFocus) {
    const withDist = candidates
      .filter((c) => c.id !== targetRec?.id && Number.isFinite(c.lat) && Number.isFinite(c.lon))
      .map((c) => ({ c, dist_km: Math.round(haversineKm(focusLat, focusLon, c.lat, c.lon) * 10) / 10 }))
      .filter((x) => x.dist_km <= 220)
      .sort((a, b) => a.dist_km - b.dist_km);

    const nearbyByKind = { plant: 0, sub: 0, dc: 0, line: 0, future: 0, gas: 0 };
    const nearby120 = { sub: 0, dc_60: 0, dc_150: 0, gas_80: 0, fp_80: 0 };
    for (const x of withDist) {
      if (x.c.kind === "tc" || x.c.kind === "enbridge") {
        nearbyByKind.gas += 1;
        if (x.dist_km <= 80) nearby120.gas_80 += 1;
      } else if (nearbyByKind[x.c.kind] !== undefined) {
        nearbyByKind[x.c.kind] += 1;
      }
      if (x.c.kind === "sub" && x.dist_km <= 120) nearby120.sub += 1;
      if (x.c.kind === "dc") {
        if (x.dist_km <= 60) nearby120.dc_60 += 1;
        else if (x.dist_km <= 150) nearby120.dc_150 += 1;
      }
      if (x.c.kind === "future" && x.dist_km <= 80) nearby120.fp_80 += 1;
    }

    const breakdown = [{ label: "Baseline", points: 15, reason: "Tracked grid/energy asset floor" }];
    const kv = Number(targetRec?.voltage_kv || 0);
    const mw = Number(targetRec?.mw || 0);
    if (kv >= 500 || targetRec?.is_hvdc || mw >= 1000) {
      breakdown.push({
        label: "Scale & Voltage",
        points: 25,
        reason: kv >= 500 || targetRec?.is_hvdc ? `${kv || "HVDC"} kV backbone` : `${mw} MW major capacity`,
      });
    } else if (kv >= 230 || mw >= 300 || (targetRec?.kind === "dc" && mw >= 100)) {
      breakdown.push({
        label: "Scale & Voltage",
        points: 15,
        reason: kv >= 230 ? `${kv} kV regional link` : `${mw} MW medium-large facility`,
      });
    } else if (kv >= 115 || mw >= 100 || targetRec?.kind === "tc" || targetRec?.kind === "enbridge") {
      breakdown.push({
        label: "Scale & Voltage",
        points: 8,
        reason: targetRec?.kind === "tc" || targetRec?.kind === "enbridge" ? "Major gas corridor segment" : `${kv ? kv + " kV" : mw + " MW"} local/sub-regional`,
      });
    } else {
      breakdown.push({
        label: "Scale & Voltage",
        points: 2,
        reason: "Smaller facility (<100 MW / <115 kV)",
      });
    }

    const fuelStr = String(targetRec?.fuel || "").toLowerCase();
    const statusStr = `${targetRec?.status || ""} ${targetRec?.name || ""}`.toLowerCase();
    const isRefurbOrOutage = /refurb|outage|mcr|shutdown/.test(statusStr);
    if (/nuclear|hydro/.test(fuelStr) || targetRec?.is_hvdc) {
      breakdown.push({
        label: "Baseload / Coupling",
        points: isRefurbOrOutage ? 15 : 12,
        reason: isRefurbOrOutage ? "Baseload with active refurbishment/outage" : "Core baseload / HVDC intertie",
      });
    } else if (/gas/.test(fuelStr) || targetRec?.kind === "tc" || targetRec?.kind === "enbridge" || nearby120.gas_80 > 0) {
      breakdown.push({
        label: "Baseload / Coupling",
        points: 10,
        reason: nearby120.gas_80 > 0 ? `Gas-electric coupling (${nearby120.gas_80} gas corridor <=80 km)` : "Gas generation / pipeline dependency",
      });
    } else {
      breakdown.push({
        label: "Baseload / Coupling",
        points: 5,
        reason: "Standard generation / load / project profile",
      });
    }

    let redPts = 0;
    const redReasons = [];
    if (Number(targetRec?.circuits) === 1 || (Number(targetRec?.unit_count) === 1 && mw >= 200)) {
      redPts += 10;
      redReasons.push("single-bus/unit N-1 exposure");
    }
    if (nearby120.sub <= 1) {
      redPts += 10;
      redReasons.push(`${nearby120.sub} nearby substation <=120 km`);
    } else if (nearby120.sub <= 3) {
      redPts += 5;
      redReasons.push(`${nearby120.sub} nearby substations <=120 km`);
    } else {
      redReasons.push(`dense mesh (${nearby120.sub} substations <=120 km)`);
    }
    breakdown.push({
      label: "Redundancy (N-1)",
      points: Math.min(20, redPts),
      reason: redReasons.join("; "),
    });

    const dcPts = Math.min(12, nearby120.dc_60 * 6) + Math.min(6, nearby120.dc_150 * 3);
    const fpPts = nearby120.fp_80 > 0 ? 3 : 0;
    const loadPts = Math.min(15, dcPts + fpPts);
    breakdown.push({
      label: "Nearby Critical Load",
      points: loadPts,
      reason:
        loadPts > 0
          ? `${nearby120.dc_60} DC <=60 km, ${nearby120.dc_150} DC <=150 km, ${nearby120.fp_80} future project <=80 km`
          : "No tracked datacenters or future projects nearby",
    });

    const swarmRows = swarmRes.results || [];
    const targetCorr = String(targetRec?.corridor || targetRec?.region || "").toLowerCase();
    const matchedSwarm =
      swarmRows.find((s) => targetCorr && String(s.corridor_name || s.corridor_id || "").toLowerCase().includes(targetCorr)) ||
      swarmRows.reduce((best, s) => (Number(s.risk_score) > Number(best?.risk_score || 0) ? s : best), null);
    const swarmRisk = Number(matchedSwarm?.risk_score || 0);
    const swarmPts = swarmRisk >= 70 ? 10 : swarmRisk >= 50 ? 6 : swarmRisk >= 30 ? 3 : 0;
    breakdown.push({
      label: "Corridor Swarm Risk",
      points: swarmPts,
      reason: matchedSwarm ? `${matchedSwarm.corridor_name} (${swarmRisk}/100)` : "No corridor score matched",
    });

    const baseRisk = Math.max(
      15,
      Math.min(
        100,
        breakdown.reduce((sum, b) => sum + b.points, 0)
      )
    );
    deterministicRisk = {
      baseline_score: baseRisk,
      risk_level: baseRisk >= 75 ? "CRITICAL" : baseRisk >= 55 ? "HIGH" : baseRisk >= 35 ? "MODERATE" : "LOW",
      breakdown,
      nearby_counts_within_220km: nearbyByKind,
    };

    const picked = [];
    if (targetRec) picked.push({ c: targetRec, dist_km: 0 });
    for (const x of withDist.slice(0, 42)) picked.push(x);
    selected = picked.map(({ c, dist_km }) => ({
      id: c.id,
      kind: c.kind,
      distance_km: dist_km,
      name: c.name,
      region: c.region || undefined,
      metro: c.metro || undefined,
      corridor: c.corridor || undefined,
      operator: c.operator || undefined,
      owners: c.owners || undefined,
      tickers: c.tickers || undefined,
      mw: c.mw != null ? c.mw : undefined,
      voltage_kv: c.voltage_kv != null ? c.voltage_kv : undefined,
      circuits: c.circuits != null ? c.circuits : undefined,
      fuel: c.fuel || undefined,
      unit_count: c.unit_count || undefined,
      status: c.status || undefined,
      category: c.category || c.substation_type || undefined,
      stage: c.stage || undefined,
      target_year: c.target_year || undefined,
      statutory_status: c.statutory_status || undefined,
      regulator_name: c.regulator_name || undefined,
      system: c.system || undefined,
      capacity: c.capacity || c.capacity_note || undefined,
    }));
  } else {
    const scored = candidates.map((c) => {
      const hay = [
        c.id,
        c.kind,
        c.name,
        c.fuel,
        c.category,
        c.substation_type,
        c.stage,
        c.system,
        c.operator,
        c.owners,
        c.tickers,
        c.region,
        c.metro,
        c.corridor,
        c.statutory_status,
        c.regulator_name,
        c.status,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      let score = 0;
      for (const tok of tokens) {
        if (hay.includes(tok)) score += 3;
      }
      if (c.kind === "future") score += 0.6;
      if (c.kind === "sub") score += 0.35;
      if (c.kind === "tc" || c.kind === "enbridge") score += 0.3;
      if (Number(c.mw) >= 500 || Number(c.voltage_kv) >= 500) score += 0.4;
      if (Number(c.mw) >= 1500) score += 0.4;
      return { c, score };
    });
    scored.sort((a, b) => b.score - a.score);

    selected = scored.slice(0, 45).map(({ c }) => ({
      id: c.id,
      kind: c.kind,
      name: c.name,
      region: c.region || undefined,
      metro: c.metro || undefined,
      corridor: c.corridor || undefined,
      operator: c.operator || undefined,
      owners: c.owners || undefined,
      tickers: c.tickers || undefined,
      mw: c.mw != null ? c.mw : undefined,
      voltage_kv: c.voltage_kv != null ? c.voltage_kv : undefined,
      circuits: c.circuits != null ? c.circuits : undefined,
      fuel: c.fuel || undefined,
      unit_count: c.unit_count || undefined,
      status: c.status || undefined,
      category: c.category || c.substation_type || undefined,
      stage: c.stage || undefined,
      target_year: c.target_year || undefined,
      statutory_status: c.statutory_status || undefined,
      regulator_name: c.regulator_name || undefined,
      system: c.system || undefined,
      capacity: c.capacity || c.capacity_note || undefined,
    }));
  }

  let fuelMix = null;
  try {
    fuelMix = telRow?.fuel_mix_json ? JSON.parse(telRow.fuel_mix_json) : null;
  } catch {
    fuelMix = null;
  }

  const contextPayload = {
    query,
    focus_asset: focusAsset
      ? {
          id: targetRec?.id || focusAsset.id || null,
          name: targetRec?.name || focusAsset.name || null,
          kind: targetRec?.kind || focusAsset.kind || null,
          lat: Number.isFinite(focusLat) ? focusLat : null,
          lon: Number.isFinite(focusLon) ? focusLon : null,
        }
      : null,
    deterministic_risk: deterministicRisk,
    telemetry: telRow
      ? {
          obs_date: telRow.obs_date,
          ontario_demand_mw: telRow.ontario_demand_mw,
          peak_demand_mw: telRow.peak_demand_mw,
          fuel_share_pct: fuelMix?.share_pct || null,
        }
      : null,
    corridor_scores: (swarmRes.results || []).map((s) => ({
      corridor_id: s.corridor_id,
      corridor_name: s.corridor_name,
      risk_score: s.risk_score,
      opportunity_score: s.opportunity_score,
      stance: s.stance,
      summary: s.summary,
    })),
    records: selected,
  };

  const askSystem = hasLocationFocus
    ? "You are a North American critical-infrastructure and grid threat analyst. STRICT ZERO-INVENTION RULE: You may ONLY cite record IDs, stations, towns, regions, companies, tickers, MW, kV, or km values that appear verbatim in the provided JSON `records` (ordered by `distance_km`), `deterministic_risk`, `telemetry`, and `corridor_scores`. NEVER use outside knowledge or memory. If `records` does not contain town names or affected companies, explicitly state 'Not verifiable from current D1 records'. Return JSON with: (1) concise 2-4 sentence `answer` citing exact record IDs in square brackets [id], (2) `cited_ids`, and (3) `location_brief` with `risk_score`, `risk_level`, `risk_rationale`, `dependencies`, `outage_impact` (`communities_and_grid` and `companies_and_load`), and `protection_posture`."
    : "You are a factual North American power grid and gas infrastructure analyst. STRICT ZERO-INVENTION RULE: Answer ONLY from the provided D1 `records`, `telemetry`, and `corridor_scores`. NEVER invent MW, kV, km, dates, towns, companies, licences, or statutory statuses; if a detail is not in `records`, explicitly state 'Not verifiable from current D1 records'. Write a concise 2-4 sentence BLUF-style `answer` citing exact record IDs in square brackets [id], populate `cited_ids`, and optionally include `suggested_filters`.";

  const baseInput = {
    messages: [
      { role: "system", content: askSystem },
      { role: "user", content: JSON.stringify(contextPayload) },
    ],
    temperature: 0.1,
    max_tokens: 1100,
    response_format: { type: "json_schema", json_schema: ASK_JSON_SCHEMA },
  };

  let modelUsed = PRIMARY_MODEL;
  let res;
  try {
    res = await env.AI.run(PRIMARY_MODEL, {
      ...baseInput,
      chat_template_kwargs: { enable_thinking: false },
    });
  } catch (err) {
    if (!isModelUnavailableError(err)) throw err;
    modelUsed = FALLBACK_MODEL;
    res = await env.AI.run(FALLBACK_MODEL, baseInput);
  }

  const rawObj = extractAiJsonObject(res);
  let answer = typeof rawObj?.answer === "string" ? rawObj.answer.replace(/\s+/g, " ").trim() : "";
  if (!answer) throw new Error("empty_ai_answer");

  const citedIds = [];
  const citations = [];
  const seen = new Set();
  for (const cid of Array.isArray(rawObj?.cited_ids) ? rawObj.cited_ids : []) {
    if (typeof cid !== "string") continue;
    const tr = cid.trim();
    const rec = byId.get(tr);
    if (!rec || seen.has(tr)) continue;
    seen.add(tr);
    citedIds.push(tr);
    citations.push({
      id: rec.id,
      kind: rec.kind,
      name: rec.name,
      lat: Number.isFinite(rec.lat) ? rec.lat : null,
      lon: Number.isFinite(rec.lon) ? rec.lon : null,
      subtitle: rec.subtitle,
    });
  }

  let locationBrief = null;
  if (rawObj?.location_brief && typeof rawObj.location_brief === "object") {
    const lb = rawObj.location_brief;
    const score = deterministicRisk ? deterministicRisk.baseline_score : Math.max(0, Math.min(100, Math.round(Number(lb.risk_score) || 50)));
    const riskLevel = deterministicRisk
      ? deterministicRisk.risk_level
      : score >= 75
        ? "CRITICAL"
        : score >= 55
          ? "HIGH"
          : score >= 35
            ? "MODERATE"
            : "LOW";
    locationBrief = {
      risk_score: score,
      risk_level: riskLevel,
      risk_breakdown: deterministicRisk?.breakdown || [],
      risk_rationale: String(lb.risk_rationale || "").replace(/\s+/g, " ").trim(),
      dependencies: Array.isArray(lb.dependencies)
        ? lb.dependencies.map((d) => String(d || "").replace(/\s+/g, " ").trim()).filter(Boolean).slice(0, 5)
        : [],
      outage_impact: {
        communities_and_grid: String(lb.outage_impact?.communities_and_grid || "").replace(/\s+/g, " ").trim(),
        companies_and_load: String(lb.outage_impact?.companies_and_load || "").replace(/\s+/g, " ").trim(),
      },
      protection_posture: String(lb.protection_posture || "").replace(/\s+/g, " ").trim(),
    };
  }

  // Build 100% deterministic D1 Provenance & Evidence block (Zero LLM)
  const nearestAssets = selected.slice(0, 7).map((s) => {
    const full = byId.get(s.id) || s;
    const metric = full.voltage_kv ? `${full.voltage_kv} kV` : full.mw ? `${full.mw} MW` : full.capacity || full.category || full.kind;
    return {
      id: full.id,
      kind: full.kind,
      name: full.name,
      distance_km: s.distance_km != null ? s.distance_km : null,
      metric,
      operator: full.operator || null,
      owners: full.owners || null,
      tickers: full.tickers || null,
      region: full.metro || full.region || null,
      source: full.source || "d1_grid",
      updated_at: full.updated_at ? String(full.updated_at).slice(0, 10) : null,
      lat: Number.isFinite(full.lat) ? full.lat : null,
      lon: Number.isFinite(full.lon) ? full.lon : null,
    };
  });

  const entitySet = new Set();
  const regionSet = new Set();
  for (const s of selected.slice(0, 20)) {
    const full = byId.get(s.id);
    if (!full) continue;
    if (full.owners) entitySet.add(full.owners);
    if (full.tickers) entitySet.add(full.tickers);
    if (full.operator) entitySet.add(full.operator);
    if (full.metro) regionSet.add(full.metro);
    else if (full.region) regionSet.add(full.region);
  }
  const verifiedEvidence = {
    scope_summary: `6 D1 tables • ${selected.length} grounded records${telRow?.obs_date ? ` • IESO Obs: ${telRow.obs_date}` : ""}`,
    target: targetRec
      ? {
          id: targetRec.id,
          name: targetRec.name,
          kind: targetRec.kind,
          region: targetRec.metro || targetRec.region || null,
          operator: targetRec.operator || null,
          owners: targetRec.owners || null,
          tickers: targetRec.tickers || null,
          source: targetRec.source || "d1_grid",
          updated_at: targetRec.updated_at ? String(targetRec.updated_at).slice(0, 10) : null,
        }
      : null,
    nearest_assets: nearestAssets,
    affected_entities: Array.from(entitySet).slice(0, 8),
    regions_in_scope: Array.from(regionSet).slice(0, 6),
  };

  // Post-generation fail-closed verification of [id] refs & MW/kV/km numbers
  const selectedIds = new Set(selected.map((s) => s.id));
  const allowedNums = new Set([0, 1, 2, 3, 4, 5, 6, 15, 35, 55, 60, 75, 80, 100, 120, 150, 220]);
  const addNum = (val) => {
    const n = Number(val);
    if (Number.isFinite(n)) {
      allowedNums.add(n);
      allowedNums.add(Math.round(n));
      allowedNums.add(Math.floor(n));
      allowedNums.add(Math.ceil(n));
    }
  };
  for (const s of selected) {
    addNum(s.mw);
    addNum(s.voltage_kv);
    addNum(s.distance_km);
    addNum(s.circuits);
    addNum(s.unit_count);
    addNum(s.target_year);
  }
  if (deterministicRisk) {
    addNum(deterministicRisk.baseline_score);
    for (const b of deterministicRisk.breakdown || []) addNum(b.points);
  }
  if (telRow) {
    addNum(telRow.ontario_demand_mw);
    addNum(telRow.peak_demand_mw);
    for (const v of Object.values(fuelMix?.share_pct || {})) addNum(v);
  }
  for (const sw of swarmRes.results || []) addNum(sw.risk_score);

  const textsToCheck = [
    answer,
    locationBrief?.risk_rationale || "",
    ...(locationBrief?.dependencies || []),
    locationBrief?.outage_impact?.communities_and_grid || "",
    locationBrief?.outage_impact?.companies_and_load || "",
    locationBrief?.protection_posture || "",
  ].join(" ");

  const unverifiedRefs = [];
  for (const m of textsToCheck.matchAll(/\[([A-Za-z0-9_.:-]+)\]/g)) {
    if (!selectedIds.has(m[1]) && !byId.has(m[1])) {
      unverifiedRefs.push(m[1]);
    }
  }
  const unverifiedNumbers = [];
  for (const m of textsToCheck.matchAll(/\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(MW|kV|km)\b/gi)) {
    const num = Number(m[1].replace(/,/g, ""));
    if (!Number.isFinite(num)) continue;
    let matched = allowedNums.has(num) || allowedNums.has(Math.round(num));
    if (!matched) {
      for (const a of allowedNums) {
        if (Math.abs(a - num) <= 1.1) {
          matched = true;
          break;
        }
      }
    }
    if (!matched) unverifiedNumbers.push(`${m[1]} ${m[2]}`);
  }

  const verificationPassed = unverifiedRefs.length === 0 && unverifiedNumbers.length === 0;
  const verification = {
    status: verificationPassed ? "PASS" : "UNVERIFIED_FALLBACK",
    passed: verificationPassed,
    unverified_refs: unverifiedRefs.slice(0, 5),
    unverified_numbers: unverifiedNumbers.slice(0, 5),
  };

  if (!verificationPassed) {
    // Fail-closed: suppress ungrounded AI prose and serve deterministic D1 facts only
    const targetName = targetRec?.name || focusAsset?.name || "Selected query";
    answer = `${targetName}: Unverified AI prose suppressed (${[...unverifiedRefs, ...unverifiedNumbers].join(", ")}). Showing verified D1 topology and deterministic risk rubric only.`;
    if (locationBrief) {
      locationBrief.risk_rationale = `Deterministic 100-pt rubric score (${locationBrief.risk_score}/100 ${locationBrief.risk_level}) computed directly from D1 topology.`;
      locationBrief.dependencies = nearestAssets
        .filter((a) => a.id !== targetRec?.id)
        .slice(0, 4)
        .map((a) => `${a.name} (${a.metric}${a.distance_km != null ? `, ${a.distance_km} km` : ""}) [Source: ${a.source}]`);
      locationBrief.outage_impact = {
        communities_and_grid: verifiedEvidence.regions_in_scope.length
          ? `Tracked D1 regions/metros in scope: ${verifiedEvidence.regions_in_scope.join(", ")}. Town-level population impact is not verifiable from current D1 records.`
          : "Town-level impact is not verifiable from current D1 records.",
        companies_and_load: verifiedEvidence.affected_entities.length
          ? `Tracked D1 operators/owners/tickers in scope: ${verifiedEvidence.affected_entities.join(", ")}.`
          : "No additional affected companies verifiable in D1 within radius.",
      };
      locationBrief.protection_posture = "Verify N-1 redundancy and regional telemetry directly from the Verified D1 Topology list below.";
    }
  }

  const sf = rawObj?.suggested_filters && typeof rawObj.suggested_filters === "object" ? rawObj.suggested_filters : null;
  const allowedPresets = new Set(["live_grid", "future_projects", "gas_electric", "corridor_watch"]);
  const suggestedFilters = {};
  if (sf) {
    if (typeof sf.preset === "string" && allowedPresets.has(sf.preset.trim())) {
      suggestedFilters.preset = sf.preset.trim();
    }
    if (typeof sf.search === "string" && sf.search.trim()) {
      suggestedFilters.search = sf.search.trim().slice(0, 80);
    }
    if (typeof sf.fuel === "string" && sf.fuel.trim()) {
      suggestedFilters.fuel = sf.fuel.trim().slice(0, 40);
    }
    if (typeof sf.corridor === "string" && sf.corridor.trim()) {
      suggestedFilters.corridor = sf.corridor.trim().slice(0, 60);
    }
  }

  return {
    ok: true,
    model_id: modelUsed,
    answer,
    cited_ids: citedIds,
    citations,
    location_brief: locationBrief,
    verified_evidence: verifiedEvidence,
    verification,
    suggested_filters: Object.keys(suggestedFilters).length ? suggestedFilters : null,
  };
}

const AREA_BLUF_SCHEMA = {
  type: "object",
  properties: {
    bluf: { type: "string" },
    capacity_and_fuel: { type: "string" },
    dependencies_and_risks: { type: "string" },
    affected_operators_and_regions: { type: "string" },
    watch_posture: { type: "string" },
    cited_ids: { type: "array", items: { type: "string" } },
  },
  required: [
    "bluf",
    "capacity_and_fuel",
    "dependencies_and_risks",
    "affected_operators_and_regions",
    "watch_posture",
    "cited_ids",
  ],
  additionalProperties: false,
};

function matchesCapabilityFilter(rec, capability) {
  const cap = String(capability || "all").toLowerCase();
  if (cap === "all") return true;
  const fuel = String(rec.fuel || "").toLowerCase();
  const cat = String(rec.category || "").toLowerCase();
  const name = String(rec.name || "").toLowerCase();
  if (cap === "nuclear") return /nuclear|smr/.test(fuel) || /nuclear|smr/.test(cat) || /pickering|darlington|bruce/.test(name);
  if (cap === "gas") return rec.kind === "tc" || rec.kind === "enbridge" || /gas/.test(fuel) || /gas|pipeline/.test(cat);
  if (cap === "hydro") return /hydro/.test(fuel) || /hydro/.test(cat);
  if (cap === "grid") return rec.kind === "sub" || rec.kind === "line";
  if (cap === "datacenters") return rec.kind === "dc" || /datacenter|data center/.test(cat);
  if (cap === "future") return rec.kind === "future";
  return true;
}

function scoreSingleAssetDeterministic(targetRec, allCandidates, swarmRows) {
  const focusLat = targetRec.lat;
  const focusLon = targetRec.lon;
  const withDist = allCandidates
    .filter((c) => c.id !== targetRec.id && Number.isFinite(c.lat) && Number.isFinite(c.lon))
    .map((c) => ({ c, dist_km: Math.round(haversineKm(focusLat, focusLon, c.lat, c.lon) * 10) / 10 }))
    .filter((x) => x.dist_km <= 220);

  const nearby120 = { sub: 0, dc_60: 0, dc_150: 0, gas_80: 0, fp_80: 0 };
  for (const x of withDist) {
    if ((x.c.kind === "tc" || x.c.kind === "enbridge") && x.dist_km <= 80) nearby120.gas_80 += 1;
    if (x.c.kind === "sub" && x.dist_km <= 120) nearby120.sub += 1;
    if (x.c.kind === "dc") {
      if (x.dist_km <= 60) nearby120.dc_60 += 1;
      else if (x.dist_km <= 150) nearby120.dc_150 += 1;
    }
    if (x.c.kind === "future" && x.dist_km <= 80) nearby120.fp_80 += 1;
  }

  let pts = 15;
  const kv = Number(targetRec.voltage_kv || 0);
  const mw = Number(targetRec.mw || 0);
  if (kv >= 500 || targetRec.is_hvdc || mw >= 1000) pts += 25;
  else if (kv >= 230 || mw >= 300 || (targetRec.kind === "dc" && mw >= 100)) pts += 15;
  else if (kv >= 115 || mw >= 100 || targetRec.kind === "tc" || targetRec.kind === "enbridge") pts += 8;
  else pts += 2;

  const fuelStr = String(targetRec.fuel || "").toLowerCase();
  const isRefurb = /refurb|outage|mcr|shutdown/.test(`${targetRec.status || ""} ${targetRec.name || ""}`.toLowerCase());
  if (/nuclear|hydro/.test(fuelStr) || targetRec.is_hvdc) pts += isRefurb ? 15 : 12;
  else if (/gas/.test(fuelStr) || targetRec.kind === "tc" || targetRec.kind === "enbridge" || nearby120.gas_80 > 0) pts += 10;
  else pts += 5;

  let redPts = 0;
  if (Number(targetRec.circuits) === 1 || (Number(targetRec.unit_count) === 1 && mw >= 200)) redPts += 10;
  if (nearby120.sub <= 1) redPts += 10;
  else if (nearby120.sub <= 3) redPts += 5;
  pts += Math.min(20, redPts);

  const loadPts = Math.min(15, Math.min(12, nearby120.dc_60 * 6) + Math.min(6, nearby120.dc_150 * 3) + (nearby120.fp_80 > 0 ? 3 : 0));
  pts += loadPts;

  const targetCorr = String(targetRec.corridor || targetRec.region || "").toLowerCase();
  const matchedSwarm =
    swarmRows.find((s) => targetCorr && String(s.corridor_name || s.corridor_id || "").toLowerCase().includes(targetCorr)) ||
    swarmRows.reduce((best, s) => (Number(s.risk_score) > Number(best?.risk_score || 0) ? s : best), null);
  const swarmRisk = Number(matchedSwarm?.risk_score || 0);
  pts += swarmRisk >= 70 ? 10 : swarmRisk >= 50 ? 6 : swarmRisk >= 30 ? 3 : 0;

  const score = Math.max(15, Math.min(100, pts));
  return {
    risk_score: score,
    risk_level: score >= 75 ? "CRITICAL" : score >= 55 ? "HIGH" : score >= 35 ? "MODERATE" : "LOW",
    nearby_sub_count: nearby120.sub,
    gas_coupled: nearby120.gas_80 > 0,
  };
}

export async function generateAreaBluf(env, bounds, capability = "all") {
  if (!env?.AI || typeof env.AI.run !== "function") throw new Error("ai_binding_missing");
  if (!env?.DB) throw new Error("db_binding_missing");

  const north = Number(bounds?.north);
  const south = Number(bounds?.south);
  const east = Number(bounds?.east);
  const west = Number(bounds?.west);
  if (![north, south, east, west].every(Number.isFinite) || north <= south || east <= west) {
    throw new Error("invalid_bounds");
  }

  const [plantsRes, subsRes, dcRes, txRes, fpRes, gasRes, telRow, swarmRes] = await Promise.all([
    env.DB.prepare(
      "SELECT id, name, fuel, mw, status, operator, region, corridor, lat, lon, unit_count, owners, tickers, source, updated_at FROM plants"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, voltage_kv, volt_class, operator, owners, tickers, substation_type, circuits, region, country, lat, lon, status, source, updated_at FROM substations"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, operator, owners, tickers, capacity_mw, metro, region, country, dc_type, lat, lon, status, source, updated_at FROM datacenters"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, voltage_kv, volt_class, is_hvdc, line_type, capacity_mw, operator, owners, tickers, status, geometry_json, source, updated_at FROM transmission_lines"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, category, stage, mw_delta, capacity_note, target_year, corridor, region, lat, lon, proponent, owners, tickers, statutory_status, regulator_name, updated_at FROM future_projects"
    ).all(),
    env.DB.prepare(
      "SELECT id, name, system, asset_kind, operator, owners, tickers, capacity, length_km, region, status, geometry_json, source, updated_at FROM gas_infrastructure"
    ).all(),
    env.DB.prepare(
      "SELECT obs_date, ontario_demand_mw, peak_demand_mw, fuel_mix_json FROM telemetry_daily ORDER BY created_at DESC LIMIT 1"
    ).first(),
    env.DB.prepare(
      "SELECT corridor_id, corridor_name, risk_score, opportunity_score, stance, summary FROM swarm_scores"
    ).all(),
  ]);

  const candidates = [];
  for (const r of subsRes.results || []) {
    candidates.push({
      id: r.id, kind: "sub", name: r.name, voltage_kv: r.voltage_kv, volt_class: r.volt_class,
      circuits: r.circuits, operator: r.operator, owners: r.owners, tickers: r.tickers,
      region: r.region, status: r.status, source: r.source || "na_grid_enrichment",
      updated_at: r.updated_at || null, lat: Number(r.lat), lon: Number(r.lon),
      subtitle: `${r.voltage_kv ? r.voltage_kv + " kV" : "Substation"} • ${r.operator || r.region || ""}`.trim(),
    });
  }
  for (const r of dcRes.results || []) {
    candidates.push({
      id: r.id, kind: "dc", name: r.name, category: r.dc_type || "Datacenter", mw: r.capacity_mw,
      metro: r.metro, region: r.region, operator: r.operator, owners: r.owners, tickers: r.tickers,
      status: r.status, source: r.source || "na_grid_enrichment", updated_at: r.updated_at || null,
      lat: Number(r.lat), lon: Number(r.lon),
      subtitle: `Datacenter${r.capacity_mw ? " • " + r.capacity_mw + " MW" : ""} • ${r.metro || r.region || ""}`.trim(),
    });
  }
  for (const r of txRes.results || []) {
    const [tlat, tlon] = extractFirstLatLon(r.geometry_json);
    candidates.push({
      id: r.id, kind: "line", name: r.name, voltage_kv: r.voltage_kv, is_hvdc: Boolean(r.is_hvdc),
      category: r.line_type || "Transmission", mw: r.capacity_mw, operator: r.operator,
      owners: r.owners, tickers: r.tickers, status: r.status, source: r.source || "na_grid_enrichment",
      updated_at: r.updated_at || null, lat: tlat, lon: tlon,
      subtitle: `${r.voltage_kv ? r.voltage_kv + " kV " : ""}Line • ${r.operator || ""}`.trim(),
    });
  }
  for (const r of fpRes.results || []) {
    candidates.push({
      id: r.id, kind: "future", name: r.name, category: r.category, stage: r.stage, mw: r.mw_delta,
      capacity_note: r.capacity_note, target_year: r.target_year, corridor: r.corridor, region: r.region,
      operator: r.proponent, owners: r.owners, tickers: r.tickers, statutory_status: r.statutory_status,
      regulator_name: r.regulator_name, source: r.regulator_name || "future_projects",
      updated_at: r.updated_at || null, lat: Number(r.lat), lon: Number(r.lon),
      subtitle: `${r.regulator_name || r.stage} • ${r.capacity_note || ""}`.trim(),
    });
  }
  for (const r of gasRes.results || []) {
    const [glat, glon] = extractFirstLatLon(r.geometry_json);
    candidates.push({
      id: r.id, kind: r.system === "TC Canadian Mainline" ? "tc" : "enbridge", name: r.name,
      category: r.asset_kind, system: r.system, status: r.status, capacity: r.capacity,
      region: r.region, operator: r.operator, owners: r.owners, tickers: r.tickers,
      source: r.source || "gas_infrastructure", updated_at: r.updated_at || null, lat: glat, lon: glon,
      subtitle: `${r.system} • ${r.capacity || r.asset_kind}`.trim(),
    });
  }
  for (const r of plantsRes.results || []) {
    candidates.push({
      id: r.id, kind: "plant", name: r.name, fuel: r.fuel, mw: r.mw, unit_count: r.unit_count,
      status: r.status, operator: r.operator, owners: r.owners, tickers: r.tickers,
      region: r.region, corridor: r.corridor, source: r.source || "gem_snapshot",
      updated_at: r.updated_at || null, lat: Number(r.lat), lon: Number(r.lon),
      subtitle: `${r.mw ? r.mw + " MW " : ""}${r.fuel || ""} • ${r.region || ""}`.trim(),
    });
  }

  const inBox = candidates.filter(
    (c) =>
      Number.isFinite(c.lat) &&
      Number.isFinite(c.lon) &&
      c.lat <= north &&
      c.lat >= south &&
      c.lon <= east &&
      c.lon >= west &&
      matchesCapabilityFilter(c, capability)
  );

  const byId = new Map(candidates.map((c) => [c.id, c]));
  const swarmRows = swarmRes.results || [];
  let totalMw = 0;
  let maxKv = 0;
  const byKind = {};
  const operators = new Set();
  const regions = new Set();
  for (const c of inBox) {
    if (Number(c.mw) > 0) totalMw += Number(c.mw);
    if (Number(c.voltage_kv) > maxKv) maxKv = Number(c.voltage_kv);
    byKind[c.kind] = (byKind[c.kind] || 0) + 1;
    if (c.owners) operators.add(c.owners);
    if (c.operator) operators.add(c.operator);
    if (c.tickers) operators.add(c.tickers);
    if (c.metro) regions.add(c.metro);
    else if (c.region) regions.add(c.region);
  }
  totalMw = Math.round(totalMw * 10) / 10;

  if (inBox.length === 0) {
    return {
      ok: true,
      model_id: "deterministic",
      capability,
      bounds: { north, south, east, west },
      rollup: { total_assets: 0, total_mw: 0, max_kv: 0, by_kind: {}, top_risk_stations: [], affected_entities: [], regions: [] },
      bluf: {
        bluf: `No D1 assets matching capability "${capability}" were found inside the selected bounding box.`,
        capacity_and_fuel: "0 MW and 0 stations in selected area.",
        dependencies_and_risks: "None verifiable inside the selected bounding box.",
        affected_operators_and_regions: "None in selected box.",
        watch_posture: "Expand the box or switch capability to All Capabilities.",
      },
      citations: [],
      verification: { status: "PASS", passed: true, unverified_refs: [], unverified_numbers: [] },
      scope_summary: `0 D1 assets in box (${capability})`,
    };
  }

  // Sort top critical assets in box to score deterministically
  const rankedForScoring = [...inBox]
    .sort((a, b) => (Number(b.mw || 0) + Number(b.voltage_kv || 0) * 2) - (Number(a.mw || 0) + Number(a.voltage_kv || 0) * 2))
    .slice(0, 25);

  const scoredStations = rankedForScoring
    .map((c) => {
      const s = scoreSingleAssetDeterministic(c, candidates, swarmRows);
      return {
        id: c.id,
        kind: c.kind,
        name: c.name,
        risk_score: s.risk_score,
        risk_level: s.risk_level,
        nearby_sub_count: s.nearby_sub_count,
        gas_coupled: s.gas_coupled,
        metric: c.voltage_kv ? `${c.voltage_kv} kV` : c.mw ? `${c.mw} MW` : c.capacity || c.kind,
        operator: c.operator || null,
        owners: c.owners || null,
        tickers: c.tickers || null,
        region: c.metro || c.region || null,
        source: c.source,
        lat: c.lat,
        lon: c.lon,
      };
    })
    .sort((a, b) => b.risk_score - a.risk_score);

  const topRiskStations = scoredStations.slice(0, 6);
  const selectedRecords = inBox
    .sort((a, b) => (Number(b.mw || 0) + Number(b.voltage_kv || 0) * 2) - (Number(a.mw || 0) + Number(a.voltage_kv || 0) * 2))
    .slice(0, 25)
    .map((c) => ({
      id: c.id, kind: c.kind, name: c.name, mw: c.mw ?? undefined, voltage_kv: c.voltage_kv ?? undefined,
      fuel: c.fuel || undefined, status: c.status || undefined, operator: c.operator || undefined,
      owners: c.owners || undefined, tickers: c.tickers || undefined, region: c.metro || c.region || undefined,
      system: c.system || undefined, capacity: c.capacity || c.capacity_note || undefined,
    }));

  let fuelMix = null;
  try {
    fuelMix = telRow?.fuel_mix_json ? JSON.parse(telRow.fuel_mix_json) : null;
  } catch {
    fuelMix = null;
  }

  const areaContext = {
    capability,
    bounds: { north, south, east, west },
    rollup: {
      total_assets: inBox.length,
      total_mw: totalMw,
      max_kv: maxKv,
      by_kind: byKind,
      top_risk_stations: topRiskStations.map((t) => ({ id: t.id, name: t.name, risk_score: t.risk_score, risk_level: t.risk_level, metric: t.metric, region: t.region })),
      affected_entities: Array.from(operators).slice(0, 10),
      regions: Array.from(regions).slice(0, 8),
    },
    telemetry: telRow ? { obs_date: telRow.obs_date, ontario_demand_mw: telRow.ontario_demand_mw, peak_demand_mw: telRow.peak_demand_mw, fuel_share_pct: fuelMix?.share_pct || null } : null,
    records: selectedRecords,
  };

  const areaSystem =
    "You are a North American grid operations & threat analyst producing a concise 5-part Commander BLUF for a selected map bounding box and capability filter. Keep each field to 1-2 short sentences. STRICT ZERO-INVENTION RULE: Cite ONLY record IDs, stations, regions, operators, tickers, MW, and kV values present verbatim in the provided JSON `rollup` and `records`. Output valid JSON with: `bluf`, `capacity_and_fuel`, `dependencies_and_risks`, `affected_operators_and_regions`, `watch_posture`, and `cited_ids`.";

  const baseInput = {
    messages: [
      { role: "system", content: areaSystem },
      { role: "user", content: JSON.stringify(areaContext) },
    ],
    temperature: 0.1,
    max_tokens: 1600,
    response_format: { type: "json_schema", json_schema: AREA_BLUF_SCHEMA },
  };

  let modelUsed = PRIMARY_MODEL;
  let rawObj = null;
  try {
    let res;
    try {
      res = await env.AI.run(PRIMARY_MODEL, { ...baseInput, chat_template_kwargs: { enable_thinking: false } });
    } catch (err) {
      if (!isModelUnavailableError(err)) throw err;
      modelUsed = FALLBACK_MODEL;
      res = await env.AI.run(FALLBACK_MODEL, baseInput);
    }
    rawObj = extractAiJsonObject(res);
  } catch {
    modelUsed = "deterministic-fallback";
    rawObj = null;
  }
  let blufObj = {
    bluf: String(rawObj?.bluf || "").replace(/\s+/g, " ").trim(),
    capacity_and_fuel: String(rawObj?.capacity_and_fuel || "").replace(/\s+/g, " ").trim(),
    dependencies_and_risks: String(rawObj?.dependencies_and_risks || "").replace(/\s+/g, " ").trim(),
    affected_operators_and_regions: String(rawObj?.affected_operators_and_regions || "").replace(/\s+/g, " ").trim(),
    watch_posture: String(rawObj?.watch_posture || "").replace(/\s+/g, " ").trim(),
  };

  const selectedIds = new Set(selectedRecords.map((r) => r.id));
  const allowedNums = new Set([0, 1, 2, 3, 4, 5, 6, 15, 35, 55, 60, 75, 80, 100, 120, 150, 220, inBox.length, totalMw, Math.round(totalMw), maxKv]);
  const addN = (v) => {
    const n = Number(v);
    if (Number.isFinite(n)) {
      allowedNums.add(n);
      allowedNums.add(Math.round(n));
    }
  };
  for (const r of selectedRecords) { addN(r.mw); addN(r.voltage_kv); }
  for (const t of topRiskStations) addN(t.risk_score);
  if (telRow) { addN(telRow.ontario_demand_mw); addN(telRow.peak_demand_mw); for (const v of Object.values(fuelMix?.share_pct || {})) addN(v); }

  const allText = Object.values(blufObj).join(" ");
  const unverifiedRefs = [];
  for (const m of allText.matchAll(/\[([A-Za-z0-9_.:-]+)\]/g)) {
    if (!selectedIds.has(m[1]) && !byId.has(m[1])) unverifiedRefs.push(m[1]);
  }
  const unverifiedNumbers = [];
  for (const m of allText.matchAll(/\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(MW|kV|km)\b/gi)) {
    const num = Number(m[1].replace(/,/g, ""));
    let matched = allowedNums.has(num) || allowedNums.has(Math.round(num));
    if (!matched) {
      for (const a of allowedNums) {
        if (Math.abs(a - num) <= 1.1) { matched = true; break; }
      }
    }
    if (!matched) unverifiedNumbers.push(`${m[1]} ${m[2]}`);
  }

  const passed = unverifiedRefs.length === 0 && unverifiedNumbers.length === 0 && Boolean(blufObj.bluf);
  if (!passed) {
    blufObj = {
      bluf: `${inBox.length} D1 assets in box (${capability.toUpperCase()}): ${totalMw} MW tracked${maxKv ? `, up to ${maxKv} kV` : ""}. Top risk asset: ${topRiskStations[0]?.name || "N/A"} (${topRiskStations[0]?.risk_score || "--"}/100 ${topRiskStations[0]?.risk_level || ""}).`,
      capacity_and_fuel: `Tracked capacity in box: ${totalMw} MW across ${inBox.length} assets (${Object.entries(byKind).map(([k, v]) => `${k}: ${v}`).join(", ")}).`,
      dependencies_and_risks: topRiskStations.map((t) => `${t.name} (${t.risk_score}/100 ${t.risk_level}, ${t.metric})`).join("; "),
      affected_operators_and_regions: `Operators/Owners: ${Array.from(operators).slice(0, 6).join(", ") || "None in D1"}. Regions: ${Array.from(regions).slice(0, 6).join(", ") || "None in D1"}.`,
      watch_posture: "Monitor top-scored stations and N-1 substation redundancy inside the selected bounding box.",
    };
  }

  const citedIds = [];
  const citations = [];
  const seen = new Set();
  for (const cid of [...(Array.isArray(rawObj?.cited_ids) ? rawObj.cited_ids : []), ...topRiskStations.map((t) => t.id)]) {
    if (typeof cid !== "string") continue;
    const tr = cid.trim();
    const rec = byId.get(tr);
    if (!rec || seen.has(tr)) continue;
    seen.add(tr);
    citedIds.push(tr);
    citations.push({
      id: rec.id, kind: rec.kind, name: rec.name,
      lat: Number.isFinite(rec.lat) ? rec.lat : null,
      lon: Number.isFinite(rec.lon) ? rec.lon : null,
      subtitle: rec.subtitle,
    });
  }

  return {
    ok: true,
    model_id: modelUsed,
    capability,
    bounds: { north, south, east, west },
    rollup: {
      total_assets: inBox.length,
      total_mw: totalMw,
      max_kv: maxKv,
      by_kind: byKind,
      top_risk_stations: topRiskStations,
      affected_entities: Array.from(operators).slice(0, 10),
      regions: Array.from(regions).slice(0, 8),
    },
    bluf: blufObj,
    citations: citations.slice(0, 10),
    verification: {
      status: passed ? "PASS" : "UNVERIFIED_FALLBACK",
      passed,
      unverified_refs: unverifiedRefs.slice(0, 5),
      unverified_numbers: unverifiedNumbers.slice(0, 5),
    },
    scope_summary: `${inBox.length} assets in box • ${totalMw} MW • ${capability}`,
  };
}
