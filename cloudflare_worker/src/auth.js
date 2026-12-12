function toBase64Url(bytes) {
  let bin = "";
  const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  for (let i = 0; i < arr.length; i += 1) {
    bin += String.fromCharCode(arr[i]);
  }
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(str) {
  const b64 = String(str || "").replace(/-/g, "+").replace(/_/g, "/");
  const pad = b64.length % 4 === 0 ? "" : "=".repeat(4 - (b64.length % 4));
  const bin = atob(b64 + pad);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
  return out;
}

export async function timingSafeEqualStrings(a, b) {
  const encoder = new TextEncoder();
  const [ha, hb] = await Promise.all([
    crypto.subtle.digest("SHA-256", encoder.encode(String(a || ""))),
    crypto.subtle.digest("SHA-256", encoder.encode(String(b || ""))),
  ]);
  return crypto.subtle.timingSafeEqual(ha, hb);
}

async function importHmacKey(secret) {
  return crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"]
  );
}

export async function createSessionCookie(secret, ttlSec = 86400) {
  const nowSec = Math.floor(Date.now() / 1000);
  const nonceBytes = new Uint8Array(16);
  crypto.getRandomValues(nonceBytes);
  const payload = { exp: nowSec + ttlSec, nonce: toBase64Url(nonceBytes) };
  const payloadB64 = toBase64Url(new TextEncoder().encode(JSON.stringify(payload)));
  const key = await importHmacKey(secret);
  const sigBuf = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(payloadB64));
  const sigB64 = toBase64Url(new Uint8Array(sigBuf));
  return `ps_session=${payloadB64}.${sigB64}; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=${ttlSec}`;
}

export async function verifySessionCookie(request, secret) {
  if (!secret) return false;
  const cookieHeader = request.headers.get("Cookie") || "";
  if (!cookieHeader) return false;

  let token = "";
  for (const part of cookieHeader.split(";")) {
    const idx = part.indexOf("=");
    if (idx === -1) continue;
    if (part.slice(0, idx).trim() === "ps_session") {
      token = part.slice(idx + 1).trim();
      break;
    }
  }
  if (!token || !token.includes(".")) return false;

  const dotIdx = token.indexOf(".");
  const payloadB64 = token.slice(0, dotIdx);
  const sigB64 = token.slice(dotIdx + 1);
  if (!payloadB64 || !sigB64) return false;

  try {
    const key = await importHmacKey(secret);
    const expectedSigBuf = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(payloadB64));
    const expectedSigB64 = toBase64Url(new Uint8Array(expectedSigBuf));
    const sigMatch = await timingSafeEqualStrings(sigB64, expectedSigB64);
    if (!sigMatch) return false;

    const parsed = JSON.parse(new TextDecoder().decode(fromBase64Url(payloadB64)));
    const nowSec = Math.floor(Date.now() / 1000);
    return Number.isFinite(parsed?.exp) && parsed.exp > nowSec;
  } catch {
    return false;
  }
}

export function getClientIp(request) {
  const cfIp = request.headers.get("CF-Connecting-IP");
  if (cfIp && cfIp.trim()) return cfIp.trim();
  const xff = request.headers.get("X-Forwarded-For");
  if (xff && xff.trim()) {
    const first = xff.split(",")[0].trim();
    if (first) return first;
  }
  return "unknown";
}

export async function checkAuthRateLimit(request, env) {
  if (!env?.AUTH_RATE_LIMITER || typeof env.AUTH_RATE_LIMITER.limit !== "function") {
    return { allowed: true, retryAfter: 60 };
  }
  const ip = getClientIp(request);
  const outcome = await env.AUTH_RATE_LIMITER.limit({ key: `auth:${ip}` });
  return { allowed: Boolean(outcome?.success), retryAfter: 60 };
}

export function clearSessionCookie() {
  return "ps_session=; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=0";
}
