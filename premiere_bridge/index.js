// Kasa Bridge for Adobe Premiere Pro (UXP, Premiere 25.6 or later).
// Premiere draws its timeline as pictures, so screen readers cannot read it. This plugin connects to Kasa Screen
// Reader on this computer (ws://localhost, ports 47830 to 47833) and answers Kasa's questions: the sequence,
// the playhead time, the clips under it, the selection, tracks and markers. It also moves the playhead to a
// marker when asked. It changes nothing else in the project.
const ppro = require("premierepro");
const { entrypoints } = require("uxp");

const PORTS = [47830, 47831, 47832, 47833];
let socket = null;
let attempt = 0;

function show(text) {
  const el = document.getElementById("status");
  if (el) el.textContent = text;
}

function hostVersion() {
  try { return require("uxp").host.version || ""; } catch (e) { return ""; }
}

const CLIP = (() => {
  try {
    const t = ppro.Constants && ppro.Constants.TrackItemType;
    if (t) return t.CLIP !== undefined ? t.CLIP : (t.Clip !== undefined ? t.Clip : 1);
  } catch (e) { /* older builds */ }
  return 1;
})();

async function active() {
  const project = await ppro.Project.getActiveProject();
  if (!project) return [null, null];
  const sequence = await project.getActiveSequence();
  return [project, sequence];
}

async function trackList(seq) {
  const out = [];
  for (const kind of ["video", "audio"]) {
    const count = kind === "video" ? await seq.getVideoTrackCount() : await seq.getAudioTrackCount();
    for (let i = 0; i < count; i++) {
      const track = kind === "video" ? await seq.getVideoTrack(i) : await seq.getAudioTrack(i);
      if (!track) continue;
      const items = (await track.getTrackItems(CLIP, false)) || [];
      let muted = false;
      try { muted = await track.isMuted(); } catch (e) { /* not every track says */ }
      out.push({ kind, index: i, label: (kind === "video" ? "V" : "A") + (i + 1), name: track.name || "",
                 track, items, muted });
    }
  }
  return out;
}

async function clipInfo(item, label) {
  const start = await item.getStartTime();
  const end = await item.getEndTime();
  let disabled = false;
  try { disabled = await item.isDisabled(); } catch (e) { /* audio items may not say */ }
  return { track: label, name: await item.getName(), start: start.seconds, end: end.seconds, disabled };
}

const answers = {
  async status() {
    const [project, seq] = await active();
    if (!seq) return { project: project ? project.name : "", sequence: "" };
    const position = await seq.getPlayerPosition();
    const end = await seq.getEndTime();
    return { project: project.name, sequence: seq.name, position: position.seconds, end: end.seconds,
             timebase: await seq.getTimebase() };
  },

  async at_playhead() {
    const [, seq] = await active();
    if (!seq) return { clips: [] };
    const at = (await seq.getPlayerPosition()).seconds;
    const clips = [];
    for (const t of await trackList(seq)) {
      for (const item of t.items) {
        const start = (await item.getStartTime()).seconds;
        const end = (await item.getEndTime()).seconds;
        if (start <= at && at < end) { clips.push(await clipInfo(item, t.label)); break; }
      }
    }
    return { clips };
  },

  async selection() {
    const [, seq] = await active();
    if (!seq) return { clips: [] };
    const selection = await seq.getSelection();
    const items = selection ? await selection.getTrackItems() : [];
    const clips = [];
    for (const item of (items || []).slice(0, 50)) clips.push(await clipInfo(item, ""));
    return { clips };
  },

  async tracks() {
    const [, seq] = await active();
    if (!seq) return { tracks: [] };
    return { tracks: (await trackList(seq)).map(t => ({ kind: t.kind, index: t.index, name: t.name,
                                                         clips: t.items.length, muted: t.muted })) };
  },

  async markers() {
    const [, seq] = await active();
    if (!seq) return { markers: [] };
    const owner = await ppro.Markers.getMarkers(seq);
    const list = owner ? owner.getMarkers() : [];
    return { markers: (list || []).slice(0, 500).map(m => ({ name: m.getName(), start: m.getStart().seconds,
                                                            comments: m.getComments(), type: m.getType() })) };
  },

  async seek(args) {
    const [, seq] = await active();
    if (!seq) return { ok: false };
    const ok = await seq.setPlayerPosition(ppro.TickTime.createWithSeconds(Number(args.seconds) || 0));
    return { ok: !!ok };
  },
};

function connect() {
  const port = PORTS[attempt % PORTS.length];
  attempt++;
  let ws;
  try {
    ws = new WebSocket("ws://localhost:" + port);
  } catch (e) {
    setTimeout(connect, 3000);
    return;
  }
  ws.onopen = () => {
    socket = ws;
    attempt = 0;
    show("Connected to Kasa Screen Reader.");
    ws.send(JSON.stringify({ hello: "premiere", version: hostVersion() }));
  };
  ws.onmessage = async (event) => {
    let msg;
    try { msg = JSON.parse(event.data); } catch (e) { return; }
    const handler = answers[msg.ask];
    if (!handler) { ws.send(JSON.stringify({ id: msg.id, error: "unknown question" })); return; }
    try {
      ws.send(JSON.stringify({ id: msg.id, result: await handler(msg.args || {}) }));
    } catch (e) {
      ws.send(JSON.stringify({ id: msg.id, error: String(e && e.message ? e.message : e) }));
    }
  };
  ws.onclose = () => {
    if (socket === ws) {
      socket = null;
      show("Looking for Kasa Screen Reader...");
    }
    setTimeout(connect, socket ? 30000 : 3000);
  };
  ws.onerror = () => { /* onclose follows and tries the next port */ };
}

entrypoints.setup({
  panels: { kasaBridge: { show() { /* the connection runs whether the panel is shown or not */ } } },
});

connect();
