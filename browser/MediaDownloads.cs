using Microsoft.Web.WebView2.Core;

internal static class MediaDownloads
{
    private const string ReadSources = """
        (() => Array.from(document.querySelectorAll('video, audio')).slice(0, 20).flatMap(media => {
          const result = Array.from(media.querySelectorAll('source[src]')).slice(0, 12).map(source => ({
            Url: source.src, Label: source.getAttribute('label') || source.getAttribute('data-quality') || ''
          }));
          if (media.currentSrc) result.unshift({Url: media.currentSrc, Label: 'Currently playing'});
          return result;
        }))()
        """;

    private static readonly HashSet<string> Extensions = new(StringComparer.OrdinalIgnoreCase)
        { ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".mp4", ".webm", ".ogv", ".mov", ".m4v" };
    private static readonly HttpClient Client = new(new HttpClientHandler { UseCookies = false })
        { Timeout = TimeSpan.FromMinutes(2) };
    private sealed record Source(string Url, string Label);
    private sealed record Option(Uri Address, string Label, string Extension)
    {
        public override string ToString() => $"{Label} ({Extension.TrimStart('.').ToUpperInvariant()}, {Address.Host})";
    }

    /// <summary>Called with the saved file's path, so the downloads list keeps media downloads too.</summary>
    internal static Action<string>? Completed;

    public static async Task SaveAsync(Form owner, CoreWebView2 core, Action<string> status, CancellationToken stop)
    {
        string page = core.Source;
        string? youtube = MediaTools.YoutubeVideo(page);
        if (youtube is not null)
        {
            await SaveYoutube(owner, core, page, youtube, status, stop);
            return;
        }

        var sources = (Json.Array(Json.Parse(await core.ExecuteScriptAsync(ReadSources))) ?? [])
            .Select(item => Json.Object(item)).Where(item => item is not null)
            .Select(item => new Source(Json.Str(item!["Url"]), Json.Str(item["Label"]))).ToArray();
        if (stop.IsCancellationRequested || owner.IsDisposed || core.Source != page) return;
        var options = new List<Option>();
        foreach (var source in sources.Take(100))
        {
            if (!Uri.TryCreate(source.Url, UriKind.Absolute, out var uri) || uri.Scheme is not ("http" or "https")
                || !string.IsNullOrEmpty(uri.UserInfo))
                continue;
            var extension = Path.GetExtension(uri.AbsolutePath);
            if (!Extensions.Contains(extension) || options.Any(existing => existing.Address == uri)) continue;
            var label = string.IsNullOrWhiteSpace(source.Label) ? "Media file" : source.Label;
            options.Add(new Option(uri, label.Substring(0, Math.Min(label.Length, 75)), extension));
        }
        if (options.Count == 0)
        {
            MessageBox.Show(owner, "This page does not expose a direct audio or video file that Kasa can save.",
                "Download media", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        var choice = SelectOption(owner, options);
        if (choice is null || stop.IsCancellationRequested || core.Source != page) return;
        string[] formats = [$"Original ({choice.Extension.TrimStart('.').ToUpperInvariant()})", "MP3 audio", "WAV audio"];
        string? format = SelectOption(owner, formats);
        if (format is null || core.Source != page) return;
        string extensionToSave = format == formats[1] ? ".mp3" : format == formats[2] ? ".wav" : choice.Extension;
        if (format != formats[0] && !await EnsureTools(owner, status, stop)) return;
        if (core.Source != page) return;
        var destination = ChooseFile(owner, extensionToSave);
        if (destination is null || core.Source != page) return;
        await SaveTransaction(owner, destination, status, stop, async (directory, token) =>
        {
            string input = Path.Combine(directory, "original" + choice.Extension);
            using var response = await Client.GetAsync(choice.Address, HttpCompletionOption.ResponseHeadersRead, token);
            response.EnsureSuccessStatusCode();
            var type = response.Content.Headers.ContentType?.MediaType;
            if (type is not null && !type.StartsWith("audio/", StringComparison.OrdinalIgnoreCase)
                && !type.StartsWith("video/", StringComparison.OrdinalIgnoreCase)
                && type != "application/octet-stream")
                throw new InvalidDataException("The server returned a non-media file.");
            using (var download = await response.Content.ReadAsStreamAsync())
            using (var output = new FileStream(input, FileMode.CreateNew, FileAccess.Write, FileShare.None,
                             81920, useAsync: true))
                await download.CopyToAsync(output, 81920, token);
            if (format == formats[0]) return input;
            string converted = Path.Combine(directory, "converted" + extensionToSave);
            status($"Converting to {extensionToSave.Substring(1).ToUpperInvariant()}.");
            await MediaTools.ConvertAudio(input, converted, extensionToSave, token);
            return converted;
        });
    }

    private sealed record YoutubeFormat(string Label, string Extension, int Height)
    {
        public override string ToString() => Label;
    }

    private static async Task SaveYoutube(Form owner, CoreWebView2 core, string page, string youtube,
                                          Action<string> status, CancellationToken stop)
    {
        YoutubeFormat[] options =
        [
            new("MP4 video, up to 1080p", ".mp4", 1080),
            new("MP4 video, up to 720p", ".mp4", 720),
            new("MP4 video, up to 480p", ".mp4", 480),
            new("MP4 video, up to 360p", ".mp4", 360),
            new("MP3 audio", ".mp3", 0),
            new("WAV audio", ".wav", 0),
        ];
        var choice = SelectOption(owner, options);
        if (choice is null || stop.IsCancellationRequested || core.Source != page) return;
        if (!await EnsureTools(owner, status, stop) || core.Source != page) return;
        string? destination = ChooseFile(owner, choice.Extension);
        if (destination is null || core.Source != page) return;
        await SaveTransaction(owner, destination, status, stop,
            (directory, token) => MediaTools.DownloadYoutube(youtube, directory, choice.Height, choice.Extension, token));
    }

    private static async Task<bool> EnsureTools(Form owner, Action<string> status, CancellationToken stop)
    {
        if (MediaTools.Installed) return true;
        try
        {
            bool ready = await MediaTools.EnsureAsync(
                question => MessageBox.Show(owner, question, "Download media tools", MessageBoxButtons.YesNo,
                                            MessageBoxIcon.Question) == DialogResult.Yes,
                message => { if (!owner.IsDisposed) owner.BeginInvoke((Action)(() => status(message))); }, stop);
            if (ready && !owner.IsDisposed)
                MessageBox.Show(owner, "Media tools are ready. Choose where to save the file.", "Download media tools");
            return ready;
        }
        catch (Exception) when (!stop.IsCancellationRequested)
        {
            status("Could not download the media tools. Check your internet connection and try again.");
            MessageBox.Show(owner, "Kasa could not download the media tools. Check your internet connection and try again.",
                            "Download media tools");
            return false;
        }
    }

    private static string? ChooseFile(Form owner, string extension)
    {
        string format = extension.TrimStart('.');
        using var save = new SaveFileDialog
        {
            Title = "Save media file", FileName = "Kasa media" + extension,
            Filter = $"{format.ToUpperInvariant()} media|*{extension}",
            DefaultExt = format, AddExtension = true, OverwritePrompt = true,
        };
        if (save.ShowDialog(owner) != DialogResult.OK) return null;
        if (Path.GetExtension(save.FileName).Equals(extension, StringComparison.OrdinalIgnoreCase)) return save.FileName;
        MessageBox.Show(owner, $"Use the {extension} extension for this format.", "Download media");
        return null;
    }

    private static async Task SaveTransaction(Form owner, string destination, Action<string> status,
        CancellationToken stop, Func<string, CancellationToken, Task<string>> produce)
    {
        string directory = Path.Combine(Path.GetDirectoryName(destination)!, ".kasa-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        using var transfer = CancellationTokenSource.CreateLinkedTokenSource(stop);
        transfer.CancelAfter(TimeSpan.FromMinutes(20));
        try
        {
            status("Downloading media.");
            string output = await produce(directory, transfer.Token);
            transfer.Token.ThrowIfCancellationRequested();
            if (new FileInfo(output).Length == 0) throw new IOException("The file was empty.");
            Compat.MoveOverwrite(output, destination);
            Completed?.Invoke(destination);
            status("Media download completed.");
            MessageBox.Show(owner, "Media download completed.", "Download media");
        }
        finally
        {
            try { Directory.Delete(directory, recursive: true); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    private static T? SelectOption<T>(Form owner, IReadOnlyCollection<T> options) where T : class
    {
        using var dialog = new Form
        {
            Text = "Download media", StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(565, 110), FormBorderStyle = FormBorderStyle.FixedDialog,
            MinimizeBox = false, MaximizeBox = false,
        };
        var choices = new ComboBox
        {
            AccessibleName = "Available media formats and quality", DropDownStyle = ComboBoxStyle.DropDownList,
            TabIndex = 0,
        };
        choices.Items.AddRange(options.Cast<object>().ToArray());
        choices.SelectedIndex = 0;
        choices.SetBounds(12, 12, 540, 28);
        var save = new Button { Text = "&Save", DialogResult = DialogResult.OK, TabIndex = 1 };
        var cancel = new Button { Text = "&Cancel", DialogResult = DialogResult.Cancel, TabIndex = 2 };
        save.SetBounds(380, 65, 80, 28);
        cancel.SetBounds(470, 65, 82, 28);
        dialog.Controls.AddRange([choices, save, cancel]);
        dialog.AcceptButton = save;
        dialog.CancelButton = cancel;
        return dialog.ShowDialog(owner) == DialogResult.OK ? (T?)choices.SelectedItem : null;
    }
}
