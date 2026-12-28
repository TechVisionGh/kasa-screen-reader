using System.Net;
using System.Text;
using System.Text.RegularExpressions;

internal sealed class BrowserBookmarks
{
    internal sealed record Entry(string Title, string Url);
    private const int Limit = 500;
    private readonly string path;
    private readonly string lockPath;
    internal BrowserBookmarks(string data)
    {
        path = Path.Combine(data, "bookmarks.json");
        lockPath = Path.Combine(data, "bookmarks.lock");
    }

    internal static string? SafeUrl(string? input, bool keepQuery)
    {
        if (input is null || input.Length > 4096 || !Uri.TryCreate(input, UriKind.Absolute, out var uri)
            || uri.Scheme is not ("http" or "https") || !string.IsNullOrEmpty(uri.UserInfo)
            || string.IsNullOrWhiteSpace(uri.Host) || uri.Host.Equals(BrowserWindow.DocumentsHost, StringComparison.OrdinalIgnoreCase))
            return null;
        return keepQuery ? uri.AbsoluteUri : new UriBuilder(uri) { Query = "", Fragment = "" }.Uri.AbsoluteUri;
    }

    internal static string CleanTitle(string? title, string url)
    {
        string clean = new string((title ?? "").Where(c => !char.IsControl(c)).Take(200).ToArray()).Trim();
        return clean.Length == 0 ? new Uri(url).Host : clean;
    }

    private FileStream Acquire()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        return new FileStream(lockPath, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
    }

    private List<Entry> ReadUnlocked()
    {
        if (!File.Exists(path)) return new List<Entry>();
        if (new FileInfo(path).Length > 5000000) throw new InvalidDataException("The bookmark file is too large.");
        var data = Json.Array(Json.Parse(File.ReadAllText(path))) ?? throw new InvalidDataException("Invalid bookmarks.");
        var items = new List<Entry>();
        if (data.Count > Limit) throw new InvalidDataException("Too many bookmarks.");
        foreach (var item in data)
        {
            var obj = Json.Object(item) ?? throw new InvalidDataException("Invalid bookmark.");
            var url = SafeUrl(Json.Str(obj["Url"]), true) ?? throw new InvalidDataException("Invalid bookmark address.");
            items.Add(new(CleanTitle(Json.Str(obj["Title"]), url), url));
        }
        return items;
    }

    internal Entry[] Read()
    {
        using var guard = Acquire();
        return ReadUnlocked().ToArray();
    }

    private void WriteUnlocked(List<Entry> entries)
    {
        string temp = path + ".tmp";
        try
        {
            File.WriteAllText(temp, Json.Write(entries.Select(e => Json.Obj(("Title", e.Title), ("Url", e.Url))).ToList()));
            Compat.MoveOverwrite(temp, path);
        }
        finally { try { File.Delete(temp); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }

    internal int Add(IEnumerable<Entry> additions)
    {
        using var guard = Acquire();
        var entries = ReadUnlocked();
        var urls = new HashSet<string>(entries.Select(e => e.Url), StringComparer.Ordinal);
        int count = 0;
        foreach (var entry in additions)
        {
            if (entries.Count >= Limit) break;
            if (SafeUrl(entry.Url, true) is not { } url || !urls.Add(url)) continue;
            entries.Add(new(CleanTitle(entry.Title, url), url)); count++;
        }
        if (count > 0) WriteUnlocked(entries);
        return count;
    }

    internal void Remove(string url)
    {
        using var guard = Acquire();
        var entries = ReadUnlocked();
        if (entries.RemoveAll(e => e.Url == url) > 0) WriteUnlocked(entries);
    }

    internal static Entry[] ImportHtml(string file, bool keepQuery)
    {
        if (new FileInfo(file).Length > 4000000) throw new InvalidDataException("The bookmark export is too large.");
        string html = File.ReadAllText(file);
        if (html.IndexOf("NETSCAPE-Bookmark-file-1", StringComparison.OrdinalIgnoreCase) < 0)
            throw new InvalidDataException("Choose a bookmarks HTML export from a browser.");
        // Parse only the exported anchor text and address. Do not render, execute or follow imported links.
        var pattern = new Regex("<a\\b[^>]*?\\s+href\\s*=\\s*(?<q>[\"'])(?<url>.*?)\\k<q>[^>]*>(?<title>.*?)</a\\s*>",
            RegexOptions.IgnoreCase | RegexOptions.Singleline, TimeSpan.FromSeconds(2));
        var result = new List<Entry>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (Match match in pattern.Matches(html))
        {
            if (result.Count >= Limit) break;
            string raw = WebUtility.HtmlDecode(match.Groups["url"].Value);
            if (SafeUrl(raw, keepQuery) is not { } url || !seen.Add(url)) continue;
            string title = WebUtility.HtmlDecode(match.Groups["title"].Value);
            result.Add(new(CleanTitle(title, url), url));
        }
        return result.ToArray();
    }

    internal static void ExportHtml(string file, IEnumerable<Entry> entries)
    {
        var html = new StringBuilder("<!DOCTYPE NETSCAPE-Bookmark-file-1>\n<meta charset=\"UTF-8\">\n<title>Kasa Bookmarks</title>\n<h1>Kasa Bookmarks</h1>\n<DL><p>\n");
        foreach (var entry in entries)
            if (SafeUrl(entry.Url, true) is { } url)
                html.Append("<DT><A HREF=\"").Append(WebUtility.HtmlEncode(url)).Append("\">")
                    .Append(WebUtility.HtmlEncode(entry.Title)).Append("</A>\n");
        html.Append("</DL><p>\n");
        string temp = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try { File.WriteAllText(temp, html.ToString(), new UTF8Encoding(false)); Compat.MoveOverwrite(temp, file); }
        finally { try { File.Delete(temp); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }
}

internal sealed class BookmarkWindow : Form
{
    private readonly BrowserBookmarks store;
    private readonly TextBox filter = new() { Dock = DockStyle.Top, AccessibleName = "Search bookmarks", TabIndex = 0 };
    private readonly ListBox list = new() { Dock = DockStyle.Fill, AccessibleName = "Saved bookmarks", TabIndex = 1 };
    private readonly Button open = new() { Text = "Open in new tab", AutoSize = true };
    private readonly Button remove = new() { Text = "Remove bookmark", AutoSize = true };
    private readonly Label status = new() { Dock = DockStyle.Bottom, Height = 28, AccessibleName = "Bookmark status" };
    private BrowserBookmarks.Entry[] items = [];
    private readonly List<BrowserBookmarks.Entry> matching = new();
    internal string? OpenAddress { get; private set; }

    internal BookmarkWindow(BrowserBookmarks store)
    {
        this.store = store;
        Text = "Kasa Browser bookmarks"; Width = 750; Height = 480;
        StartPosition = FormStartPosition.CenterParent; MinimizeBox = false;
        var label = new Label { Text = "Search bookmarks", Dock = DockStyle.Top, AutoSize = true };
        var bar = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true, TabIndex = 2 };
        var import = new Button { Text = "Import HTML bookmarks", AutoSize = true };
        var export = new Button { Text = "Export HTML bookmarks", AutoSize = true };
        var close = new Button { Text = "Close", AutoSize = true, DialogResult = DialogResult.Cancel };
        bar.Controls.Add(open); bar.Controls.Add(remove); bar.Controls.Add(import); bar.Controls.Add(export); bar.Controls.Add(close);
        Controls.Add(list); Controls.Add(filter); Controls.Add(label); Controls.Add(status); Controls.Add(bar);
        AcceptButton = open; CancelButton = close;
        open.Click += (_, _) => OpenSelected();
        list.DoubleClick += (_, _) => OpenSelected();
        filter.TextChanged += (_, _) => RefreshList();
        filter.KeyDown += (_, e) => { if (e.KeyCode == Keys.Down && list.Items.Count > 0)
            { list.Focus(); e.SuppressKeyPress = true; } };
        list.SelectedIndexChanged += (_, _) => open.Enabled = remove.Enabled = Selected() is not null;
        remove.Click += (_, _) => Run(() =>
        {
            if (Selected() is not { } entry || MessageBox.Show(this, $"Remove bookmark {entry.Title}?",
                "Remove bookmark", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            store.Remove(entry.Url); Reload();
        });
        import.Click += (_, _) => Run(Import);
        export.Click += (_, _) => Run(Export);
        Shown += (_, _) => { Run(Reload); filter.Focus(); };
    }

    private BrowserBookmarks.Entry? Selected() => list.SelectedIndex >= 0 && list.SelectedIndex < matching.Count ? matching[list.SelectedIndex] : null;
    private void OpenSelected()
    {
        if (Selected() is not { } entry) return;
        OpenAddress = entry.Url;
        DialogResult = DialogResult.OK;
    }
    private void Run(Action action)
    {
        try { action(); }
        catch (Exception error) { MessageBox.Show(this, "Bookmark operation failed. " + error.Message,
            "Kasa Browser bookmarks", MessageBoxButtons.OK, MessageBoxIcon.Warning); }
    }
    private void Reload() { items = store.Read(); RefreshList(); }
    private void RefreshList()
    {
        matching.Clear(); list.BeginUpdate(); list.Items.Clear();
        foreach (var item in items)
        {
            string description = item.Title + " — " + new Uri(item.Url).Host;
            if (description.IndexOf(filter.Text, StringComparison.CurrentCultureIgnoreCase) < 0) continue;
            matching.Add(item); list.Items.Add(description);
        }
        if (matching.Count > 0) list.SelectedIndex = 0;
        list.EndUpdate(); open.Enabled = remove.Enabled = Selected() is not null;
        status.Text = $"{matching.Count} matching bookmarks, {items.Length} saved.";
    }
    private void Import()
    {
        using var file = new OpenFileDialog { Title = "Import bookmarks exported by another browser", Filter = "Bookmark HTML files|*.html;*.htm" };
        if (file.ShowDialog(this) != DialogResult.OK) return;
        var keep = MessageBox.Show(this, "Include URL query strings and fragments? They can contain private values. Choose No to remove them, or Cancel to stop.",
            "Bookmark import privacy", MessageBoxButtons.YesNoCancel, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2);
        if (keep == DialogResult.Cancel) return;
        var entries = BrowserBookmarks.ImportHtml(file.FileName, keep == DialogResult.Yes);
        int added = store.Add(entries); Reload();
        MessageBox.Show(this, $"{added} bookmarks imported. Duplicates and unsupported URLs are skipped; maximum 500 saved bookmarks.", "Import bookmarks");
    }
    private void Export()
    {
        using var file = new SaveFileDialog { Title = "Export bookmarks", Filter = "Bookmark HTML file|*.html",
            FileName = "kasa-bookmarks.html", AddExtension = true, DefaultExt = "html" };
        if (file.ShowDialog(this) != DialogResult.OK) return;
        BrowserBookmarks.ExportHtml(file.FileName, store.Read());
        MessageBox.Show(this, "Bookmarks exported. Share only with people you trust, because saved URLs may contain private information.", "Export bookmarks");
    }

    internal static BrowserBookmarks.Entry? Review(Form owner, string? title, string raw)
    {
        var safe = BrowserBookmarks.SafeUrl(raw, false);
        if (safe is null) return null;
        using var dialog = new Form { Text = "Save bookmark", Width = 680, Height = 250,
            StartPosition = FormStartPosition.CenterParent, MinimizeBox = false };
        var nameLabel = new Label { Text = "Bookmark name", Dock = DockStyle.Top, AutoSize = true };
        var name = new TextBox { Text = BrowserBookmarks.CleanTitle(title, safe), Dock = DockStyle.Top, AccessibleName = "Bookmark name", MaxLength = 200 };
        var keep = new CheckBox { Text = "Keep query and fragment (may contain private information)", Dock = DockStyle.Top, AutoSize = true };
        var addressLabel = new Label { Text = "Address to be saved", Dock = DockStyle.Top, AutoSize = true };
        var address = new TextBox { Text = safe, ReadOnly = true, Dock = DockStyle.Top, AccessibleName = "Address to be saved" };
        keep.CheckedChanged += (_, _) => address.Text = BrowserBookmarks.SafeUrl(raw, keep.Checked) ?? safe;
        var bar = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true };
        var save = new Button { Text = "Save bookmark", DialogResult = DialogResult.OK, AutoSize = true };
        var cancel = new Button { Text = "Cancel", DialogResult = DialogResult.Cancel, AutoSize = true };
        bar.Controls.Add(save); bar.Controls.Add(cancel);
        dialog.Controls.Add(address); dialog.Controls.Add(addressLabel); dialog.Controls.Add(keep);
        dialog.Controls.Add(name); dialog.Controls.Add(nameLabel); dialog.Controls.Add(bar);
        dialog.AcceptButton = save; dialog.CancelButton = cancel;
        dialog.Shown += (_, _) => { name.Focus(); name.SelectAll(); };
        if (dialog.ShowDialog(owner) != DialogResult.OK) return null;
        return new BrowserBookmarks.Entry(BrowserBookmarks.CleanTitle(name.Text, address.Text), address.Text);
    }
}
