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
  if (!/^https:\/\/raw\.githubusercontent\.com\/TechVisionGh\/kasa-screen-reader\/[0-9a-f]{40}\//.test(v.url)) throw new Error("bad url");
  return v;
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
    if (url.pathname === "/admin" || url.pathname.startsWith("/admin/")) return admin(request, env, url);
    let path = url.pathname.replace(/\/+$/, "") || "/";
    if (path.endsWith(".html")) path = path.slice(0, -5) || "/";
    if (path === "/version.json") {
      const v = await latest();
      return new Response(JSON.stringify(v), { headers: { "content-type": "application/json", "cache-control": "public, max-age=300" } });
    }
    if (path === "/download") {
      if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method not allowed", { status: 405 });
      const v = await latest();
      const h = {};
      const range = request.headers.get("range");
      if (range && /^bytes=\d*-\d*$/.test(range)) h.range = range;   // a broken download carries on
      const r = await fetch(v.url, { headers: h, cf: { cacheTtl: 86400, cacheEverything: true } });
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
