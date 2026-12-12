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
