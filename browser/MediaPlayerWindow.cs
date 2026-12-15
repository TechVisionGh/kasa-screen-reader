using System.Globalization;
using System.Text;
using System.Windows.Forms.Automation;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

/// <summary>
/// Kasa's media player (Ctrl+Shift+P in Kasa Browser, or Play on a finished download). Every action is a key, said
/// back in words: Space plays or pauses, Left and Right go 5 seconds, Ctrl+Left and Ctrl+Right 30 seconds, [ and ]
/// change the speed (the pitch stays the same), Ctrl+Up and Ctrl+Down the volume, Ctrl+G goes to a time, T says the
/// time, Ctrl+B marks a bookmark and Ctrl+Shift+B lists them, N and P change the track, R repeats, H shuffles, S
/// reads subtitles aloud and Ctrl+T opens the transcript. Each file reopens where you stopped. While you press
/// keys the volume dips for a moment, so Kasa's speech stays clear over music (optional).
/// Playback is the Edge engine (WebView2): MP3, MP4, M4A, AAC, WAV, WebM, OGG, Opus and FLAC.
/// </summary>
internal sealed class MediaPlayerWindow : Form
{
    internal static readonly string[] Playable =
        [".mp3", ".mp4", ".m4a", ".m4v", ".aac", ".wav", ".webm", ".ogg", ".oga", ".opus", ".flac", ".mov"];
    private const string Host = "kasa-player.invalid";
    private const string SubtitleHost = "kasa-subtitles.invalid";
    private static readonly double[] Speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0];

    private readonly CoreWebView2Environment environment;
    private readonly string stateFile;
    private readonly string subtitleFolder;
    private readonly WebView2 view = new() { Dock = DockStyle.Fill, AccessibleName = "Video", TabStop = false };
    private readonly TextBox now = new() { ReadOnly = true, AccessibleName = "Now playing", TabIndex = 0 };
    private readonly ListBox playlist = new() { AccessibleName = "Playlist", IntegralHeight = false, TabIndex = 1 };
    private readonly CheckBox repeat = new() { Text = "&Repeat (R)", AutoSize = true };
    private readonly CheckBox shuffle = new() { Text = "S&huffle (H)", AutoSize = true };
    private readonly CheckBox readSubtitles = new() { Text = "Read &subtitles aloud (S)", AutoSize = true };
    private readonly CheckBox duck = new() { Text = "Lower the volume while I press keys", AutoSize = true, Checked = true };
    private readonly System.Windows.Forms.Timer clock = new() { Interval = 500 };
    private readonly Random random = new();
    private readonly List<string> files = new();
    private Dictionary<string, (double Position, List<(double Time, string Label)> Marks)> saved = new();
    private List<(double Start, double End, string Text)> cues = new();
    private int current = -1;
    private int speedIndex = 2;
    private double volume = 1.0, position, duration;
    private bool paused = true, ready;
    private string lastCue = "";
    private DateTime duckUntil = DateTime.MinValue;

    internal MediaPlayerWindow(CoreWebView2Environment environment, string dataFolder, IEnumerable<string>? open)
    {
        this.environment = environment;
        stateFile = Path.Combine(dataFolder, "player.json");
        subtitleFolder = Path.Combine(dataFolder, "player-subtitles");
        Text = "Media player - Kasa Browser";
        ClientSize = new Size(900, 560);
        StartPosition = FormStartPosition.CenterParent;
        KeyPreview = true;
        var left = new TableLayoutPanel { Dock = DockStyle.Left, Width = 360, ColumnCount = 1, Padding = new Padding(6) };
        left.Controls.Add(new Label { Text = "Now playing:", AutoSize = true });
        now.Width = 340;
        left.Controls.Add(now);
        left.Controls.Add(new Label { Text = "&Playlist (Enter plays):", AutoSize = true });
        playlist.Size = new Size(340, 220);
        left.Controls.Add(playlist);
        var buttons = new FlowLayoutPanel { AutoSize = true, Width = 340 };
        foreach (var (text, action) in new (string, Action)[]
                 {
                     ("&Add files...", AddFiles), ("Play or pa&use (Space)", PlayPause), ("S&top", Stop),
                     ("&Go to time... (Ctrl+G)", GoToTime), ("&Bookmark (Ctrl+B)", AddBookmark),
                     ("Boo&kmarks (Ctrl+Shift+B)", ShowBookmarks), ("&Transcript (Ctrl+T)", ShowTranscript),
                 })
        {
            var b = new Button { Text = text, AutoSize = true };
            b.Click += (_, _) => action();
            buttons.Controls.Add(b);
        }
        left.Controls.Add(buttons);
        foreach (var box in new[] { repeat, shuffle, readSubtitles, duck }) left.Controls.Add(box);
        Controls.Add(view);
        Controls.Add(left);
        playlist.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Enter && playlist.SelectedIndex >= 0) { _ = Load(playlist.SelectedIndex, true); e.Handled = e.SuppressKeyPress = true; }
            else if (e.KeyCode == Keys.Delete) { RemoveSelected(); e.Handled = true; }
        };
        playlist.DoubleClick += (_, _) => { if (playlist.SelectedIndex >= 0) _ = Load(playlist.SelectedIndex, true); };
        clock.Tick += async (_, _) => await Poll();
        FormClosing += (_, _) => { Remember(); clock.Stop(); };
        LoadState();
        foreach (string file in open ?? []) AddPath(file);
        Shown += async (_, _) =>
        {
            await view.EnsureCoreWebView2Async(environment);
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            Directory.CreateDirectory(subtitleFolder);
            core.SetVirtualHostNameToFolderMapping(SubtitleHost, subtitleFolder, CoreWebView2HostResourceAccessKind.Allow);
            // Served from Kasa's own folder, so the subtitles it loads are from the same site as the page.
            File.WriteAllText(Path.Combine(subtitleFolder, "player.html"), Page);
            core.Navigate($"https://{SubtitleHost}/player.html");
            Diagnostic = "page loading";
            await WaitForPage(core);
            Diagnostic = "page ready";
            ready = true;
            clock.Start();
            if (files.Count > 0) await Load(0, true);
            playlist.Focus();
        };
    }

    // The page holds one media element and answers the window's questions; nothing on it takes keys or focus.
    private const string Page = """
        <!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#000;height:100%}
        video{width:100%;height:100%}</style></head><body><video id="m" preload="auto" tabindex="-1"></video>
        <script>
        const m = document.getElementById('m');
        m.preservesPitch = true;
        window.kasa = {
          load(src, sub, start) {
            for (const t of [...m.querySelectorAll('track')]) t.remove();
            m.src = src;
            if (sub) { const t = document.createElement('track'); t.kind = 'subtitles'; t.src = sub; t.default = true; m.appendChild(t); }
            m.addEventListener('loadedmetadata', () => { if (start > 0 && start < m.duration - 2) m.currentTime = start; }, { once: true });
            return true;
          },
          state() {
            let cue = '';
            const t = m.textTracks[0];
            if (t) { t.mode = 'hidden'; if (t.activeCues && t.activeCues.length) cue = t.activeCues[0].text; }
            return JSON.stringify({ t: m.currentTime || 0, d: isFinite(m.duration) ? m.duration : 0, p: m.paused,
                                    e: m.ended, err: m.error ? m.error.code : 0, msg: m.error ? (m.error.message || '') : '',
                                    rs: m.readyState, ns: m.networkState, src: m.currentSrc, cue });
          }
        };
        </script></body></html>
        """;

    private static async Task WaitForPage(CoreWebView2 core)
    {
        for (int i = 0; i < 100; i++)
        {
            if (await core.ExecuteScriptAsync("typeof window.kasa === 'object'") == "true") return;
            await Task.Delay(50);
        }
    }

    private Task<string> Js(string script) => view.CoreWebView2?.ExecuteScriptAsync(script) ?? Task.FromResult("null");

    private void Say(string text) =>
        now.AccessibilityObject.RaiseAutomationNotification(AutomationNotificationKind.Other,
            AutomationNotificationProcessing.ImportantMostRecent, text);

    internal void AddFiles(IEnumerable<string> paths)
    {
        int before = files.Count;
        foreach (string p in paths) AddPath(p);
        int added = files.Count - before;
        if (added > 0) Say(added == 1 ? "1 file added to the playlist." : $"{added} files added to the playlist.");
        if (current < 0 && files.Count > 0 && ready) _ = Load(before, true);
    }

    private void AddPath(string path)
    {
        if (!File.Exists(path) || files.Contains(path, StringComparer.OrdinalIgnoreCase)) return;
        if (!Playable.Contains(Path.GetExtension(path).ToLowerInvariant()))
        {
            Say($"{Path.GetFileName(path)} cannot be played here. Convert it to MP4 or MP3 first with Convert media.");
            return;
        }
        files.Add(path);
        playlist.Items.Add(Path.GetFileName(path));
    }

    private void AddFiles()
    {
        using var open = new OpenFileDialog
        {
            Title = "Add to the playlist", Multiselect = true,
            Filter = "Audio and video|" + string.Join(";", Playable.Select(e => "*" + e)) + "|All files|*.*",
        };
        if (open.ShowDialog(this) == DialogResult.OK) AddFiles(open.FileNames);
    }

    private void RemoveSelected()
    {
        int i = playlist.SelectedIndex;
        if (i < 0) return;
        if (i == current) { Stop(); current = -1; }
        else if (i < current) current--;
        files.RemoveAt(i);
        playlist.Items.RemoveAt(i);
        if (playlist.Items.Count > 0) playlist.SelectedIndex = Math.Min(i, playlist.Items.Count - 1);
    }

    private async Task Load(int index, bool play)
    {
        if (!ready || index < 0 || index >= files.Count || view.CoreWebView2 is not { } core) return;
        Remember();
        current = index;
        playlist.SelectedIndex = index;
        string path = files[index];
        string folder = Path.GetDirectoryName(path)!;
        core.SetVirtualHostNameToFolderMapping(Host, folder, CoreWebView2HostResourceAccessKind.Allow);
        string url = $"https://{Host}/{Uri.EscapeDataString(Path.GetFileName(path))}";
        cues = ReadSubtitles(path, subtitleFolder, out string? vttName);
        string sub = vttName is null ? "" : $"https://{SubtitleHost}/{Uri.EscapeDataString(vttName)}";
        double resume = saved.TryGetValue(path, out var s) ? s.Position : 0;
        await Js($"window.kasa.load({Json.Quote(url)}, {Json.Quote(sub)}, {resume.ToString(CultureInfo.InvariantCulture)})");
        await Js($"m.playbackRate = {Speeds[speedIndex].ToString(CultureInfo.InvariantCulture)}; m.volume = {volume.ToString(CultureInfo.InvariantCulture)}");
        lastCue = "";
        string where = resume > 2 ? $", from {Speak(resume)} where you stopped" : "";
        string subtitles = cues.Count > 0 ? ", with subtitles" : "";
        Say($"{Path.GetFileName(path)}{subtitles}{where}.");
        if (play) await Js("m.play()");
    }

    /// <summary>A .srt or .vtt beside the file with the same name, as cues, and a WebVTT copy in Kasa's own folder
    /// for playback (nothing is written beside your files).</summary>
    internal static List<(double Start, double End, string Text)> ReadSubtitles(string media, string folder, out string? vttName)
    {
        vttName = null;
        string stem = Path.Combine(Path.GetDirectoryName(media)!, Path.GetFileNameWithoutExtension(media));
        string? source = new[] { stem + ".vtt", stem + ".srt" }.FirstOrDefault(File.Exists);
        if (source is null) return new();
        string text;
        try { text = File.ReadAllText(source); } catch (IOException) { return new(); } catch (UnauthorizedAccessException) { return new(); }
        var cues = ParseCues(text);
        {
            string vtt = Path.Combine(folder, "current.vtt");
            try
            {
                var b = new StringBuilder("WEBVTT\n\n");
                foreach (var c in cues) b.Append($"{Vtt(c.Start)} --> {Vtt(c.End)}\n{c.Text}\n\n");
                File.WriteAllText(vtt, b.ToString());
                vttName = Path.GetFileName(vtt);
            }
            catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
        return cues;
    }

    internal static List<(double Start, double End, string Text)> ParseCues(string text)
    {
        var result = new List<(double, double, string)>();
        var blocks = text.Replace("\r\n", "\n").Split(new[] { "\n\n" }, StringSplitOptions.RemoveEmptyEntries);
        foreach (string block in blocks)
        {
            var lines = block.Split('\n').Where(l => l.Trim().Length > 0).ToList();
            int timing = lines.FindIndex(l => l.Contains("-->"));
            if (timing < 0) continue;
            var parts = lines[timing].Split(new[] { "-->" }, StringSplitOptions.None);
            double? a = CueTime(parts[0]), b = CueTime(parts[1].Trim().Split(' ')[0]);
            string words = string.Join(" ", lines.Skip(timing + 1)).Trim();
            words = System.Text.RegularExpressions.Regex.Replace(words, "<[^>]+>", "");
            if (a is not null && b is not null && words.Length > 0) result.Add((a.Value, b.Value, words));
        }
        return result;
    }

    private static double? CueTime(string text)
    {
        var parts = text.Trim().Replace(',', '.').Split(':');
        double total = 0;
        foreach (string p in parts)
        {
            if (!double.TryParse(p, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out double n)) return null;
            total = total * 60 + n;
        }
        return total;
    }

    private static string Vtt(double seconds)
    {
        var t = TimeSpan.FromSeconds(seconds);
        return $"{(int)t.TotalHours:00}:{t.Minutes:00}:{t.Seconds:00}.{t.Milliseconds:000}";
    }

    internal static string Speak(double seconds)
    {
        var t = TimeSpan.FromSeconds(Math.Max(0, seconds));
        var words = new List<string>();
        if (t.TotalHours >= 1) words.Add($"{(int)t.TotalHours} hour{((int)t.TotalHours == 1 ? "" : "s")}");
        if (t.Minutes > 0) words.Add($"{t.Minutes} minute{(t.Minutes == 1 ? "" : "s")}");
        if (t.Seconds > 0 || words.Count == 0) words.Add($"{t.Seconds} second{(t.Seconds == 1 ? "" : "s")}");
        return string.Join(" ", words);
    }

    private async Task Poll()
    {
        if (!ready || current < 0) return;
        string raw = await Js("window.kasa ? window.kasa.state() : 'no page: ' + location.href");
        Diagnostic = raw;
        var s = Json.Object(Json.Parse(Json.StrOrNull(Json.Parse(raw)) ?? "{}"));
        if (s is null) return;
        position = s["t"] is double t ? t : 0;
        duration = s["d"] is double d ? d : 0;
        paused = Json.Bool(s["p"]);
        if (s["err"] is double err && err > 0)
        {
            Say($"{Path.GetFileName(files[current])} could not be played. Convert it to MP4 or MP3 with Convert media.");
            current = -1;
            return;
        }
        string state = paused ? "paused" : "playing";
        string speed = speedIndex == 2 ? "" : $", speed {Speeds[speedIndex]:0.##}";
        now.Text = $"{Path.GetFileName(files[current])}, {MediaConverter.Clock(position)} of {MediaConverter.Clock(duration)}, {state}{speed}";
        if (duck.Checked)
            await Js($"m.volume = {(DateTime.Now < duckUntil ? volume * 0.3 : volume).ToString("0.###", CultureInfo.InvariantCulture)}");
        string cue = Json.StrOrNull(s["cue"]) ?? "";
        if (readSubtitles.Checked && cue.Length > 0 && cue != lastCue)
            Say(System.Text.RegularExpressions.Regex.Replace(cue, "<[^>]+>", " "));
        lastCue = cue;
        if (Json.Bool(s["e"])) await Next(auto: true);
    }

    private async Task Next(bool auto = false, int step = 1)
    {
        if (files.Count == 0) return;
        if (saved.TryGetValue(files[Math.Max(0, current)], out var s) && auto) saved[files[current]] = (0, s.Marks);
        int next;
        if (auto && repeat.Checked && files.Count == 1) next = current;
        else if (shuffle.Checked && files.Count > 1) { do next = random.Next(files.Count); while (next == current); }
        else next = current + step;
        if (next >= files.Count) { if (!repeat.Checked) { Say("End of the playlist."); current = -1; return; } next = 0; }
        if (next < 0) next = repeat.Checked ? files.Count - 1 : 0;
        if (auto && saved.ContainsKey(files[next])) saved[files[next]] = (0, saved[files[next]].Marks);
        await Load(next, true);
    }

    private void PlayPause()
    {
        if (current < 0) { if (playlist.SelectedIndex >= 0) _ = Load(playlist.SelectedIndex, true); return; }
        _ = Js(paused ? "m.play()" : "m.pause()");
        Say(paused ? "Play." : $"Paused at {Speak(position)}.");
    }

    private void Stop()
    {
        if (current < 0) return;
        _ = Js("m.pause(); m.currentTime = 0");
        position = 0;
        Remember();
        Say("Stopped.");
    }

    private void Seek(double by)
    {
        if (current < 0) return;
        double to = Math.Max(0, Math.Min(duration > 0 ? duration - 0.5 : position + by, position + by));
        _ = Js($"m.currentTime = {to.ToString("0.###", CultureInfo.InvariantCulture)}");
        position = to;
        Say(MediaConverter.Clock(to));
    }

    private void Speed(int step)
    {
        speedIndex = Math.Max(0, Math.Min(Speeds.Length - 1, speedIndex + step));
        _ = Js($"m.playbackRate = {Speeds[speedIndex].ToString(CultureInfo.InvariantCulture)}");
        Say(speedIndex == 2 ? "Normal speed." : $"Speed {Speeds[speedIndex]:0.##}.");
    }

    private void Volume(double step)
    {
        volume = Math.Round(Math.Max(0, Math.Min(1, volume + step)), 2);
        _ = Js($"m.volume = {volume.ToString(CultureInfo.InvariantCulture)}");
        Say($"Volume {(int)Math.Round(volume * 100)} percent.");
    }

    private void GoToTime()
    {
        if (current < 0) return;
        string? typed = Ask("Go to which time? For example 90, or 1:30, or 1:02:30.", "Go to time");
        if (typed is null) return;
        if (MediaConverter.ParseTime(typed) is not { } t) { Say("That is not a time. Try 1:30."); return; }
        if (duration > 0 && t > duration) { Say($"The file is only {Speak(duration)} long."); return; }
        Seek(t - position);
    }

    // For the build check, which cannot answer dialogs.
    internal bool Ready => ready && current >= 0 && duration > 0;
    internal double Position => position;
    internal double Duration => duration;
    internal int CueCount => cues.Count;
    internal string Diagnostic = "not started";
    internal void SeekTo(double seconds) => Seek(seconds - position);

    private void AddBookmark()
    {
        if (current < 0) return;
        string? label = Ask($"Name for the bookmark at {MediaConverter.Clock(position)} (optional):", "Bookmark");
        if (label is not null) BookmarkHere(label);
    }

    internal void BookmarkHere(string label)
    {
        if (current < 0) return;
        var (pos, marks) = saved.TryGetValue(files[current], out var s) ? s : (position, new List<(double, string)>());
        marks.Add((position, label.Trim()));
        marks.Sort((a, b) => a.Item1.CompareTo(b.Item1));
        saved[files[current]] = (pos, marks);
        SaveState();
        Say($"Bookmark at {MediaConverter.Clock(position)} saved.");
    }

    private void ShowBookmarks()
    {
        if (current < 0 || !saved.TryGetValue(files[current], out var s) || s.Marks.Count == 0)
        {
            Say("No bookmarks in this file. Ctrl+B adds one.");
            return;
        }
        var lines = s.Marks.Select(m => m.Label.Length > 0 ? $"{MediaConverter.Clock(m.Time)}, {m.Label}" : MediaConverter.Clock(m.Time)).ToList();
        int? pick = Choose("Bookmarks: Enter goes there, Delete removes one.", "Bookmarks", lines, i =>
        {
            s.Marks.RemoveAt(i);
            SaveState();
        });
        if (pick is { } i && i < s.Marks.Count) Seek(s.Marks[i].Time - position);
    }

    private void ShowTranscript()
    {
        if (cues.Count == 0) { Say("This file has no subtitles. Put an SRT or VTT file with the same name beside it."); return; }
        var lines = cues.Select(c => $"{MediaConverter.Clock(c.Start)}, {c.Text}").ToList();
        int near = Math.Max(0, cues.FindLastIndex(c => c.Start <= position));
        int? pick = Choose("Transcript: Enter plays from that line.", "Transcript", lines, null, near);
        if (pick is { } i) { Seek(cues[i].Start - position); _ = Js("m.play()"); }
    }

    private string? Ask(string question, string title)
    {
        using var form = new Form { Text = title, ClientSize = new Size(420, 110), FormBorderStyle = FormBorderStyle.FixedDialog,
                                    StartPosition = FormStartPosition.CenterParent, MinimizeBox = false, MaximizeBox = false };
        var label = new Label { Text = question, AutoSize = false, Bounds = new Rectangle(10, 8, 400, 34) };
        var box = new TextBox { Bounds = new Rectangle(10, 44, 400, 24), AccessibleName = question };
        var ok = new Button { Text = "OK", DialogResult = DialogResult.OK, Bounds = new Rectangle(250, 76, 75, 26) };
        var cancel = new Button { Text = "Cancel", DialogResult = DialogResult.Cancel, Bounds = new Rectangle(335, 76, 75, 26) };
        form.Controls.AddRange(new Control[] { label, box, ok, cancel });
        form.AcceptButton = ok;
        form.CancelButton = cancel;
        return form.ShowDialog(this) == DialogResult.OK ? box.Text : null;
    }

    private int? Choose(string caption, string title, List<string> lines, Action<int>? delete, int start = 0)
    {
        using var form = new Form { Text = title, ClientSize = new Size(560, 380), StartPosition = FormStartPosition.CenterParent,
                                    MinimizeBox = false, MaximizeBox = false, KeyPreview = true };
        var label = new Label { Text = caption, AutoSize = true, Location = new Point(10, 8) };
        var list = new ListBox { Bounds = new Rectangle(10, 30, 540, 340), AccessibleName = title, IntegralHeight = false,
                                 HorizontalScrollbar = true };
        foreach (var line in lines) list.Items.Add(line);
        list.SelectedIndex = Math.Min(start, lines.Count - 1);
        form.Controls.AddRange(new Control[] { label, list });
        int? picked = null;
        list.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Enter) { picked = list.SelectedIndex; form.Close(); e.Handled = e.SuppressKeyPress = true; }
            else if (e.KeyCode == Keys.Escape) form.Close();
            else if (e.KeyCode == Keys.Delete && delete is not null && list.SelectedIndex >= 0)
            {
                int i = list.SelectedIndex;
                delete(i);
                list.Items.RemoveAt(i);
                if (list.Items.Count == 0) form.Close(); else list.SelectedIndex = Math.Min(i, list.Items.Count - 1);
            }
        };
        list.DoubleClick += (_, _) => { picked = list.SelectedIndex; form.Close(); };
        form.ShowDialog(this);
        return picked;
    }

    protected override bool ProcessCmdKey(ref Message message, Keys key)
    {
        if (ActiveControl is TextBox { ReadOnly: false }) return base.ProcessCmdKey(ref message, key);
        if (duck.Checked && current >= 0) duckUntil = DateTime.Now.AddSeconds(1.5);
        switch (key)
        {
            case Keys.Space when ActiveControl is not Button and not CheckBox: PlayPause(); return true;
            case Keys.Left when ActiveControl is not TextBox: Seek(-5); return true;
            case Keys.Right when ActiveControl is not TextBox: Seek(5); return true;
            case Keys.Control | Keys.Left: Seek(-30); return true;
            case Keys.Control | Keys.Right: Seek(30); return true;
            case Keys.Control | Keys.Up: Volume(0.1); return true;
            case Keys.Control | Keys.Down: Volume(-0.1); return true;
            case Keys.OemOpenBrackets: Speed(-1); return true;
            case Keys.OemCloseBrackets: Speed(1); return true;
            case Keys.Control | Keys.G: GoToTime(); return true;
            case Keys.Control | Keys.B: AddBookmark(); return true;
            case Keys.Control | Keys.Shift | Keys.B: ShowBookmarks(); return true;
            case Keys.Control | Keys.T: ShowTranscript(); return true;
            case Keys.T: Say(current < 0 ? "Nothing is playing." : $"{Speak(position)} of {Speak(duration)}."); return true;
            case Keys.N: _ = Next(); return true;
            case Keys.P: _ = Next(step: -1); return true;
            case Keys.R: repeat.Checked = !repeat.Checked; Say(repeat.Checked ? "Repeat on." : "Repeat off."); return true;
            case Keys.H: shuffle.Checked = !shuffle.Checked; Say(shuffle.Checked ? "Shuffle on." : "Shuffle off."); return true;
            case Keys.S: readSubtitles.Checked = !readSubtitles.Checked; Say(readSubtitles.Checked ? "Subtitles read aloud." : "Subtitles silent."); return true;
            case Keys.Escape: Close(); return true;
        }
        return base.ProcessCmdKey(ref message, key);
    }

    private void Remember()
    {
        if (current < 0 || current >= files.Count) return;
        var marks = saved.TryGetValue(files[current], out var s) ? s.Marks : new List<(double, string)>();
        saved[files[current]] = (duration > 0 && position > duration - Math.Min(5, duration * 0.1) ? 0 : position, marks);  // finished: start over next time
        SaveState();
    }

    private void LoadState()
    {
        try
        {
            if (!File.Exists(stateFile) || new FileInfo(stateFile).Length > 1 << 20) return;
            foreach (var item in Json.Array(Json.Parse(File.ReadAllText(stateFile))) ?? new List<object?>())
            {
                if (Json.Object(item) is not { } o) continue;
                var marks = (Json.Array(o["Marks"]) ?? new List<object?>()).Select(Json.Object).Where(m => m is not null)
                    .Select(m => (Number(m!["Time"]), Json.Str(m["Label"]))).ToList();
                saved[Json.Str(o["File"])] = (Number(o["Position"]), marks);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException) { }
    }

    private static double Number(object? value) => value is double d ? d : 0;

    private void SaveState()
    {
        try
        {
            var items = saved.Take(500).Select(p => (object?)Json.Obj(("File", p.Key), ("Position", p.Value.Position),
                ("Marks", p.Value.Marks.Select(m => (object?)Json.Obj(("Time", m.Time), ("Label", m.Label))).ToList()))).ToList();
            File.WriteAllText(stateFile + ".tmp", Json.Write(items));
            Compat.MoveOverwrite(stateFile + ".tmp", stateFile);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}
