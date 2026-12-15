// Kasa hub admin (kasa.netwavesolution.net/admin): only the owner signs in.
// Sign in: a password the owner chooses on first visit with a one-time setup code (valid 24 hours, used once).
// Passwords: PBKDF2-SHA256 with a random salt. Sessions: random 32-byte token in a Secure, HttpOnly, SameSite=Strict
// cookie, kept in KV only as a SHA-256 hash, 12 hours. Every form carries the session's own form token.
// Five wrong passwords from one address lock sign-in for 15 minutes.
// The Gemini key is kept in KV encrypted with AES-GCM (ENC_KEY secret, shared with the kasa-ai Worker) and is never
// shown again, only its last four characters.

const enc = new TextEncoder();
const hex = b => Array.from(new Uint8Array(b)).map(x => x.toString(16).padStart(2, "0")).join("");
const sha256 = async s => hex(await crypto.subtle.digest("SHA-256", enc.encode(s)));
const randomHex = n => hex(crypto.getRandomValues(new Uint8Array(n)));
const escA = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function sameBytes(a, b) {
  if (a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

async function pbkdf2(password, saltHex) {
  const key = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveBits"]);
  const salt = new Uint8Array(saltHex.match(/../g).map(h => parseInt(h, 16)));
  return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: 100000 }, key, 256));
}

async function aesKey(env) {
  const raw = new Uint8Array(env.ENC_KEY.match(/../g).map(h => parseInt(h, 16)));
  return crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
}

async function encryptSecret(env, text) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await aesKey(env), enc.encode(text));
  return hex(iv) + ":" + hex(ct);
}

function adminPage(title, body, status = 200, extra = {}) {
  const html = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>${escA(title)}</title><style>${ADMIN_CSS}</style></head><body>
<a class="skip" href="#main">Skip to main content</a><header><a class="brand" href="/">Kasa Screen Reader</a> <span>Admin</span></header>
<main id="main" tabindex="-1">${body}</main></body></html>`;
  return new Response(html, { status, headers: { ...ADMIN_HEADERS, ...extra } });
}

const ADMIN_CSS = `body{margin:0;background:#0e1726;color:#f4f6fb;font:18px/1.6 "Segoe UI",system-ui,Arial,sans-serif}
a{color:#9fd0ff}:focus-visible{outline:3px solid #ffcc4d;outline-offset:3px}
.skip{position:absolute;left:-999px}.skip:focus{left:1rem;top:1rem;background:#ffcc4d;color:#000;padding:.5rem}
header,main{max-width:46rem;margin:0 auto;padding:1rem 1.25rem}.brand{font-weight:700;color:#fff;font-size:1.3rem}
h1{font-size:1.9rem}h2{color:#ffcc4d;margin-top:2rem}
form{background:#16233a;border-radius:12px;padding:1.1rem 1.3rem;margin:1rem 0}
label{display:block;font-weight:600;margin:.6rem 0 .25rem}
input[type=text],input[type=password],textarea{width:100%;box-sizing:border-box;font:inherit;padding:.6rem;border-radius:8px;border:2px solid #6b7fa6;background:#0b1220;color:#fff}
textarea{min-height:6rem}.hint{color:#c9d2e3;font-size:.95rem;margin:.2rem 0}
button{font:inherit;font-weight:700;background:#ffcc4d;color:#111;border:0;border-radius:8px;padding:.6rem 1.2rem;margin-top:.8rem;cursor:pointer}
button.secondary{background:#c9d2e3}.status{border-left:5px solid #ffcc4d;padding:.4rem 1rem;background:#16233a}
.ok{color:#9be59b}.bad{color:#ffb4b4}`;

const ADMIN_HEADERS = {
  "content-type": "text/html; charset=utf-8",
  "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
  "strict-transport-security": "max-age=31536000", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
  "cache-control": "no-store",
};

function cookie(request, name) {
  const m = (request.headers.get("cookie") || "").match(new RegExp(`(?:^|;\\s*)${name}=([0-9a-f]{64})`));
  return m ? m[1] : null;
}

async function session(request, env) {
  const token = cookie(request, "__Host-kasa_admin");
  if (!token) return null;
  const rec = await env.HUB.get("session:" + await sha256(token), "json");
  if (!rec || rec.expires < Date.now()) return null;
  return rec;  // { expires, form }
}

async function tooManyTries(env, ip) {
  const n = Number(await env.HUB.get("fail:" + ip) || 0);
  return n >= 5;
}

async function failed(env, ip) {
  const n = Number(await env.HUB.get("fail:" + ip) || 0) + 1;
  await env.HUB.put("fail:" + ip, String(n), { expirationTtl: 900 });
}

async function startSession(env) {
  const token = randomHex(32), form = randomHex(16);
  await env.HUB.put("session:" + await sha256(token), JSON.stringify({ expires: Date.now() + 12 * 3600e3, form }),
    { expirationTtl: 12 * 3600 });
  return new Response(null, { status: 303, headers: {
    location: "/admin", "set-cookie": `__Host-kasa_admin=${token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=43200`,
    "cache-control": "no-store" } });
}

const passwordRules = p => typeof p === "string" && p.length >= 10 && p.length <= 200;

async function keyVerdict(key) {
  for (const model of ["gemini-flash-lite-latest", "gemini-flash-latest"]) {
    let r;
    try {  // never leave the page waiting: Google's busy models can take minutes
      r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
        method: "POST", headers: { "content-type": "application/json", "x-goog-api-key": key },
        body: JSON.stringify({ contents: [{ parts: [{ text: "Reply with the single word: ready" }] }] }),
        signal: AbortSignal.timeout(12000),
      });
    } catch (e) {
      return { text: "Google is slow to answer right now, so the key could not be tested. It was kept; press Test the saved key in a minute." };
    }
    if (r.status === 404) continue;
    if (r.ok) return { text: `The key works (model ${model}). Pictures can be described.` };
    let why = "";
    try { why = ((await r.json()).error || {}).message || ""; } catch (e) {}
    why = why.replace(/[A-Za-z0-9_\-]{30,}/g, "").slice(0, 160);  // never echo anything key-like
    if (r.status === 429) return { text: "The key works, but its free limit is used up for now." };
    if (r.status === 400 || r.status === 401 || r.status === 403)
      return { refused: true, text: `Google did not accept this key (${r.status}${why ? ": " + why : ""}).` };
    return { text: `Google answered ${r.status}${why ? ": " + why : ""}. The key was kept; test it again in a minute.` };
  }
  return { text: "No Gemini model answered for this key." };
}

async function geminiTest(env) {
  const stored = await env.HUB.get("gemini_key_enc");
  if (!stored) return "No key saved yet.";
  let key;
  try {
    const [ivh, cth] = stored.split(":");
    const iv = new Uint8Array(ivh.match(/../g).map(h => parseInt(h, 16)));
    const ct = new Uint8Array(cth.match(/../g).map(h => parseInt(h, 16)));
    key = new TextDecoder().decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv }, await aesKey(env), ct));
  } catch (e) {
    return "Kasa could not read the saved key. Save it again.";
  }
  return (await keyVerdict(key)).text;
}

async function admin(request, env, url) {
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  const path = url.pathname.replace(/\/+$/, "");
  const hasPassword = !!(await env.HUB.get("admin_password"));
  const form = request.method === "POST" ? await request.formData() : null;

  // First visit: choose the admin password with the one-time setup code.
  if (!hasPassword) {
    if (path === "/admin/setup" && form) {
      if (await tooManyTries(env, ip)) return adminPage("Wait", "<h1>Too many tries</h1><p>Wait 15 minutes, then try again.</p>", 429);
      const setup = await env.HUB.get("setup_code_hash", "json");
      const code = String(form.get("code") || "").trim().toLowerCase();
      const p1 = String(form.get("password") || ""), p2 = String(form.get("password2") || "");
      if (!setup || setup.expires < Date.now() || !sameBytes(await sha256(code), setup.hash)) {
        await failed(env, ip);
        return adminPage("Setup", setupForm("That setup code is not right, or it has expired."), 401);
      }
      if (!passwordRules(p1) || p1 !== p2) return adminPage("Setup", setupForm("The two passwords must match and be at least 10 characters."), 400);
      const salt = randomHex(16);
      await env.HUB.put("admin_password", JSON.stringify({ salt, hash: await pbkdf2(p1, salt) }));
      await env.HUB.delete("setup_code_hash");  // used once
      return startSession(env);
    }
    return adminPage("Set up the Kasa admin", setupForm(""));
  }

  if (path === "/admin/login" && form) {
    if (await tooManyTries(env, ip)) return adminPage("Wait", "<h1>Too many tries</h1><p>Wait 15 minutes, then try again.</p>", 429);
    const rec = await env.HUB.get("admin_password", "json");
    const ok = sameBytes(await pbkdf2(String(form.get("password") || ""), rec.salt), rec.hash);
    if (!ok) { await failed(env, ip); return adminPage("Sign in", loginForm("That password is not right."), 401); }
    return startSession(env);
  }

  const s = await session(request, env);
  if (!s) return adminPage("Sign in", loginForm(""));
  if (path === "/admin/reports" && !form) return adminPage("Kasa reports", await reportsPage(env, url));

  if (form) {
    if (!sameBytes(String(form.get("form") || ""), s.form)) return adminPage("Expired", "<h1>Please try again</h1><p>The page was out of date. <a href=\"/admin\">Open the admin page</a>.</p>", 403);
    let said = "";
    if (path === "/admin/logout") {
      await env.HUB.delete("session:" + await sha256(cookie(request, "__Host-kasa_admin")));
      return new Response(null, { status: 303, headers: { location: "/", "set-cookie": "__Host-kasa_admin=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0" } });
    } else if (path === "/admin/key") {
      // Pasting can bring spaces, line breaks or quotes along: keep only the key itself.
      const key = String(form.get("gemini_key") || "").replace(/\s+/g, "").replace(/^["'`]+|["'`]+$/g, "");
      if (key.length < 20 || key.length > 300 || !/^[\x21-\x7E]+$/.test(key)) {
        said = `That paste has ${key.length} characters, which is not a whole key. Copy the key again from Google AI Studio and paste it. Nothing was saved.`;
      } else {
        const verdict = await keyVerdict(key);
        if (verdict.refused) said = verdict.text + " Nothing was saved.";
        else {
          await env.HUB.put("gemini_key_enc", await encryptSecret(env, key));
          await env.HUB.put("gemini_key_tail", key.slice(-4));
          said = "Key saved. " + verdict.text;
        }
      }
    } else if (path === "/admin/key-remove") {
      await env.HUB.delete("gemini_key_enc"); await env.HUB.delete("gemini_key_tail");
      said = "Key removed. Pictures are no longer described for people without their own key.";
    } else if (path === "/admin/service") {
      const on = form.get("on") === "yes";
      await env.HUB.put("ai_enabled", on ? "true" : "false");
      said = on ? "Picture service turned on." : "Picture service turned off.";
    } else if (path === "/admin/test") {
      said = await geminiTest(env);
    } else if (path === "/admin/notice") {
      const text = String(form.get("notice") || "").slice(0, 600).trim();
      if (text) await env.HUB.put("notice", text); else await env.HUB.delete("notice");
      said = text ? "Notice saved. It shows on the home page." : "Notice removed from the home page.";
    } else if (path === "/admin/password") {
      const rec = await env.HUB.get("admin_password", "json");
      const now = String(form.get("current") || ""), p1 = String(form.get("password") || ""), p2 = String(form.get("password2") || "");
      if (!sameBytes(await pbkdf2(now, rec.salt), rec.hash)) said = "Your current password is not right. Nothing changed.";
      else if (!passwordRules(p1) || p1 !== p2) said = "The new passwords must match and be at least 10 characters.";
      else { const salt = randomHex(16); await env.HUB.put("admin_password", JSON.stringify({ salt, hash: await pbkdf2(p1, salt) })); said = "Password changed."; }
    }
    return adminPage("Kasa admin", await dashboard(env, s, said));
  }
  return adminPage("Kasa admin", await dashboard(env, s, ""));
}

function setupForm(problem) {
  return `<h1>Set up the Kasa admin</h1>
<p>Type the one-time setup code you were given, then choose your admin password. You will use this password to sign in from now on.</p>
${problem ? `<p class="status bad" role="alert">${escA(problem)}</p>` : ""}
<form method="post" action="/admin/setup">
<label for="code">Setup code</label><input id="code" name="code" type="text" autocomplete="one-time-code" required>
<label for="password">New admin password (at least 10 characters)</label><input id="password" name="password" type="password" autocomplete="new-password" required minlength="10">
<label for="password2">Type the password again</label><input id="password2" name="password2" type="password" autocomplete="new-password" required minlength="10">
<button type="submit">Save and sign in</button></form>`;
}

function loginForm(problem) {
  return `<h1>Sign in</h1>${problem ? `<p class="status bad" role="alert">${escA(problem)}</p>` : ""}
<form method="post" action="/admin/login"><label for="password">Admin password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required>
<button type="submit">Sign in</button></form>`;
}

async function dashboard(env, s, said) {
  const tail = await env.HUB.get("gemini_key_tail");
  const enabled = (await env.HUB.get("ai_enabled")) !== "false";
  const notice = await env.HUB.get("notice") || "";
  const f = `<input type="hidden" name="form" value="${s.form}">`;
  return `<h1>Kasa admin</h1>
${said ? `<p class="status" role="status">${escA(said)}</p>` : ""}
<h2>Picture service</h2>
<p>Key: ${tail ? `saved, ending in <strong>${escA(tail.split("").join(" "))}</strong>` : "<strong>no key saved</strong>"}.
Service: <strong>${enabled ? "on" : "off"}</strong>.</p>
<form method="post" action="/admin/key">${f}
<label for="gemini_key">Gemini API key</label>
<p class="hint" id="keyhint">Paste the key from Google AI Studio. Use a project with no billing, so it can never cost money. The key is stored encrypted and never shown again.</p>
<input id="gemini_key" name="gemini_key" type="password" autocomplete="off" aria-describedby="keyhint" required>
<button type="submit">Save key and test it</button></form>
<form method="post" action="/admin/test">${f}<button type="submit" class="secondary">Test the saved key</button></form>
<form method="post" action="/admin/service">${f}<input type="hidden" name="on" value="${enabled ? "no" : "yes"}">
<button type="submit">${enabled ? "Turn the picture service off" : "Turn the picture service on"}</button></form>
<form method="post" action="/admin/key-remove">${f}<button type="submit" class="secondary">Remove the saved key</button></form>
<h2>Reports from testers</h2>
<p><a href="/admin/reports">Read problem reports and health summaries</a></p>
<h2>Home page notice</h2>
<form method="post" action="/admin/notice">${f}<label for="notice">Notice for testers (empty removes it)</label>
<textarea id="notice" name="notice" maxlength="600">${escA(notice)}</textarea><button type="submit">Save notice</button></form>
<h2>Your password</h2>
<form method="post" action="/admin/password">${f}
<label for="current">Current password</label><input id="current" name="current" type="password" autocomplete="current-password" required>
<label for="np">New password (at least 10 characters)</label><input id="np" name="password" type="password" autocomplete="new-password" required minlength="10">
<label for="np2">Type the new password again</label><input id="np2" name="password2" type="password" autocomplete="new-password" required minlength="10">
<button type="submit">Change password</button></form>
<form method="post" action="/admin/logout">${f}<button type="submit" class="secondary">Sign out</button></form>`;
}


async function reportsPage(env, url) {
  if (!env.DB) return "<h1>Reports</h1><p>The reports store is not connected.</p>";
  const id = Number(url.searchParams.get("id") || 0);
  if (id) {
    const r = await env.DB.prepare("SELECT * FROM reports WHERE id = ?").bind(id).first();
    if (!r) return '<h1>Report not found</h1><p><a href="/admin/reports">Back to reports</a></p>';
    let body = {};
    try { body = JSON.parse(r.body); } catch (e) {}
    const sys = body.system || {};
    const errors = Object.entries(body.errors || {});
    return `<h1>${r.kind === "problem" ? "Problem report" : "Health summary"} ${r.id}</h1>
<p><a href="/admin/reports">Back to reports</a></p>
<h2>Summary</h2><ul><li>When: ${escA(r.at)}</li><li>Kasa ${escA(r.version)}, ${escA(r.windows)}</li>
<li>Computer number: ${escA(r.install)}</li><li>Last run ended in a crash: ${r.crashed ? "yes" : "no"}</li>
<li>Voice: ${escA(sys.speech || "")}</li></ul>
${r.description ? `<h2>What the tester said</h2><p>${escA(r.description)}</p>` : ""}
<h2>Settings</h2><ul>${Object.entries(sys).filter(([k]) => !["kasa", "windows", "speech"].includes(k)).map(([k, v]) => `<li>${escA(k)}: ${escA(v)}</li>`).join("")}</ul>
<h2>Errors (${errors.length})</h2>${errors.length ? `<ul>${errors.map(([k, v]) => `<li>${escA(k)}, ${escA(v)} times</li>`).join("")}</ul>` : "<p>None.</p>"}
${body.log ? `<h2>Log (${body.log.length} lines)</h2><pre style="white-space:pre-wrap">${escA(body.log.join("\n"))}</pre>` : ""}`;
  }
  const rows = (await env.DB.prepare("SELECT id, at, kind, version, crashed, description, substr(body, 1, 2000) AS b FROM reports ORDER BY id DESC LIMIT 60").all()).results || [];
  const counts = (await env.DB.prepare("SELECT kind, COUNT(*) AS n, COUNT(DISTINCT install) AS c FROM reports GROUP BY kind").all()).results || [];
  const items = rows.map(r => {
    const what = r.kind === "problem" ? "Problem report" : (r.crashed ? "Health summary, last run crashed" : "Health summary");
    const said = r.description ? `: ${escA(r.description.slice(0, 90))}` : "";
    return `<li><a href="/admin/reports?id=${r.id}">${what}, Kasa ${escA(r.version)}, ${escA(r.at.slice(0, 16).replace("T", " "))}${said}</a></li>`;
  }).join("");
  return `<h1>Reports from testers</h1><p><a href="/admin">Back to the dashboard</a></p>
<p>${counts.map(c => `${c.kind === "problem" ? "Problem reports" : "Health summaries"}: ${c.n} from ${c.c} computers`).join(". ") || "No reports yet."}</p>
<h2>Newest first</h2>${items ? `<ul>${items}</ul>` : "<p>No reports yet.</p>"}`;
}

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
