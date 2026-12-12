const HIFLD_QUERY_URL =
  "https://services1.arcgis.com/Hp6G80Pky0om7QvQ/arcgis/rest/services/Electric_Power_Transmission_Lines/FeatureServer/0/query";
const TILE_STEP_DEG = 0.5;
const MAX_BBOX_SPAN_DEG = 4.0;
const TILE_CACHE_TTL_SEC = 604800; // 7 days
const UPSTREAM_TIMEOUT_MS = 12000;
const CACHE_KEY_ORIGIN = "https://pierrepowerscraper.ca";

function jsonError(status, message, corsHeaders = {}) {
  return new Response(JSON.stringify({ ok: false, error: message }), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      ...corsHeaders,
    },
  });
}

export function parseAndValidateBbox(url) {
  const westRaw = url.searchParams.get("west");
  const southRaw = url.searchParams.get("south");
  const eastRaw = url.searchParams.get("east");
  const northRaw = url.searchParams.get("north");

  if (westRaw === null || southRaw === null || eastRaw === null || northRaw === null) {
    return { ok: false, error: "missing_bbox_params" };
  }

  const west = Number(westRaw);
  const south = Number(southRaw);
  const east = Number(eastRaw);
  const north = Number(northRaw);

  if (![west, south, east, north].every(Number.isFinite)) {
    return { ok: false, error: "invalid_bbox_numbers" };
  }
  if (west < -180 || east > 180 || south < -90 || north > 90 || west >= east || south >= north) {
    return { ok: false, error: "invalid_bbox_bounds" };
  }
  if (east - west > MAX_BBOX_SPAN_DEG || north - south > MAX_BBOX_SPAN_DEG) {
    return { ok: false, error: "bbox_exceeds_max_4_deg_span" };
  }

  const mvRaw = url.searchParams.get("min_voltage") ?? url.searchParams.get("minVoltage");
  let minVoltage = 0;
  if (mvRaw !== null && mvRaw.trim() !== "") {
    minVoltage = Number(mvRaw);
    if (!Number.isFinite(minVoltage) || minVoltage < 0) {
      return { ok: false, error: "invalid_min_voltage" };
    }
  }

  return { ok: true, west, south, east, north, minVoltage };
}

export function computeTilesForBbox({ west, south, east, north }) {
  const eps = 1e-9;
  const xStart = Math.floor(west / TILE_STEP_DEG);
  const xEnd = Math.floor((east - eps) / TILE_STEP_DEG);
  const yStart = Math.floor(south / TILE_STEP_DEG);
  const yEnd = Math.floor((north - eps) / TILE_STEP_DEG);

  const tiles = [];
  for (let x = xStart; x <= xEnd; x += 1) {
    for (let y = yStart; y <= yEnd; y += 1) {
      const w = (x * TILE_STEP_DEG).toFixed(1);
      const s = (y * TILE_STEP_DEG).toFixed(1);
      const e = ((x + 1) * TILE_STEP_DEG).toFixed(1);
      const n = ((y + 1) * TILE_STEP_DEG).toFixed(1);
      const cacheUrl = `${CACHE_KEY_ORIGIN}/__tile_cache/hifld-hv-lines/v1?w=${w}&s=${s}&e=${e}&n=${n}`;
      tiles.push({ w, s, e, n, cacheUrl });
    }
  }
  return tiles;
}

async function fetchOrLoadTile(tile, cache) {
  const cacheReq = new Request(tile.cacheUrl, { method: "GET" });
  if (cache) {
    try {
      const cachedResp = await cache.match(cacheReq);
      if (cachedResp) {
        const cachedData = await cachedResp.json();
        if (Array.isArray(cachedData?.features)) {
          return { hit: true, features: cachedData.features };
        }
      }
    } catch {
      // Fall through to upstream fetch on malformed cache entry
    }
  }

  const upstreamParams = new URLSearchParams({
    where: "1=1",
    geometry: `${tile.w},${tile.s},${tile.e},${tile.n}`,
    geometryType: "esriGeometryEnvelope",
    inSR: "4326",
    spatialRel: "esriSpatialRelIntersects",
    outFields: "OBJECTID,ID,OWNER,VOLTAGE,VOLT_CLASS,TYPE,STATUS,SUB_1,SUB_2",
    outSR: "4326",
    f: "geojson",
  });

  const upstreamRes = await fetch(`${HIFLD_QUERY_URL}?${upstreamParams.toString()}`, {
    headers: {
      "User-Agent": "Mozilla/5.0 (compatible; PierresPowerScraperWorker/1.0)",
      Accept: "application/json",
    },
    signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
  });
  if (!upstreamRes.ok) {
    throw new Error(`hifld_upstream_http_${upstreamRes.status}`);
  }

  const upstreamJson = await upstreamRes.json();
  const features = Array.isArray(upstreamJson?.features) ? upstreamJson.features : [];

  if (cache) {
    const cacheBody = JSON.stringify({ type: "FeatureCollection", features });
    const cacheResp = new Response(cacheBody, {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": `public, max-age=${TILE_CACHE_TTL_SEC}`,
      },
    });
    await cache.put(cacheReq, cacheResp);
  }

  return { hit: false, features };
}

function getFeatureDedupeKey(feature, fallbackIdx) {
  const props = feature?.properties || {};
  if (props.OBJECTID !== undefined && props.OBJECTID !== null) return `oid:${props.OBJECTID}`;
  if (props.ID !== undefined && props.ID !== null && String(props.ID).trim() !== "") return `id:${props.ID}`;
  if (feature?.id !== undefined && feature?.id !== null) return `fid:${feature.id}`;
  return `idx:${fallbackIdx}:${JSON.stringify(feature?.geometry?.coordinates?.[0] || [])}`;
}

export async function handleHifldHvLines(request, corsHeaders = {}) {
  const url = new URL(request.url);
  const parsed = parseAndValidateBbox(url);
  if (!parsed.ok) {
    return jsonError(400, parsed.error, corsHeaders);
  }

  const tiles = computeTilesForBbox(parsed);
  if (tiles.length === 0 || tiles.length > 100) {
    return jsonError(400, "invalid_tile_count", corsHeaders);
  }

  const cache = typeof caches !== "undefined" ? caches.default : null;
  let tileResults;
  try {
    tileResults = await Promise.all(tiles.map((t) => fetchOrLoadTile(t, cache)));
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return jsonError(502, `upstream_gis_error:${msg}`, corsHeaders);
  }

  let hits = 0;
  let misses = 0;
  const deduped = new Map();
  let seq = 0;

  for (const res of tileResults) {
    if (res.hit) hits += 1;
    else misses += 1;

    for (const feat of res.features) {
      const voltage = Number(feat?.properties?.VOLTAGE || 0);
      if (parsed.minVoltage > 0 && (!Number.isFinite(voltage) || voltage < parsed.minVoltage)) {
        continue;
      }
      const key = getFeatureDedupeKey(feat, seq);
      seq += 1;
      if (!deduped.has(key)) {
        deduped.set(key, feat);
      }
    }
  }

  return new Response(
    JSON.stringify({
      type: "FeatureCollection",
      features: Array.from(deduped.values()),
    }),
    {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "private, max-age=3600",
        "X-Tile-Cache": `hits=${hits},misses=${misses}`,
        "X-Tile-Count": String(tiles.length),
        Vary: "Cookie, Authorization",
        ...corsHeaders,
      },
    }
  );
}
