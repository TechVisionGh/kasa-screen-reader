// Local player only. No microphone, network, device enumeration or file access.
// Keep the source stereo, downmix multichannel using Web Audio's speakers interpretation.
// The matrix deliberately never makes a stereo source wider than its own stereo image.
(() => {
  "use strict";
  let graph = null;
  const db = x => Math.pow(10, x / 20);
  const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, Number.isFinite(n) ? n : 0));
  function ramp(param, value, ctx) {
    param.cancelScheduledValues(ctx.currentTime);
    param.setTargetAtTime(value, ctx.currentTime, .015);
  }
  function makeGraph(ctx, source) {
    const input = ctx.createGain();
    input.channelCount = 2;
    input.channelCountMode = "explicit";
    input.channelInterpretation = "speakers";
    source.connect(input);
    const eq = [["lowshelf", 120], ["peaking", 1000], ["highshelf", 6500]].map(([type, hz]) => {
      const node = ctx.createBiquadFilter(); node.type = type; node.frequency.value = hz;
      node.Q.value = .8; return node;
    });
    let tail = input;
    for (const node of eq) { tail.connect(node); tail = node; }
    const split = ctx.createChannelSplitter(2), merge = ctx.createChannelMerger(2);
    tail.connect(split);
    const matrix = [0, 1, 2, 3].map(i => {
      const g = ctx.createGain(); g.gain.value = i === 0 || i === 3 ? 1 : 0;
      split.connect(g, i < 2 ? 0 : 1); g.connect(merge, 0, i % 2); return g;
    });
    const output = ctx.createGain(); output.gain.value = 0;
    merge.connect(output); output.connect(ctx.destination);
    const meterSplit=ctx.createChannelSplitter(2), meters=[ctx.createAnalyser(),ctx.createAnalyser()];
    output.connect(meterSplit);
    meters.forEach((meter,i)=>{ meter.fftSize=2048; meterSplit.connect(meter,i); });
    return {ctx, eq, matrix, output, meters};
  }
  function apply(g, options) {
    const v = [options.bass, options.mid, options.treble].map(n => clamp(n, -6, 6));
    v.forEach((n, i) => ramp(g.eq[i].gain, n, g.ctx));
    const b = clamp(options.balance, -100, 100) / 100;
    const l = b > 0 ? 1-b : 1, r = b < 0 ? 1+b : 1;
    const mix = options.mono ? .5 : 0;
    [l*(1-mix), r*mix, l*mix, r*(1-mix)].forEach((n,i) => ramp(g.matrix[i].gain,n,g.ctx));
    // Reserve six dB even at flat, plus the sum of positive filter gains.
    // This is conservative headroom, not a true-peak mastering limiter.
    const headroom = -6-v.reduce((sum,n) => sum+Math.max(0,n),0);
    ramp(g.output.gain, db(headroom) * clamp(options.level,0,1), g.ctx);
  }
  window.playerAudio = {
    async start(media, options) {
      // Never attach a MediaElementSource to a file:// or cross-origin source.
      if (location.protocol !== "https:" || location.hostname !== "kasa-player.invalid") return false;
      try {
        if (!graph) {
          const Ctx = window.AudioContext || window.webkitAudioContext;
          const ctx = new Ctx();
          graph = makeGraph(ctx, ctx.createMediaElementSource(media));
        }
        apply(graph, options);
        await graph.ctx.resume();
        return graph.ctx.state === "running";
      } catch (_) { return false; }
    },
    apply(options) { if (!graph) return false; apply(graph, options); return true; },
    state() { return graph ? graph.ctx.state : "direct"; },
    signal() {
      if (!graph) return [];
      return graph.meters.map(meter => {
        const samples=new Float32Array(meter.fftSize);meter.getFloatTimeDomainData(samples);
        return Math.sqrt(samples.reduce((sum,x)=>sum+x*x,0)/samples.length);
      });
    },
    // Offline signal test uses only synthesized, distinct channel test tones.
    async selfTest() {
      const rate = 48000, n = rate / 2;
      async function run(options) {
        const ctx = new OfflineAudioContext(2,n,rate);
        const buffer = ctx.createBuffer(2,n,rate);
        for(let i=0;i<n;i++) {
          buffer.getChannelData(0)[i] = .2*Math.sin(2*Math.PI*440*i/rate);
          buffer.getChannelData(1)[i] = .05*Math.sin(2*Math.PI*880*i/rate);
        }
        const source = ctx.createBufferSource(); source.buffer=buffer;
        const g=makeGraph(ctx,source); apply(g,options); source.start();
        const o=await ctx.startRendering();
        const a=o.getChannelData(0), b=o.getChannelData(1);
        function rms(x) { let s=0; for(let i=12000;i<n;i++)s+=x[i]*x[i];return Math.sqrt(s/(n-12000)); }
        let diff=0; for(let i=12000;i<n;i++)diff=Math.max(diff,Math.abs(a[i]-b[i]));
        return [rms(a),rms(b),diff];
      }
      const flat={bass:0,mid:0,treble:0,balance:0,mono:false,level:1};
      const stereo=await run(flat), mono=await run({...flat,mono:true}), right=await run({...flat,balance:100});
      return stereo[0]>.05 && stereo[1]>.01 && stereo[0]>3*stereo[1] &&
             mono[2]<.0001 && mono[0]>.02 && right[0]<.0001 && right[1]>.01;
    }
  };
})();
