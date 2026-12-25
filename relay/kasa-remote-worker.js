// Kasa remote help relay (Cloudflare Worker + Durable Object), deployed as "kasa-remote" and served at
// kasa.netwavesolution.net/remote/.
//
// Roles in one room (one ten-digit key):
//   controlled  the Kasa user who asked for help (one)
//   controller  a helper using Kasa on their own computer (one): hears, and may send keys
//   viewer      a helper on the web page /remote/help/<key> (up to 3): sees, hears, sends spoken tips only
//
// A viewer can never send keys: anything from a viewer that is not a short tip is dropped here, before it
// reaches the Kasa user's computer.

const MAX_VIEWERS = 3;
const MAX_FROM_CONTROLLED = 900000; // screen pictures are the biggest messages
const MAX_TIP = 500;

export class Room {
  constructor(state, env) { this.state = state; }

  async fetch(request) {
    const url = new URL(request.url);
    const role = url.searchParams.get("role");
    if (request.headers.get("Upgrade") !== "websocket") return new Response("Kasa remote relay", { status: 426 });
    if (!["controlled", "controller", "viewer"].includes(role)) return new Response("bad role", { status: 400 });
    if (role !== "viewer" && this.state.getWebSockets(role).length) return new Response("busy", { status: 409 });
    if (role === "viewer" && this.state.getWebSockets("viewer").length >= MAX_VIEWERS)
      return new Response("busy", { status: 409 });
    if (role !== "controlled" && this.state.getWebSockets("controlled").length === 0)
      return new Response("no session", { status: 404 });
    const pair = new WebSocketPair();
    this.state.acceptWebSocket(pair[1], [role]);
    if (role === "controlled") {
      const others = [...this.state.getWebSockets("controller"), ...this.state.getWebSockets("viewer")];
      if (others.length) pair[1].send(JSON.stringify({ t: "peer", joined: true }));
    } else {
      for (const ws of this.state.getWebSockets("controlled")) {
        try { ws.send(JSON.stringify({ t: "peer", joined: true, who: role })); } catch (e) {}
      }
      pair[1].send(JSON.stringify({ t: "peer", joined: true }));
    }
    return new Response(null, { status: 101, webSocket: pair[0] });
  }

  webSocketMessage(ws, msg) {
    if (typeof msg !== "string") return;
    const tags = this.state.getTags(ws);
    if (tags.includes("controlled")) {
      if (msg.length > MAX_FROM_CONTROLLED) return;
      let kind = "";
      try { kind = JSON.parse(msg).t || ""; } catch (e) { return; }
      // Screen pictures and focus only go to web helpers; speech goes to everyone.
      const to = kind === "screen" || kind === "focus" ? ["viewer"] : ["controller", "viewer"];
      for (const r of to) for (const o of this.state.getWebSockets(r)) { try { o.send(msg); } catch (e) {} }
      return;
    }
    if (msg.length > 20000) return;
    if (tags.includes("viewer")) {
      let data;
      try { data = JSON.parse(msg); } catch (e) { return; }
      if (!data || data.t !== "note" || typeof data.text !== "string") return; // tips only, never keys
      const text = data.text.split(/\s+/).join(" ").trim().slice(0, MAX_TIP);
      if (!text) return;
      msg = JSON.stringify({ t: "note", text });
    }
    for (const o of this.state.getWebSockets("controlled")) { try { o.send(msg); } catch (e) {} }
  }

  webSocketClose(ws, code) {
    const tags = this.state.getTags(ws);
    const controlled = tags.includes("controlled");
    if (controlled) {
      for (const r of ["controller", "viewer"]) for (const o of this.state.getWebSockets(r)) {
        try { o.send(JSON.stringify({ t: "peer", joined: false })); o.close(1000, "ended"); } catch (e) {}
      }
    } else {
      const who = tags.includes("viewer") ? "viewer" : "controller";
      for (const o of this.state.getWebSockets("controlled")) {
        try { o.send(JSON.stringify({ t: "peer", joined: false, who })); } catch (e) {}
      }
    }
    try { ws.close(1000, "bye"); } catch (e) {}
  }

  webSocketError(ws) { this.webSocketClose(ws, 1011); }
}

const PAGE = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kasa remote help</title>
<style>
  :root { color-scheme: light dark; --accent: #0b6b4f; }
  body { font: 17px/1.5 system-ui, sans-serif; margin: 0; background: Canvas; color: CanvasText; }
  header { padding: 14px 18px; background: var(--accent); color: #fff; }
  header h1 { margin: 0; font-size: 20px; }
  #status { margin: 4px 0 0; }
  main { display: grid; gap: 16px; padding: 16px; grid-template-columns: minmax(0, 2fr) minmax(260px, 1fr); }
  @media (max-width: 800px) { main { grid-template-columns: 1fr; } }
  section { border: 1px solid color-mix(in srgb, CanvasText 20%, transparent); border-radius: 10px; padding: 12px; }
  h2 { font-size: 16px; margin: 0 0 8px; }
  #screen { width: 100%; height: auto; background: #222; border-radius: 6px; min-height: 120px; }
  #focus { margin: 8px 0 0; font-weight: 600; }
  #said { list-style: none; margin: 0; padding: 0; max-height: 50vh; overflow: auto; }
  #said li { padding: 4px 0; border-bottom: 1px solid color-mix(in srgb, CanvasText 10%, transparent); }
  form { display: flex; gap: 8px; margin-top: 12px; }
  input { flex: 1; font: inherit; padding: 8px 10px; border-radius: 6px; border: 1px solid #888; }
  button { font: inherit; padding: 8px 14px; border-radius: 6px; border: 0; background: var(--accent); color: #fff; }
  .quick { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .quick button { background: transparent; color: CanvasText; border: 1px solid #888; padding: 4px 10px; font-size: 15px; }
  .note { font-size: 14px; opacity: .8; }
</style>
</head>
<body>
<header>
  <h1>Kasa remote help</h1>
  <p id="status" role="status">Connecting…</p>
</header>
<main>
  <section aria-labelledby="h-screen">
    <h2 id="h-screen">Their screen</h2>
    <img id="screen" alt="The screen of the person you are helping. It updates every few seconds.">
    <p id="focus" aria-live="polite"></p>
    <p class="note">You can see and guide, but you cannot click or type on their computer.
      Password boxes are never shown.</p>
  </section>
  <section aria-labelledby="h-said">
    <h2 id="h-said">What Kasa says to them</h2>
    <ul id="said"></ul>
    <form id="tip">
      <label for="text" class="visually-hidden" style="position:absolute;left:-9999px">Tip</label>
      <input id="text" maxlength="500" placeholder="Type a tip, e.g. Press Tab twice" autocomplete="off">
      <button type="submit">Send tip</button>
    </form>
    <div class="quick" aria-label="Quick tips">
      <button type="button">Press Tab</button>
      <button type="button">Press Enter</button>
      <button type="button">Press Escape</button>
      <button type="button">Press the Down arrow</button>
      <button type="button">Wait a moment</button>
    </div>
  </section>
</main>
<script>
(() => {
  const key = location.pathname.split("/").pop();
  const status = document.getElementById("status");
  const screen = document.getElementById("screen");
  const focus = document.getElementById("focus");
  const said = document.getElementById("said");
  let ws, url = screen.src;
  function add(text) {
    const li = document.createElement("li");
    li.textContent = text;
    said.prepend(li);
    while (said.children.length > 200) said.lastChild.remove();
  }
  function connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(proto + "//" + location.host + "/remote/" + key + "?role=viewer");
    ws.onopen = () => { status.textContent = "Connected. You can see their screen and what Kasa says."; };
    ws.onmessage = (ev) => {
      let d; try { d = JSON.parse(ev.data); } catch (e) { return; }
      if (d.t === "speak" && typeof d.text === "string") add(d.text);
      else if (d.t === "screen" && typeof d.jpg === "string") {
        const blob = new Blob([Uint8Array.from(atob(d.jpg), c => c.charCodeAt(0))], { type: "image/jpeg" });
        const next = URL.createObjectURL(blob);
        screen.src = next; if (url) URL.revokeObjectURL(url); url = next;
      } else if (d.t === "focus" && typeof d.text === "string") focus.textContent = "Focus: " + d.text;
      else if (d.t === "peer" && d.joined === false) status.textContent = "The session has ended.";
    };
    ws.onclose = (ev) => {
      status.textContent = ev.code === 1000 ? "The session has ended." :
        "Could not connect. Check the link, and that the person still has Kasa remote help on.";
    };
  }
  function send(text) {
    text = (text || "").trim();
    if (!text || !ws || ws.readyState !== 1) return;
    ws.send(JSON.stringify({ t: "note", text }));
    add("You: " + text);
  }
  document.getElementById("tip").addEventListener("submit", (e) => {
    e.preventDefault(); const box = document.getElementById("text"); send(box.value); box.value = ""; box.focus();
  });
  document.querySelectorAll(".quick button").forEach(b => b.addEventListener("click", () => send(b.textContent)));
  if (/^[0-9]{10}$/.test(key)) connect(); else status.textContent = "This link is not complete.";
})();
</script>
</body>
</html>`;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const page = url.pathname.match(/^\/remote\/help\/([0-9]{10})$/);
    if (page) {
      return new Response(PAGE, { headers: { "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store", "x-frame-options": "DENY", "referrer-policy": "no-referrer",
        "content-security-policy": "default-src 'none'; img-src blob:; style-src 'unsafe-inline'; " +
          "script-src 'unsafe-inline'; connect-src wss://kasa.netwavesolution.net" } });
    }
    const m = url.pathname.match(/^\/remote\/([0-9]{10})$/);
    if (!m) return new Response("Not found", { status: 404 });
    return env.ROOMS.get(env.ROOMS.idFromName(m[1])).fetch(request);
  }
};
