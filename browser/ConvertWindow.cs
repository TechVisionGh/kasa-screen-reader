using System.Windows.Forms.Automation;
using Kind = MediaConverter.Kind;

/// <summary>
/// The conversion centre (Ctrl+Shift+M in Kasa Browser): pick files, pick a conversion, fill in only the fields
/// that conversion needs (the others are hidden, so Tab never stops on them), hear the estimated size, then
/// convert. Files are done one after another in the background; progress is said every quarter and at the end,
/// and each result is kept as a line you can read again. A failure is said in words and never stops Kasa.
/// </summary>
internal sealed class ConvertWindow : Form
{
    private readonly ListBox files = new() { AccessibleName = "Files to convert", IntegralHeight = false, HorizontalScrollbar = true };
    private readonly ComboBox kind = Combo("Conversion", MediaConverter.Kinds.Select(k => k.Label));
    private readonly ComboBox quality = Combo("Quality", MediaConverter.Qualities);
    private readonly TextBox start = new() { AccessibleName = "Start time, like 1:30" };
    private readonly TextBox end = new() { AccessibleName = "End time, like 2:45" };
    private readonly ComboBox channel = Combo("Channel", MediaConverter.Channels);
    private readonly ComboBox rate = Combo("Sample rate", MediaConverter.SampleRates.Select(r => $"{r} hertz"));
    private readonly TextBox title = new() { AccessibleName = "Title" };
    private readonly TextBox artist = new() { AccessibleName = "Artist" };
    private readonly TextBox album = new() { AccessibleName = "Album" };
    private readonly ComboBox saveIn = Combo("Save the new files", ["Beside each original file", "In a folder I choose"]);
    private readonly TextBox estimate = new() { AccessibleName = "Estimated size", ReadOnly = true };
    private readonly ListBox results = new() { AccessibleName = "Results", IntegralHeight = false, HorizontalScrollbar = true };
    private readonly Button convert = new() { Text = "&Convert", AutoSize = true };
    private readonly Button stopButton = new() { Text = "S&top", AutoSize = true, Enabled = false };
    private readonly FlowLayoutPanel fields = new()
    {
        FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoScroll = true,
    };
    private readonly Dictionary<Control, Label> captions = new();
    private readonly Dictionary<string, MediaConverter.Probe> probes = new(StringComparer.OrdinalIgnoreCase);
    private readonly CancellationToken closing;
    private CancellationTokenSource? work;
    private string folder = "";

    internal ConvertWindow(IEnumerable<string>? initial, CancellationToken closing)
    {
        this.closing = closing;
        Text = "Kasa media converter";
        ClientSize = new Size(720, 620);
        StartPosition = FormStartPosition.CenterParent;
        rate.SelectedIndex = Array.IndexOf(MediaConverter.SampleRates, 44100);
        quality.SelectedIndex = 1;
        fields.Dock = DockStyle.Fill;
        Controls.Add(fields);
        AddField("&Files to convert:", files, 120);
        var fileButtons = new FlowLayoutPanel { AutoSize = true };
        fileButtons.Controls.Add(Button("&Add files...", AddFiles));
        fileButtons.Controls.Add(Button("&Remove file", RemoveFile));
        fields.Controls.Add(fileButtons);
        AddField("Con&version:", kind);
        AddField("&Quality:", quality);
        AddField("&Start time (empty: from the beginning):", start);
        AddField("&End time (empty: to the end):", end);
        AddField("C&hannel:", channel);
        AddField("Sample rate:", rate);
        AddField("Title:", title);
        AddField("Artist:", artist);
        AddField("Album:", album);
        AddField("Save the new files:", saveIn);
        AddField("Estimated size:", estimate);
        var actions = new FlowLayoutPanel { AutoSize = true };
        actions.Controls.Add(convert);
        actions.Controls.Add(stopButton);
        var close = Button("Close", Close);
        actions.Controls.Add(close);
        fields.Controls.Add(actions);
        AddField("Res&ults:", results, 110);
        CancelButton = close;
        convert.Click += async (_, _) => await ConvertAll();
        stopButton.Click += (_, _) => work?.Cancel();
        kind.SelectedIndexChanged += (_, _) => { ShowFields(); UpdateEstimate(); };
        foreach (var c in new Control[] { quality, start, end, channel, rate })
            c.TextChanged += (_, _) => UpdateEstimate();
        quality.SelectedIndexChanged += (_, _) => UpdateEstimate();
        saveIn.SelectedIndexChanged += (_, _) => ChooseFolder();
        files.KeyDown += (_, e) => { if (e.KeyCode == Keys.Delete) { RemoveFile(); e.Handled = true; } };
        FormClosing += (_, e) =>
        {
            if (work is null) return;
            work.Cancel();  // the half-made file is removed
        };
        foreach (string path in initial ?? []) AddPath(path);
        kind.SelectedIndex = 0;
        ShowFields();
        Shown += async (_, _) =>
        {
            if (files.Items.Count == 0) files.Focus(); else kind.Focus();
            await ProbeAll();
        };
    }

    private static ComboBox Combo(string name, IEnumerable<string> items)
    {
        var c = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, AccessibleName = name, Width = 520 };
        foreach (var item in items) c.Items.Add(item);
        if (c.Items.Count > 0) c.SelectedIndex = 0;
        return c;
    }

    private static Button Button(string text, Action action)
    {
        var b = new Button { Text = text, AutoSize = true };
        b.Click += (_, _) => action();
        return b;
    }

    private void AddField(string label, Control control, int height = 0)
    {
        var caption = new Label { Text = label, AutoSize = true, Margin = new Padding(3, 8, 3, 0) };
        control.Width = 680;
        if (height > 0) control.Height = height;
        fields.Controls.Add(caption);
        fields.Controls.Add(control);
        captions[control] = caption;
    }

    private void Show(Control control, bool visible)
    {
        control.Visible = visible;
        captions[control].Visible = visible;
    }

    private Kind Current => MediaConverter.Kinds[Math.Max(0, kind.SelectedIndex)].Kind;

    private void ShowFields()
    {
        var k = Current;
        Show(quality, k is Kind.ToMp3 or Kind.ToM4a or Kind.CompressAudio or Kind.CompressVideo);
        Show(start, k == Kind.Trim);
        Show(end, k == Kind.Trim);
        Show(channel, k == Kind.Channel);
        Show(rate, k == Kind.SampleRate);
        Show(title, k == Kind.Metadata);
        Show(artist, k == Kind.Metadata);
        Show(album, k == Kind.Metadata);
    }

    private MediaConverter.Options Options() => new()
    {
        Quality = Math.Max(0, quality.SelectedIndex), Start = start.Text, End = end.Text,
        Channel = Math.Max(0, channel.SelectedIndex),
        SampleRate = MediaConverter.SampleRates[Math.Max(0, rate.SelectedIndex)],
        Title = title.Text, Artist = artist.Text, Album = album.Text, OutputFolder = folder,
    };

    private void AddFiles()
    {
        using var open = new OpenFileDialog
        {
            Title = "Add files to convert", Multiselect = true,
            Filter = "Audio and video|*.mp3;*.wav;*.m4a;*.aac;*.flac;*.ogg;*.opus;*.wma;*.mp4;*.mkv;*.webm;*.mov;*.avi;*.m4v;*.wmv|All files|*.*",
        };
        if (open.ShowDialog(this) != DialogResult.OK) return;
        foreach (string path in open.FileNames) AddPath(path);
        Announce(open.FileNames.Length == 1 ? "1 file added." : $"{open.FileNames.Length} files added.");
        _ = ProbeAll();
    }

    /// <summary>From the downloads list while this window is open: add the file and read its length.</summary>
    internal void AddFromOutside(string path)
    {
        AddPath(path);
        Announce($"{Path.GetFileName(path)} added.");
        _ = ProbeAll();
    }

    private void AddPath(string path)
    {
        if (File.Exists(path) && !files.Items.Contains(path)) files.Items.Add(path);
        if (files.SelectedIndex < 0 && files.Items.Count > 0) files.SelectedIndex = 0;
    }

    private void RemoveFile()
    {
        int i = files.SelectedIndex;
        if (i < 0) return;
        files.Items.RemoveAt(i);
        if (files.Items.Count > 0) files.SelectedIndex = Math.Min(i, files.Items.Count - 1);
        UpdateEstimate();
    }

    private void ChooseFolder()
    {
        if (saveIn.SelectedIndex != 1) { folder = ""; return; }
        using var choose = new FolderBrowserDialog { Description = "Where should the new files be saved?" };
        if (choose.ShowDialog(this) == DialogResult.OK) folder = choose.SelectedPath;
        else saveIn.SelectedIndex = 0;
    }

    /// <summary>Reads each file's length once (needs the media tools; nothing is downloaded without asking).</summary>
    private async Task ProbeAll()
    {
        if (!MediaTools.Installed) { estimate.Text = "Shown once the media tools are installed."; return; }
        foreach (string path in files.Items.Cast<string>().ToList())
        {
            if (probes.ContainsKey(path)) continue;
            try { probes[path] = await MediaConverter.ProbeAsync(path, closing); }
            catch (Exception) when (!closing.IsCancellationRequested) { }
        }
        UpdateEstimate();
    }

    private void UpdateEstimate()
    {
        if (files.Items.Count == 0) { estimate.Text = "Add files first."; return; }
        long total = 0;
        double seconds = 0;
        foreach (string path in files.Items)
        {
            if (!probes.TryGetValue(path, out var probe)) { estimate.Text = "Not known yet."; return; }
            long size = 0;
            try { size = new FileInfo(path).Length; } catch (IOException) { }
            var bytes = MediaConverter.EstimateBytes(Current, probe.Seconds, Options(), size);
            if (bytes is null) { estimate.Text = "About the same size as the original."; return; }
            total += bytes.Value;
            seconds += probe.Seconds;
        }
        estimate.Text = $"About {DownloadManager.Size(total)}, {MediaConverter.Clock(seconds)} of media.";
    }

    private void Announce(string text) =>
        results.AccessibilityObject.RaiseAutomationNotification(AutomationNotificationKind.Other,
            AutomationNotificationProcessing.ImportantMostRecent, text);

    private void Result(string line)
    {
        results.Items.Add(line);
        results.SelectedIndex = results.Items.Count - 1;
        Announce(line);
    }

    private async Task ConvertAll()
    {
        if (work is not null) return;
        var paths = files.Items.Cast<string>().ToList();
        if (paths.Count == 0) { Announce("Add files first."); files.Focus(); return; }
        var k = Current;
        var options = Options();
        work = CancellationTokenSource.CreateLinkedTokenSource(closing);
        convert.Enabled = false;
        stopButton.Enabled = true;
        int done = 0;
        try
        {
            bool Ask(string question) => MessageBox.Show(this, question, "Convert media", MessageBoxButtons.YesNo,
                                                          MessageBoxIcon.Question) == DialogResult.Yes;
            if (!await MediaTools.EnsureAsync(Ask, Announce, work.Token))
            {
                Result("The media tools are needed to convert. Nothing was converted.");
                return;
            }
            string videoEncoder = await MediaConverter.VideoEncoderAsync(work.Token);
            foreach (string path in paths)
            {
                string name = Path.GetFileName(path);
                try
                {
                    if (!probes.TryGetValue(path, out var probe))
                        probes[path] = probe = await MediaConverter.ProbeAsync(path, work.Token);
                    if (k == Kind.Subtitles && !probe.HasSubtitles) { Result($"{name}: has no subtitles."); continue; }
                    if ((k is Kind.ExtractAudio or Kind.ToMp3 or Kind.ToWav or Kind.ToM4a or Kind.AudioToVideo) && !probe.HasAudio)
                    { Result($"{name}: has no sound to convert."); continue; }
                    if (k == Kind.CompressVideo && !probe.HasVideo) { Result($"{name}: is not a video. Use Compress audio."); continue; }
                    string output = MediaConverter.OutputPath(k, path, options, probe.AudioCodec);
                    var (args, error) = MediaConverter.Arguments(k, path, output, options, videoEncoder);
                    if (args is null) { Result(error); break; }
                    Announce($"Converting {name}.");
                    int said = 0;
                    await MediaConverter.RunAsync(args, output, probe.Seconds, p =>
                    {
                        if (p >= said + 25 && p < 100)
                        {
                            said = p / 25 * 25;
                            BeginInvoke((Action)(() => Announce($"{name}, {said} percent.")));
                        }
                    }, work.Token);
                    long size = new FileInfo(output).Length;
                    Result($"{name}: done, saved as {Path.GetFileName(output)}, {DownloadManager.Size(size)}.");
                    done++;
                }
                catch (OperationCanceledException) { throw; }
                catch (Exception error)
                {
                    Result($"{name}: not converted, {error.Message}.");
                }
            }
            if (paths.Count > 1) Result($"Finished: {done} of {paths.Count} files converted.");
        }
        catch (OperationCanceledException)
        {
            if (!IsDisposed) Result("Stopped. The unfinished file was removed.");
        }
        finally
        {
            work.Dispose();
            work = null;
            if (!IsDisposed)
            {
                convert.Enabled = true;
                stopButton.Enabled = false;
            }
        }
    }
}
