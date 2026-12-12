export const IESO_DEMAND_URL = "https://reports-public.ieso.ca/public/Demand/PUB_Demand.csv";
export const IESO_INTERTIE_URL = "https://reports-public.ieso.ca/public/IntertieScheduleFlow/PUB_IntertieScheduleFlow.xml";
export const IESO_FUEL_MIX_URL = "https://reports-public.ieso.ca/public/GenOutputbyFuelHourly/PUB_GenOutputbyFuelHourly.xml";

const FETCH_HEADERS = {
  "User-Agent": "Mozilla/5.0 (compatible; PierresPowerScraperWorker/1.0)",
};

const TRACKED_FUELS = ["NUCLEAR", "GAS", "HYDRO", "WIND", "SOLAR", "BIOFUEL"];

function round1(val) {
  return Math.round(Number(val || 0) * 10) / 10;
}

export async function fetchIesoDemand() {
  const res = await fetch(IESO_DEMAND_URL, {
    headers: FETCH_HEADERS,
    signal: AbortSignal.timeout(15000),
  });
  if (!res.ok) {
    throw new Error(`ieso_demand_http_${res.status}`);
  }
  const csv = await res.text();
  const lines = csv.split(/\r?\n/);

  let createdAtIeso = null;
  const rows = [];

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;
    if (line.startsWith("\\\\Created at")) {
      createdAtIeso = line.replace(/^\\\\Created at\s*/i, "").replace(/,+$/, "").trim();
      continue;
    }
    if (line.startsWith("\\") || line.startsWith("Date,")) continue;

    const parts = line.split(",");
    if (parts.length < 4) continue;
    const obsDate = parts[0].trim();
    const hour = Number.parseInt(parts[1].trim(), 10);
    const marketDemand = Number.parseFloat(parts[2].trim());
    const ontarioDemand = Number.parseFloat(parts[3].trim());

    if (
      /^\d{4}-\d{2}-\d{2}$/.test(obsDate) &&
      Number.isFinite(hour) &&
      Number.isFinite(marketDemand) &&
      Number.isFinite(ontarioDemand)
    ) {
      rows.push({
        obs_date: obsDate,
        hour,
        market_demand_mw: round1(marketDemand),
        ontario_demand_mw: round1(ontarioDemand),
      });
    }
  }

  if (rows.length === 0) {
    throw new Error("ieso_demand_empty_rows");
  }

  const latest = rows[rows.length - 1];
  const window24h = rows.slice(-24);
  let peakOntario = -Infinity;
  let minOntario = Infinity;
  let peakMarket = -Infinity;

  for (const r of window24h) {
    if (r.ontario_demand_mw > peakOntario) peakOntario = r.ontario_demand_mw;
    if (r.ontario_demand_mw < minOntario) minOntario = r.ontario_demand_mw;
    if (r.market_demand_mw > peakMarket) peakMarket = r.market_demand_mw;
  }

  return {
    obs_date: latest.obs_date,
    as_of: latest.obs_date,
    carried_forward: false,
    latest_hour: latest.hour,
    ontario_demand_mw: latest.ontario_demand_mw,
    market_demand_mw: latest.market_demand_mw,
    peak_demand_mw: round1(peakOntario),
    min_demand_24h_mw: round1(minOntario),
    peak_market_demand_mw: round1(peakMarket),
    rows_24h_count: window24h.length,
    total_rows_ytd: rows.length,
    created_at_ieso: createdAtIeso,
  };
}

export async function fetchIesoInterties() {
  const res = await fetch(IESO_INTERTIE_URL, {
    headers: FETCH_HEADERS,
    signal: AbortSignal.timeout(15000),
  });
  if (!res.ok) {
    throw new Error(`ieso_intertie_http_${res.status}`);
  }
  const xml = await res.text();

  const docDateMatch = xml.match(/<Date>(\d{4}-\d{2}-\d{2})<\/Date>/);
  const zoneRegex = /<IntertieZone>([\s\S]*?)<\/IntertieZone>/g;
  const actualRegex = /<Actual>\s*<Hour>(\d+)<\/Hour>\s*<Interval>(\d+)<\/Interval>\s*<Flow>([^<]+)<\/Flow>\s*<\/Actual>/g;

  const zoneFlows = {};
  let quebecTotal = 0;
  let quebecZones = 0;
  let newYorkTotal = 0;
  let michiganTotal = 0;
  let manitobaTotal = 0;
  let minnesotaTotal = 0;
  let totalNet = 0;
  let zonesParsed = 0;
  let latestHour = null;
  let latestInterval = null;

  let zoneMatch;
  while ((zoneMatch = zoneRegex.exec(xml)) !== null) {
    const block = zoneMatch[1];
    const nameMatch = block.match(/<IntertieZoneName>([^<]+)<\/IntertieZoneName>/);
    if (!nameMatch) continue;
    const zoneName = nameMatch[1].trim();

    actualRegex.lastIndex = 0;
    let lastActual = null;
    let actMatch;
    while ((actMatch = actualRegex.exec(block)) !== null) {
      lastActual = {
        hour: Number.parseInt(actMatch[1], 10),
        interval: Number.parseInt(actMatch[2], 10),
        flow: Number.parseFloat(actMatch[3].trim()),
      };
    }
    if (!lastActual || !Number.isFinite(lastActual.flow)) continue;

    const flowMw = round1(lastActual.flow);
    zoneFlows[zoneName] = flowMw;
    zonesParsed += 1;
    totalNet += flowMw;
    latestHour = lastActual.hour;
    latestInterval = lastActual.interval;

    if (zoneName.startsWith("PQ.")) {
      quebecTotal += flowMw;
      quebecZones += 1;
    } else if (zoneName === "NEW-YORK") {
      newYorkTotal += flowMw;
    } else if (zoneName === "MICHIGAN") {
      michiganTotal += flowMw;
    } else if (zoneName === "MANITOBA" || zoneName === "MANITOBA SK") {
      manitobaTotal += flowMw;
    } else if (zoneName === "MINNESOTA") {
      minnesotaTotal += flowMw;
    }
  }

  if (zonesParsed === 0) {
    throw new Error("ieso_intertie_empty_zones");
  }

  const docDate = docDateMatch ? docDateMatch[1] : null;
  return {
    doc_date: docDate,
    as_of: docDate,
    carried_forward: false,
    latest_hour: latestHour,
    latest_interval: latestInterval,
    zones_parsed: zonesParsed,
    quebec_zones_count: quebecZones,
    quebec_mw: round1(quebecTotal),
    new_york_mw: round1(newYorkTotal),
    michigan_mw: round1(michiganTotal),
    manitoba_mw: round1(manitobaTotal),
    minnesota_mw: round1(minnesotaTotal),
    total_net_mw: round1(totalNet),
    zones: zoneFlows,
  };
}

export async function fetchIesoFuelMix() {
  const res = await fetch(IESO_FUEL_MIX_URL, {
    headers: FETCH_HEADERS,
    signal: AbortSignal.timeout(15000),
  });
  if (!res.ok) {
    throw new Error(`ieso_fuel_mix_http_${res.status}`);
  }
  const xml = await res.text();
  const createdMatch = xml.slice(0, 1024).match(/<CreatedAt>([^<]+)<\/CreatedAt>/);
  const createdAtIeso = createdMatch ? createdMatch[1].trim() : null;

  // Slice strictly from the final <DailyData> block so parsing 7.7 MB YTD stays < 2ms CPU
  const lastDayIdx = xml.lastIndexOf("<DailyData>");
  if (lastDayIdx === -1) {
    throw new Error("ieso_fuel_mix_missing_daily_data");
  }
  const dayBlock = xml.slice(lastDayIdx);
  const dayMatch = dayBlock.match(/<Day>(\d{4}-\d{2}-\d{2})<\/Day>/);
  const obsDate = dayMatch ? dayMatch[1] : null;

  const hourRegex = /<HourlyData>([\s\S]*?)<\/HourlyData>/g;
  const fuelRegex = /<Fuel>([^<]+)<\/Fuel>[\s\S]*?<Output>([^<]+)<\/Output>/g;

  const sums = {};
  const counts = {};
  let latestByFuel = {};
  let latestHour = 0;
  let hoursParsed = 0;

  let hourMatch;
  while ((hourMatch = hourRegex.exec(dayBlock)) !== null) {
    const hBlock = hourMatch[1];
    const hNumMatch = hBlock.match(/<Hour>(\d+)<\/Hour>/);
    const hourNum = hNumMatch ? Number.parseInt(hNumMatch[1], 10) : hoursParsed + 1;
    const hourTotals = {};

    fuelRegex.lastIndex = 0;
    let fMatch;
    while ((fMatch = fuelRegex.exec(hBlock)) !== null) {
      const rawFuel = fMatch[1].trim().toUpperCase();
      if (!TRACKED_FUELS.includes(rawFuel)) continue;
      const mw = Number.parseFloat(fMatch[2].trim());
      if (!Number.isFinite(mw)) continue;
      const key = rawFuel.toLowerCase();
      const clampedMw = Math.max(0, round1(mw));
      hourTotals[key] = clampedMw;
      sums[key] = (sums[key] || 0) + clampedMw;
      counts[key] = (counts[key] || 0) + 1;
    }

    if (Object.keys(hourTotals).length > 0) {
      hoursParsed += 1;
      if (hourNum >= latestHour) {
        latestHour = hourNum;
        latestByFuel = hourTotals;
      }
    }
  }

  if (hoursParsed === 0) {
    throw new Error("ieso_fuel_mix_empty_hours");
  }

  const latestMw = {};
  const avg24hMw = {};
  let totalLatestMw = 0;
  let totalAvgMw = 0;

  for (const rawFuel of TRACKED_FUELS) {
    const key = rawFuel.toLowerCase();
    const lVal = round1(latestByFuel[key] || 0);
    const aVal = counts[key] ? round1(sums[key] / counts[key]) : 0;
    latestMw[key] = lVal;
    avg24hMw[key] = aVal;
    totalLatestMw += lVal;
    totalAvgMw += aVal;
  }

  const sharePct = {};
  const latestSharePct = {};
  for (const rawFuel of TRACKED_FUELS) {
    const key = rawFuel.toLowerCase();
    sharePct[key] = totalAvgMw > 0 ? round1((avg24hMw[key] / totalAvgMw) * 100) : 0;
    latestSharePct[key] = totalLatestMw > 0 ? round1((latestMw[key] / totalLatestMw) * 100) : 0;
  }

  return {
    obs_date: obsDate,
    as_of: obsDate,
    carried_forward: false,
    latest_hour: latestHour,
    hours_parsed: hoursParsed,
    total_latest_mw: round1(totalLatestMw),
    total_avg_mw: round1(totalAvgMw),
    latest_mw: latestMw,
    avg_24h_mw: avg24hMw,
    share_pct: sharePct,
    latest_share_pct: latestSharePct,
    created_at_ieso: createdAtIeso,
  };
}

export async function fetchIesoTelemetry() {
  const feedsOk = [];
  const feedsFailed = [];
  let demand = null;
  let interties = null;
  let fuelMix = null;

  try {
    demand = await fetchIesoDemand();
    feedsOk.push("ieso_demand_csv");
  } catch (err) {
    feedsFailed.push({
      feed: "ieso_demand_csv",
      error: err instanceof Error ? err.message : String(err),
    });
  }

  try {
    interties = await fetchIesoInterties();
    feedsOk.push("ieso_intertie_xml");
  } catch (err) {
    feedsFailed.push({
      feed: "ieso_intertie_xml",
      error: err instanceof Error ? err.message : String(err),
    });
  }

  try {
    fuelMix = await fetchIesoFuelMix();
    feedsOk.push("ieso_fuel_mix_xml");
  } catch (err) {
    feedsFailed.push({
      feed: "ieso_fuel_mix_xml",
      error: err instanceof Error ? err.message : String(err),
    });
  }

  return { feedsOk, feedsFailed, demand, interties, fuelMix };
}

export function mergeLastKnownGoodTelemetry(fresh, previous, fallbackDate) {
  const prevSummary = previous?.summary || null;
  const prevDemand = prevSummary?.demand || null;
  const prevInterties = previous?.interties && Object.keys(previous.interties).length > 0 ? previous.interties : null;
  const prevFuelMix = previous?.fuelMix && Object.keys(previous.fuelMix).length > 0 ? previous.fuelMix : null;
  const prevObsDate = previous?.obs_date || fallbackDate;

  let demandOut = null;
  if (fresh?.demand) {
    demandOut = {
      ...fresh.demand,
      as_of: fresh.demand.as_of || fresh.demand.obs_date || fallbackDate,
      carried_forward: false,
    };
  } else if (prevDemand) {
    demandOut = {
      ...prevDemand,
      as_of: prevDemand.as_of || prevDemand.obs_date || prevObsDate,
      carried_forward: true,
    };
  }

  let intertiesOut = null;
  if (fresh?.interties) {
    intertiesOut = {
      ...fresh.interties,
      as_of: fresh.interties.as_of || fresh.interties.doc_date || fallbackDate,
      carried_forward: false,
    };
  } else if (prevInterties) {
    intertiesOut = {
      ...prevInterties,
      as_of: prevInterties.as_of || prevInterties.doc_date || prevObsDate,
      carried_forward: true,
    };
  }

  let fuelMixOut = null;
  if (fresh?.fuelMix) {
    fuelMixOut = {
      ...fresh.fuelMix,
      as_of: fresh.fuelMix.as_of || fresh.fuelMix.obs_date || fallbackDate,
      carried_forward: false,
    };
  } else if (prevFuelMix) {
    fuelMixOut = {
      ...prevFuelMix,
      as_of: prevFuelMix.as_of || prevFuelMix.obs_date || prevObsDate,
      carried_forward: true,
    };
  }

  const obsDate =
    fresh?.demand?.obs_date ||
    fresh?.interties?.doc_date ||
    fresh?.fuelMix?.obs_date ||
    prevObsDate ||
    fallbackDate;

  return {
    obsDate,
    demand: demandOut,
    interties: intertiesOut,
    fuelMix: fuelMixOut,
    carriedForwardFeeds: [
      demandOut?.carried_forward ? "demand" : null,
      intertiesOut?.carried_forward ? "interties" : null,
      fuelMixOut?.carried_forward ? "fuel_mix" : null,
    ].filter(Boolean),
  };
}
