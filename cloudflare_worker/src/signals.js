import { FRESHNESS_WINDOW_MS, isWithinFreshnessWindow } from "./brief.js";

export const CORE_TICKERS = [
  "TRP.TO",
  "ENB.TO",
  "H.TO",
  "CPX.TO",
  "FTS.TO",
  "CCO.TO",
  "GEV",
  "CEG",
  "VST",
];

const TICKER_ALIASES = new Map([
  ["TRP", "TRP.TO"],
  ["TRP.TO", "TRP.TO"],
  ["ENB", "ENB.TO"],
  ["ENB.TO", "ENB.TO"],
  ["H", "H.TO"],
  ["H.TO", "H.TO"],
  ["CPX", "CPX.TO"],
  ["CPX.TO", "CPX.TO"],
  ["FTS", "FTS.TO"],
  ["FTS.TO", "FTS.TO"],
  ["CCO", "CCO.TO"],
  ["CCO.TO", "CCO.TO"],
  ["CCJ", "CCO.TO"],
  ["TA", "TA.TO"],
  ["TAC", "TA.TO"],
  ["TA.TO", "TA.TO"],
  ["BEP", "BEP-UN.TO"],
  ["BEP.UN", "BEP-UN.TO"],
  ["BEP-UN.TO", "BEP-UN.TO"],
  ["BIP", "BIP-UN.TO"],
  ["BIP-UN.TO", "BIP-UN.TO"],
  ["AQN", "AQN.TO"],
  ["AQN.TO", "AQN.TO"],
  ["ACO-X.TO", "CU.TO"],
  ["CU", "CU.TO"],
  ["CU.TO", "CU.TO"],
  ["BLX", "BLX.TO"],
  ["BLX.TO", "BLX.TO"],
  ["INE", "INE.TO"],
  ["INE.TO", "INE.TO"],
  ["NPI", "NPI.TO"],
  ["NPI.TO", "NPI.TO"],
  ["EMA", "EMA.TO"],
  ["EMA.TO", "EMA.TO"],
  ["BAM", "BAM.TO"],
  ["BAM.TO", "BAM.TO"],
  ["BN", "BN.TO"],
  ["BN.TO", "BN.TO"],
  ["GEV", "GEV"],
  ["CEG", "CEG"],
  ["VST", "VST"],
]);

const CORRIDOR_REGION_MAP = {
  "qc-ny": ["QC", "NY", "QC-NY"],
  chpe: ["QC", "NY", "QC-NY"],
  "ontario-nuclear": ["ON", "ON-MI", "ON-QC", "ON-NY"],
  enbridge: ["ON", "QC", "AB", "MB", "MI", "NY"],
  "tc-mainline": ["ON", "QC", "AB", "SK", "MB"],
  mainline: ["ON", "QC", "AB", "SK", "MB"],
  midwest: ["MB", "MN", "MB-MN"],
  atlantic: ["NB", "NS", "NL", "PE", "ATLANTIC"],
  west: ["AB", "BC", "AB-BC"],
};

const IGNORE_TOKENS = new Set(["", "N/A", "NA", "NONE", "NULL", "PRIVATE", "TBD", "GOV", "MUNICIPAL"]);

const ACTIVE_PIPELINE_STAGES = new Set(["approved", "licensed", "licensed_construction", "under_construction"]);

function round1(value) {
  return Math.round(Number(value || 0) * 10) / 10;
}

export function canonicalizeTicker(rawToken) {
  if (typeof rawToken !== "string") return null;
  let cleaned = rawToken.trim().toUpperCase();
  if (!cleaned) return null;
  cleaned = cleaned.replace(/^(?:TSX|TSE|NYSE|NASDAQ|US|CA):/i, "").trim();
  if (!cleaned || IGNORE_TOKENS.has(cleaned)) return null;
  if (TICKER_ALIASES.has(cleaned)) return TICKER_ALIASES.get(cleaned);
  if (/^[A-Z0-9]{1,6}(?:[.-][A-Z0-9]{1,4})?$/.test(cleaned)) {
    return cleaned;
  }
  return null;
}

export function parseTickerList(rawTickers) {
  if (!rawTickers) return [];
  const items = Array.isArray(rawTickers)
    ? rawTickers
    : String(rawTickers).split(/[,;/|\s]+/);
  const seen = new Set();
  for (const item of items) {
    const canon = canonicalizeTicker(item);
    if (canon) seen.add(canon);
  }
  return [...seen];
}

function safeJsonParse(raw, fallback = null) {
  if (!raw) return fallback;
  if (typeof raw === "object") return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function isWeekdayObsDate(obsDate) {
  if (typeof obsDate !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(obsDate)) return false;
  const dt = new Date(`${obsDate}T12:00:00Z`);
  if (!Number.isFinite(dt.getTime())) return false;
  const day = dt.getUTCDay();
  return day >= 1 && day <= 5;
}

function isWeekendUtc(nowMs) {
  const day = new Date(nowMs).getUTCDay();
  return day === 0 || day === 6;
}

export function computeFreshness(telemetryRow, briefRow, nowMs = Date.now()) {
  const refIso = telemetryRow?.created_at || null;
  const refMs = refIso ? Date.parse(refIso) : NaN;
  const validRef = Number.isFinite(refMs);
  const ageHours = validRef ? round1(Math.max(0, (nowMs - refMs) / 3600000)) : null;
  const withinWindow = validRef && isWithinFreshnessWindow(refIso, nowMs, FRESHNESS_WINDOW_MS);
  const stale = !withinWindow;
  const weekendHold =
    !stale &&
    isWeekendUtc(nowMs) &&
    Boolean(telemetryRow?.obs_date) &&
    isWeekdayObsDate(telemetryRow.obs_date);

  return {
    obs_date: telemetryRow?.obs_date || null,
    brief_date: briefRow?.brief_date || null,
    telemetry_created_at: refIso,
    age_hours: ageHours,
    freshness_window_hours: Math.round(FRESHNESS_WINDOW_MS / 3600000),
    weekend_hold: weekendHold,
    stale,
  };
}

export function computeTelemetryContext(telemetryRows = []) {
  const normalized = (telemetryRows || []).map((row) => {
    const interties = safeJsonParse(row.interties_json, {}) || {};
    const summary = safeJsonParse(row.raw_summary_json, {}) || {};
    const fuelMix = safeJsonParse(row.fuel_mix_json, null) || summary?.fuel_mix || null;
    return {
      obs_date: row.obs_date || null,
      created_at: row.created_at || null,
      ontario_demand_mw:
        row.ontario_demand_mw !== null && row.ontario_demand_mw !== undefined
          ? Number(row.ontario_demand_mw)
          : null,
      peak_demand_mw:
        row.peak_demand_mw !== null && row.peak_demand_mw !== undefined
          ? Number(row.peak_demand_mw)
          : null,
      net_corridor_exports_mw:
        interties?.total_net_mw !== null && interties?.total_net_mw !== undefined
          ? Number(interties.total_net_mw)
          : null,
      quebec_mw:
        interties?.quebec_mw !== null && interties?.quebec_mw !== undefined
          ? Number(interties.quebec_mw)
          : null,
      new_york_mw:
        interties?.new_york_mw !== null && interties?.new_york_mw !== undefined
          ? Number(interties.new_york_mw)
          : null,
      gas_share_pct:
        fuelMix?.share_pct?.gas !== null && fuelMix?.share_pct?.gas !== undefined
          ? Number(fuelMix.share_pct.gas)
          : null,
      nuclear_share_pct:
        fuelMix?.share_pct?.nuclear !== null && fuelMix?.share_pct?.nuclear !== undefined
          ? Number(fuelMix.share_pct.nuclear)
          : null,
      hydro_share_pct:
        fuelMix?.share_pct?.hydro !== null && fuelMix?.share_pct?.hydro !== undefined
          ? Number(fuelMix.share_pct.hydro)
          : null,
    };
  });

  const weekdayRows = normalized.filter((r) => isWeekdayObsDate(r.obs_date));
  const series = weekdayRows.length > 0 ? weekdayRows : normalized;
  const latest = series[0] || null;
  const baselinePool = series.slice(1, 6);

  const avgField = (pool, key) => {
    const vals = pool.map((r) => r[key]).filter((v) => Number.isFinite(v));
    if (vals.length === 0) return null;
    return round1(vals.reduce((a, b) => a + b, 0) / vals.length);
  };

  const gasBaseline = avgField(baselinePool, "gas_share_pct");
  const demandBaseline = avgField(baselinePool, "ontario_demand_mw");
  const exportsBaseline = avgField(baselinePool, "net_corridor_exports_mw");

  const gasDelta =
    latest && Number.isFinite(latest.gas_share_pct) && Number.isFinite(gasBaseline)
      ? round1(latest.gas_share_pct - gasBaseline)
      : null;
  const demandDeltaPct =
    latest && Number.isFinite(latest.ontario_demand_mw) && Number.isFinite(demandBaseline) && demandBaseline > 0
      ? round1(((latest.ontario_demand_mw - demandBaseline) / demandBaseline) * 100)
      : null;
  const exportsDeltaMw =
    latest && Number.isFinite(latest.net_corridor_exports_mw) && Number.isFinite(exportsBaseline)
      ? round1(latest.net_corridor_exports_mw - exportsBaseline)
      : null;

  return {
    latest,
    weekday_rows_available: series.length,
    baseline_days_used: baselinePool.length,
    fallback_single_day: baselinePool.length === 0,
    gas_share_pct: latest?.gas_share_pct ?? null,
    gas_share_baseline_5d_pct: gasBaseline,
    gas_share_delta_pct: gasDelta,
    nuclear_share_pct: latest?.nuclear_share_pct ?? null,
    ontario_demand_mw: latest?.ontario_demand_mw ?? null,
    peak_demand_mw: latest?.peak_demand_mw ?? null,
    demand_baseline_5d_mw: demandBaseline,
    demand_delta_pct: demandDeltaPct,
    net_corridor_exports_mw: latest?.net_corridor_exports_mw ?? null,
    exports_baseline_5d_mw: exportsBaseline,
    exports_delta_mw: exportsDeltaMw,
  };
}

function swarmMatchesBucket(swarm, bucket) {
  const cid = String(swarm.corridor_id || "").toLowerCase();
  const cname = String(swarm.corridor_name || "").toLowerCase();
  const hasNuclear =
    bucket.fuels.has("nuclear") ||
    bucket.futureProjects.some((fp) => String(fp.category || "").toLowerCase() === "nuclear");
  const hasGasSystem = (needle) =>
    bucket.gasSystems.some((s) => s.toLowerCase().includes(needle)) ||
    bucket.futureProjects.some((fp) => String(fp.name || "").toLowerCase().includes(needle));

  if (cid.includes("nuclear") || cname.includes("nuclear")) {
    return hasNuclear && bucket.regions.has("ON");
  }

  if (cid.includes("enbridge") || cname.includes("enbridge")) {
    return hasGasSystem("enbridge");
  }

  if (cid.includes("tc-mainline") || cid.includes("mainline") || cname.includes("mainline")) {
    return hasGasSystem("mainline") || hasGasSystem("tc ");
  }

  for (const assetCorridor of bucket.corridors) {
    const ac = assetCorridor.toLowerCase();
    if (cid === ac || cid.includes(ac) || ac.includes(cid)) return true;
  }

  if (cid.includes("qc-ny") || cid.includes("chpe")) {
    return bucket.corridors.has("QC-NY") || (bucket.regions.has("QC") && bucket.regions.has("NY")) || bucket.txLines.some((tx) => String(tx.name || "").toLowerCase().includes("chpe"));
  }

  for (const [prefix, mapped] of Object.entries(CORRIDOR_REGION_MAP)) {
    if (prefix === "ontario-nuclear" || prefix === "enbridge" || prefix === "tc-mainline" || prefix === "mainline" || prefix === "qc-ny" || prefix === "chpe") {
      continue;
    }
    if (cid.includes(prefix) || cname.includes(prefix)) {
      if (mapped.some((tag) => bucket.corridors.has(tag) || bucket.regions.has(tag))) {
        return true;
      }
    }
  }

  return false;
}

function ensureBucket(map, ticker) {
  if (!map.has(ticker)) {
    map.set(ticker, {
      ticker,
      plants: [],
      gasAssets: [],
      txLines: [],
      datacenters: [],
      futureProjects: [],
      corridors: new Set(),
      regions: new Set(),
      fuels: new Set(),
      gasSystems: [],
    });
  }
  return map.get(ticker);
}

export function computeMarketSignals({
  plants = [],
  gasInfrastructure = [],
  transmissionLines = [],
  datacenters = [],
  futureProjects = [],
  telemetryRows = [],
  briefRow = null,
  swarmScores = [],
  nowMs = Date.now(),
} = {}) {
  const latestTelemetry = telemetryRows[0] || null;
  const freshness = computeFreshness(latestTelemetry, briefRow, nowMs);
  const telemetryContext = computeTelemetryContext(telemetryRows);

  const buckets = new Map();
  for (const ticker of CORE_TICKERS) {
    ensureBucket(buckets, ticker);
  }

  for (const p of plants) {
    const tickers = parseTickerList(p.tickers);
    for (const ticker of tickers) {
      const b = ensureBucket(buckets, ticker);
      b.plants.push(p);
      if (p.corridor) b.corridors.add(String(p.corridor));
      if (p.region) b.regions.add(String(p.region).toUpperCase());
      if (p.fuel) b.fuels.add(String(p.fuel).toLowerCase());
    }
  }

  for (const g of gasInfrastructure) {
    const tickers = parseTickerList(g.tickers);
    for (const ticker of tickers) {
      const b = ensureBucket(buckets, ticker);
      b.gasAssets.push(g);
      if (g.region) b.regions.add(String(g.region).toUpperCase());
      if (g.system) b.gasSystems.push(String(g.system));
    }
  }

  for (const tx of transmissionLines) {
    const tickers = parseTickerList(tx.tickers);
    for (const ticker of tickers) {
      const b = ensureBucket(buckets, ticker);
      b.txLines.push(tx);
    }
  }

  for (const dc of datacenters) {
    const tickers = parseTickerList(dc.tickers);
    for (const ticker of tickers) {
      const b = ensureBucket(buckets, ticker);
      b.datacenters.push(dc);
      if (dc.region) b.regions.add(String(dc.region).toUpperCase());
    }
  }

  for (const fp of futureProjects) {
    const tickers = parseTickerList(fp.tickers);
    for (const ticker of tickers) {
      const b = ensureBucket(buckets, ticker);
      b.futureProjects.push(fp);
      if (fp.corridor) b.corridors.add(String(fp.corridor));
      if (fp.region) b.regions.add(String(fp.region).toUpperCase());
    }
  }

  const normalizedSwarm = (swarmScores || []).map((s) => ({
    corridor_id: s.corridor_id,
    corridor_name: s.corridor_name || s.corridor_id,
    risk_score: Number(s.risk_score || 0),
    opportunity_score: Number(s.opportunity_score || 0),
    stance: String(s.stance || "neutral").toLowerCase(),
    summary: s.summary || "",
    updated_at: s.updated_at || null,
  }));

  const tickerEntries = [];

  for (const b of buckets.values()) {
    const activeMw = round1(b.plants.reduce((sum, p) => sum + (Number(p.mw) || 0), 0));
    const futureMwDelta = round1(
      b.futureProjects
        .filter((fp) => String(fp.stage || "").toLowerCase() !== "paused")
        .reduce((sum, fp) => sum + (Number(fp.mw_delta) || 0), 0)
    );

    const matchedSwarm = normalizedSwarm.filter((s) => swarmMatchesBucket(s, b));
    const pausedProjects = b.futureProjects.filter(
      (fp) => String(fp.stage || "").toLowerCase() === "paused"
    );

    // 1. Risk Veto Evaluation (strictly separated; never blended with tailwinds)
    const vetoTriggers = [];
    let maxSwarmRisk = null;
    for (const s of matchedSwarm) {
      if (maxSwarmRisk === null || s.risk_score > maxSwarmRisk) {
        maxSwarmRisk = s.risk_score;
      }
      if (s.risk_score >= 75 || s.stance === "caution") {
        vetoTriggers.push({
          source: "swarm_scores",
          corridor_id: s.corridor_id,
          corridor_name: s.corridor_name,
          risk_score: s.risk_score,
          stance: s.stance,
          reason: `${s.corridor_name} flagged risk=${s.risk_score} (${s.stance})`,
        });
      }
    }
    for (const fp of pausedProjects) {
      vetoTriggers.push({
        source: "future_projects",
        project_id: fp.id,
        project_name: fp.name,
        stage: "paused",
        reason: `${fp.name} is paused (${fp.capacity_note || `${fp.mw_delta || 0} MW`})`,
      });
    }

    const riskVeto = {
      active: vetoTriggers.length > 0,
      signal_type: vetoTriggers.length > 0 ? "risk_veto" : null,
      max_swarm_risk_score: maxSwarmRisk,
      paused_projects: pausedProjects.map((fp) => ({ id: fp.id, name: fp.name, stage: fp.stage })),
      triggers: vetoTriggers,
    };

    // 2. Tactical Daily Signal (suppressed automatically when telemetry > 120h stale)
    let tacticalDaily;
    if (freshness.stale) {
      tacticalDaily = {
        horizon: "tactical_daily",
        suppressed: true,
        suppression_reason: "telemetry_stale_over_120h",
        signal_type: null,
        drivers: [],
      };
    } else {
      const hasGasExposure =
        b.fuels.has("natural gas") ||
        b.fuels.has("gas") ||
        b.gasAssets.length > 0 ||
        b.futureProjects.some((fp) => fp.category === "gas_pipeline");
      const hasNuclearExposure =
        b.fuels.has("nuclear") || b.futureProjects.some((fp) => fp.category === "nuclear");
      const hasOntarioOrCorridorExposure =
        b.regions.has("ON") ||
        b.regions.has("QC") ||
        b.txLines.length > 0 ||
        matchedSwarm.length > 0;

      const tDrivers = [];
      let tacticalSignalType = "neutral";

      const gasPct = telemetryContext.gas_share_pct;
      const gasDelta = telemetryContext.gas_share_delta_pct;
      const demandMw = telemetryContext.ontario_demand_mw;
      const demandDeltaPct = telemetryContext.demand_delta_pct;
      const netExports = telemetryContext.net_corridor_exports_mw;
      const exportsDelta = telemetryContext.exports_delta_mw;

      if (hasGasExposure && ((Number.isFinite(gasPct) && gasPct >= 10) || (Number.isFinite(gasDelta) && gasDelta >= 1.5))) {
        tacticalSignalType = "tailwind";
        const deltaNote = Number.isFinite(gasDelta)
          ? ` (${gasDelta >= 0 ? "+" : ""}${gasDelta} pts vs ${telemetryContext.baseline_days_used}d baseline)`
          : " (single-day reading)";
        const topGasAsset = b.gasAssets[0]?.name || b.plants.find((p) => String(p.fuel).toLowerCase().includes("gas"))?.name || b.ticker;
        tDrivers.push(`Ontario gas generation share ${gasPct}%${deltaNote} supports ${topGasAsset}`);
      } else if (hasGasExposure && Number.isFinite(demandMw) && demandMw >= 15500) {
        tacticalSignalType = Number.isFinite(demandDeltaPct) && demandDeltaPct >= 2.5 ? "tailwind" : "watch";
        const topGasAsset = b.gasAssets[0]?.name || b.plants[0]?.name || b.ticker;
        tDrivers.push(
          `Ontario load at ${Math.round(demandMw)} MW (peak ${Math.round(telemetryContext.peak_demand_mw || demandMw)} MW) touches ${topGasAsset}`
        );
      }

      if (hasNuclearExposure && Number.isFinite(telemetryContext.nuclear_share_pct) && telemetryContext.nuclear_share_pct >= 45) {
        if (tacticalSignalType === "neutral") tacticalSignalType = "watch";
        const topNuc = b.plants.find((p) => String(p.fuel).toLowerCase() === "nuclear")?.name || b.futureProjects[0]?.name || b.ticker;
        tDrivers.push(`Ontario nuclear baseload ${telemetryContext.nuclear_share_pct}% share anchors ${topNuc}`);
      }

      if (hasOntarioOrCorridorExposure && Number.isFinite(netExports)) {
        const exportElevated =
          Math.abs(netExports) >= 1200 || (Number.isFinite(exportsDelta) && Math.abs(exportsDelta) >= 350);
        if (exportElevated && tacticalSignalType === "neutral") {
          tacticalSignalType = "watch";
        }
        if (exportElevated || tDrivers.length === 0) {
          tDrivers.push(
            `Corridor net intertie flow ${Math.round(netExports)} MW across ${[...b.corridors, ...b.regions].slice(0, 3).join("/") || "Ontario/QC"}`
          );
        }
      }

      tacticalDaily = {
        horizon: "tactical_daily",
        suppressed: false,
        suppression_reason: null,
        signal_type: tacticalSignalType,
        drivers: tDrivers.slice(0, 4),
      };
    }

    // 3. Structural Capex Signal (always preserved even during telemetry staleness)
    const topPlants = [...b.plants]
      .sort((a, c) => (Number(c.mw) || 0) - (Number(a.mw) || 0))
      .slice(0, 2);
    const activeFuture = b.futureProjects.filter(
      (fp) => String(fp.stage || "").toLowerCase() !== "paused"
    );
    const committedFuture = activeFuture.filter((fp) =>
      ACTIVE_PIPELINE_STAGES.has(String(fp.stage || "").toLowerCase())
    );
    const bullishSwarm = matchedSwarm.filter(
      (s) => s.stance === "bullish" && s.risk_score < 75
    );

    const sDrivers = [];
    if (topPlants.length > 0) {
      const names = topPlants.map((p) => `${p.name} (${Math.round(Number(p.mw) || 0)} MW)`).join(", ");
      sDrivers.push(`${Math.round(activeMw).toLocaleString("en-US")} MW active generation anchored by ${names}`);
    }
    if (b.gasAssets.length > 0) {
      const topGas = b.gasAssets[0]?.name || b.gasAssets[0]?.system;
      sDrivers.push(`${b.gasAssets.length} pipeline/gate assets including ${topGas}`);
    }
    if (b.txLines.length > 0) {
      const topTx = b.txLines[0]?.name;
      sDrivers.push(`${b.txLines.length} high-voltage transmission corridors (${topTx})`);
    }
    if (activeFuture.length > 0) {
      const topFp = [...activeFuture].sort((a, c) => (Number(c.mw_delta) || 0) - (Number(a.mw_delta) || 0))[0];
      sDrivers.push(
        `${activeFuture.length} pipeline projects (+${Math.round(futureMwDelta).toLocaleString("en-US")} MW delta), led by ${topFp.name} (${topFp.stage}${topFp.target_year ? `, ${topFp.target_year}` : ""})`
      );
    }
    if (bullishSwarm.length > 0) {
      const bs = bullishSwarm[0];
      sDrivers.push(`Corridor ${bs.corridor_name} opp=${bs.opportunity_score} / risk=${bs.risk_score} (${bs.stance})`);
    }

    const structuralTailwind =
      committedFuture.length > 0 ||
      futureMwDelta >= 500 ||
      activeMw >= 2500 ||
      b.gasAssets.length >= 5 ||
      b.txLines.length >= 5 ||
      bullishSwarm.length > 0;

    const structuralSignalType = structuralTailwind ? "tailwind" : "watch";

    const structuralCapex = {
      horizon: "structural_capex",
      signal_type: structuralSignalType,
      active_mw: activeMw,
      future_mw_delta: futureMwDelta,
      future_projects_count: b.futureProjects.length,
      committed_projects_count: committedFuture.length,
      drivers: sDrivers.slice(0, 4),
      linked_future_projects: b.futureProjects.slice(0, 6).map((fp) => ({
        id: fp.id,
        name: fp.name,
        category: fp.category,
        stage: fp.stage,
        mw_delta: fp.mw_delta,
        target_year: fp.target_year,
        corridor: fp.corridor,
      })),
    };

    // Dominant classification without score blending: risk_veto > tactical_daily > structural_capex
    let topSignalType = "watch";
    let topHorizon = "structural_capex";
    if (riskVeto.active) {
      topSignalType = "risk_veto";
      topHorizon = pausedProjects.length > 0 && vetoTriggers.every((t) => t.source === "future_projects")
        ? "structural_capex"
        : "tactical_daily";
    } else if (!tacticalDaily.suppressed && tacticalDaily.signal_type === "tailwind") {
      topSignalType = "tailwind";
      topHorizon = "tactical_daily";
    } else if (structuralCapex.signal_type === "tailwind") {
      topSignalType = "tailwind";
      topHorizon = "structural_capex";
    } else if (!tacticalDaily.suppressed && tacticalDaily.signal_type === "watch") {
      topSignalType = "watch";
      topHorizon = "tactical_daily";
    }

    tickerEntries.push({
      ticker: b.ticker,
      signal_type: topSignalType,
      horizon: topHorizon,
      exposure_summary: {
        active_mw: activeMw,
        plants_count: b.plants.length,
        gas_assets_count: b.gasAssets.length,
        transmission_count: b.txLines.length,
        datacenters_count: b.datacenters.length,
        future_projects_count: b.futureProjects.length,
        future_mw_delta: futureMwDelta,
        corridors: [...b.corridors].sort(),
        regions: [...b.regions].sort(),
      },
      risk_veto: riskVeto,
      tactical_daily: tacticalDaily,
      structural_capex: structuralCapex,
    });
  }

  // Sort core tickers first, then alphabetically
  const coreOrder = new Map(CORE_TICKERS.map((t, idx) => [t, idx]));
  tickerEntries.sort((a, b) => {
    if (a.risk_veto.active !== b.risk_veto.active) return a.risk_veto.active ? -1 : 1;
    const ai = coreOrder.has(a.ticker) ? coreOrder.get(a.ticker) : 999;
    const bi = coreOrder.has(b.ticker) ? coreOrder.get(b.ticker) : 999;
    if (ai !== bi) return ai - bi;
    return a.ticker.localeCompare(b.ticker);
  });

  const riskVetos = tickerEntries
    .filter((t) => t.risk_veto.active)
    .map((t) => ({
      ticker: t.ticker,
      signal_type: "risk_veto",
      horizon: t.horizon,
      triggers: t.risk_veto.triggers,
    }));

  const tacticalSignals = freshness.stale
    ? []
    : tickerEntries
        .filter((t) => !t.tactical_daily.suppressed && (t.tactical_daily.signal_type === "tailwind" || t.tactical_daily.signal_type === "watch"))
        .map((t) => ({
          ticker: t.ticker,
          signal_type: t.tactical_daily.signal_type,
          horizon: "tactical_daily",
          drivers: t.tactical_daily.drivers,
        }));

  const structuralSignals = tickerEntries.map((t) => ({
    ticker: t.ticker,
    signal_type: t.structural_capex.signal_type,
    horizon: "structural_capex",
    active_mw: t.structural_capex.active_mw,
    future_mw_delta: t.structural_capex.future_mw_delta,
    future_projects_count: t.structural_capex.future_projects_count,
    drivers: t.structural_capex.drivers,
  }));

  return {
    generated_at: new Date(nowMs).toISOString(),
    deterministic: true,
    ai_invoked: false,
    freshness,
    telemetry_context: telemetryContext,
    summary: {
      tickers_count: tickerEntries.length,
      risk_veto_count: riskVetos.length,
      tactical_signals_count: tacticalSignals.length,
      tactical_suppressed: freshness.stale,
      structural_signals_count: structuralSignals.length,
    },
    risk_vetos: riskVetos,
    tactical_signals: tacticalSignals,
    structural_signals: structuralSignals,
    tickers: tickerEntries,
  };
}

export async function loadMarketSignalsFromDb(db, nowMs = Date.now()) {
  const [plantsRes, gasRes, txRes, dcRes, fpRes, telRes, briefRow, swarmRes] = await Promise.all([
    db
      .prepare("SELECT id, name, fuel, mw, status, region, corridor, tickers FROM plants WHERE tickers IS NOT NULL AND tickers != ''")
      .all(),
    db
      .prepare("SELECT id, name, system, asset_kind, region, status, tickers FROM gas_infrastructure WHERE tickers IS NOT NULL AND tickers != ''")
      .all(),
    db
      .prepare("SELECT id, name, voltage_kv, capacity_mw, status, tickers FROM transmission_lines WHERE tickers IS NOT NULL AND tickers != ''")
      .all(),
    db
      .prepare("SELECT id, name, region, capacity_mw, status, tickers FROM datacenters WHERE tickers IS NOT NULL AND tickers != ''")
      .all(),
    db
      .prepare("SELECT id, name, category, stage, mw_delta, capacity_note, target_year, corridor, region, tickers FROM future_projects")
      .all(),
    db
      .prepare("SELECT obs_date, ontario_demand_mw, peak_demand_mw, interties_json, raw_summary_json, fuel_mix_json, created_at FROM telemetry_daily ORDER BY obs_date DESC, created_at DESC LIMIT 10")
      .all(),
    db
      .prepare("SELECT brief_date, created_at FROM daily_briefs ORDER BY created_at DESC LIMIT 1")
      .first(),
    db
      .prepare("SELECT corridor_id, corridor_name, risk_score, opportunity_score, stance, summary, updated_at FROM swarm_scores ORDER BY risk_score DESC")
      .all(),
  ]);

  return computeMarketSignals({
    plants: plantsRes.results || [],
    gasInfrastructure: gasRes.results || [],
    transmissionLines: txRes.results || [],
    datacenters: dcRes.results || [],
    futureProjects: fpRes.results || [],
    telemetryRows: telRes.results || [],
    briefRow: briefRow || null,
    swarmScores: swarmRes.results || [],
    nowMs,
  });
}
