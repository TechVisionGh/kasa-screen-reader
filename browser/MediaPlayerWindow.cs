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
    private static readonly double[] Speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0];

    private readonly CoreWebView2Environment environment;
    private readonly string stateFile;
    private readonly string subtitleFolder;
    private readonly WebView2 view = new() { Dock = DockStyle.Fill, AccessibleName = "Video", TabStop = false };
    private readonly TextBox now = new() { ReadOnly = true, AccessibleName = "Now playing", TabIndex = 0 };
    private readonly ListBox playlist = new() { AccessibleName = "Playlist", IntegralHeight = false, TabIndex = 1 };
    private readonly ToolStripMenuItem repeat = KasaChrome.Toggle("Repeat", false);
    private readonly ToolStripMenuItem shuffle = KasaChrome.Toggle("Shuffle", false);
    private readonly ToolStripMenuItem readSubtitles = KasaChrome.Toggle("Read subtitles aloud", false);
    private readonly ToolStripMenuItem duck = KasaChrome.Toggle("Lower volume for speech and keys", true);
    private readonly MenuStrip menu;
    private bool menuActive;
    private readonly Label timeline = new() { Text="00:00 / 00:00 · Volume 100%", AutoSize=true,
        AccessibleName="Playback time and volume", TabStop=false, Margin=new Padding(8,10,0,0) };
    private readonly Button playButton;
    private readonly System.Windows.Forms.Timer clock = new() { Interval = 250 };
    private readonly TextBox caption = new() { ReadOnly = true, Multiline = true, Height = 44, AccessibleName = "Current caption or audio description" };
    private readonly CancellationTokenSource lifetime = new();
    private CancellationTokenSource? captionWork;
    private ConvertWindow? converter;
    private bool polling, loading;
    private PlayerMediaSource? mediaSource;
    private bool enhanced, enhancedPage;
    private int bass, mid, treble, balance;
    private bool mono, fallbackRunning, requestedPlay, enhancedVerified;
    private string loadedUrl = "", directPage = "";
    private DateTime loadStarted;
    private double graphLevel = 1;
    private string SoundOptions(double level) => Json.Write(Json.Obj(("bass", bass), ("mid", mid),
        ("treble", treble), ("balance", balance), ("mono", mono), ("level", level)));
    private double appliedVolume = -1;
    private int loadVersion;
    private int lastCueIndex = -1;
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
        subtitleFolder = Path.Combine(dataFolder, "player-page");
        Text = "Kasa Player";
        ClientSize = new Size(1000, 700);
        StartPosition = FormStartPosition.CenterParent;
        KeyPreview = true;
        MinimumSize = new Size(690, 470);
        menu=KasaChrome.Menu(this,"Kasa Player application menu");
        menu.MenuActivate+=(_,_)=>menuActive=true;
        menu.MenuDeactivate+=(_,_)=>menuActive=false;
        ToolStripMenuItem Cmd(string title,Action action,string keys="")=>KasaChrome.Command(title,action,keys);
        KasaChrome.Group(menu,"&File",
            Cmd("&Add files...",AddFiles,"Ctrl+O"),
            Cmd("&Remove selected file",RemoveSelected,"Delete (playlist)"),
            Cmd("&Convert media...",ShowConverter,"Ctrl+Shift+M"),
            KasaChrome.Separator(),Cmd("E&xit",Close,"Alt+F4"));
        KasaChrome.Group(menu,"&Playback",
            Cmd("Play or &pause",PlayPause,"Space"),
            Cmd("&Stop",Stop),
            Cmd("&Previous track",()=>_ = Next(step:-1),"P"),
            Cmd("&Next track",()=>_ = Next(),"N"),
            KasaChrome.Separator(),
            Cmd("Seek backward 5 seconds",()=>Seek(-5),"Left"),
            Cmd("Seek forward 5 seconds",()=>Seek(5),"Right"),
            Cmd("Seek backward 30 seconds",()=>Seek(-30),"Ctrl+Left"),
            Cmd("Seek forward 30 seconds",()=>Seek(30),"Ctrl+Right"),
            Cmd("&Go to time...",GoToTime,"Ctrl+G"),
            Cmd("Report time",ReportTime,"T"),
            KasaChrome.Separator(),
            Cmd("Slower playback",()=>Speed(-1),"["),
            Cmd("Faster playback",()=>Speed(1),"]"),
            repeat,shuffle);
        KasaChrome.Group(menu,"&Sound",
            Cmd("Sound settings...",()=>_ = ShowSoundSettings(),"Ctrl+Shift+E"),
            Cmd("Volume up",()=>Volume(.1),"Ctrl+Up"),
            Cmd("Volume down",()=>Volume(-.1),"Ctrl+Down"),
            duck);
        KasaChrome.Group(menu,"&Captions",
            readSubtitles,
            Cmd("&Transcript...",ShowTranscript,"Ctrl+T"),
            Cmd("Load caption or description file...",LoadCaptionFile,"Ctrl+Shift+C"),
            Cmd("Read embedded captions",()=>_ = ReadOrGenerateCaptions(false),"Ctrl+Shift+S"),
            Cmd("Generate speech captions",()=>_ = ReadOrGenerateCaptions(true)),
            Cmd("Cancel caption task",()=>captionWork?.Cancel()),
            Cmd("Save captions or descriptions...",SaveCaptions),
            Cmd("Save current video frame for description...",()=>_ = SaveVideoFrame()));
        KasaChrome.Group(menu,"&Bookmarks",
            Cmd("Add bookmark...",AddBookmark,"Ctrl+B"),
            Cmd("Review bookmarks...",ShowBookmarks,"Ctrl+Shift+B"));
        KasaChrome.Group(menu,"&Help",
            Cmd("Keyboard help...",ShowHelp,"F1"),
            Cmd("Next focus region",()=>FocusRegion(1),"F6"),
            Cmd("Previous focus region",()=>FocusRegion(-1),"Shift+F6"));
        repeat.Click+=(_,_)=>Say(repeat.Checked?"Repeat on.":"Repeat off.");
        shuffle.Click+=(_,_)=>Say(shuffle.Checked?"Shuffle on.":"Shuffle off.");
        readSubtitles.Click+=(_,_)=>{lastCue="";lastCueIndex=-1;Say(readSubtitles.Checked?"Subtitles read aloud.":"Subtitles silent.");};
        duck.Click+=(_,_)=>{appliedVolume=-1;Say(duck.Checked?"Speech ducking on.":"Speech ducking off.");};

        // Content first: a generous video surface, a dedicated playlist, and one transport row.
        var root=new TableLayoutPanel { Name="PlayerWorkspace", AccessibleName="Player workspace",
            Dock=DockStyle.Fill, ColumnCount=1, RowCount=4, Padding=new Padding(10,6,10,8) };
        root.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        var header=new TableLayoutPanel { Dock=DockStyle.Top,ColumnCount=1,RowCount=2,AutoSize=true,
            AutoSizeMode=AutoSizeMode.GrowAndShrink,TabIndex=0 };
        header.Controls.Add(KasaChrome.Heading("Now playing"),0,0);
        now.Dock=DockStyle.Fill; now.Text="No file loaded. Use File, Add files.";
        header.Controls.Add(now,0,1);
        root.Controls.Add(header,0,0);

        var body=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,TabIndex=1 };
        body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,68));
        body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,32));
        body.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        var videoPanel=new Panel { Dock=DockStyle.Fill,BackColor=Color.Black,Margin=new Padding(3,6,6,3),TabStop=false };
        videoPanel.Controls.Add(view);
        body.Controls.Add(videoPanel,0,0);
        var queue=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=1,RowCount=2,Padding=new Padding(5,0,0,0),TabIndex=0 };
        queue.RowStyles.Add(new RowStyle(SizeType.AutoSize)); queue.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        queue.Controls.Add(KasaChrome.Heading("Playlist"),0,0);
        playlist.Dock=DockStyle.Fill; playlist.HorizontalScrollbar=true; playlist.TabIndex=0;
        playlist.AccessibleDescription="Use Up or Down to select a file, Enter to play it, or Delete to remove it.";
        queue.Controls.Add(playlist,0,1); body.Controls.Add(queue,1,0);
        root.Controls.Add(body,0,1);

        var captionPanel=new TableLayoutPanel { Dock=DockStyle.Top,ColumnCount=1,RowCount=2,AutoSize=true,
            AutoSizeMode=AutoSizeMode.GrowAndShrink,TabIndex=2 };
        captionPanel.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        captionPanel.RowStyles.Add(new RowStyle(SizeType.Absolute,48));
        captionPanel.Controls.Add(KasaChrome.Heading("Current caption or audio description"),0,0);
        caption.Dock=DockStyle.Fill; caption.Height=42; caption.ScrollBars=ScrollBars.Vertical; caption.TabIndex=0;
        captionPanel.Controls.Add(caption,0,1); root.Controls.Add(captionPanel,0,2);

        var transport=new FlowLayoutPanel { Name="PlaybackToolbar",AccessibleName="Playback controls",Dock=DockStyle.Top,
            AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,WrapContents=true,TabIndex=3,Padding=new Padding(0,5,0,0) };
        transport.Controls.Add(KasaChrome.Button("Previous",()=>_ = Next(step:-1)));
        playButton=KasaChrome.Button("Play / pause",PlayPause,primary:true);
        transport.Controls.Add(playButton);
        transport.Controls.Add(KasaChrome.Button("Next",()=>_ = Next()));
        transport.Controls.Add(KasaChrome.Button("Stop",Stop));
        transport.Controls.Add(timeline);
        BrowserFocusOrder.AssignToolbarIndices(transport);
        root.Controls.Add(transport,0,3);
        Controls.Add(root);
        Controls.Add(menu);
        KasaChrome.FollowSystemContrast(this,menu,header,captionPanel,queue,transport);
        playlist.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Enter && playlist.SelectedIndex >= 0) { _ = Load(playlist.SelectedIndex, true); e.Handled = e.SuppressKeyPress = true; }
            else if (e.KeyCode == Keys.Delete) { RemoveSelected(); e.Handled = true; }
        };
        playlist.DoubleClick += (_, _) => { if (playlist.SelectedIndex >= 0) _ = Load(playlist.SelectedIndex, true); };
        clock.Tick += async (_, _) => await Poll();
        FormClosing += (_, _) => { Remember(); clock.Stop(); loadVersion++; lifetime.Cancel(); captionWork?.Cancel(); mediaSource?.Dispose(); };
        FormClosed += (_, _) => { clock.Dispose(); lifetime.Dispose(); };
        LoadState();
        foreach (string file in open ?? []) AddPath(file);
        Shown += async (_, _) =>
        {
            try
            {
            await view.EnsureCoreWebView2Async(environment);
            if (IsDisposed) return;
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            // A local page playing local files: Edge reads them directly (a virtual web address refused them).
            Directory.CreateDirectory(subtitleFolder);
            string page = Path.Combine(subtitleFolder, "player.html");
            File.WriteAllText(page, Page);
            directPage = new Uri(page).AbsoluteUri;
            try { mediaSource = new PlayerMediaSource(core, environment,
                Page.Replace("</script></body>", "</script><script>" + AudioScript() + "</script></body>")); }
            catch (Exception) { mediaSource = null; } // original playback must still start
            core.Navigate(directPage);
            Diagnostic = "page loading";
            await WaitForPage(core, directPage);
            if (IsDisposed) return;
            Diagnostic = "page ready";
            ready = true;
            clock.Start();
            if (files.Count > 0) await Load(0, true);
            playlist.Focus();
            }
            catch (Exception) { if (!IsDisposed) { ready = false; now.Text = "The media engine could not start."; Say(now.Text); } }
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
          generation: 0,
          load(src, start, version) {
            this.generation = version;
            m.onloadedmetadata = () => { if (start > 0 && start < m.duration - 2) m.currentTime = start; };
            m.src = src;
            m.load();
            return true;
          },
          state() {
            return JSON.stringify({ generation: this.generation, t: m.currentTime || 0, d: isFinite(m.duration) ? m.duration : 0, p: m.paused,
                                    e: m.ended, err: m.error ? m.error.code : 0, msg: m.error ? (m.error.message || '') : '',
                                    rs: m.readyState, ns: m.networkState, src: m.currentSrc, audioReady: this.audioReady === true });
          }
        };
        </script></body></html>
        """;

    private static string AudioScript()
    {
        using var resource = typeof(MediaPlayerWindow).Assembly.GetManifestResourceStream("KasaBrowser.PlayerAudio.js")
            ?? throw new InvalidOperationException("Audio processor is unavailable.");
        using var reader = new StreamReader(resource);
        return reader.ReadToEnd();
    }

    private static async Task WaitForPage(CoreWebView2 core, string url)
    {
        for (int i = 0; i < 100; i++)
        {
            if (await core.ExecuteScriptAsync("typeof window.kasa === 'object' && location.href === " + Json.Quote(url)) == "true") return;
            await Task.Delay(50);
        }
        throw new TimeoutException("Kasa Player page did not load.");
    }

    private Task<string> Js(string script) => view.CoreWebView2?.ExecuteScriptAsync(script) ?? Task.FromResult("null");

    private void ReportTime() => Say(current<0?"Nothing is playing.":$"{Speak(position)} of {Speak(duration)}.");

    private void FocusRegion(int step)
    {
        Control[] regions=[now,playlist,caption,playButton];
        int start=Array.FindIndex(regions,c=>c.ContainsFocus);
        if(playButton.Parent?.ContainsFocus==true) start=3;
        if(start<0) start=step>0?-1:0;
        for(int i=1;i<=regions.Length;i++)
        {
            int n=(start+(step<0?-i:i)+regions.Length)%regions.Length;
            if(regions[n].CanFocus && regions[n].Focus()) return;
        }
    }

    private void Say(string text) =>
        now.AccessibilityObject.RaiseAutomationNotification(AutomationNotificationKind.Other,
            AutomationNotificationProcessing.ImportantMostRecent, text);

    internal void AddFiles(IEnumerable<string> paths)
    {
        int before = files.Count;
        foreach (string p in paths) AddPath(p);
        int added = files.Count - before;
        if (added > 0) Say(added == 1 ? "1 file added to the playlist." : $"{added} files added to the playlist.");
        if (current < 0 && added > 0 && ready) _ = Load(before, true);
    }

    private void AddPath(string path)
    {
        // Command-line and file-dialog paths must resolve to one absolute identity.
        try { path = Path.GetFullPath(path); }
        catch (Exception error) when (error is ArgumentException or NotSupportedException or IOException) { return; }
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
        if (i == current) { Stop(); current = -1; loadVersion++; loading = false; captionWork?.Cancel(); caption.Text = ""; now.Text="No file loaded."; UpdateTimeline(); _ = Js("m.pause(); m.removeAttribute(\"src\"); m.load()"); mediaSource?.Clear(); }
        else if (i < current) current--;
        files.RemoveAt(i);
        playlist.Items.RemoveAt(i);
        if (playlist.Items.Count > 0) playlist.SelectedIndex = Math.Min(i, playlist.Items.Count - 1);
    }

    private async Task Load(int index, bool play, double? resumeOverride = null)
    {
        if (!ready || loading || index < 0 || index >= files.Count || view.CoreWebView2 is null || IsDisposed) return;
        if (!loading) Remember();
        captionWork?.Cancel();
        int version = ++loadVersion;
        loading = true;
        requestedPlay = play; enhancedVerified = false;
        current = index;
        playlist.SelectedIndex = index;
        string path = files[index];
        now.Text=Path.GetFileName(path)+", loading";
        double resume = resumeOverride ?? (saved.TryGetValue(path, out var s) ? s.Position : 0);
        try
        {
        string url = new Uri(path).AbsoluteUri;
        cues = ReadSubtitles(path);
        lastCue = ""; lastCueIndex = -1; caption.Clear();
        position = duration = 0;
        paused = true;
        appliedVolume = -1;
        if (enhanced && mediaSource is null) { enhanced = false; Say("Enhanced engine unavailable. Using original playback."); }
        if (enhanced != enhancedPage)
        {
            string pageUrl = enhanced ? PlayerMediaSource.PageUrl : directPage;
            view.CoreWebView2.Navigate(pageUrl);
            try { await WaitForPage(view.CoreWebView2, pageUrl); }
            catch when (enhanced && version == loadVersion && !IsDisposed)
            {
                enhanced = false;
                Say("Enhanced audio could not start. Using original playback.");
                view.CoreWebView2.Navigate(directPage);
                await WaitForPage(view.CoreWebView2, directPage);
            }
            if (IsDisposed || version != loadVersion) return;
            enhancedPage = enhanced;
        }
        if (enhancedPage && mediaSource is not null) url = mediaSource.Select(path);
        else mediaSource?.Clear();
        loadedUrl = url;
        loadStarted = DateTime.UtcNow;
        await Js($"window.kasa.load({Json.Quote(url)}, {resume.ToString(CultureInfo.InvariantCulture)}, {version})");
        if (IsDisposed || version != loadVersion) return;
        if (enhancedPage)
        {
            graphLevel = volume;
            await Js("m.volume=1; window.kasa.audioReady=false; playerAudio.start(m," + SoundOptions(volume) +
                     ").then(ok=>{if(window.kasa.generation===" + version + ")window.kasa.audioReady=ok;}); true");
        }
        if (IsDisposed || version != loadVersion) return;
        await Js($"m.playbackRate = {Speeds[speedIndex].ToString(CultureInfo.InvariantCulture)}; m.volume = {(enhancedPage ? 1 : volume).ToString(CultureInfo.InvariantCulture)}");
        if (IsDisposed || version != loadVersion) return;
        string where = resume > 2 ? $", from {Speak(resume)} where you stopped" : "";
        string subtitles = cues.Count > 0 ? ", with subtitles" : "";
        Say($"{Path.GetFileName(path)}{subtitles}{where}.");
        if (play) await Js("m.play()");
        }
        catch (Exception)
        {
            if (!IsDisposed && version == loadVersion)
            {
                if ((enhanced || enhancedPage) && !fallbackRunning)
                {
                    enhanced = false; enhancedPage = true; // force original page navigation
                    loading = false;
                    Say("Enhanced audio failed. Returning to original playback.");
                    fallbackRunning=true;
                    try { await Load(index,play,resume); } finally { fallbackRunning=false; }
                }
                else
                {
                    current = -1; paused = true; position = duration = 0;
                    now.Text = "This media could not be opened.";
                    caption.Clear(); UpdateTimeline(); Say(now.Text);
                }
            }
        }
        finally { if (version == loadVersion) loading = false; }
    }

    /// <summary>A .srt or .vtt beside the file with the same name, as cues. Kasa follows them itself, so nothing is
    /// written anywhere.</summary>
    internal static List<(double Start, double End, string Text)> ReadSubtitles(string media)
    {
        string stem = Path.Combine(Path.GetDirectoryName(media)!, Path.GetFileNameWithoutExtension(media));
        foreach (string source in new[] { stem + ".vtt", stem + ".srt" })
        {
            var found = ReadCaptionPath(source);
            if (found.Count > 0) return found;
        }
        return new();
    }

    internal static List<(double Start, double End, string Text)> ReadCaptionPath(string source)
    {
        try
        {
            if (!File.Exists(source) || new FileInfo(source).Length > 4 * 1024 * 1024) return new();
            return ParseCues(File.ReadAllText(source));
        }
        catch (IOException) { return new(); }
        catch (UnauthorizedAccessException) { return new(); }
    }

    internal static List<(double Start, double End, string Text)> ParseCues(string text)
    {
        var result = new List<(double Start, double End, string Text)>();
        var blocks = System.Text.RegularExpressions.Regex.Split(text.Replace("\r\n", "\n").Replace('\r', '\n'), "\\n[ \\t]*\\n");
        foreach (string block in blocks)
        {
            if (result.Count >= 20000) break;
            var lines = block.Split('\n').Where(l => l.Trim().Length > 0).ToList();
            if (lines.Count == 0 || lines[0].TrimStart().StartsWith("NOTE", StringComparison.Ordinal)) continue;
            int timing = lines.FindIndex(l => l.Contains("-->"));
            if (timing < 0) continue;
            var parts = lines[timing].Split(new[] { "-->" }, StringSplitOptions.None);
            if (parts.Length != 2) continue;
            double? a = CueTime(parts[0]), b = CueTime(parts[1].Trim().Split(' ')[0]);
            string words = System.Net.WebUtility.HtmlDecode(System.Text.RegularExpressions.Regex.Replace(
                string.Join(" ", lines.Skip(timing + 1)).Trim(), "<[^>]+>", ""));
            if (a is not null && b is not null && b > a && words.Length > 0)
                result.Add((a.Value, b.Value, words.Length > 2000 ? words.Substring(0, 2000) : words));
        }
        return result.OrderBy(c => c.Start).ThenBy(c => c.End).ToList();
    }

    internal static int CueIndexAt(List<(double Start, double End, string Text)> cues, double seconds) =>
        cues.FindIndex(c => c.Start <= seconds && seconds < c.End);

    internal static string CueAt(List<(double Start, double End, string Text)> cues, double seconds) =>
        string.Join(" ", cues.Where(c => c.Start <= seconds && seconds < c.End).Select(c => c.Text).Distinct());

    private static double? CueTime(string text)
    {
        var parts = text.Trim().Replace(',', '.').Split(':');
        if (parts.Length < 2 || parts.Length > 3) return null;
        double total = 0;
        foreach (string p in parts)
        {
            if (!double.TryParse(p, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out double n) ||
                double.IsNaN(n) || double.IsInfinity(n) || n < 0) return null;
            total = total * 60 + n;
        }
        return total <= 7 * 24 * 3600 ? total : null;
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
        if (!ready || current < 0 || polling || loading || IsDisposed) return;
        polling = true;
        int version = loadVersion;
        try
        {
        string raw = await Js("window.kasa ? window.kasa.state() : 'no page: ' + location.href");
        if (IsDisposed || version != loadVersion || current < 0 || current >= files.Count) return;
        Diagnostic = raw;
        var s = Json.Object(Json.Parse(Json.StrOrNull(Json.Parse(raw)) ?? "{}"));
        if (s is null || s["generation"] is not double generation || generation != version) return;
        position = s["t"] is double t ? t : 0;
        duration = s["d"] is double d ? d : 0;
        paused = Json.Bool(s["p"]);
        if (enhancedPage && ((s["err"] is double enhancedError && enhancedError > 0) ||
                (DateTime.UtcNow - loadStarted > TimeSpan.FromSeconds(8) && (duration <= 0 || !Json.Bool(s["audioReady"])))))
        {
            await FallbackAudio(); return;
        }
        if (s["err"] is double err && err > 0)
        {
            Say($"{Path.GetFileName(files[current])} could not be played. Convert it to MP4 or MP3 with Convert media.");
            current = -1; paused=true; now.Text="This media could not be played."; caption.Clear(); UpdateTimeline();
            return;
        }
        if (enhancedPage)
        {
            enhancedVerified = Json.Bool(s["audioReady"]) && duration > 0;
            if (!string.Equals(Json.StrOrNull(s["src"]), loadedUrl, StringComparison.Ordinal)) return;
        }
        else if (!Uri.TryCreate(Json.StrOrNull(s["src"]), UriKind.Absolute, out var source) || !source.IsFile ||
            !string.Equals(source.LocalPath, Path.GetFullPath(files[current]), StringComparison.OrdinalIgnoreCase)) return;
        string state = paused ? "paused" : "playing";
        string speed = speedIndex == 2 ? "" : $", speed {Speeds[speedIndex]:0.##}";
        string title=$"{Path.GetFileName(files[current])}, {state}{speed}";
        if(now.Text!=title) now.Text=title; // no caret/value churn once per clock tick
        UpdateTimeline();
        double effectiveVolume = duck.Checked && DateTime.Now < duckUntil ? volume * 0.3 : volume;
        if (Math.Abs(effectiveVolume - appliedVolume) > 0.001)
        {
            await SetOutput(effectiveVolume);
            if (version == loadVersion) appliedVolume = effectiveVolume;
        }
        if (IsDisposed || version != loadVersion || current < 0 || current >= files.Count) return;
        string cue = CueAt(cues, position);
        int cueIndex = CueIndexAt(cues, position);
        if (caption.Text != cue) caption.Text = cue;
        if (!paused && readSubtitles.Checked && cue.Length > 0 && (cue != lastCue || cueIndex != lastCueIndex))
        {
            if (duck.Checked) duckUntil = DateTime.Now.AddSeconds(Math.Min(5, Math.Max(1.5, cue.Length / 16.0)));
            Say(cue);
        }
        if (!paused) { lastCue = cue; lastCueIndex = cueIndex; }
        if (Json.Bool(s["e"])) await Next(auto: true);
        }
        catch (Exception) { /* a stale WebView result during shutdown is not a playback command */ }
        finally { polling = false; }
    }

    private async Task Next(bool auto = false, int step = 1)
    {
        if (files.Count == 0) return;
        if (auto && current >= 0 && current < files.Count && saved.TryGetValue(files[current], out var s)) saved[files[current]] = (0, s.Marks);
        int next;
        if (auto && repeat.Checked && files.Count == 1) next = current;
        else if (shuffle.Checked && files.Count > 1) { do next = random.Next(files.Count); while (next == current); }
        else next = current + step;
        if (next >= files.Count) { if (!repeat.Checked) { Remember(); Say("End of the playlist."); current = -1; paused=true; now.Text="End of the playlist."; caption.Clear(); UpdateTimeline(); return; } next = 0; }
        if (next < 0) next = repeat.Checked ? files.Count - 1 : 0;
        if (auto && saved.ContainsKey(files[next])) saved[files[next]] = (0, saved[files[next]].Marks);
        await Load(next, true);
    }

    private void PlayPause()
    {
        if (current < 0) { if (playlist.SelectedIndex >= 0) _ = Load(playlist.SelectedIndex, true); return; }
        _ = TogglePlayback();
    }

    private async Task TogglePlayback()
    {
        int version=loadVersion;
        try
        {
            string state = await Js("if(m.paused){m.play().catch(()=>{}); true}else{m.pause(); false}");
            if(IsDisposed || version!=loadVersion) return;
            if(state=="false") { paused=true; requestedPlay=false; Say($"Paused at {Speak(position)}."); }
            else if(state=="true") { requestedPlay=true; Say("Play requested."); }
        }
        catch(Exception) { if(!IsDisposed && version==loadVersion) Say("Playback command not confirmed."); }
    }

    private void Stop()
    {
        if (current < 0) return;
        _ = Js("m.pause(); m.currentTime = 0");
        position = 0; paused=true; requestedPlay=false; UpdateTimeline();
        Remember();
        Say("Stopped.");
    }

    private void Seek(double by)
    {
        if (current < 0) return;
        double to = Math.Max(0, Math.Min(duration > 0 ? duration - 0.5 : position + by, position + by));
        _ = Js($"m.currentTime = {to.ToString("0.###", CultureInfo.InvariantCulture)}");
        position = to;
        lastCue = ""; lastCueIndex = -1;
        Say(MediaConverter.Clock(to));
    }

    private void Speed(int step)
    {
        speedIndex = Math.Max(0, Math.Min(Speeds.Length - 1, speedIndex + step));
        _ = Js($"m.playbackRate = {Speeds[speedIndex].ToString(CultureInfo.InvariantCulture)}");
        Say(speedIndex == 2 ? "Normal speed." : $"Speed {Speeds[speedIndex]:0.##}.");
    }

    private void UpdateTimeline()
    {
        string label=$"{MediaConverter.Clock(current<0?0:position)} / {MediaConverter.Clock(current<0?0:duration)} · Volume {(int)Math.Round(volume*100)}%";
        if(timeline.Text!=label)timeline.Text=label;
    }

    private void Volume(double step)
    {
        volume = Math.Round(Math.Max(0, Math.Min(1, volume + step)), 2);
        appliedVolume = -1;
        _ = SetOutput(duck.Checked && DateTime.Now < duckUntil ? volume * 0.3 : volume);
        UpdateTimeline();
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
        if (cues.Count == 0) { Say("No captions loaded. Use Load caption or description file, Read embedded captions, or Generate speech captions."); return; }
        var lines = cues.Select(c => $"{MediaConverter.Clock(c.Start)}, {c.Text}").ToList();
        int near = Math.Max(0, cues.FindLastIndex(c => c.Start <= position));
        int? pick = Choose("Transcript: Enter plays from that line.", "Transcript", lines, null, near);
        if (pick is { } i) { Seek(cues[i].Start - position); _ = Js("m.play()"); }
    }

    private void ShowHelp()
    {
        MessageBox.Show(this, "Space plays or pauses. Left and Right seek five seconds; Control Left and Right seek thirty. " +
            "Control Up or Down changes volume. Brackets change speed. T reports time. Control G goes to a time. " +
            "Control B adds a bookmark; Control Shift B lists bookmarks. N and P change tracks. R repeats, H shuffles. " +
            "S toggles spoken captions. Control Shift C loads an SRT or VTT caption or audio-description file. " +
            "Control Shift S extracts the first embedded text subtitle track. Control T reviews or seeks through captions. " +
            "Generate speech captions uses installed Windows speech recognition locally; it does not describe visual scenes. " +
            "Save current video frame creates a local PNG you can describe with Kasa from File Explorer. " +
            "Alt or F10 opens the native application menus. Arrow keys explore menus and Escape dismisses a menu. " +
            "F6 and Shift F6 move among now playing, playlist, caption and transport; Tab explores controls. " +
            "Control Shift E opens sound settings: original or enhanced stereo, equalizer, balance and mono. " +
            "Control Shift M opens the converter. Tab moves between controls, Escape closes.", "Kasa Player keyboard help");
    }

    private Task<string> SetOutput(double level)
    {
        graphLevel = level;
        return enhancedPage ? Js("window.playerAudio && playerAudio.apply(" + SoundOptions(level) + ")")
                            : Js("m.volume = " + level.ToString(CultureInfo.InvariantCulture));
    }

    private async Task FallbackAudio()
    {
        if (fallbackRunning || current < 0) return;
        fallbackRunning = true;
        int index = current;
        bool play = duration > 0 ? !paused : requestedPlay;
        double resume = duration > 0 ? position : (saved.TryGetValue(files[index], out var state) ? state.Position : 0);
        enhanced = false;
        Say("Enhanced audio is unavailable for this file. Returning to original playback.");
        try { await Load(index, play, resume); }
        finally { fallbackRunning = false; }
    }

    private async Task ShowSoundSettings()
    {
        if (loading || !ready) { Say("Wait for the media player to finish starting."); return; }
        if (mediaSource is null) { Say("Enhanced sound is unavailable. Original playback is active."); return; }
        using var dialog = new Form { Text = "Kasa Player sound settings", ClientSize = new Size(460,405),
            StartPosition = FormStartPosition.CenterParent, FormBorderStyle = FormBorderStyle.FixedDialog,
            MinimizeBox = false, MaximizeBox = false };
        var panel = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, AutoScroll = true, Padding = new Padding(10) };
        panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 55));
        panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 45));
        var enabled = new CheckBox { Text = "Enhanced stereo processing", Checked = enhanced, AutoSize = true };
        panel.Controls.Add(enabled); panel.SetColumnSpan(enabled,2);
        NumericUpDown Knob(string label, int value, int lo, int hi)
        {
            var box = new NumericUpDown { Minimum=lo, Maximum=hi, Value=value, AccessibleName=label, Width=100 };
            panel.Controls.Add(new Label { Text=label, AutoSize=true }); panel.Controls.Add(box); return box;
        }
        var low=Knob("Bass, decibels",bass,-6,6); var middle=Knob("Midrange, decibels",mid,-6,6);
        var high=Knob("Treble, decibels",treble,-6,6); var pan=Knob("Balance: left minus, right plus",balance,-100,100);
        var monoBox=new CheckBox { Text="Mono, both channels", Checked=mono, AutoSize=true };
        panel.Controls.Add(monoBox); panel.SetColumnSpan(monoBox,2);
        var presets=new ComboBox { DropDownStyle=ComboBoxStyle.DropDownList, AccessibleName="Equalizer preset", Width=155 };
        presets.Items.AddRange(new object[] {"Custom", "Flat", "Music", "Speech", "Bass"});
        presets.SelectedIndex=0;
        panel.Controls.Add(new Label { Text="Preset", AutoSize=true }); panel.Controls.Add(presets);
        presets.SelectedIndexChanged += (_,_) =>
        {
            switch(presets.SelectedIndex)
            {
                case 1: low.Value=middle.Value=high.Value=0; break;
                case 2: low.Value=2; middle.Value=-1; high.Value=2; break;
                case 3: low.Value=-3; middle.Value=3; high.Value=1; break;
                case 4: low.Value=4; middle.Value=0; high.Value=-1; break;
            }
        };
        var note=new Label { Text="Original playback is unprocessed. Enhanced mode preserves stereo and reserves headroom; it may sound quieter. Default Windows output device.", AutoSize=true, MaximumSize=new Size(410,0) };
        panel.Controls.Add(note); panel.SetColumnSpan(note,2);
        var ok=new Button {Text="Apply",DialogResult=DialogResult.OK,AutoSize=true};
        var cancel=new Button {Text="Cancel",DialogResult=DialogResult.Cancel,AutoSize=true};
        panel.Controls.Add(ok); panel.Controls.Add(cancel); dialog.AcceptButton=ok; dialog.CancelButton=cancel;
        dialog.Controls.Add(panel);
        if(dialog.ShowDialog(this)!=DialogResult.OK || IsDisposed) return;
        bool modeChanged=enhanced!=enabled.Checked;
        enhanced=enabled.Checked; bass=(int)low.Value; mid=(int)middle.Value; treble=(int)high.Value;
        balance=(int)pan.Value; mono=monoBox.Checked;
        if(modeChanged && current>=0) { await Load(current,!paused); }
        else if(enhancedPage) await SetOutput(graphLevel);
        if(!IsDisposed)
            Say(enhanced ? $"Enhanced audio selected. Bass {bass}, midrange {mid}, treble {treble} decibels. Balance {balance}. {(mono?"Mono":"Stereo")}." :
                          "Original audio selected. Equalizer and balance are bypassed.");
    }

    internal bool EnhancedVerified => enhancedPage && enhancedVerified;
    internal async Task EnableEnhancedForTest()
    {
        enhanced=true;
        if(current>=0) await Load(current,true,0);
    }

    internal async Task<bool> StereoSignalSelfTest()
    {
        for(int i=0;i<30;i++)
        {
            var values=Json.Array(Json.Parse(await Js("playerAudio.signal()")));
            if(values is {Count:2} && values[0] is double l && values[1] is double r && l>.01 && r>.003 && l>2*r)
                return true;
            await Task.Delay(100);
        }
        return false;
    }

    internal async Task<bool> AudioGraphSelfTest()
    {
        if (view.CoreWebView2 is null || !ready) return false;
        await Js("window.audioTestResult=null; " + AudioScript() +
                  "; playerAudio.selfTest().then(ok=>window.audioTestResult=ok,()=>window.audioTestResult=false); true");
        for(int i=0;i<100;i++)
        {
            string result=await Js("window.audioTestResult");
            if(result=="true") return true;
            if(result=="false") return false;
            await Task.Delay(50);
        }
        return false;
    }

    private void ShowConverter()
    {
        if (converter is { IsDisposed: false }) { converter.Activate(); return; }
        int index = playlist.SelectedIndex >= 0 ? playlist.SelectedIndex : current;
        converter = new ConvertWindow(index >= 0 && index < files.Count ? new[] { files[index] } : null, lifetime.Token);
        converter.Show(this);
    }

    private void LoadCaptionFile()
    {
        if (current < 0) { Say("Open a media file first."); return; }
        using var open = new OpenFileDialog { Title = "Load captions or audio descriptions", Filter = "Caption files|*.srt;*.vtt" };
        if (open.ShowDialog(this) != DialogResult.OK) return;
        var loaded = ReadCaptionPath(open.FileName);
        if (loaded.Count == 0) { Say("No valid timed captions found."); return; }
        SetCaptions(loaded, "Caption or description file loaded.");
    }

    private void SetCaptions(List<(double Start, double End, string Text)> loaded, string message)
    {
        cues = loaded;
        lastCue = ""; lastCueIndex = -1;
        caption.Text = CueAt(cues, position);
        readSubtitles.Checked = true;
        Say(message + " " + cues.Count + " timed cues. Spoken captions enabled.");
    }

    private async Task SaveVideoFrame()
    {
        if (current < 0 || !ready || view.CoreWebView2 is not { } core) { Say("Open a video first."); return; }
        int version = loadVersion;
        try
        {
            if (await Js("m.videoWidth > 0 && m.videoHeight > 0 && m.readyState >= 2") != "true")
            { Say("No video frame is ready."); return; }
            if (version != loadVersion || IsDisposed) return;
            await Js("m.pause()");
            if (version != loadVersion || IsDisposed) return;
            paused = true;
            using var save = new SaveFileDialog { Title = "Save current video frame", Filter = "PNG image|*.png",
                DefaultExt = "png", FileName = "Kasa video frame.png" };
            if (save.ShowDialog(this) != DialogResult.OK || version != loadVersion) return;
            bool created = false;
            try
            {
                using (var output = new FileStream(save.FileName, FileMode.CreateNew, FileAccess.Write))
                {
                    created = true;
                    await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, output);
                    if (output.Length == 0 || version != loadVersion) throw new IOException("Frame was not available.");
                }
            }
            catch
            {
                if (created) try { File.Delete(save.FileName); } catch (IOException) {} catch (UnauthorizedAccessException) {}
                throw;
            }
            if (!IsDisposed) MessageBox.Show(this, "Video paused; frame saved locally. Select the saved PNG in File Explorer " +
                "and use Kasa modifier plus Alt plus Shift plus F to describe it. Kasa may use the picture service configured in your settings.",
                "Kasa Player");
        }
        catch (Exception) { if (!IsDisposed) Say("The video frame could not be saved. Choose a new file name."); }
    }

    private void SaveCaptions()
    {
        if (cues.Count == 0) { Say("No captions to save."); return; }
        using var save = new SaveFileDialog { Title = "Save a new SRT caption file", Filter = "SRT captions|*.srt", DefaultExt = "srt",
            FileName = current >= 0 ? Path.GetFileNameWithoutExtension(files[current]) + " (captions).srt" : "captions.srt" };
        if (save.ShowDialog(this) != DialogResult.OK) return;
        try
        {
            using var stream = new FileStream(save.FileName, FileMode.CreateNew, FileAccess.Write);
            using var writer = new StreamWriter(stream, new UTF8Encoding(false));
            writer.Write(CaptionRecognition.FormatSrt(cues));
            Say("Captions saved.");
        }
        catch (IOException) { Say("Could not save. Choose a new file name; existing files are not replaced."); }
        catch (UnauthorizedAccessException) { Say("Windows did not allow saving here."); }
    }

    private async Task ReadOrGenerateCaptions(bool generate)
    {
        if (captionWork is not null) { Say("A caption task is running. Use Cancel caption task first."); return; }
        if (current < 0 || current >= files.Count) { Say("Open a media file first."); return; }
        string path = files[current];
        int version = loadVersion;
        string? recognizer = null;
        if (generate)
        {
            try
            {
                var options = CaptionRecognition.Recognizers();
                if (options.Count == 0) { Say("No local Windows speech recognizer is installed. Add a speech language in Windows Settings, or load a caption file."); return; }
                int? choice = Choose("Choose a local speech recognizer. Generated captions may contain errors.", "Speech recognition language",
                    options.Select(x => x.Label).ToList(), null);
                if (choice is null || choice < 0 || choice >= options.Count) return;
                recognizer = options[choice.Value].Id;
            }
            catch (Exception) { Say("Windows speech recognition is unavailable. Load a caption file instead."); return; }
        }
        using var work = CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token);
        captionWork = work;
        string? temporary = null;
        try
        {
            bool AskTools(string question) => MessageBox.Show(this, question, "Kasa Player", MessageBoxButtons.YesNo,
                MessageBoxIcon.Question) == DialogResult.Yes;
            if (!await MediaTools.EnsureAsync(AskTools, message => { if (!IsDisposed) Say(message); }, work.Token)) return;
            var probe = await MediaConverter.ProbeAsync(path, work.Token);
            if (generate && (!probe.HasAudio || probe.Seconds <= 0 || probe.Seconds > 7200))
            { Say("Speech caption generation needs audio with a known duration of at most two hours."); return; }
            if (!generate && !probe.HasSubtitles) { Say("No embedded subtitle track was found."); return; }
            temporary = Compat.CreateTempDirectory("kasa-caption-");
            List<(double Start, double End, string Text)> loaded;
            if (generate)
            {
                Say("Preparing audio for local speech recognition. Use Cancel caption task to stop.");
                string wav = Path.Combine(temporary, "speech.wav");
                await MediaConverter.RunAsync(new[] { "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
                    "-protocol_whitelist", "file", "-i", path, "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
                    "-c:a", "pcm_s16le", "-progress", "pipe:1", "-nostats", wav }, wav, probe.Seconds, _ => {}, work.Token);
                if (!IsDisposed) Say("Recognizing speech locally. Captions are approximate, not visual descriptions.");
                loaded = await CaptionRecognition.Recognize(wav, recognizer!, work.Token);
            }
            else
            {
                string output = Path.Combine(temporary, "embedded.srt");
                var (args, error) = MediaConverter.Arguments(MediaConverter.Kind.Subtitles, path, output, new MediaConverter.Options());
                if (args is null) throw new IOException(error);
                await MediaConverter.RunAsync(args, output, probe.Seconds, _ => {}, work.Token);
                loaded = ReadCaptionPath(output);
            }
            if (IsDisposed || version != loadVersion || work.IsCancellationRequested) return;
            if (loaded.Count == 0) { Say("No usable text captions were found."); return; }
            SetCaptions(loaded, generate ? "Approximate speech captions generated locally." : "Embedded text captions loaded.");
        }
        catch (OperationCanceledException) { if (!IsDisposed) Say("Caption task cancelled."); }
        catch (Exception) { if (!IsDisposed) Say(generate ? "Speech recognition failed. Try a different installed language or load captions." :
            "Could not extract text captions. This video may use image-based subtitles."); }
        finally
        {
            captionWork = null;
            if (temporary is not null) try { Directory.Delete(temporary, true); } catch (IOException) {} catch (UnauthorizedAccessException) {}
        }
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
        Control focused = this;
        while (focused.Controls.Cast<Control>().FirstOrDefault(c => c.ContainsFocus) is { } child) focused = child;
        if(menuActive || menu.Items.OfType<ToolStripMenuItem>().Any(x=>x.DropDown.Visible))
            return base.ProcessCmdKey(ref message,key);
        if(key==Keys.F10)return KasaChrome.OpenFirst(menu);
        if (focused is TextBox { ReadOnly: false }) return base.ProcessCmdKey(ref message, key);
        if (duck.Checked && current >= 0) duckUntil = DateTime.Now.AddSeconds(1.5);
        switch (key)
        {
            case Keys.Space when focused is not Button and not CheckBox: PlayPause(); return true;
            case Keys.Left when focused is not TextBox and not Button: Seek(-5); return true;
            case Keys.Right when focused is not TextBox and not Button: Seek(5); return true;
            case Keys.Control | Keys.Left: Seek(-30); return true;
            case Keys.Control | Keys.Right: Seek(30); return true;
            case Keys.Control | Keys.Up: Volume(0.1); return true;
            case Keys.Control | Keys.Down: Volume(-0.1); return true;
            case Keys.OemOpenBrackets: Speed(-1); return true;
            case Keys.OemCloseBrackets: Speed(1); return true;
            case Keys.Control | Keys.O: AddFiles(); return true;
            case Keys.F6: FocusRegion(1); return true;
            case Keys.Shift | Keys.F6: FocusRegion(-1); return true;
            case Keys.Control | Keys.G: GoToTime(); return true;
            case Keys.Control | Keys.B: AddBookmark(); return true;
            case Keys.Control | Keys.Shift | Keys.B: ShowBookmarks(); return true;
            case Keys.Control | Keys.T: ShowTranscript(); return true;
            case Keys.Control | Keys.Shift | Keys.C: LoadCaptionFile(); return true;
            case Keys.Control | Keys.Shift | Keys.S: _ = ReadOrGenerateCaptions(false); return true;
            case Keys.Control | Keys.Shift | Keys.M: ShowConverter(); return true;
            case Keys.Control | Keys.Shift | Keys.E: _ = ShowSoundSettings(); return true;
            case Keys.F1: ShowHelp(); return true;
            case Keys.T: ReportTime(); return true;
            case Keys.N: _ = Next(); return true;
            case Keys.P: _ = Next(step: -1); return true;
            case Keys.R: repeat.Checked = !repeat.Checked; Say(repeat.Checked ? "Repeat on." : "Repeat off."); return true;
            case Keys.H: shuffle.Checked = !shuffle.Checked; Say(shuffle.Checked ? "Shuffle on." : "Shuffle off."); return true;
            case Keys.S: readSubtitles.Checked = !readSubtitles.Checked; lastCue = ""; lastCueIndex = -1; Say(readSubtitles.Checked ? "Subtitles read aloud." : "Subtitles silent."); return true;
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
