// Kasa hub router: pages, the newest version's facts, and /download streamed from the pinned GitHub commit.
const VERSION_URL = "https://raw.githubusercontent.com/TechVisionGh/kasa-screen-reader/main/version.json";
const HEADERS = {
  "content-type": "text/html; charset=utf-8",
  "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  "strict-transport-security": "max-age=31536000",
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "cache-control": "public, max-age=300",
};
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function latest() {
  const r = await fetch(VERSION_URL, { cf: { cacheTtl: 300, cacheEverything: true } });
  if (!r.ok) throw new Error("version " + r.status);
  const v = await r.json();
  // Updates are GitHub release assets since Kasa 0.45 (pinned raw files before). Only Kasa's own addresses.
  const RELEASE = /^https:\/\/github\.com\/TechVisionGh\/kasa-screen-reader\/releases\/download\/v[0-9][0-9.]*\/KasaSetup-[0-9][0-9.]*-x64\.exe$/;
  const PINNED = /^https:\/\/raw\.githubusercontent\.com\/TechVisionGh\/kasa-screen-reader\/[0-9a-f]{40}\//;
  if (!RELEASE.test(v.url) && !PINNED.test(v.url)) throw new Error("bad url");
  return v;
}

const RELEASES_PAGE = "https://github.com/TechVisionGh/kasa-screen-reader/releases/latest";
function downloadProblem() {
  // Never Cloudflare's "Worker threw exception": say what happened and give a way that works.
  return new Response(`<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Download Kasa Screen Reader</title></head>
<body><main><h1>The download could not start</h1><p>The Kasa download is briefly unavailable from this address.</p>
<p><a href="${RELEASES_PAGE}">Download Kasa Screen Reader from its release page</a>, or try again in a few minutes.</p>
</main></body></html>`, { status: 503, headers: { ...HEADERS, "cache-control": "no-store", "retry-after": "120" } });
}

// Problem reports and health summaries from Kasa (already cleaned on the computer: see core/diagnostics.py).
const reportSeen = new Map();
async function receiveReport(request, env) {
  const j = (b, st = 200) => new Response(JSON.stringify(b), { status: st, headers: { "content-type": "application/json" } });
  if (request.method !== "POST") return j({ error: "POST only" }, 405);
  if (!(request.headers.get("user-agent") || "").startsWith("KasaScreenReader/")) return j({ error: "Kasa only" }, 403);
  if (Number(request.headers.get("content-length") || 0) > 300000) return j({ error: "Too large" }, 413);
  const ip = request.headers.get("cf-connecting-ip") || "?";
  const hour = Math.floor(Date.now() / 3600e3);
  const seen = reportSeen.get(ip);
  const n = seen && seen.hour === hour ? seen.n + 1 : 1;
  reportSeen.set(ip, { hour, n });
  if (reportSeen.size > 5000) reportSeen.clear();
  if (n > 12) return j({ error: "Too many reports this hour" }, 429);
  let r;
  try { r = await request.json(); } catch (e) { return j({ error: "Bad report" }, 400); }
  const kind = r.kind === "problem" ? "problem" : "health";
  const sys = r.system || {};
  await env.DB.prepare("INSERT INTO reports (at, kind, install, version, windows, crashed, description, body) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")
    .bind(new Date().toISOString(), kind, String(r.install || "").slice(0, 32), String(sys.kasa || "").slice(0, 20),
          String(sys.windows || "").slice(0, 120), r.last_run_crashed ? 1 : 0, String(r.description || "").slice(0, 1000),
          JSON.stringify(r).slice(0, 300000)).run();
  return j({ ok: true });
}

let pageCache = { at: 0, pages: null };
async function pages(env) {
  if (pageCache.pages && Date.now() - pageCache.at < 60000) return pageCache.pages;
  const stored = env.HUB ? await env.HUB.get("pages", "json") : null;
  pageCache = { at: Date.now(), pages: stored || (typeof PAGES !== "undefined" ? PAGES : {}) };
  return pageCache.pages;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/v1/report") return receiveReport(request, env);
    if (url.pathname === "/admin" || url.pathname.startsWith("/admin/")) return admin(request, env, url);
    let path = url.pathname.replace(/\/+$/, "") || "/";
    if (path.endsWith(".html")) path = path.slice(0, -5) || "/";
    if (path === "/version.json") {
      let v;
      try { v = await latest(); } catch (e) { return new Response('{"error":"unavailable"}', { status: 503, headers: { "content-type": "application/json" } }); }
      return new Response(JSON.stringify(v), { headers: { "content-type": "application/json", "cache-control": "public, max-age=300" } });
    }
    if (path === "/download") {
      if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method not allowed", { status: 405 });
      let v;
      try { v = await latest(); } catch (e) { return downloadProblem(); }
      const h = {};
      const range = request.headers.get("range");
      if (range && /^bytes=\d*-\d*$/.test(range)) h.range = range;   // a broken download carries on
      let r;
      try { r = await fetch(v.url, { headers: h, redirect: "follow", cf: { cacheTtl: 86400, cacheEverything: true } }); }
      catch (e) { return downloadProblem(); }
      if (r.status !== 200 && r.status !== 206) return downloadProblem();
      const out = new Headers();
      for (const k of ["content-length", "content-range", "accept-ranges", "etag", "last-modified"]) {
        if (r.headers.get(k)) out.set(k, r.headers.get(k));
      }
      out.set("content-type", "application/vnd.microsoft.portable-executable");
      out.set("content-disposition", `attachment; filename="KasaSetup-${v.version.replace(/[^0-9.]/g, "")}.exe"`);
      out.set("x-content-type-options", "nosniff");
      out.set("x-kasa-sha256", v.sha256);
      return new Response(request.method === "HEAD" ? null : r.body, { status: r.status, headers: out });
    }
    const override = env.HUB ? await env.HUB.get("page:" + path) : null;  // page text updated without a new release
    const PAGESET = await pages(env);
    const found = override || PAGESET[path];
    const body = found || "<h1>Page not found</h1><p><a href=\"/\">Go to the Kasa home page</a>.</p>";
    let v = { version: "latest", notes: "", sha256: "" };
    try { v = await latest(); } catch (e) {}
    const page = body.replaceAll("{{VERSION}}", esc(v.version)).replaceAll("{{NOTES}}", esc(v.notes || ""))
      .replaceAll("{{SHA}}", esc(v.sha256 || "shown after the next release"));
    const notice = env.HUB ? await env.HUB.get("notice") : null;
    const withNotice = page.replace("{{NOTICE}}", notice ? `<div class="card note" role="note"><h2>Notice</h2><p>${esc(notice)}</p></div>` : "");
    return new Response(found ? withNotice : PAGESET["/"].replace(/<main id="main" tabindex="-1">[\s\S]*<\/main>/, `<main id="main" tabindex="-1">${page}</main>`),
      { status: found ? 200 : 404, headers: HEADERS });
  },
};
