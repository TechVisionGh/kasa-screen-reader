"""Eloquence / IBM ViaVoice TTS (ECI) speech driver.

ECI.DLL is a 32-bit library and Kasa is a 64-bit program, so the DLL cannot be loaded
in-process. Kasa starts a small 32-bit helper using the 32-bit Windows PowerShell that ships
with every 64-bit Windows (SysWOW64). The helper loads ECI.DLL, speaks straight to the default
audio device, and takes one-line commands on stdin. Nothing extra has to be installed.

Official Windows installers include the owner-authorized ECI runtime, staged as data outside
the 64-bit executable. The bundled engine takes precedence over older external copies.
The proprietary engine is separate from Kasa's open-source code.
"""

from __future__ import annotations

import glob
import os
import re
import unicodedata
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional, Sequence

from .backends import SpeechBackend

HOST_READY_TIMEOUT_S = 20.0
DICTIONARY_READY_TIMEOUT_S = 5.0
# The outer speech worker must not abandon the helper while its own bounded startup is still running.
ELOQUENCE_WORKER_STARTUP_S = HOST_READY_TIMEOUT_S + DICTIONARY_READY_TIMEOUT_S + 3.0

ELOQUENCE_VOICES = ["Reed", "Shelley", "Bobby", "Rocko", "Glen", "Sandy", "Grandma", "Grandpa"]
DIALECTS = {65536: "English (United States) - American English", 65537: "English (United Kingdom) - British English", 131072: "Castilian Spanish",
            131073: "Latin American Spanish", 196608: "French", 196609: "French Canadian",
            262144: "German", 327680: "Italian", 458752: "Brazilian Portuguese", 589824: "Finnish"}


BUNDLED_RUNTIME_FILES = ("ECI.DLL", "ECI.INI", "ENU.SYN", "ENG.SYN", "DEU.SYN", "ESP.SYN",
                         "ESM.SYN", "FIN.SYN", "FRA.SYN", "FRC.SYN", "ITA.SYN", "PTB.SYN")


def missing_bundled_runtime_files() -> Optional[tuple[str, ...]]:
    """None for a source checkout; otherwise the missing/inaccessible required installed files."""
    if not getattr(sys, "frozen", False):
        return None
    try:
        root = Path(sys.executable).resolve().parent / "Eloquence"
        missing = []
        for name in BUNDLED_RUNTIME_FILES:
            try:
                if not (root / name).is_file():
                    missing.append(name)
            except OSError:
                missing.append(name)
        return tuple(missing)
    except OSError:
        return BUNDLED_RUNTIME_FILES


def bundled_eci_dll() -> Optional[str]:
    """The complete official runtime is separate from the x64 executable and takes priority."""
    if missing_bundled_runtime_files() != ():
        return None
    try:
        return str(Path(sys.executable).resolve().parent / "Eloquence" / "ECI.DLL")
    except OSError:
        return None


def find_eci_dll(explicit: Optional[str] = None) -> Optional[str]:
    """Use Kasa's own packaged engine, then fall back to an earlier licensed installation."""
    bundled = bundled_eci_dll()
    if bundled:
        return bundled
    if explicit and os.path.isfile(explicit):
        return explicit
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None  # do not search relative to an arbitrary working directory
    # Kasa's own optional licensed-engine location, independent of NVDA.
    own = os.path.join(appdata, "KasaScreenReader", "eloquence")
    dll_name = "[eE][cC][iI].[dD][lL][lL]"
    patterns = [os.path.join(own, dll_name),
                os.path.join(appdata, "nvda", "addons", "*", "synthDrivers", "**", dll_name)]
    for pat in patterns:
        hits = sorted(path for path in glob.glob(pat, recursive=True) if os.path.isfile(path))
        if hits:
            return hits[0]
    return None


def pe_machine(path: str) -> str:
    """'x86', 'x64', 'arm64' or 'unknown' from the PE header."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
        off = struct.unpack_from("<I", head, 0x3C)[0]
        machine = struct.unpack_from("<H", head, off + 4)[0]
        return {0x14C: "x86", 0x8664: "x64", 0xAA64: "arm64"}.get(machine, "unknown")
    except (OSError, struct.error):
        return "unknown"


def rate_to_eci_speed(rate: int) -> int:
    """Kasa rate -10..10 -> ECI speed 0..250 (0 = 50, the engine's normal speed)."""
    return max(0, min(250, round(50 * 5 ** (rate / 10.0))))


def pitch_to_eci_baseline(pitch: int, base: int = 65) -> int:
    return max(0, min(100, base + pitch * 3))


def sanitize_for_eci(text: str) -> str:
    """ECI treats backquote as the start of an inline annotation; keep text plain and on one line."""
    # A NUL truncates ECI's byte string; other control characters can enter the
    # line/mark protocol. PDF ligatures and discretionary hyphens are visual
    # formatting, not words. Preserve supported accented letters and punctuation.
    text = text.translate(str.maketrans({
        "`": "'", "\u00ad": "", "\ufeff": "", "\u200b": " ",
        "\u2028": " ", "\u2029": " ", "\ufb00": "ff", "\ufb01": "fi",
        "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
    }))
    return "".join(" " if unicodedata.category(char) == "Cc" else char for char in text)


def prepare_for_eci(text: str, rate: int) -> str:
    """Keep word boundaries clear at high speed without reducing the requested rate.

    NFC preserves accents representable by the ECI code page. Only insert a
    missing space at an existing comma/semicolon between letters; never change
    numeric punctuation, URLs' dots, or an isolated typed symbol.
    """
    text = sanitize_for_eci(unicodedata.normalize("NFC", text))
    if rate >= 6:
        text = re.sub(r"(?<=[^\W\d_])([,;])(?=[^\W\d_])", r"\1 ", text)
    return text


HOST_SCRIPT = r'''
param([string]$Dll, [int]$Dialect, [string]$Cache, [string]$Device = "", [int]$Rate = 1)
$ErrorActionPreference = "Stop"
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$src = @"
using System;
using System.Collections.Concurrent;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
public static class KasaEciHost {
    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr LoadLibraryW(string p);
    [DllImport("kernel32", CharSet = CharSet.Unicode)] static extern bool SetDllDirectoryW(string p);
    [DllImport("eci.dll")] static extern IntPtr eciNewEx(int dialect);
    [DllImport("eci.dll")] static extern IntPtr eciNew();
    [DllImport("eci.dll")] static extern IntPtr eciDelete(IntPtr h);
    [DllImport("eci.dll")] static extern int eciAddText(IntPtr h, byte[] t);
    [DllImport("eci.dll")] static extern int eciSynthesize(IntPtr h);
    [DllImport("eci.dll")] static extern int eciStop(IntPtr h);
    [DllImport("eci.dll")] static extern int eciSpeaking(IntPtr h);
    [DllImport("eci.dll")] static extern int eciPause(IntPtr h, int on);
    [DllImport("eci.dll")] static extern int eciSetVoiceParam(IntPtr h, int voice, int param, int value);
    [DllImport("eci.dll")] static extern int eciSetParam(IntPtr h, int param, int value);
    [DllImport("eci.dll")] static extern int eciGetParam(IntPtr h, int param);
    [DllImport("eci.dll")] static extern int eciSetDefaultParam(int param, int value);
    [DllImport("eci.dll")] static extern int eciGetVoiceParam(IntPtr h, int voice, int param);
    [DllImport("eci.dll")] static extern int eciCopyVoice(IntPtr h, int from, int to);
    [DllImport("eci.dll")] static extern IntPtr eciNewDict(IntPtr h);
    [DllImport("eci.dll")] static extern int eciLoadDict(IntPtr h, IntPtr d, int volume, byte[] path);
    [DllImport("eci.dll")] static extern int eciSetDict(IntPtr h, IntPtr d);
    // Buffered output: when a specific sound card is chosen, Eloquence fills a buffer instead of playing to the
    // default device, and the host plays that buffer through winmm waveOut on the chosen card. Left alone (no
    // device), Eloquence plays to the default device as before, which keeps the proven path for everyone else.
    [DllImport("eci.dll")] static extern int eciSetOutputBuffer(IntPtr h, int samples, IntPtr buffer);
    [DllImport("winmm")] static extern uint waveOutGetNumDevs();
    [DllImport("winmm", CharSet = CharSet.Unicode)] static extern int waveOutGetDevCapsW(UIntPtr id, out WaveOutCaps caps, int size);
    [DllImport("winmm")] static extern int waveOutOpen(out IntPtr h, uint dev, ref WaveFormatEx fmt, IntPtr cb, IntPtr inst, uint flags);
    [DllImport("winmm")] static extern int waveOutPrepareHeader(IntPtr h, IntPtr hdr, int size);
    [DllImport("winmm")] static extern int waveOutWrite(IntPtr h, IntPtr hdr, int size);
    [DllImport("winmm")] static extern int waveOutUnprepareHeader(IntPtr h, IntPtr hdr, int size);
    [DllImport("winmm")] static extern int waveOutReset(IntPtr h);
    [DllImport("winmm")] static extern int waveOutPause(IntPtr h);
    [DllImport("winmm")] static extern int waveOutRestart(IntPtr h);
    [DllImport("winmm")] static extern int waveOutClose(IntPtr h);
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct WaveOutCaps {
        public ushort wMid; public ushort wPid; public uint vDriverVersion;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string szPname;
        public uint dwFormats; public ushort wChannels; public ushort wReserved1; public uint dwSupport; }
    [StructLayout(LayoutKind.Sequential)] struct WaveFormatEx {
        public ushort wFormatTag; public ushort nChannels; public uint nSamplesPerSec; public uint nAvgBytesPerSec;
        public ushort nBlockAlign; public ushort wBitsPerSample; public ushort cbSize; }
    [StructLayout(LayoutKind.Sequential)] struct WaveHdr {
        public IntPtr lpData; public uint dwBufferLength; public uint dwBytesRecorded; public IntPtr dwUser;
        public uint dwFlags; public uint dwLoops; public IntPtr lpNext; public IntPtr reserved; }
    static IntPtr waveOut = IntPtr.Zero;
    static bool buffered = false;
    static short[] eciBuf;
    static bool testPcm = false;
    static long testSamples = 0;
    static int testPeak = 0;
    static System.IO.MemoryStream labPcm = null;
    static bool labOverflow = false;
    static GCHandle eciBufPin;
    static readonly object waveLock = new object();
    static readonly System.Collections.Generic.List<IntPtr[]> pending = new System.Collections.Generic.List<IntPtr[]>();
    static int hdrSize = Marshal.SizeOf(typeof(WaveHdr));
    static int ResolveDevice(string name) {
        if (string.IsNullOrEmpty(name)) return -1;
        uint n = waveOutGetNumDevs();
        int sz = Marshal.SizeOf(typeof(WaveOutCaps));
        for (uint i = 0; i < n; i++) { WaveOutCaps c; if (waveOutGetDevCapsW((UIntPtr)i, out c, sz) == 0 && (c.szPname ?? "") == name) return (int)i; }
        string key = name.Length > 31 ? name.Substring(0, 31) : name;
        for (uint i = 0; i < n; i++) { WaveOutCaps c; if (waveOutGetDevCapsW((UIntPtr)i, out c, sz) == 0) { string p = c.szPname ?? ""; if (p.Length > 0 && (p.StartsWith(key) || name.StartsWith(p.Length > 31 ? p.Substring(0, 31) : p))) return (int)i; } }
        return -1;
    }
    // Heard-progress (0.56.90): a sentence mark counts as HEARD only when the sound card has played every buffer
    // written before Eloquence reached that mark (not when Eloquence merely synthesized it). Marks are cleared before
    // any reset, so a stop never reports unheard sentences as heard.
    static long buffersWritten = 0, buffersDone = 0;
    // Underrun (Batch 3A): the card has played everything while Eloquence is still producing the phrase: a break
    // you hear in the middle. Reported once per dry spell as "UR".
    static bool dry = false;
    static readonly System.Diagnostics.Stopwatch audioClock = System.Diagnostics.Stopwatch.StartNew();
    static double lastAudioActivity = 0;
    static bool hasWrittenAudio = false;
    static int outputSampleHz = 11025;
    static System.Collections.Generic.List<long[]> heardMarks = new System.Collections.Generic.List<long[]>();
    static System.Collections.Concurrent.ConcurrentQueue<int> heardNow = new System.Collections.Concurrent.ConcurrentQueue<int>();
    static System.Collections.Generic.Dictionary<int, int> sentenceMarks = new System.Collections.Generic.Dictionary<int, int>();
    static int nextSentenceMark = 1000000;
    static int SentenceMark(int index) {
        lock (waveLock) {
            if (nextSentenceMark == Int32.MaxValue) nextSentenceMark = 1000000;
            int mark = nextSentenceMark++;
            sentenceMarks[mark] = index;
            return mark;
        }
    }
    static void Reclaim() {  // free the buffers Windows has finished playing (call under waveLock)
        bool wasPlaying = pending.Count > 0;
        for (int i = pending.Count - 1; i >= 0; i--) {
            WaveHdr wh = (WaveHdr)Marshal.PtrToStructure(pending[i][0], typeof(WaveHdr));
            if ((wh.dwFlags & 1) != 0) {  // WHDR_DONE
                waveOutUnprepareHeader(waveOut, pending[i][0], hdrSize);
                Marshal.FreeHGlobal(pending[i][1]); Marshal.FreeHGlobal(pending[i][0]); pending.RemoveAt(i);
                buffersDone++;
            }
        }
        if (wasPlaying && pending.Count == 0) lastAudioActivity = audioClock.Elapsed.TotalSeconds;
        for (int i = 0; i < heardMarks.Count; ) {
            if (heardMarks[i][1] <= buffersDone) { heardNow.Enqueue((int)heardMarks[i][0]); heardMarks.RemoveAt(i); }
            else i++;
        }
    }
    // Loudness boost. Eloquence's own output peaks well below full scale, so at 100 percent volume it was much
    // quieter than NVDA or Narrator through laptop speakers (owner, 25 December). Each sample goes through a
    // table: louder by the boost, with a soft limit near the top instead of harsh clipping.
    static short[] lut;
    static short[] boosted = new short[4096];
    static void SetBoost(int pct) {
        if (pct <= 100) { lut = null; return; }
        double g = Math.Min(pct, 600) / 100.0, knee = 0.72, room = 1.0 - knee;
        short[] t = new short[65536];
        for (int i = 0; i < 65536; i++) {
            double v = (i - 32768) / 32768.0 * g, a = Math.Abs(v);
            if (a > knee) a = knee + room * Math.Tanh((a - knee) / room);
            t[i] = (short)Math.Round(Math.Sign(v) * Math.Min(a, 0.999) * 32767);
        }
        lut = t;
    }
    // When the first sound of a phrase reaches the sound card: reported as "O <ms>", so Kasa can measure from the
    // key you pressed to the sound you hear.
    static volatile bool awaitingOnset = false, onsetReady = false, audioFailed = false;
    static double commandAt;
    static int onsetMs;
    static void Feed(int nSamples) {  // one waveform chunk from Eloquence, queued to the chosen card
        if (testPcm) {
            if (eciBuf != null && nSamples > 0 && nSamples <= eciBuf.Length) {
                testSamples += nSamples;
                for (int n = 0; n < nSamples; n++) testPeak = Math.Max(testPeak, Math.Abs((int)eciBuf[n]));
                if (labPcm != null && !labOverflow) {
                    int bytes = nSamples * 2;
                    if (labPcm.Length + bytes > 2000000) labOverflow = true;
                    else {
                        byte[] chunk = new byte[bytes];
                        Buffer.BlockCopy(eciBuf, 0, chunk, 0, bytes);
                        labPcm.Write(chunk, 0, bytes);
                    }
                }
            }
            return;
        }
        if (!buffered || waveOut == IntPtr.Zero || nSamples <= 0) return;
        // An invalid callback length must never read beyond the pinned PCM buffer.
        if (eciBuf == null || nSamples > eciBuf.Length) { audioFailed = true; return; }
        lock (waveLock) {
            Reclaim();
            // Protect both a newly opened endpoint and a long-silent endpoint with
            // one 80 ms lead-in. Monotonic elapsed time survives clock changes.
            int lead = pending.Count == 0 && (!hasWrittenAudio || audioClock.Elapsed.TotalSeconds - lastAudioActivity >= 20) ? (int)Math.Round(outputSampleHz * 0.08) * 2 : 0;
            int bytes = nSamples * 2 + lead;
            IntPtr data = Marshal.AllocHGlobal(bytes);
            IntPtr samples = IntPtr.Add(data, lead);
            if (lead > 0) Marshal.Copy(new byte[lead], 0, data, lead);
            short[] t = lut;
            if (t != null) {
                if (boosted.Length < nSamples) boosted = new short[nSamples];
                for (int i = 0; i < nSamples; i++) boosted[i] = t[eciBuf[i] + 32768];
                Marshal.Copy(boosted, 0, samples, nSamples);
            } else Marshal.Copy(eciBuf, 0, samples, nSamples);
            IntPtr hdr = Marshal.AllocHGlobal(hdrSize);
            WaveHdr wh = new WaveHdr(); wh.lpData = data; wh.dwBufferLength = (uint)bytes;
            Marshal.StructureToPtr(wh, hdr, false);
            if (waveOutPrepareHeader(waveOut, hdr, hdrSize) != 0) {
                audioFailed = true; Marshal.FreeHGlobal(data); Marshal.FreeHGlobal(hdr); return;
            }
            if (waveOutWrite(waveOut, hdr, hdrSize) != 0) {
                waveOutUnprepareHeader(waveOut, hdr, hdrSize);
                audioFailed = true; Marshal.FreeHGlobal(data); Marshal.FreeHGlobal(hdr); return;
            }
            pending.Add(new IntPtr[] { hdr, data });
            buffersWritten++;
            hasWrittenAudio = true;
            dry = false;
        }
        if (awaitingOnset) { awaitingOnset = false; onsetMs = (int)((audioClock.Elapsed.TotalSeconds - commandAt) * 1000); onsetReady = true; }
    }
    static bool Draining() { lock (waveLock) { Reclaim(); return pending.Count > 0; } }
    static void DropQueued() { lock (waveLock) {
        sentenceMarks.Clear(); heardMarks.Clear(); if (waveOut != IntPtr.Zero) waveOutReset(waveOut); Reclaim();
        int ignored; while (heardNow.TryDequeue(out ignored)) {}
        awaitingOnset = false; onsetReady = false; reachedIndex = 0; dry = false; audioFailed = false;
    } }
    // The end of each phrase is marked with a numbered index; Eloquence calls back when playback reaches it.
    // NVDA's Eloquence driver relies on these markers too: eciSpeaking alone stayed "speaking" for 9 to 14 s.
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] public delegate int EciCallback(IntPtr h, int msg, int lParam, IntPtr data);
    [DllImport("eci.dll")] static extern int eciRegisterCallback(IntPtr h, EciCallback cb, IntPtr data);
    [DllImport("eci.dll")] static extern int eciInsertIndex(IntPtr h, int index);
    static EciCallback keepAlive;
    static volatile int reachedIndex = 0;
    static int OnEci(IntPtr h, int msg, int lParam, IntPtr data) {
        if (msg == 0) Feed(lParam);          // eciWaveformBuffer: lParam samples are ready in eciBuf
        else if (msg == 2) {  // eciIndexReply
            if (lParam >= 1000000) {  // a sentence mark: heard once its audio has played
                lock (waveLock) {
                    int index;
                    if (sentenceMarks.TryGetValue(lParam, out index)) {
                        sentenceMarks.Remove(lParam);
                        if (buffered) heardMarks.Add(new long[] { index, buffersWritten });
                        else heardNow.Enqueue(index);  // Eloquence plays it itself: reached is heard
                    }
                }
            }
            else reachedIndex = lParam;
        }
        return 1;  // eciDataProcessed
    }
    // Eloquence plays sound through Windows, which tells it a sound has finished by a message to this thread.
    // Without reading those messages eciSpeaking stayed "speaking" for ever, so every phrase held up the next
    // one until Kasa's safety limit (11 to 14 seconds): late speech, late hints, a slow start.
    [StructLayout(LayoutKind.Sequential)] struct MSG { public IntPtr hwnd; public uint message; public IntPtr wParam;
        public IntPtr lParam; public uint time; public int x; public int y; }
    [DllImport("user32")] static extern bool PeekMessageW(out MSG m, IntPtr h, uint min, uint max, uint remove);
    [DllImport("user32")] static extern bool TranslateMessage(ref MSG m);
    [DllImport("user32")] static extern IntPtr DispatchMessageW(ref MSG m);
    static void Pump() { MSG m; int n = 0; while (n++ < 200 && PeekMessageW(out m, IntPtr.Zero, 0, 0, 1)) {
        TranslateMessage(ref m); DispatchMessageW(ref m); } }
    static void Say(string s) { Console.Out.WriteLine(s); Console.Out.Flush(); }
    public static void Run(string dll, int dialect, string device, int rate) {
        string dir = System.IO.Path.GetDirectoryName(dll);
        SetDllDirectoryW(dir);
        Environment.CurrentDirectory = dir;
        if (LoadLibraryW(dll) == IntPtr.Zero) { Say("ERR LoadLibrary failed " + Marshal.GetLastWin32Error()); return; }
        // Some ECI builds only take the sample rate as a default before the voice is made (0.57.31 build check:
        // eciSetParam alone left the bundled engine at 11 kHz). Set both; the voice reports what it really uses.
        try { if (rate >= 0 && rate <= 2) eciSetDefaultParam(5, rate); } catch (Exception) { }
        IntPtr h = eciNewEx(dialect);
        if (h == IntPtr.Zero && dialect == 65536) h = eciNew();
        if (h == IntPtr.Zero) { Say("ERR Eloquence language unavailable " + dialect); return; }
        // Register the waveform and index callback BEFORE asking ECI to write into our buffer. Without a callback
        // registered, ECI has no way to hand samples back, so eciSetOutputBuffer is refused (it returned 0) and
        // the voice keeps playing to the default device. With the callback first, buffer mode engages and the
        // audio flows through our waveOut to the chosen sound card.
        keepAlive = new EciCallback(OnEci);
        bool marks = false;
        try { eciRegisterCallback(h, keepAlive, IntPtr.Zero); marks = true; } catch (Exception) { }
        // Sample rate (eciSampleRate = 5): 0 = 8 kHz, 1 = 11 kHz (Eloquence's default), 2 = 22 kHz. 22 kHz is
        // clearer: users said Eloquence sounded muffled (owner, 27 December). Set before the output buffer.
        try { if (rate >= 0 && rate <= 2) eciSetParam(h, 5, rate); } catch (Exception) { }
        int actualRate = 1;
        try { actualRate = eciGetParam(h, 5); } catch (Exception) { actualRate = 1; }
        int sampleHz = actualRate == 0 ? 8000 : actualRate == 2 ? 22050 : 11025;
        outputSampleHz = sampleHz;
        Say("RATE " + rate + " " + actualRate + " " + sampleHz);  // asked code, the engine's code, Hz played
        int devIndex = ResolveDevice(device);
        int woRes = -99, sob = -99;  // for the diagnostic line below, so a tester log shows what the device did
        // "default": no card chosen. Kasa still keeps one sound stream open on the Windows default device, as NVDA
        // does, instead of Eloquence opening and closing the device for every letter you type, which made speech
        // break up in small gaps while typing (owner, 25 December).
        // A named device that disappeared must use the default buffered route,
        // rather than silently bypassing Kasa's waveOut clarity and progress features.
        bool mapper = device == "default" || (devIndex < 0 && !string.IsNullOrEmpty(device));
        testPcm = device == "__kasa_test_pcm__" || device == "__kasa_lab_pcm__";  // diagnostic, no endpoint needed
        if (device == "__kasa_lab_pcm__") labPcm = new System.IO.MemoryStream();
        if (testPcm) {
            eciBuf = new short[4096];
            eciBufPin = GCHandle.Alloc(eciBuf, GCHandleType.Pinned);
            sob = eciSetOutputBuffer(h, eciBuf.Length, eciBufPin.AddrOfPinnedObject());
        } else if (devIndex >= 0 || mapper) {
            try {
                WaveFormatEx fmt = new WaveFormatEx();
                fmt.wFormatTag = 1; fmt.nChannels = 1; fmt.nSamplesPerSec = (uint)sampleHz;  // Eloquence's output rate
                fmt.wBitsPerSample = 16; fmt.nBlockAlign = 2; fmt.nAvgBytesPerSec = (uint)(sampleHz * 2); fmt.cbSize = 0;
                IntPtr wo;
                woRes = waveOutOpen(out wo, mapper ? 0xFFFFFFFFu : (uint)devIndex, ref fmt, IntPtr.Zero, IntPtr.Zero, 0);
                if (woRes != 0 && !mapper) {
                    woRes = waveOutOpen(out wo, 0xFFFFFFFFu, ref fmt, IntPtr.Zero, IntPtr.Zero, 0);
                    if (woRes == 0) { devIndex = -1; mapper = true; }
                }
                if (woRes == 0) {
                    waveOut = wo;
                    eciBuf = new short[4096];
                    eciBufPin = GCHandle.Alloc(eciBuf, GCHandleType.Pinned);
                    sob = eciSetOutputBuffer(h, eciBuf.Length, eciBufPin.AddrOfPinnedObject());
                    buffered = true;
                }
            } catch (Exception) { buffered = false; }  // any trouble: leave Eloquence on the default device
        }
        Say("DEV idx=" + devIndex + " wave=" + woRes + " sob=" + sob + " buffered=" + (buffered ? 1 : 0) + " hz=" + sampleHz);
        Encoding ansi = Encoding.GetEncoding(1252, new EncoderReplacementFallback("?"), DecoderFallback.ReplacementFallback);
        var q = new BlockingCollection<string>();
        var reader = new Thread(() => { string l; while ((l = Console.In.ReadLine()) != null) q.Add(l); q.Add("Q"); });
        reader.IsBackground = true; reader.Start();
        int voiceBase = eciGetVoiceParam(h, 0, 2);
        Say("READY " + voiceBase);
        bool speaking = false;
        int phrase = 0;
        long request = 0;
        DateTime started = DateTime.UtcNow;
        while (true) {
            string cmd;
            Pump();
            if (q.TryTake(out cmd, speaking ? 5 : 20)) {
                int tab = cmd.IndexOf('\t');
                string op = tab < 0 ? cmd : cmd.Substring(0, tab);
                string arg = tab < 0 ? "" : cmd.Substring(tab + 1);
                if (op == "Q") break;
                long nextRequest = request;
                if (op == "S" || op == "M" || op == "A" || op == "X") {
                    int split = arg.IndexOf('\t');
                    nextRequest = long.Parse(split < 0 ? arg : arg.Substring(0, split));
                    arg = split < 0 ? "" : arg.Substring(split + 1);
                }
                if (op == "X") { eciStop(h); DropQueued(); request = nextRequest; speaking = false; Say("E " + request + " D stop"); }
                else if (op == "S") {
                    eciStop(h); DropQueued(); request = nextRequest;
                    if (testPcm) { testSamples = 0; testPeak = 0; }
                    if (labPcm != null) { labPcm.SetLength(0); labPcm.Position = 0; labOverflow = false; }
                    byte[] b = ansi.GetBytes(arg + "\0");
                    phrase = phrase % 100000 + 1;
                    eciAddText(h, b);
                    if (marks) { try { eciInsertIndex(h, phrase); } catch (Exception) { marks = false; } }
                    commandAt = audioClock.Elapsed.TotalSeconds; awaitingOnset = buffered;
                    eciSynthesize(h);
                    speaking = true; started = DateTime.UtcNow; Say("E " + request + " B");
                }
                else if (op == "M") {  // like S, with a mark after each sentence (separated by \x1f): heard progress
                    eciStop(h); DropQueued(); request = nextRequest;
                    string[] parts = arg.Split((char)31);
                    for (int k = 0; k < parts.Length; k++) {
                        eciAddText(h, ansi.GetBytes(parts[k] + " \0"));
                        if (marks) { try { eciInsertIndex(h, SentenceMark(k)); } catch (Exception) { } }
                    }
                    phrase = phrase % 100000 + 1;
                    if (marks) { try { eciInsertIndex(h, phrase); } catch (Exception) { marks = false; } }
                    commandAt = audioClock.Elapsed.TotalSeconds; awaitingOnset = buffered;
                    eciSynthesize(h);
                    speaking = true; started = DateTime.UtcNow; Say("E " + request + " B");
                }
                else if (op == "A") {  // add after what is playing: no eciStop, so nothing is cut off
                    request = nextRequest;
                    lock (waveLock) { sentenceMarks.Clear(); heardMarks.Clear(); int ignored; while (heardNow.TryDequeue(out ignored)) {} }
                    onsetReady = false; commandAt = audioClock.Elapsed.TotalSeconds; awaitingOnset = buffered;
                    byte[] b = ansi.GetBytes(arg + "\0");
                    phrase = phrase % 100000 + 1;
                    eciAddText(h, b);
                    if (marks) { try { eciInsertIndex(h, phrase); } catch (Exception) { marks = false; } }
                    eciSynthesize(h);
                    if (!speaking) started = DateTime.UtcNow;
                    speaking = true; Say("E " + request + " B");
                }
                else if (op == "R") eciSetVoiceParam(h, 0, 6, int.Parse(arg));
                else if (op == "P") eciSetVoiceParam(h, 0, 2, int.Parse(arg));
                else if (op == "PO") eciSetVoiceParam(h, 0, 2, Math.Max(0, Math.Min(100, voiceBase + 3 * int.Parse(arg))));
                else if (op == "V") eciSetVoiceParam(h, 0, 7, int.Parse(arg));
                else if (op == "VP") {  // a voice shape value: "1 50" = head size 50 (1 head size, 3 inflection,
                    // 4 roughness, 5 breathiness), as NVDA's IBMTTS driver offers
                    string[] pv = arg.Split(' ');
                    int which = int.Parse(pv[0]), val = int.Parse(pv[1]);
                    if (which == 1 || which == 3 || which == 4 || which == 5) eciSetVoiceParam(h, 0, which, Math.Max(0, Math.Min(100, val)));
                }
                else if (op == "G") SetBoost(int.Parse(arg));
                else if (op == "C") { eciCopyVoice(h, int.Parse(arg), 0); voiceBase = eciGetVoiceParam(h, 0, 2); Say("BASE " + voiceBase); }
                else if (op == "U") { int on = int.Parse(arg); eciPause(h, on);
                    if (buffered && waveOut != IntPtr.Zero) { if (on != 0) waveOutPause(waveOut); else waveOutRestart(waveOut); } }
                else if (op == "DICT") {
                    // arg: main<TAB>root<TAB>abbr (empty = none); reply DICT <main> <root> <abbr> (0 = loaded)
                    string[] p = arg.Split('\t');
                    IntPtr d = eciNewDict(h);
                    string res = "DICT";
                    for (int i = 0; i < 3; i++) {
                        if (i < p.Length && p[i].Length > 0) res += " " + eciLoadDict(h, d, i, ansi.GetBytes(p[i] + "\0"));
                        else res += " -";
                    }
                    eciSetDict(h, d);
                    Say(res);
                }
            }
            Pump();
            if (audioFailed) {
                eciStop(h); DropQueued(); speaking = false;
                Say("E " + request + " F");
                continue;
            }
            if (onsetReady) { onsetReady = false; Say("E " + request + " O " + onsetMs); }
            if (buffered) { lock (waveLock) { Reclaim(); } }
            int heardIndex;
            while (heardNow.TryDequeue(out heardIndex)) Say("E " + request + " H " + heardIndex);
            if (speaking) {
                int still = eciSpeaking(h);  // also lets Eloquence deliver the index and waveform callbacks
                bool synthDone = (marks && reachedIndex == phrase) || still == 0;
                if (buffered && !synthDone && !awaitingOnset) {
                    bool ranDry = false;
                    lock (waveLock) { if (pending.Count == 0 && !dry) { dry = true; ranDry = true; } }
                    if (ranDry) Say("E " + request + " UR");
                }
                if (synthDone && !(buffered && Draining())) {  // in buffered mode, wait for the card to finish playing
                    speaking = false;
                    if (testPcm) Say("TEST " + testSamples + " " + testPeak + " " + sampleHz);
                    if (labPcm != null && !labOverflow) Say("PCM " + Convert.ToBase64String(labPcm.ToArray()));
                    Say("E " + request + " D " + ((marks && reachedIndex == phrase) ? "mark " : "check ") + (int)(DateTime.UtcNow - started).TotalMilliseconds);
                }
            }
        }
        eciStop(h);
        if (waveOut != IntPtr.Zero) { try { waveOutReset(waveOut); waveOutClose(waveOut); } catch (Exception) { } }
        eciDelete(h);
    }
}
"@
$h = [BitConverter]::ToString(([Security.Cryptography.SHA256]::Create()).ComputeHash([Text.Encoding]::UTF8.GetBytes($src))).Replace('-','').Substring(0,16)
$asm = Join-Path $Cache ("KasaEciHost32_" + $h + ".dll")
if (Test-Path $asm) { try { Add-Type -Path $asm } catch {} }
if (-not ("KasaEciHost" -as [type])) {
    try { Add-Type -TypeDefinition $src -OutputAssembly $asm } catch {}
    if (-not ("KasaEciHost" -as [type]) -and (Test-Path $asm)) { try { Add-Type -Path $asm } catch {} }
    if (-not ("KasaEciHost" -as [type])) { Add-Type -TypeDefinition $src }
}
[KasaEciHost]::Run($Dll, $Dialect, $Device, $Rate)
'''


#: Eloquence voice shape values (ECI voice parameters), as NVDA's IBMTTS driver offers them.
SHAPE_PARAMS = {"head_size": 1, "inflection": 3, "roughness": 4, "breathiness": 5}
SAMPLE_RATES = (8000, 11025, 22050)


def rate_code(hz: int) -> int:
    """ECI's sample rate code: 0 = 8 kHz, 1 = 11 kHz, 2 = 22 kHz."""
    return {8000: 0, 11025: 1, 22050: 2}.get(int(hz), 2)


#: Loudness boost for Eloquence, in percent (100 = none). Set from the "speech_boost" setting.
BOOST = 250


class EloquenceBackend(SpeechBackend):  # pragma: no cover - needs Windows + ECI.DLL
    name = "eloquence"
    scoped_audio_events = True
    reports_first_audio = False  # set from the helper's DEV line: only through Kasa's own sound stream

    def __init__(self, dll_path: Optional[str] = None, dialect: int = 65536, cache_dir: Optional[Path] = None,
                 sample_rate: int = 22050, shape: Optional[dict] = None, test_pcm: bool = False,
                 capture_pcm: bool = False) -> None:
        import sys
        if sys.platform != "win32":
            raise RuntimeError("Eloquence needs Windows")
        dll = find_eci_dll(dll_path)
        if not dll:
            raise RuntimeError("Eloquence runtime not found. Repair or reinstall Kasa, or specify a licensed ECI runtime.")
        arch = pe_machine(dll)
        from ..core.arch import windows_folder
        ps = os.path.join(windows_folder("x86" if arch == "x86" else "x64"), "WindowsPowerShell", "v1.0",
                          "powershell.exe")  # 32-bit Windows has no SysWOW64: its own System32 is 32-bit
        if not os.path.isfile(ps):
            raise RuntimeError(f"PowerShell for {arch} not found at {ps}")
        if cache_dir is None:
            from ..core.settings import default_config_dir
            cache_dir = default_config_dir()
        cache_dir.mkdir(parents=True, exist_ok=True)
        script = cache_dir / "kasa_eci_host.ps1"
        if not script.exists() or script.read_text(encoding="utf-8-sig") != HOST_SCRIPT:
            script.write_text(HOST_SCRIPT, encoding="utf-8-sig")
        self.dll = dll
        self.dialect = dialect
        self.cache_dir = cache_dir
        device = ""
        try:  # the card chosen in settings; empty means Eloquence keeps playing to the Windows default
            from ..platform_win.wave_out import preferred_output_device
            device = preferred_output_device() or ""
        except Exception:
            device = ""
        self.output_device = device
        # No card chosen: one steady stream on the Windows default device ("default"), unless a tester turns it
        # off with KASA_ELOQUENCE_DIRECT=1 (then Eloquence plays by itself, as before 0.56.46).
        self._capture_pcm = bool(capture_pcm and test_pcm)
        host_device = "__kasa_lab_pcm__" if self._capture_pcm else "__kasa_test_pcm__" if test_pcm else device or ("" if os.environ.get("KASA_ELOQUENCE_DIRECT") == "1" else "default")
        self.test_pcm_result = None
        self.sample_rate = int(sample_rate)
        self.actual_sample_rate: Optional[int] = None
        self._shape = dict(shape or {})
        self._cmd = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                     "-Dll", dll, "-Dialect", str(dialect), "-Cache", str(cache_dir), "-Device", host_device,
                     "-Rate", str(rate_code(self.sample_rate))]
        self.dict_status = "not loaded"
        self.restarts = 0
        self._voice_index: Optional[int] = 1  # Reed is the neutral default; user selection still overrides
        self._volume: Optional[int] = None
        self._request_lock = threading.Lock()
        self._request_id = 0
        self._request_sink = None
        self._spawn()

    def _spawn(self) -> None:
        old_err = getattr(self, "_err_file", None)
        if old_err is not None:
            try:
                old_err.close()  # one log handle, not one more for every restart of the helper
            except Exception:
                pass
        self._err_file = open(self.cache_dir / "eci_host_errors.txt", "ab")
        self._proc = subprocess.Popen(
            self._cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._err_file,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
        )
        self._speaking = False
        self._ready = threading.Event()
        self._dict_reply = threading.Event()
        self._error: Optional[str] = None
        self._base_pitch = 65
        self._last = {"R": None, "PO": None, "V": None}
        self.test_pcm_result = None
        self.captured_pcm = None
        threading.Thread(target=self._read_loop, args=(self._proc,), name="kasa-eci-reader", daemon=True).start()
        try:  # the voice must answer at once after idle: keep its helper out of Windows 11's efficiency mode
            from ..platform_win.awake import stay_responsive
            stay_responsive(self._proc.pid)
        except Exception:
            pass
        if not self._ready.wait(HOST_READY_TIMEOUT_S):
            self._kill()
            raise RuntimeError("Eloquence helper did not start in time")
        if self._error:
            self._kill()
            raise RuntimeError(self._error)
        self._load_dictionaries()
        if self._voice_index:
            self._send("C", str(self._voice_index))
        self._send_shape()
        if self._volume is not None:
            self._param("V", self._volume)
        self.set_boost(getattr(self, "boost", BOOST))

    def set_shape(self, shape: dict) -> None:
        """Head size, inflection, roughness and breathiness (0 to 100; -1 or absent = the voice's own), as in
        NVDA's IBMTTS driver, so each user can make Eloquence clearer for their ear."""
        self._shape = dict(shape or {})
        if self._voice_index:
            self._select_voice_index(self._voice_index)
        else:
            self._send_shape()

    def _select_voice_index(self, index: int) -> None:
        # ECI copies *all* voice parameters, not just the name. Reapply the user's
        # rate and volume after the copy; the next phrase sets its relative pitch.
        speed = self._last.get("R")
        self._send("C", str(index))
        self._last["R"] = self._last["V"] = self._last["PO"] = None
        self._send_shape()
        if speed is not None:
            self._param("R", speed)
        if getattr(self, "_volume", None) is not None:
            self._param("V", self._volume)

    def _send_shape(self) -> None:
        for name, param in SHAPE_PARAMS.items():
            value = self._shape.get(name, -1)
            if isinstance(value, int) and 0 <= value <= 100:
                self._send("VP", f"{param} {value}")

    def set_sample_rate(self, hz: int) -> None:
        """8, 11 or 22 kHz: the helper restarts with the new rate (Eloquence sets it when it starts)."""
        hz = int(hz)
        if hz == self.sample_rate:
            return
        self.sample_rate = hz
        self._cmd[self._cmd.index("-Rate") + 1] = str(rate_code(hz))
        try:
            self._send("Q")
        except Exception:
            pass
        self._kill()
        self._spawn()

    def set_boost(self, percent: int) -> None:
        """Make Eloquence louder than its own 100 percent (100 = as Eloquence makes it, up to 600)."""
        self.boost = max(100, min(600, int(percent)))
        self._send("G", str(self.boost))

    def _load_dictionaries(self) -> None:
        from .eloquence_dict import build_dictionaries
        try:
            paths = build_dictionaries(self.cache_dir / "eloquence", self.dialect, [Path(self.dll).parent])
        except Exception as exc:  # dictionaries are an improvement, never a reason to go silent
            self.dict_status = f"error building dictionaries: {exc}"
            return
        args = "\t".join(str(paths[k]) if paths[k] else "" for k in ("main", "root", "abbr"))
        self._dict_reply.clear()
        self._send("DICT", args)
        self._dict_reply.wait(DICTIONARY_READY_TIMEOUT_S)

    def _kill(self) -> None:
        try:
            self._proc.kill()
        except Exception:
            pass

    def _ensure_alive(self) -> None:
        """Eloquence can crash on rare words; restart the helper instead of falling silent."""
        if self._proc.poll() is not None:
            self.restarts += 1
            self._spawn()

    def _read_loop(self, proc) -> None:
        for raw in proc.stdout:
            if proc is not self._proc:
                return
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("E "):
                self._read_event(proc, line)
                continue
            if line.startswith("READY"):
                try:
                    self._base_pitch = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
                self._ready.set()
            elif line.startswith("DEV"):
                # Eloquence reports its first audio buffer ("O") only when it plays through Kasa's sound stream.
                self.reports_first_audio = "buffered=1" in line
                try:
                    from .backends import _trace
                    _trace("eloquence output device: " + line + " (requested '" + getattr(self, "output_device", "") + "')")
                except Exception:
                    pass
            elif line.startswith("RATE "):
                # The engine plays at the rate it accepted, which can be lower than the one asked for: ETI-Eloquence
                # 6.1 may only do 8 and 11 kHz. Sound is always played at the engine's real rate, never sped up.
                try:
                    _asked, _code, hz = (int(x) for x in line.split()[1:4])
                    self.actual_sample_rate = hz
                    if hz != self.sample_rate:
                        from .backends import _trace
                        _trace(f"eloquence: {self.sample_rate} Hz asked, this engine plays at {hz} Hz")
                except (ValueError, IndexError):
                    pass
            elif line.startswith("PCM ") and getattr(self, "_capture_pcm", False):
                import base64
                try:
                    self.captured_pcm = base64.b64decode(line[4:], validate=True) if len(line) <= 2666672 else None
                except ValueError:
                    self.captured_pcm = None
            elif line.startswith("TEST "):
                try:
                    self.test_pcm_result = tuple(map(int, line.split()[1:4]))
                except (ValueError, IndexError):
                    self.test_pcm_result = None
            elif line.startswith("BASE"):
                try:
                    self._base_pitch = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
            elif line.startswith("DICT"):
                self.dict_status = line
                self._dict_reply.set()
            elif line.startswith("ERR"):
                self._error = line[4:]
                self._ready.set()
        if proc is not self._proc:
            return
        with self._request_lock:
            if proc is not self._proc:
                return
            self._speaking = False
            self._error = self._error or "Eloquence helper exited"
        if not self._ready.is_set():
            self._ready.set()

    def _read_event(self, proc, line: str) -> None:
        import time
        try:
            _, number, event = line.split(" ", 2)
            request = int(number)
        except ValueError:
            return
        with self._request_lock:
            if proc is not self._proc or request != self._request_id:
                return
            sink = self._request_sink
            if event == "B":
                self._speaking = True
            elif event.startswith("H "):
                try:
                    if sink:
                        sink("progress", int(event.split()[1]))
                except (IndexError, ValueError):
                    pass
            elif event.startswith("O "):
                if sink:
                    sink("onset", time.perf_counter())
            elif event == "F":
                self._speaking = False
                self._error = "Eloquence audio output failed"
                if sink:
                    sink("failure")
            elif event == "UR":
                if sink:
                    sink("underrun")
            elif event == "D" or event.startswith("D "):
                self._speaking = False
                if event == "D stop" and getattr(self, "_cancel_at", None) is not None:
                    if sink:
                        sink("cancel", time.perf_counter() - self._cancel_at)
                    self._cancel_at = None
                self._note_end(event)
                if sink and event != "D stop":
                    sink("done")

    def _send_request(self, op: str, text: str = "") -> None:
        import time
        with self._request_lock:
            self._request_id += 1
            self._request_sink = getattr(self, "_event_sink", None)
            self._cancel_at = time.perf_counter() if op == "X" and self._speaking else None
            self._speaking = op != "X"
            arg = str(self._request_id) + ("\t" + text if text else "")
        self._send(op, arg)

    def _note_end(self, line: str) -> None:
        """For the log (debug only, first few phrases and any slow one): how Eloquence said a phrase ended."""
        self._ends = getattr(self, "_ends", 0) + 1
        try:
            from .backends import _trace
            ms = int(line.split()[2]) if len(line.split()) > 2 else 0
            if self._ends <= 5 or ms > 6000:
                _trace(f"eloquence phrase ended by {line.split()[1] if len(line.split()) > 1 else '?'} after {ms} ms")
        except Exception:
            pass

    def _send(self, op: str, arg: str = "") -> None:
        if self._proc.poll() is not None:
            raise RuntimeError("Eloquence helper is not running")
        self._proc.stdin.write((f"{op}\t{arg}\n" if arg != "" else f"{op}\n").encode("utf-8"))
        self._proc.stdin.flush()

    def _param(self, op: str, value: int) -> None:
        if self._last.get(op) != value:
            self._send(op, str(value))
            self._last[op] = value

    def speak(self, text: str, rate: int, pitch: int) -> None:
        self._ensure_alive()
        if getattr(self, "_capture_pcm", False):
            self.captured_pcm = None
            self.test_pcm_result = None
        self._param("R", rate_to_eci_speed(rate))
        self._param("PO", pitch)
        # Mark "speaking" BEFORE sending: a short phrase can finish, and its "D" (done) reach the reader thread,
        # before this line would run after the send. Kasa then believed Eloquence spoke for ever, and everything
        # queued after it ("Kasa ready", where focus is) waited in silence until a key was pressed.
        try:
            self._send_request("S", prepare_for_eci(text, rate))
        except (OSError, RuntimeError):
            self.restarts += 1
            self._spawn()
            self._param("R", rate_to_eci_speed(rate))
            self._param("PO", pitch)  # keep the chosen pitch after a restart
            self._send_request("S", prepare_for_eci(text, rate))

    def speak_progress(self, text: str, rate: int, pitch: int) -> None:
        """Speak with a mark after each sentence; the helper answers "H <n>" as sentence n is heard."""
        from ..reading.reading_tools import sentences
        parts = [prepare_for_eci(p, rate).replace("\x1f", " ") for p in sentences(text) if p.strip()]
        if len(parts) < 2:
            self.speak(text, rate, pitch)
            return
        self._ensure_alive()
        self._param("R", rate_to_eci_speed(rate))
        self._param("PO", pitch)
        try:
            self._send_request("M", "\x1f".join(parts))
        except (OSError, RuntimeError):
            self.restarts += 1
            self._spawn()
            self._param("R", rate_to_eci_speed(rate))
            self._param("PO", pitch)
            self._send_request("M", "\x1f".join(parts))

    def speak_after(self, text: str, rate: int, pitch: int) -> None:
        self._ensure_alive()
        # A new/recovered helper may be idle, with default voice parameters.
        # Start normally so the saved high-speed rate and pitch are restored.
        if not self.is_speaking():
            self.speak(text, rate, pitch)
            return
        try:
            self._send_request("A", prepare_for_eci(text, rate))
        except (OSError, RuntimeError):
            self.speak(text, rate, pitch)

    def _send_quietly(self, op: str, arg: str = "") -> None:
        """Stop, pause and resume must never fail: if the helper has just died there is nothing to stop, and the
        next phrase starts it again. Before, Control raised an error here and the whole voice had to restart."""
        try:
            if self._proc.poll() is None:
                self._send(op, arg)
        except (OSError, RuntimeError, ValueError):
            pass

    def cancel(self) -> None:
        try:
            self._send_request("X")
        except (OSError, RuntimeError, ValueError):
            pass

    def pause(self) -> None:
        self._send_quietly("U", "1")

    def resume(self) -> None:
        self._send_quietly("U", "0")

    def is_speaking(self) -> bool:
        if self._error or self._proc.poll() is not None:
            raise RuntimeError("Eloquence helper failed")
        return self._speaking

    def set_volume(self, volume: int) -> None:
        self._volume = max(0, min(100, int(volume)))
        self._param("V", self._volume)

    def list_voices(self) -> List[str]:
        return list(ELOQUENCE_VOICES)

    def voice_locales(self) -> dict[str, str]:
        tags = {65536: "en-US", 65537: "en-GB", 131072: "es-ES", 131073: "es-MX",
                196608: "fr-FR", 196609: "fr-CA", 262144: "de-DE", 327680: "it-IT",
                458752: "pt-BR", 589824: "fi-FI"}
        return dict.fromkeys(ELOQUENCE_VOICES, tags.get(self.dialect, "en-US"))

    def select_voice(self, hints: Sequence[str]) -> Optional[str]:
        for hint in hints:
            for i, name in enumerate(ELOQUENCE_VOICES, start=1):
                if hint.lower() in name.lower():
                    self._voice_index = i
                    self._select_voice_index(i)
                    # The helper processes C, PO and S in order; no stale pitch or blind sleep.
                    return name
        return None

    def close(self) -> None:
        try:
            self._send("Q")
        except Exception:
            pass
        try:
            self._proc.wait(timeout=2)
        except Exception:
            self._proc.kill()
        try:
            self._err_file.close()
        except Exception:
            pass

