using System.Net.Http;
using System.Text.Json;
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

    public static async Task SaveAsync(Form owner, CoreWebView2 core, Action<string> status, CancellationToken stop)
    {
        string page = core.Source;
        var sources = JsonSerializer.Deserialize<Source[]>(await core.ExecuteScriptAsync(ReadSources)) ?? [];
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
            options.Add(new Option(uri, label[..Math.Min(label.Length, 75)], extension));
        }
        if (options.Count == 0)
        {
            MessageBox.Show(owner, "This page does not expose a direct audio or video file that Kasa can save.",
                "Download media", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        var choice = SelectSource(owner, options);
        if (choice is null || stop.IsCancellationRequested || core.Source != page) return;
        using var save = new SaveFileDialog
        {
            Title = "Save media file",
            FileName = "Kasa media" + choice.Extension,
            Filter = $"{choice.Extension.TrimStart('.').ToUpperInvariant()} media|*{choice.Extension}",
            DefaultExt = choice.Extension.TrimStart('.'),
            AddExtension = true,
            OverwritePrompt = true,
        };
        if (save.ShowDialog(owner) != DialogResult.OK) return;
        string temporary = save.FileName + "." + Guid.NewGuid().ToString("N") + ".part";
        status("Downloading media.");
        using var transfer = CancellationTokenSource.CreateLinkedTokenSource(stop);
        transfer.CancelAfter(TimeSpan.FromMinutes(10));
        try
        {
            using var response = await Client.GetAsync(choice.Address, HttpCompletionOption.ResponseHeadersRead, transfer.Token);
            response.EnsureSuccessStatusCode();
            var type = response.Content.Headers.ContentType?.MediaType;
            if (type is not null && !type.StartsWith("audio/", StringComparison.OrdinalIgnoreCase)
                && !type.StartsWith("video/", StringComparison.OrdinalIgnoreCase)
                && type != "application/octet-stream")
                throw new InvalidDataException("The server returned a non-media file.");
            await using (var output = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None,
                             81920, useAsync: true))
                await response.Content.CopyToAsync(output, transfer.Token);
            File.Move(temporary, save.FileName, overwrite: true);
            status("Media download completed.");
            MessageBox.Show(owner, "Media download completed.", "Download media");
        }
        finally
        {
            if (File.Exists(temporary)) File.Delete(temporary);
        }
    }

    private static Option? SelectSource(Form owner, List<Option> options)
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
        return dialog.ShowDialog(owner) == DialogResult.OK ? (Option?)choices.SelectedItem : null;
    }
}
