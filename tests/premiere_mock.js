// Runs premiere_bridge/index.js under Node with a pretend Premiere (the same method names as Adobe's UXP
// reference), so Kasa's side can be tested end to end without Premiere. Used by tests/test_premiere_link.py.
const Module = require("module");
const path = require("path");

const tick = (seconds) => ({ seconds, ticks: String(Math.round(seconds * 254016000000)) });
function clip(name, start, end) {
  return {
    getName: async () => name, getStartTime: async () => tick(start), getEndTime: async () => tick(end),
    isDisabled: async () => false,
  };
}
function track(name, items, muted = false) {
  return { name, getTrackItems: (type, empty) => (type === 1 && empty === false ? items : []), isMuted: async () => muted };
}
let position = 12.5;
const video = [track("", [clip("Interview.mp4", 0, 20), clip("B-roll.mp4", 20, 40)])];
const audio = [track("Voice", [clip("Interview.mp4", 0, 20)]), track("Music", [clip("Song.mp3", 5, 60)], true)];
const sequence = {
  name: "Episode 1",
  getPlayerPosition: async () => tick(position),
  setPlayerPosition: async (t) => { position = t.seconds; return true; },
  getEndTime: async () => tick(60),
  getTimebase: async () => String(254016000000 / 25),
  getVideoTrackCount: async () => video.length,
  getAudioTrackCount: async () => audio.length,
  getVideoTrack: async (i) => video[i],
  getAudioTrack: async (i) => audio[i],
  getSelection: async () => ({ getTrackItems: async () => [video[0].getTrackItems(1, false)[1]] }),
};
const marker = (name, start, comments) => ({ getName: () => name, getStart: () => tick(start),
                                             getComments: () => comments, getType: () => "Comment" });
const fake = {
  Constants: { TrackItemType: { EMPTY: 0, CLIP: 1 } },
  Project: { getActiveProject: async () => ({ name: "Show", getActiveSequence: async () => sequence }) },
  Markers: { getMarkers: async (owner) => ({ getMarkers: () => [marker("Intro ends", 20, "cut music here")] }) },
  TickTime: { createWithSeconds: (s) => tick(s) },
};
const uxp = { entrypoints: { setup: () => {} }, host: { version: "26.2.0" } };
const load = Module._load;
Module._load = function (request, ...rest) {
  if (request === "premierepro") return fake;
  if (request === "uxp") return uxp;
  return load.call(this, request, ...rest);
};
global.document = { getElementById: () => ({ textContent: "" }) };
require(path.join(__dirname, "..", "premiere_bridge", "index.js"));
setTimeout(() => process.exit(0), Number(process.argv[2] || 15000));
