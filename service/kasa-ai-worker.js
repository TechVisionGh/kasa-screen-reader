// Kasa picture service: describes one picture for Kasa Screen Reader users who have no AI key of their own.
// The Gemini key is set by the owner in the Kasa admin page (kasa.netwavesolution.net/admin) and kept in KV,
// encrypted with ENC_KEY. The admin page also turns the service on and off. Pictures are passed to Gemini and
// never stored.
const MAX_IMAGE_B64 = 2_800_000;   // about 2 MB of picture
const MAX_PROMPT = 1500;
const PER_MINUTE = 20;              // per address, per server (a soft limit; Google's own quota is the hard one)
const PER_DAY = 300;
const MODELS = ["gemini-flash-latest", "gemini-3.5-flash", "gemini-2.5-flash"];
const seen = new Map();             // address -> {minute, m, day, d}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function allowed(ip) {
  const now = Date.now(), minute = Math.floor(now / 60000), day = Math.floor(now / 86400000);
  const s = seen.get(ip) || { minute, m: 0, day, d: 0 };
  if (s.minute !== minute) { s.minute = minute; s.m = 0; }
  if (s.day !== day) { s.day = day; s.d = 0; }
  s.m++; s.d++;
  seen.set(ip, s);
  if (seen.size > 5000) seen.clear();
  return s.m <= PER_MINUTE && s.d <= PER_DAY;
}

let cached = { key: null, at: 0, on: false };
async function settings(env) {
  if (Date.now() - cached.at < 60000) return cached;
  let key = env.GEMINI_KEY || null, on = true;
  try {
    on = (await env.HUB.get("ai_enabled")) !== "false";
    const stored = await env.HUB.get("gemini_key_enc");
    if (stored && env.ENC_KEY) {
      const toBytes = h => new Uint8Array(h.match(/../g).map(x => parseInt(x, 16)));
      const [ivh, cth] = stored.split(":");
      const aes = await crypto.subtle.importKey("raw", toBytes(env.ENC_KEY), "AES-GCM", false, ["decrypt"]);
      key = new TextDecoder().decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv: toBytes(ivh) }, aes, toBytes(cth)));
    }
  } catch (e) { /* fall back to the secret, if any */ }
  cached = { key, on: on && !!key, at: Date.now() };
  return cached;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const cfg = await settings(env);
    const on = env.ENABLED !== "false" && cfg.on;
    if (url.pathname === "/health") return json({ on });
    if (request.method !== "POST" || url.pathname !== "/v1/describe") return json({ error: "Not found" }, 404);
    if (!on) return json({ error: "The shared picture service is off. Add your own free key with Kasa+Shift+K." }, 503);
    if (!(request.headers.get("user-agent") || "").startsWith("KasaScreenReader")) return json({ error: "Kasa only" }, 403);
    if (Number(request.headers.get("content-length") || 0) > MAX_IMAGE_B64 + MAX_PROMPT + 1000)
      return json({ error: "The picture is too large." }, 413);
    if (!allowed(request.headers.get("cf-connecting-ip") || "unknown"))
      return json({ error: "Too many pictures at once. Wait a minute and try again." }, 429);
    let body;
    try { body = await request.json(); } catch { return json({ error: "Bad request" }, 400); }
    const image = typeof body.image === "string" ? body.image : "";
    const prompt = typeof body.prompt === "string" ? body.prompt.slice(0, MAX_PROMPT) : "";
    const mime = body.mime === "image/jpeg" ? "image/jpeg" : "image/png";
    if (!image || image.length > MAX_IMAGE_B64 || !/^[A-Za-z0-9+/=]+$/.test(image.slice(0, 200)) || !prompt)
      return json({ error: "A picture and a question are needed." }, 400);
    const contents = [{ parts: [{ inline_data: { mime_type: mime, data: image } }, { text: prompt }] }];
    // Describing a picture needs no long thinking: ask for a quick answer (models that do not know the
    // setting are asked again without it).
    const quick = JSON.stringify({ contents, generationConfig: { maxOutputTokens: 800, thinkingConfig: { thinkingBudget: 0 } } });
    const plain = JSON.stringify({ contents, generationConfig: { maxOutputTokens: 800 } });
    let last = "";
    for (const model of (env.MODEL ? [env.MODEL, ...MODELS] : MODELS)) {
      let r;
      const call = body => fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
        method: "POST", headers: { "content-type": "application/json", "x-goog-api-key": cfg.key }, body,
        signal: AbortSignal.timeout(40000),
      });
      const started = Date.now();
      try {
        r = await call(quick);
        if (r.status === 400) r = await call(plain);
      } catch (e) { last = `${model} gave no answer in ${Math.round((Date.now() - started) / 1000)} s`; continue; }
      if (r.status === 404) { if (!last) last = `${model} not found`; continue; }
      if (r.status === 429) return json({ error: "The shared picture service is busy today. Try later, or add your own free key with Kasa+Shift+K." }, 429);
      if (!r.ok) { let why = ""; try { why = ((await r.json()).error || {}).message || ""; } catch (e) {}
        last = `${model} answered ${r.status} ${why.slice(0, 120)}`; continue; }
      const data = await r.json();
      const parts = data?.candidates?.[0]?.content?.parts || [];
      return json({ text: parts.map(p => p.text || "").join("").trim(), model });
    }
    return json({ error: `The picture service could not describe this picture (${last}).` }, 502);
  },
};
