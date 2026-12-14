using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        if (args.SequenceEqual(new[] { "--media-self-test" }))
        {
            try { MediaTools.SelfTest().GetAwaiter().GetResult(); return 0; }
            catch (Exception) { return 1; }
        }
        ApplicationConfiguration.Initialize();
        if (args.FirstOrDefault() == "--browser-self-test")
            return BrowserSelfTest.Run(args.ElementAtOrDefault(1));
        Application.Run(new BrowserWindow(args.FirstOrDefault()));
        return 0;
    }
}

internal sealed class BrowserWindow : Form
{
    private static readonly string Data = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KasaBrowser");
    private static readonly string AdsPreference = Path.Combine(Data, "allow-ads");
    private static readonly string MutePreference = Path.Combine(Data, "mute-youtube-ads");
    private static readonly string RepairPreference = Path.Combine(Data, "disable-label-repair");
    private static readonly string[] AdHosts =
        ["doubleclick.net", "googlesyndication.com", "googleadservices.com", "amazon-adsystem.com",
         "adnxs.com", "rubiconproject.com", "pubmatic.com", "openx.net", "criteo.com"];

    private readonly TextBox address = new() { AccessibleName = "Address or search", Width = 420, TabIndex = 0 };
    private readonly TabControl tabs = new() { AccessibleName = "Browser tabs", Dock = DockStyle.Fill, TabIndex = 6 };
    private readonly CheckBox blockAds = new() { Text = "Block ads and unwanted pop-ups", AutoSize = true, TabIndex = 5 };
    private readonly CheckBox muteAds = new() { Text = "Mute detected YouTube ads", AutoSize = true, TabIndex = 11 };
    private readonly CheckBox repairLabels = new() { Text = "Recover missing control labels", AutoSize = true, TabIndex = 8 };
    private readonly Label status = new() { Dock = DockStyle.Bottom, Height = 24, AccessibleName = "Browser status" };
    private readonly CancellationTokenSource closing = new();
    private bool downloadingMedia;
    private bool inspectingControls;
    private CoreWebView2Environment? environment;
    private WebView2? ActiveView => tabs.SelectedTab?.Controls.OfType<WebView2>().FirstOrDefault();

    public BrowserWindow(string? first)
    {
        Text = "Kasa Browser";
        Width = 1060;
        Height = 740;
        KeyPreview = true;
        var toolbar = new FlowLayoutPanel
        {
            Dock = DockStyle.Top, AutoSize = true, Padding = new Padding(4), TabIndex = 0
        };
        toolbar.Controls.Add(address);
        toolbar.Controls.Add(Button("Go", 1, () => Navigate(address.Text)));
        toolbar.Controls.Add(Button("Back", 2, () => { if (ActiveView?.CanGoBack == true) ActiveView.GoBack(); }));
        toolbar.Controls.Add(Button("Reload", 3, () => ActiveView?.Reload()));
        toolbar.Controls.Add(Button("New tab", 4, () => _ = AddTab(null)));
        toolbar.Controls.Add(Button("Focus page", 6, FocusPage));
        toolbar.Controls.Add(Button("Focus tabs", 7, () => tabs.Focus()));
        toolbar.Controls.Add(Button("Download media", 9, () => _ = DownloadMedia()));
        toolbar.Controls.Add(Button("Downloads", 10, ShowDownloads));
        toolbar.Controls.Add(Button("Page controls", 12, () => _ = InspectControls()));
        blockAds.Checked = !File.Exists(AdsPreference);
        blockAds.CheckedChanged += (_, _) => PersistPreference(AdsPreference, blockAds.Checked);
        toolbar.Controls.Add(blockAds);
        muteAds.Checked = File.Exists(MutePreference);
        muteAds.CheckedChanged += (_, _) => PersistPreference(MutePreference, !muteAds.Checked);
        toolbar.Controls.Add(muteAds);
        repairLabels.Checked = !File.Exists(RepairPreference);
        repairLabels.CheckedChanged += (_, _) => PersistPreference(RepairPreference, repairLabels.Checked);
        toolbar.Controls.Add(repairLabels);
        Controls.Add(tabs);
        Controls.Add(status);
        Controls.Add(toolbar);
        FormClosed += (_, _) => closing.Cancel();
        tabs.SelectedIndexChanged += (_, _) =>
        {
            address.Text = ActiveView?.Source?.AbsoluteUri ?? "";
            UpdateTitle();
        };
        address.KeyDown += (_, e) =>
        {
            if (e.KeyCode != Keys.Enter) return;
            Navigate(address.Text);
            e.SuppressKeyPress = true;
        };
        Shown += async (_, _) =>
        {
            try
            {
                Directory.CreateDirectory(Data);
                environment = await CoreWebView2Environment.CreateAsync(userDataFolder: Data);
                await AddTab(first);
                address.Focus();
            }
            catch (Exception)
            {
                MessageBox.Show(this, "Kasa Browser needs the Microsoft Edge WebView2 Runtime.",
                    "Kasa Browser", MessageBoxButtons.OK, MessageBoxIcon.Information);
                Close();
            }
        };
    }

    private static Button Button(string text, int index, Action action)
    {
        var button = new Button { Text = text, AutoSize = true, TabIndex = index };
        button.Click += (_, _) => action();
        return button;
    }

    protected override bool ProcessCmdKey(ref Message message, Keys key)
    {
        switch (key)
        {
            case Keys.Control | Keys.L: address.Focus(); address.SelectAll(); return true;
            case Keys.Control | Keys.T: _ = AddTab(null); return true;
            case Keys.Control | Keys.W: CloseTab(); return true;
            case Keys.Control | Keys.J: ShowDownloads(); return true;
            case Keys.F8: _ = DownloadMedia(); return true;
            case Keys.F9: _ = InspectControls(); return true;
            case Keys.Control | Keys.Tab: MoveTab(1); return true;
            case Keys.Control | Keys.Shift | Keys.Tab: MoveTab(-1); return true;
            case Keys.Alt | Keys.Left: if (ActiveView?.CanGoBack == true) ActiveView.GoBack(); return true;
            case Keys.Alt | Keys.Right: if (ActiveView?.CanGoForward == true) ActiveView.GoForward(); return true;
            case Keys.F5: ActiveView?.Reload(); return true;
            case Keys.F6: MoveFocusRegion(1); return true;
            case Keys.Shift | Keys.F6: MoveFocusRegion(-1); return true;
        }
        return base.ProcessCmdKey(ref message, key);
    }

    private void ShowDownloads() => ActiveView?.CoreWebView2?.OpenDefaultDownloadDialog();

    private async Task InspectControls()
    {
        if (inspectingControls || ActiveView is not { CoreWebView2: not null } view) return;
        inspectingControls = true;
        bool IsCurrent() => !IsDisposed && !view.IsDisposed && ActiveView == view;
        try { await ControlInspector.InspectAsync(this, view, IsCurrent); }
        catch (Exception)
        {
            if (IsCurrent()) MessageBox.Show(this, "Kasa could not inspect this page.", "Page controls");
        }
        finally { inspectingControls = false; }
    }

    private async Task DownloadMedia()
    {
        if (downloadingMedia || ActiveView?.CoreWebView2 is not { } core) return;
        downloadingMedia = true;
        try
        {
            await MediaDownloads.SaveAsync(this, core, message => status.Text = message, closing.Token);
        }
        catch (Exception) when (closing.IsCancellationRequested) { }
        catch (Exception)
        {
            status.Text = "Could not save this media. The site may not offer the selected format, or access may be restricted.";
            MessageBox.Show(this, status.Text, "Download media");
        }
        finally { downloadingMedia = false; }
    }

    private void MoveTab(int step)
    {
        if (tabs.TabCount == 0) return;
        tabs.SelectedIndex = (tabs.SelectedIndex + step + tabs.TabCount) % tabs.TabCount;
        tabs.Focus();
    }

    private void MoveFocusRegion(int step)
    {
        var view = ActiveView;
        var region = view?.ContainsFocus == true ? 2 : tabs.ContainsFocus ? 1 : 0;
        switch ((region + step + 3) % 3)
        {
            case 0: address.Focus(); break;
            case 1: tabs.Focus(); break;
            case 2: FocusPage(); break;
        }
    }

    private void FocusPage()
    {
        if (ActiveView is { CoreWebView2: not null } view) view.Focus();
        else address.Focus();
    }

    private async Task AddTab(string? location)
    {
        if (environment is null) return;
        var tab = new TabPage("New tab");
        var view = new WebView2 { Dock = DockStyle.Fill, AccessibleName = "Web page", TabStop = true };
        tab.Controls.Add(view);
        tabs.TabPages.Add(tab);
        tabs.SelectedTab = tab;
        try
        {
            await view.EnsureCoreWebView2Async(environment);
            var core = view.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += (_, e) =>
            {
                if (!blockAds.Checked || !Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out var uri)) return;
                if (AdHosts.Any(domain => uri.Host.Equals(domain, StringComparison.OrdinalIgnoreCase) ||
                    uri.Host.EndsWith("." + domain, StringComparison.OrdinalIgnoreCase)))
                    e.Response = environment.CreateWebResourceResponse(null, 403, "Blocked by Kasa", "");
            };
            core.NewWindowRequested += (_, e) =>
            {
                if (!blockAds.Checked) return;
                e.Handled = true;
                if (e.IsUserInitiated && IsWebAddress(e.Uri))
                    BeginInvoke((Action)(() => _ = AddTab(e.Uri)));
            };
            core.DocumentTitleChanged += (_, _) =>
            {
                tab.Text = string.IsNullOrWhiteSpace(core.DocumentTitle) ? "Web page" : core.DocumentTitle;
                UpdateTitle();
            };
            core.SourceChanged += (_, _) =>
            {
                if (tabs.SelectedTab == tab) address.Text = view.Source?.AbsoluteUri ?? "";
            };
            core.NavigationCompleted += (_, e) =>
            {
                if (tabs.SelectedTab == tab) status.Text = e.IsSuccess ? "Page loaded" : $"Page could not load: {e.WebErrorStatus}";
            };
            core.ProcessFailed += (_, _) =>
            {
                if (tabs.SelectedTab == tab) status.Text = "The web page stopped responding. Press F5 to reload.";
            };
            await core.AddScriptToExecuteOnDocumentCreatedAsync(YoutubeSkip);
            await core.AddScriptToExecuteOnDocumentCreatedAsync(FacebookSponsored);
            await core.AddScriptToExecuteOnDocumentCreatedAsync(LabelRepairScript(repairLabels.Checked));
            blockAds.CheckedChanged += UpdateSkip;
            muteAds.CheckedChanged += UpdateSkip;
            repairLabels.CheckedChanged += UpdateRepair;
            tab.Disposed += (_, _) =>
            {
                blockAds.CheckedChanged -= UpdateSkip;
                muteAds.CheckedChanged -= UpdateSkip;
                repairLabels.CheckedChanged -= UpdateRepair;
            };
            void UpdateRepair(object? sender, EventArgs args)
            {
                _ = core.ExecuteScriptAsync($"window.dispatchEvent(new CustomEvent('kasa-label-repair', {{ detail: {repairLabels.Checked.ToString().ToLowerInvariant()} }}))");
            }
            void UpdateSkip(object? sender, EventArgs args)
            {
                string block = blockAds.Checked ? "true" : "false";
                string mute = blockAds.Checked && muteAds.Checked ? "true" : "false";
                _ = core.ExecuteScriptAsync(
                    $"window.dispatchEvent(new CustomEvent('kasa-ad-option', {{ detail: {block} }})); "
                    + $"window.dispatchEvent(new CustomEvent('kasa-ad-mute', {{ detail: {mute} }}));");
            }
            core.DOMContentLoaded += (_, _) =>
            {
                UpdateSkip(null, EventArgs.Empty);
                UpdateRepair(null, EventArgs.Empty);
            };
            if (IsWebAddress(location)) core.Navigate(location!);
            address.Focus();
        }
        catch (Exception)
        {
            if (tab.IsDisposed) return;
            tabs.TabPages.Remove(tab);
            tab.Dispose();
            status.Text = "Could not initialize a browser tab.";
            MessageBox.Show(this, status.Text, "Kasa Browser");
        }
    }

    internal static string LabelRepairScript(bool enabled)
    {
        using var stream = typeof(BrowserWindow).Assembly.GetManifestResourceStream("KasaBrowser.RepairLabels.js")
            ?? throw new InvalidOperationException("The label repair script is missing.");
        using var reader = new StreamReader(stream);
        return reader.ReadToEnd().Replace("INITIAL_REPAIR_STATE", enabled ? "true" : "false");
    }

    internal const string FacebookSponsored = """
        (() => {
          if (top !== window || !['www.facebook.com', 'm.facebook.com'].includes(location.hostname)) return;
          const marker = 'data-kasa-sponsored-hidden';
          let enabled = false;
          let scheduled = false;
          function filter() {
            scheduled = false;
            const found = new Set();
            if (enabled) {
              // Require a site-provided English sponsorship label exposed as a link inside a feed article.
              for (const label of document.querySelectorAll('[role="feed"] [role="article"] a[aria-label="Sponsored"]')) {
                const article = label.closest('[role="article"]');
                if (article && !article.contains(document.activeElement)) found.add(article);
              }
            }
            for (const article of document.querySelectorAll('[' + marker + ']')) {
              if (!found.has(article)) article.removeAttribute(marker);
            }
            for (const article of found) article.setAttribute(marker, '');
          }
          function schedule() {
            if (!enabled || scheduled) return;
            scheduled = true;
            setTimeout(filter, 250);
          }
          addEventListener('kasa-ad-option', e => {
            enabled = e.detail === true;
            if (enabled && document.documentElement && !document.getElementById('kasa-sponsored-css')) {
              const style = document.createElement('style');
              style.id = 'kasa-sponsored-css';
              style.textContent = '[' + marker + ']{display:none!important}';
              document.documentElement.append(style);
            }
            filter();
          });
          addEventListener('DOMContentLoaded', () => {
            new MutationObserver(schedule).observe(document.documentElement,
              {subtree:true, childList:true, attributes:true, attributeFilter:['aria-label','role']});
            document.addEventListener('focusout', schedule);
          }, {once:true});
        })();
        """;

    internal const string YoutubeSkip = """
        (() => {
          if (location.hostname !== 'www.youtube.com' && location.hostname !== 'm.youtube.com') return;
          let enabled = false;
          let mute = false;
          let ownedVideo = null;
          let seenVideo = null;
          function restore() {
            if (ownedVideo?.muted) ownedVideo.muted = false;
            ownedVideo = null;
            seenVideo = null;
          }
          addEventListener('kasa-ad-option', e => { enabled = e.detail === true; if (!enabled) restore(); });
          addEventListener('kasa-ad-mute', e => { mute = e.detail === true; if (!mute) restore(); });
          setInterval(() => {
            const player = enabled ? document.querySelector('.ad-showing') : null;
            const video = mute ? player?.querySelector('video') : null;
            if (!video || video !== seenVideo) restore();
            if (video && video !== seenVideo) {
              seenVideo = video;
              if (!video.muted) {
                ownedVideo = video;
                video.muted = true;
              }
            }
            const skip = player?.querySelector('button.ytp-ad-skip-button, button.ytp-ad-skip-button-modern, button.ytp-skip-ad-button');
            if (skip && !skip.disabled && skip.getClientRects().length) skip.click();
          }, 500);
        })();
        """;

    private static bool IsWebAddress(string? value) =>
        Uri.TryCreate(value, UriKind.Absolute, out var uri) && uri.Scheme is "http" or "https";

    private void Navigate(string input)
    {
        var core = ActiveView?.CoreWebView2;
        if (core is null) return;
        input = input.Trim();
        if (input.Length == 0) return;
        if (!IsWebAddress(input))
            input = !input.Any(char.IsWhiteSpace) && input.Contains('.') && !input.Contains(':')
                ? "https://" + input
                : "https://www.bing.com/search?q=" + Uri.EscapeDataString(input);
        core.Navigate(input);
        ActiveView?.Focus();
    }

    private void UpdateTitle() => Text = tabs.SelectedTab is { } tab ? $"{tab.Text} - Kasa Browser" : "Kasa Browser";

    private void CloseTab()
    {
        if (tabs.SelectedTab is not { } tab) { Close(); return; }
        tabs.TabPages.Remove(tab);
        tab.Dispose();
        if (tabs.TabCount == 0) Close();
    }

    private void PersistPreference(string path, bool enabled)
    {
        try
        {
            Directory.CreateDirectory(Data);
            if (enabled) File.Delete(path);
            else File.WriteAllText(path, "");
        }
        catch (IOException) { status.Text = "Could not save the browser setting."; }
        catch (UnauthorizedAccessException) { status.Text = "Could not save the browser setting."; }
    }
}
