using Microsoft.Web.WebView2.Core;

internal static class BrowserEnvironments
{
    internal static Task<CoreWebView2Environment> BrowserAsync(string data) =>
        CoreWebView2Environment.CreateAsync(userDataFolder: data,
            options: new CoreWebView2EnvironmentOptions { AreBrowserExtensionsEnabled = true });

    // Browser extensions must never run in the standalone or embedded local-media player.
    internal static Task<CoreWebView2Environment> PlayerAsync(string data) =>
        CoreWebView2Environment.CreateAsync(userDataFolder: Path.Combine(data, "player-webview2"),
            options: new CoreWebView2EnvironmentOptions { AreBrowserExtensionsEnabled = false });
}

internal static class ExtensionManifest
{
    internal static string Review(string folder)
    {
        string root = Path.GetFullPath(folder);
        if (root.StartsWith(@"\\", StringComparison.Ordinal) || !Directory.Exists(root))
            throw new InvalidDataException("Choose an unpacked extension folder on this computer.");
        var manifest = new FileInfo(Path.Combine(root, "manifest.json"));
        if (!manifest.Exists || manifest.Length > 262144)
            throw new InvalidDataException("The folder must contain a valid manifest.json.");
        var json = Json.Object(Json.Parse(File.ReadAllText(manifest.FullName), 32))
            ?? throw new InvalidDataException("Invalid extension manifest.");
        var name = Clean(Json.Str(json["name"]));
        var version = Clean(Json.Str(json["version"]));
        var manifestVersion = Json.Int(json["manifest_version"]);
        if (name.Length == 0 || version.Length == 0 || manifestVersion is not (2 or 3))
            throw new InvalidDataException("Missing extension name, version or supported manifest version.");
        var lines = new List<string> { $"Name: {name}", $"Version: {version}", $"Manifest version: {manifestVersion}",
            "Folder: " + root, "", "Declared permissions and website access:" };
        int count = 0;
        void Append(string category, object? values)
        {
            foreach (var value in Json.Strings(values))
            {
                if (++count > 100) return;
                lines.Add(category + ": " + Clean(value));
            }
        }
        foreach (var key in new[] { "permissions", "host_permissions", "optional_permissions", "optional_host_permissions" })
            Append(key, json[key]);
        foreach (var entry in Json.Array(json["content_scripts"]) ?? [])
        {
            if (Json.Object(entry) is { } script) Append("Content script website", script["matches"]);
            if (count > 100) break;
        }
        if (count == 0) lines.Add("No entries in the reviewed permission fields.");
        if (count > 100) lines.Add("Additional permissions omitted from this preview. Review the original manifest.");
        lines.Add("");
        lines.Add("Only install an extension you obtained from a trusted source. Extensions can read or modify websites and may see sensitive information, including documents opened in this browser. A permission preview is not a security audit. The extension may start immediately, and changes to its source folder may change its behavior. Keep that folder available. Disable or remove extensions before browsing sensitive sites. Kasa Player uses a separate extension-free profile.");
        return string.Join(Environment.NewLine, lines);
    }

    private static string Clean(string text) => new string(text.Where(c => !char.IsControl(c)).Take(240).ToArray());
}

internal sealed class ExtensionManager : Form
{
    private readonly CoreWebView2Profile profile;
    private readonly ListBox list = new() { Dock = DockStyle.Fill, AccessibleName = "Installed extensions", TabIndex = 0 };
    private readonly TextBox path = new() { Width = 420, AccessibleName = "Unpacked extension folder path", TabIndex = 0 };
    private readonly Button browse = new() { Text = "Browse folder", AutoSize = true, TabIndex = 1 };
    private readonly Button install = new() { Text = "Review and install", AutoSize = true, TabIndex = 2 };
    private readonly Button enable = new() { Text = "Enable or disable selected", AutoSize = true };
    private readonly Button remove = new() { Text = "Remove selected", AutoSize = true };
    private readonly Button refresh = new() { Text = "Refresh", AutoSize = true };
    private readonly Button close = new() { Text = "Close", AutoSize = true, DialogResult = DialogResult.Cancel };
    private readonly Label status = new() { Text = "Loading extensions", AccessibleName = "Extension status", Dock = DockStyle.Bottom, Height = 48 };
    private IReadOnlyList<CoreWebView2BrowserExtension> extensions = Array.Empty<CoreWebView2BrowserExtension>();
    private bool busy;

    internal ExtensionManager(CoreWebView2Profile profile)
    {
        this.profile = profile;
        Text = "Kasa Browser extensions";
        Width = 850; Height = 500; StartPosition = FormStartPosition.CenterParent; MinimizeBox = false;
        var top = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, TabIndex = 1 };
        top.Controls.Add(new Label { Text = "Extension folder:", AutoSize = true, Anchor = AnchorStyles.Left });
        top.Controls.Add(path); top.Controls.Add(browse); top.Controls.Add(install);
        var bottom = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true, TabIndex = 2 };
        bottom.Controls.Add(enable); bottom.Controls.Add(remove); bottom.Controls.Add(refresh); bottom.Controls.Add(close);
        Controls.Add(list); Controls.Add(status); Controls.Add(bottom); Controls.Add(top);
        CancelButton = close;
        browse.Click += (_, _) =>
        {
            using var dialog = new FolderBrowserDialog { Description = "Select an unpacked extension containing manifest.json", ShowNewFolderButton = false };
            if (dialog.ShowDialog(this) == DialogResult.OK) path.Text = dialog.SelectedPath;
        };
        install.Click += async (_, _) => await Run(InstallAsync);
        enable.Click += async (_, _) => await Run(async () =>
        {
            if (Selected() is not { } extension) return;
            bool next = !extension.IsEnabled;
            if (next && MessageBox.Show(this, "Enable this trusted extension? It can access websites according to its permissions.",
                "Enable extension", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            await extension.EnableAsync(next);
            await Reload();
            Say(next ? "Extension enabled." : "Extension disabled.");
        });
        remove.Click += async (_, _) => await Run(async () =>
        {
            if (Selected() is not { } extension || MessageBox.Show(this, "Remove this extension from Kasa Browser?",
                "Remove extension", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            await extension.RemoveAsync(); await Reload(); Say("Extension removed.");
        });
        refresh.Click += async (_, _) => await Run(Reload);
        list.SelectedIndexChanged += (_, _) => UpdateButtons();
        FormClosing += (_, e) => { if (busy) e.Cancel = true; };
        Shown += async (_, _) => { await Run(Reload); if (!IsDisposed) list.Focus(); };
        UpdateButtons();
    }

    private CoreWebView2BrowserExtension? Selected() =>
        list.SelectedIndex >= 0 && list.SelectedIndex < extensions.Count ? extensions[list.SelectedIndex] : null;

    private void UpdateButtons()
    {
        browse.Enabled = install.Enabled = refresh.Enabled = close.Enabled = path.Enabled = !busy;
        enable.Enabled = remove.Enabled = !busy && Selected() is not null;
    }

    private void Say(string value)
    {
        if (IsDisposed) return;
        status.Text = value;
        status.AccessibilityObject.RaiseAutomationNotification(
            System.Windows.Forms.Automation.AutomationNotificationKind.Other,
            System.Windows.Forms.Automation.AutomationNotificationProcessing.ImportantMostRecent, value);
    }

    private async Task Run(Func<Task> action)
    {
        if (busy || IsDisposed) return;
        busy = true; UpdateButtons();
        try { await action(); }
        catch (Exception error) { if (!IsDisposed) MessageBox.Show(this, "Extension operation failed. " + error.Message,
            "Kasa Browser extensions", MessageBoxButtons.OK, MessageBoxIcon.Warning); }
        finally { busy = false; if (!IsDisposed) UpdateButtons(); }
    }

    private async Task Reload()
    {
        var selected = Selected()?.Id;
        extensions = await profile.GetBrowserExtensionsAsync();
        list.BeginUpdate();
        list.Items.Clear();
        int index = 0;
        for (int i = 0; i < extensions.Count; i++)
        {
            var extension = extensions[i];
            list.Items.Add($"{extension.Name}, {(extension.IsEnabled ? "enabled" : "disabled")}");
            if (extension.Id == selected) index = i;
        }
        if (list.Items.Count > 0) list.SelectedIndex = index;
        list.EndUpdate();
        Say($"{extensions.Count} installed extensions. Compatible unpacked Chromium extensions only.");
    }

    private async Task InstallAsync()
    {
        string folder = Path.GetFullPath(path.Text.Trim().Trim('"'));
        string review = ExtensionManifest.Review(folder);
        using var dialog = new Form { Text = "Review extension permissions before installing", Width = 720, Height = 540,
            StartPosition = FormStartPosition.CenterParent, MinimizeBox = false };
        var detail = new TextBox { Text = review, Multiline = true, ReadOnly = true, Dock = DockStyle.Fill,
            ScrollBars = ScrollBars.Vertical, AccessibleName = "Extension details and security warning", TabIndex = 0 };
        var bar = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true, TabIndex = 1 };
        var yes = new Button { Text = "Install trusted extension", AutoSize = true, DialogResult = DialogResult.OK };
        var no = new Button { Text = "Cancel", AutoSize = true, DialogResult = DialogResult.Cancel };
        bar.Controls.Add(yes); bar.Controls.Add(no); dialog.Controls.Add(detail); dialog.Controls.Add(bar);
        dialog.CancelButton = no; dialog.Shown += (_, _) => { detail.Focus(); detail.SelectionStart = 0; };
        if (dialog.ShowDialog(this) != DialogResult.OK) return;
        if (ExtensionManifest.Review(folder) != review)
            throw new InvalidDataException("The extension manifest changed during review. Review it again.");
        await profile.AddBrowserExtensionAsync(folder);
        await Reload(); Say("Extension installed. Review its enabled state in the list.");
    }
}
