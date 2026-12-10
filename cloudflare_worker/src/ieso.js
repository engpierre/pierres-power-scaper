export const IESO_DEMAND_URL = "https://reports-public.ieso.ca/public/Demand/PUB_Demand.csv";
export const IESO_INTERTIE_URL = "https://reports-public.ieso.ca/public/IntertieScheduleFlow/PUB_IntertieScheduleFlow.xml";

const FETCH_HEADERS = {
  "User-Agent": "Mozilla/5.0 (compatible; PierresPowerScraperWorker/1.0)",
};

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

  return {
    doc_date: docDateMatch ? docDateMatch[1] : null,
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

export async function fetchIesoTelemetry() {
  const feedsOk = [];
  const feedsFailed = [];
  let demand = null;
  let interties = null;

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

  return { feedsOk, feedsFailed, demand, interties };
}
