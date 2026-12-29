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
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (args.FirstOrDefault() == "--browser-self-test")
            return BrowserSelfTest.Run(args.ElementAtOrDefault(1));
        bool playerAlias = IsPlayerExecutable(Application.ExecutablePath);
        if (playerAlias || args.FirstOrDefault() == "--player")
        {
            // The separate shell alias shares the browser binaries, but opens only the player.
            // Keep the original --player shortcut compatible with older installs.
            Application.Run(new PlayerHost(PlayerFiles(args)));
            return 0;
        }
        Application.Run(new BrowserWindow(args.FirstOrDefault()));
        return 0;
    }

    internal static bool IsPlayerExecutable(string path) =>
        string.Equals(Path.GetFileName(path), "KasaPlayer.exe", StringComparison.OrdinalIgnoreCase);

    internal static string[] PlayerFiles(string[] args) =>
        args.Skip(args.FirstOrDefault() == "--player" ? 1 : 0).Where(File.Exists).ToArray();
}

/// <summary>Starts the media player without the browser: an invisible window that prepares the web engine,
/// opens Kasa Player, and ends the program when the player is closed.</summary>
internal sealed class PlayerHost : Form
{
    private static readonly string Data = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KasaBrowser");

    internal PlayerHost(string[] files)
    {
        Text = "Kasa Player";
        ShowInTaskbar = false;
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.Manual;
        Location = new Point(-32000, -32000);
        Size = new Size(1, 1);
        Opacity = 0;
        Load += async (_, _) =>
        {
            try
            {
                Directory.CreateDirectory(Data);
                var environment = await BrowserEnvironments.PlayerAsync(Data);
                var player = new MediaPlayerWindow(environment, Data, files.Length > 0 ? files : null);
                player.FormClosed += (_, _) => Close();
                player.Show();
                player.Activate();
            }
            catch (Exception ex)
            {
                MessageBox.Show("Kasa Player could not start: " + ex.Message, "Kasa Player");
                Close();
            }
        };
    }
}

internal sealed class BrowserWindow : Form
{
    private static readonly string Data = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KasaBrowser");
    private static readonly string RepairDirectory = Path.Combine(Data, "page-labels");
    private static readonly string DocumentFolder = Path.Combine(Data, "documents");
    internal const string DocumentsHost = "kasa-documents.invalid";
    private static readonly string AdsPreference = Path.Combine(Data, "allow-ads");
    private static readonly string RestorePreference = Path.Combine(Data, "restore-tabs");
    private static readonly string MutePreference = Path.Combine(Data, "mute-youtube-ads");
    private static readonly string RepairPreference = Path.Combine(Data, "disable-label-repair");
    private static readonly string LargeControlsPreference = Path.Combine(Data, "large-controls");
    private readonly BrowserBookmarks bookmarks = new(Data);
    private readonly BrowserHistory history = new(Data);
    private readonly BrowserSearchPreference searchPreference = new(Data);
    private readonly PageVisualAids visualAids = new(Data);
    private readonly BrowserActivity activity = new();
    private int visualAidEpoch;
    private bool clearingData;

    private readonly TextBox address = new() { AccessibleName = "Address or search", Width = 420, TabIndex = 0 };
    private readonly TabControl tabs = new() { AccessibleName = "Browser tabs", Dock = DockStyle.Fill, TabIndex = 6 };
    private readonly ToolStripMenuItem blockAds = KasaChrome.Toggle("Block ads and unwanted pop-ups");
    private readonly ToolStripMenuItem muteAds = KasaChrome.Toggle("Mute detected YouTube ads");
    private readonly ToolStripMenuItem repairLabels = KasaChrome.Toggle("Recover missing control labels");
    private readonly ToolStripMenuItem restoreTabs = KasaChrome.Toggle("Restore tabs at startup");
    private readonly MenuStrip menu;
    private bool menuActive;
    private readonly Label status = new() { Dock = DockStyle.Bottom, Height = 24, AccessibleName = "Browser status" };
    private readonly CancellationTokenSource closing = new();
    private bool downloadingMedia;
    private bool inspectingControls;
    private readonly TabSession session = new(Data);
    private readonly DownloadManager downloads = new(Data);
    private DownloadsWindow? downloadsWindow;
    private bool starting = true;
    private bool reopening;
    private readonly ClosedTabHistory closedTabs = new();
    private long selectedTabEpoch;
    internal sealed class TabState(string? address)
    {
        internal string? Address = address;
        internal bool RetryUsed;
        internal bool NeedsNewView;
        internal bool Ready;
        internal bool Deferred;
        internal int ZoomPercent = 100;
        internal string? PendingAddress;
        internal long PageEpoch;
        internal bool PageLoading;
        internal void InvalidatePage() => PageEpoch++;
        internal string? TakeInitialAddress(string? original)
        {
            string? target = PendingAddress ?? original;
            PendingAddress = null;
            return target;
        }
        internal bool CanUpdateAddress(bool selected, bool modified) => selected && !modified;
    }
    private CoreWebView2Environment? environment;
    private WebView2? ActiveView => tabs.SelectedTab?.Controls.OfType<WebView2>().FirstOrDefault();

    public BrowserWindow(string? first)
    {
        Text = "Kasa Browser";
        Width = 1060;
        Height = 740;
        KeyPreview = true;
        MinimumSize = new Size(630, 420);
        menu = KasaChrome.Menu(this, "Kasa Browser application menu");
        menu.MenuActivate += (_,_) => menuActive=true;
        menu.MenuDeactivate += (_,_) => menuActive=false;
        ToolStripMenuItem Cmd(string title,Action action,string keys="") => KasaChrome.Command(title,action,keys);
        var largeControls = KasaChrome.Toggle("Large browser controls", File.Exists(LargeControlsPreference));

        KasaChrome.Group(menu,"&File",
            Cmd("&New tab",()=>_ = AddTab(null),"Ctrl+T"),
            Cmd("&Open document...",()=>_ = OpenDocument(null),"Ctrl+O"),
            Cmd("&Files...",()=>ShowFiles(null),"Ctrl+Shift+E"),
            KasaChrome.Separator(),
            Cmd("Save accessible copy...",()=>SaveDocumentCopy(text:false)),
            Cmd("Export text...",()=>SaveDocumentCopy(text:true)),
            KasaChrome.Separator(),
            Cmd("Close &tab",CloseTab,"Ctrl+W"),
            Cmd("E&xit",Close,"Alt+F4"));
        KasaChrome.Group(menu,"&Navigate",
            Cmd("&Address or search",()=>{address.Focus(); address.SelectAll();},"Ctrl+L"),
            Cmd("&Back",GoBack,"Alt+Left"),
            Cmd("&Forward",GoForward,"Alt+Right"),
            Cmd("&Reload",()=>_ = ReloadCurrent(),"F5"),
            KasaChrome.Separator(),
            Cmd("Search &tabs...",SearchTabs,"Ctrl+Shift+A"),
            Cmd("Reopen closed tab",ReopenClosedTab,"Ctrl+Shift+T"),
            Cmd("Next tab",()=>MoveTab(1),"Ctrl+Tab"),
            Cmd("Previous tab",()=>MoveTab(-1),"Ctrl+Shift+Tab"),
            KasaChrome.Separator(),
            Cmd("Focus tabs",()=>tabs.Focus()),
            Cmd("Focus page",FocusPage),
            Cmd("Next focus region",()=>MoveFocusRegion(1),"F6"),
            Cmd("Previous focus region",()=>MoveFocusRegion(-1),"Shift+F6"));
        KasaChrome.Group(menu,"&View",
            Cmd("&Find on page...",ShowFind,"Ctrl+F"),
            Cmd("&Reading view",()=>_ = ShowReadingView(),"Ctrl+Alt+R"),
            KasaChrome.Separator(),
            Cmd("Zoom &in",()=>ChangeZoom(25),"Ctrl+Plus"),
            Cmd("Zoom &out",()=>ChangeZoom(-25),"Ctrl+Minus"),
            Cmd("Reset page zoom",()=>ChangeZoom(0),"Ctrl+0"),
            KasaChrome.Separator(),
            Cmd("Website appearance...",ShowAppearance),
            largeControls,
            Cmd("Page visual aids...",()=>_ = ShowVisualAids(),"Ctrl+Alt+V"));
        KasaChrome.Group(menu,"&Accessibility",
            Cmd("&Page controls...",()=>_ = InspectControls(),"F9"),
            Cmd("&Form fields...",()=>_ = InspectControls(formOnly:true),"Ctrl+F9"),
            Cmd("Page &outline...",()=>_ = ShowOutline(),"Ctrl+Shift+F9"),
            repairLabels,
            Cmd("Media accessibility...",()=>_ = ShowMediaAccessibility(),"Ctrl+Alt+M"),
            Cmd("Browser status and activity...",ShowActivity,"Ctrl+Shift+F8"));
        KasaChrome.Group(menu,"&Bookmarks",
            Cmd("Bookmark this page...",SaveBookmark,"Ctrl+D"),
            Cmd("Manage bookmarks...",ShowBookmarks,"Ctrl+Shift+B"),
            Cmd("Browsing history...",ShowHistory,"Ctrl+H"));
        KasaChrome.Group(menu,"&Media",
            Cmd("&Downloads...",ShowDownloads,"Ctrl+J"),
            Cmd("Download &media...",()=>_ = DownloadMedia(),"F8"),
            Cmd("Open Kasa &Player",()=>ShowPlayer(null),"Ctrl+Shift+P"),
            Cmd("&Convert media...",()=>ShowConverter(null),"Ctrl+Shift+M"));
        KasaChrome.Group(menu,"&Settings",
            blockAds,muteAds,restoreTabs,
            KasaChrome.Separator(),
            Cmd("Search engine...",ShowSearchPreference),
            Cmd("Clear browsing data...",()=>_ = ClearBrowsingData(),"Ctrl+Shift+Delete"),
            Cmd("Extensions...",ShowExtensions,"Ctrl+Shift+X"));
        KasaChrome.Group(menu,"&Help",Cmd("Browser command guide...",()=>BrowserCommandGuide.Show(this),"F1"));

        // Compact, responsive navigation strip. Every other command lives in the native menus.
        var toolbar = new TableLayoutPanel { Name="NavigationToolbar", AccessibleName="Navigation toolbar",
            Dock=DockStyle.Top, AutoSize=true, AutoSizeMode=AutoSizeMode.GrowAndShrink, ColumnCount=6,
            RowCount=1, Padding=new Padding(8,5,8,5), TabIndex=0 };
        for(int i=0;i<6;i++) toolbar.ColumnStyles.Add(i==3?new ColumnStyle(SizeType.Percent,100):new ColumnStyle(SizeType.AutoSize));
        toolbar.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        toolbar.Controls.Add(KasaChrome.Button("Back",GoBack),0,0);
        toolbar.Controls.Add(KasaChrome.Button("Forward",GoForward),1,0);
        toolbar.Controls.Add(KasaChrome.Button("Reload",()=>_ = ReloadCurrent()),2,0);
        address.Dock=DockStyle.Fill; address.Anchor=AnchorStyles.Left|AnchorStyles.Right;
        address.Margin=new Padding(5,7,5,5); address.MinimumSize=new Size(80,0);
        toolbar.Controls.Add(address,3,0);
        toolbar.Controls.Add(KasaChrome.Button("Go",()=>Navigate(address.Text),primary:true),4,0);
        toolbar.Controls.Add(KasaChrome.Button("New tab",()=>_ = AddTab(null)),5,0);
        var normalFont = toolbar.Font;
        var largeFont = new Font(normalFont.FontFamily, Math.Max(14f, normalFont.Size * 1.4f), normalFont.Style);
        void ApplyControlSize()
        {
            var font = largeControls.Checked ? largeFont : normalFont;
            toolbar.Font = menu.Font = tabs.Font = status.Font = font;
            status.Height = largeControls.Checked ? 44 : 26;
        }
        largeControls.CheckedChanged += (_, _) =>
        {
            ApplyControlSize();
            PersistPreference(LargeControlsPreference, !largeControls.Checked);
        };
        ApplyControlSize();
        Disposed += (_, _) => largeFont.Dispose();
        blockAds.Checked = !File.Exists(AdsPreference);
        blockAds.CheckedChanged += (_, _) => PersistPreference(AdsPreference, blockAds.Checked);
        muteAds.Checked = File.Exists(MutePreference);
        muteAds.CheckedChanged += (_, _) => PersistPreference(MutePreference, !muteAds.Checked);
        repairLabels.Checked = !File.Exists(RepairPreference);
        repairLabels.CheckedChanged += (_, _) => PersistPreference(RepairPreference, repairLabels.Checked);
        restoreTabs.Checked = File.Exists(RestorePreference);
        restoreTabs.Enabled = session.OwnsSession;
        restoreTabs.CheckedChanged += (_, _) =>
        {
            PersistPreference(RestorePreference, !restoreTabs.Checked);
            if (restoreTabs.Checked) SaveSession();
            else if (!session.Clear()) status.Text = "Could not remove the saved tabs.";
        };
        foreach(var toggle in new[]{blockAds,muteAds,repairLabels,restoreTabs,largeControls})
            toggle.Click+=(_,_)=>Announce(toggle.Text+" "+(toggle.Checked?"on":"off")+".");
        BrowserFocusOrder.AssignToolbarIndices(toolbar);
        tabs.TabIndex = 1;
        status.TabStop = false;
        status.Padding=new Padding(8,4,8,0);
        Controls.Add(tabs);
        Controls.Add(status);
        Controls.Add(toolbar);
        Controls.Add(menu);
        KasaChrome.FollowSystemContrast(this,menu,toolbar,status);
        status.TextChanged += (_, _) => activity.Record(status.Text);
        Action<string> downloadCompleted = path => downloads.Record(path, "");
        MediaDownloads.Completed = downloadCompleted;
        downloads.Changed += (_, say) =>
        {
            // With the downloads list closed, the browser itself says "Download complete" and the like.
            if (say is null || IsDisposed) return;
            try
            {
                BeginInvoke((Action)(() =>
                {
                    if (downloadsWindow is { IsDisposed: false, Visible: true } && downloadsWindow.ContainsFocus) return;
                    status.Text = say;
                    status.AccessibilityObject.RaiseAutomationNotification(
                        System.Windows.Forms.Automation.AutomationNotificationKind.Other,
                        System.Windows.Forms.Automation.AutomationNotificationProcessing.ImportantMostRecent, say);
                }));
            }
            catch (InvalidOperationException) { }
        };
        FormClosing += (_, _) => SaveSession();
        FormClosed += (_,_)=>{activity.SetEnabled(false);closing.Cancel();session.Dispose();};
        Disposed += (_, _) =>
        {
            activity.SetEnabled(false);
            if(MediaDownloads.Completed==downloadCompleted) MediaDownloads.Completed=null;
            closing.Cancel(); session.Dispose();
        };
        tabs.SelectedIndexChanged += (_, _) =>
        {
            selectedTabEpoch++;
            findWindow?.Close();
            var state = tabs.SelectedTab?.Tag as TabState;
            address.Text = state?.PendingAddress ?? state?.Address ?? "";
            address.Modified = false;
            UpdateTitle();
            StartSelectedTab();
            SaveSession();
        };
        address.KeyDown += (_, e) =>
        {
            if (e.KeyCode != Keys.Enter) return;
            Navigate(address.Text);
            e.SuppressKeyPress = true;
        };
        address.ReadOnly = true;
        status.Text = "Starting Kasa Browser";
        Shown += async (_, _) =>
        {
            try
            {
                Directory.CreateDirectory(Data);
                _ = LoadAdFilters();
                environment = await BrowserEnvironments.BrowserAsync(Data);
                var previous = restoreTabs.Checked ? session.Read() : new TabSession.Snapshot([], 0);
                if (IsDisposed || closing.IsCancellationRequested) return;
                // Restore lightweight tab placeholders. No background web pages, processes or scripts
                // should start until the user selects their tab.
                foreach (var saved in previous.Addresses)
                    tabs.TabPages.Add(CreateDeferredTab(saved));
                if (IsWebAddress(first) || tabs.TabCount == 0)
                {
                    var initial = CreateDeferredTab(first);
                    tabs.TabPages.Add(initial);
                    tabs.SelectedTab = initial;
                }
                else
                    tabs.SelectedIndex = Math.Min(previous.Selected, tabs.TabCount - 1);
                starting = false;
                address.ReadOnly = false;
                status.Text = "Browser ready";
                SaveSession();
                if (ActiveControl is null || address.Focused || tabs.ContainsFocus) address.Focus();
                StartSelectedTab();
            }
            catch (Exception) when (IsDisposed || closing.IsCancellationRequested) { }
            catch (Exception)
            {
                MessageBox.Show(this, "Kasa Browser could not start WebView2. Close any older Kasa Browser and Player windows, check the Microsoft Edge WebView2 Runtime, then try again.",
                    "Kasa Browser", MessageBoxButtons.OK, MessageBoxIcon.Information);
                Close();
            }
        };
    }

    protected override bool ProcessCmdKey(ref Message message, Keys key)
    {
        if(menuActive || menu.Items.OfType<ToolStripMenuItem>().Any(x=>x.DropDown.Visible)) return base.ProcessCmdKey(ref message,key);
        if(key==Keys.F10) return KasaChrome.OpenFirst(menu);
        switch (key)
        {
            case Keys.Control | Keys.L: address.Focus(); address.SelectAll(); return true;
            case Keys.Control | Keys.T: _ = AddTab(null); return true;
            case Keys.Control | Keys.W: CloseTab(); return true;
            case Keys.Control | Keys.Shift | Keys.T: ReopenClosedTab(); return true;
            case Keys.Control | Keys.Oemplus:
            case Keys.Control | Keys.Shift | Keys.Oemplus:
            case Keys.Control | Keys.Add: ChangeZoom(25); return true;
            case Keys.Control | Keys.OemMinus:
            case Keys.Control | Keys.Subtract: ChangeZoom(-25); return true;
            case Keys.Control | Keys.D0:
            case Keys.Control | Keys.NumPad0: ChangeZoom(0); return true;
            case Keys.Control | Keys.J: ShowDownloads(); return true;
            case Keys.Control | Keys.Shift | Keys.M: ShowConverter(null); return true;
            case Keys.Control | Keys.Shift | Keys.P: ShowPlayer(null); return true;
            case Keys.Control | Keys.O: _ = OpenDocument(null); return true;
            case Keys.Control | Keys.Shift | Keys.E: ShowFiles(null); return true;
            case Keys.F8: _ = DownloadMedia(); return true;
            case Keys.F9: _ = InspectControls(); return true;
            case Keys.Control | Keys.F9: _ = InspectControls(formOnly: true); return true;
            case Keys.Control | Keys.Shift | Keys.F9: _ = ShowOutline(); return true;
            case Keys.Control | Keys.Shift | Keys.X: ShowExtensions(); return true;
            case Keys.Control | Keys.D: SaveBookmark(); return true;
            case Keys.Control | Keys.Shift | Keys.B: ShowBookmarks(); return true;
            case Keys.Control | Keys.Shift | Keys.A: SearchTabs(); return true;
            case Keys.Control | Keys.F: ShowFind(); return true;
            case Keys.F3 when findWindow is { IsDisposed: false }: findWindow.Step(true); return true;
            case Keys.Shift | Keys.F3 when findWindow is { IsDisposed: false }: findWindow.Step(false); return true;
            case Keys.Control | Keys.Alt | Keys.R: _ = ShowReadingView(); return true;
            case Keys.Control | Keys.Alt | Keys.M: _ = ShowMediaAccessibility(); return true;
            case Keys.Control | Keys.H: ShowHistory(); return true;
            case Keys.Control | Keys.Shift | Keys.Delete: _ = ClearBrowsingData(); return true;
            case Keys.Control | Keys.Alt | Keys.V: _ = ShowVisualAids(); return true;
            case Keys.Control | Keys.Shift | Keys.F8: ShowActivity(); return true;
            case Keys.F1: BrowserCommandGuide.Show(this); return true;
            case Keys.Control | Keys.Tab: MoveTab(1); return true;
            case Keys.Control | Keys.Shift | Keys.Tab: MoveTab(-1); return true;
            case Keys.Alt | Keys.Left: GoBack(); return true;
            case Keys.Alt | Keys.Right: GoForward(); return true;
            case Keys.F5: _ = ReloadCurrent(); return true;
            case Keys.F6: MoveFocusRegion(1); return true;
            case Keys.Shift | Keys.F6: MoveFocusRegion(-1); return true;
        }
        return base.ProcessCmdKey(ref message, key);
    }

    private void GoBack()
    {
        if(ActiveView?.CanGoBack==true)ActiveView.GoBack();
        else Announce("No previous page.");
    }
    private void GoForward()
    {
        if(ActiveView?.CanGoForward==true)ActiveView.GoForward();
        else Announce("No next page.");
    }

    private readonly HashSet<string> trustedAnyway = new(StringComparer.OrdinalIgnoreCase);

    private void ShowActivity() => activity.Show(this, () => status.Text);

    /// <summary>Say something without moving focus (UI Automation notification, read by Kasa).</summary>
    private void Announce(string text)
    {
        status.Text = text;
        status.AccessibilityObject.RaiseAutomationNotification(
            System.Windows.Forms.Automation.AutomationNotificationKind.Other,
            System.Windows.Forms.Automation.AutomationNotificationProcessing.ImportantMostRecent, text);
    }

    /// <summary>Kasa's warnings in words: look-alike and trick sites before they open, certificate errors, program
    /// files before they are saved, and which site asks for the camera, microphone or location.</summary>
    private void AddSafety(CoreWebView2 core, Func<bool> alive, Func<bool> selected)
    {
        long safetyNavigation = 0;
        core.NavigationStarting += (_, e) =>
        {
            long generation = ++safetyNavigation;
            if (!alive()) { e.Cancel = true; return; }
            var (risk, warning) = SiteSafety.Check(e.Uri);
            if (risk == SiteSafety.Risk.None || !Uri.TryCreate(e.Uri, UriKind.Absolute, out var uri)
                || trustedAnyway.Contains(SiteSafety.Registrable(uri.Host)))
                return;
            e.Cancel = true;
            string address = e.Uri;
            BeginInvoke((Action)(() =>
            {
                if (!alive() || !selected() || safetyNavigation != generation) return;
                var answer = MessageBox.Show(this, warning + "\n\nOpen it anyway?", "Kasa safety warning",
                    MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2);
                if (!alive() || !selected() || safetyNavigation != generation) return;
                if (answer != DialogResult.Yes) { Announce("Not opened. You are still on the previous page."); return; }
                trustedAnyway.Add(SiteSafety.Registrable(uri.Host));
                core.Navigate(address);
            }));
        };
        core.DOMContentLoaded += async (_, _) =>
        {
            if (!alive() || !selected() || !core.Source.StartsWith("http:", StringComparison.OrdinalIgnoreCase)) return;
            string source = core.Source;
            try
            {
                if (await core.ExecuteScriptAsync("document.querySelector('input[type=password]') !== null") == "true")
                    if (alive() && selected() && core.Source == source)
                        Announce(SiteSafety.Check(source, hasPassword: true).Warning);
            }
            catch (Exception) { }
        };
        core.ServerCertificateErrorDetected += (_, e) =>
        {
            e.Action = CoreWebView2ServerCertificateErrorAction.Cancel;  // never opened silently, never bypassed
            string host = Uri.TryCreate(e.RequestUri, UriKind.Absolute, out var u) ? u.Host : "this site";
            string error = e.ErrorStatus.ToString();
            BeginInvoke((Action)(() =>
            {
                if (alive() && selected())
                    Announce($"Not opened: the security certificate of {host} is not valid "
                        + $"({error}). Someone may be pretending to be this site.");
            }));
        };
        core.PermissionRequested += (_, e) =>
        {
            string what = e.PermissionKind switch
            {
                CoreWebView2PermissionKind.Microphone => "use your microphone",
                CoreWebView2PermissionKind.Camera => "use your camera",
                CoreWebView2PermissionKind.Geolocation => "know your location",
                CoreWebView2PermissionKind.Notifications => "show notifications",
                CoreWebView2PermissionKind.ClipboardRead => "read what you copied",
                CoreWebView2PermissionKind.MultipleAutomaticDownloads => "download several files at once",
                CoreWebView2PermissionKind.FileReadWrite => "read and change files on your computer",
                _ => "",
            };
            if (!alive() || !selected())
            {
                e.State = CoreWebView2PermissionState.Deny;
                e.Handled = true;
                return;
            }
            if (what.Length == 0) return;  // the rest keeps WebView2's own handling
            string site = Uri.TryCreate(e.Uri, UriKind.Absolute, out var u) ? u.Host : "This page";
            long generation = safetyNavigation;
            var deferral = e.GetDeferral();
            // Default to denial before yielding to the UI; never grant to a retired navigation.
            e.State = CoreWebView2PermissionState.Deny;
            e.Handled = true;
            BeginInvoke((Action)(() =>
            {
                try
                {
                    if (!alive() || !selected() || safetyNavigation != generation) return;
                    var answer = MessageBox.Show(this, $"{site} wants to {what}. Allow it?", "Kasa Browser permission",
                        MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2);
                    if (answer == DialogResult.Yes && alive() && selected() && safetyNavigation == generation)
                        e.State = CoreWebView2PermissionState.Allow;
                }
                catch (Exception) { /* The tab may have been disposed by the time the prompt closes. */ }
                finally { try { deferral.Complete(); } catch (Exception) { } }
            }));
        };
    }

    private void ShowDownloads()
    {
        if (downloadsWindow is { IsDisposed: false })
        {
            downloadsWindow.Activate();
            return;
        }
        downloadsWindow = new DownloadsWindow(downloads, uri => ActiveView?.CoreWebView2?.Navigate(uri),
                                              path => ShowConverter(path), path => ShowPlayer(path));
        downloadsWindow.Show(this);
    }

    /// <summary>The document workspace: a document becomes a plain accessible page in a new tab, read with browse mode
    /// (H headings, T tables, Ctrl+Alt+arrows in cells). PDF opens in Edge's own reader.</summary>
    internal async Task OpenDocument(string? path)
    {
        if (path is null)
        {
            using var open = new OpenFileDialog
            {
                Title = "Open a document",
                Filter = "Documents|" + string.Join(";", DocumentConverter.Supported.Append(".pdf").Select(e => "*" + e))
                         + "|All files|*.*",
            };
            if (open.ShowDialog(this) != DialogResult.OK) return;
            path = open.FileName;
        }
        string name = Path.GetFileName(path);
        string ext = Path.GetExtension(path).ToLowerInvariant();
        Announce($"Opening {name}.");
        try
        {
            string stem = $"{SafeName(Path.GetFileNameWithoutExtension(path))}-{DateTime.Now:HHmmss}";
            Directory.CreateDirectory(DocumentFolder);
            string page;
            if (ext == ".pdf")
            {
                page = stem + ".pdf";
                File.Copy(path, Path.Combine(DocumentFolder, page), overwrite: true);
                await AddTab($"https://{DocumentsHost}/{Uri.EscapeDataString(page)}");
                Announce($"{name} opened in the PDF reader. For scanned pages, press Kasa plus Alt plus P.");
                return;
            }
            var result = await Task.Run(() => DocumentConverter.Convert(path));
            page = stem + ".html";
            File.WriteAllText(Path.Combine(DocumentFolder, page), result.Html, System.Text.Encoding.UTF8);
            File.WriteAllText(Path.Combine(DocumentFolder, stem + ".txt"), result.Text, System.Text.Encoding.UTF8);
            await AddTab($"https://{DocumentsHost}/{Uri.EscapeDataString(page)}");
            Announce($"{name}: {result.Summary}. Press H for headings and T for tables.");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidDataException
                                          or System.Xml.XmlException or NotSupportedException)
        {
            Announce($"{name} could not be opened: {error.Message}");
        }
    }

    private static string SafeName(string name)
    {
        var clean = new string(name.Select(c => char.IsLetterOrDigit(c) || c is ' ' or '-' or '_' ? c : '_').ToArray()).Trim();
        return clean.Length == 0 ? "document" : clean.Length > 60 ? clean.Substring(0, 60) : clean;
    }

    private void SaveDocumentCopy(bool text)
    {
        if (ActiveView?.CoreWebView2?.Source is not { } source || !Uri.TryCreate(source, UriKind.Absolute, out var uri)
            || uri.Host != DocumentsHost || !uri.AbsolutePath.EndsWith(".html"))
        {
            Announce("Open a document first with Control O.");
            return;
        }
        string file = Path.Combine(DocumentFolder, Uri.UnescapeDataString(uri.AbsolutePath.TrimStart('/')));
        if (text) file = Path.ChangeExtension(file, ".txt");
        using var save = new SaveFileDialog
        {
            Title = text ? "Export the text" : "Save the accessible copy",
            FileName = Path.GetFileNameWithoutExtension(file).Split('-')[0] + (text ? ".txt" : " (accessible).html"),
            Filter = text ? "Text|*.txt" : "Web page|*.html",
        };
        if (save.ShowDialog(this) != DialogResult.OK) return;
        try
        {
            File.Copy(file, save.FileName, overwrite: true);
            Announce($"Saved {Path.GetFileName(save.FileName)}.");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Announce("Could not save: " + error.Message);
        }
    }

    private FilesWindow? files;

    private void ShowFiles(string? folder)
    {
        if (files is { IsDisposed: false }) { files.Activate(); return; }
        files = new FilesWindow(folder, path => { Activate(); _ = OpenDocument(path); }, path => ShowPlayer(path));
        files.Show(this);
    }

    private ConvertWindow? converter;
    private MediaPlayerWindow? player;
    private bool openingPlayer;
    private bool outlining;
    private bool readingPage;
    private bool reviewingMedia;
    private PageFindWindow? findWindow;
    private volatile AdFilters? adFilters;  // AdGuard's and EasyList's rules, once loaded

    private async Task LoadAdFilters()
    {
        try
        {
            using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
            http.DefaultRequestHeaders.UserAgent.ParseAdd("KasaBrowser/1.0");
            var loaded = await Task.Run(() => AdFilters.LoadAsync(Path.Combine(Data, "filters"), http, closing.Token));
            adFilters = loaded;
        }
        catch (Exception) { }  // Kasa's own short list stays in use
    }

    private bool BlocksAd(string host) => adFilters?.Blocks(host) ?? SiteSafety.IsAdHost(host);

    internal static string JsString(string text)
    {
        var sb = new System.Text.StringBuilder("\"");
        foreach (char c in text)
            sb.Append(c switch
            {
                '"' => "\\\"", '\\' => "\\\\", '\n' => "\\n", '\r' => "\\r", '<' => "\\u003c", '\u2028' => "\\u2028",
                '\u2029' => "\\u2029", _ => c.ToString()
            });
        return sb.Append('"').ToString();
    }

    private async void ShowPlayer(string? file)
    {
        if (player is { IsDisposed: false })
        {
            if (file is not null) player.AddFiles([file]);
            player.Activate();
            return;
        }
        if (openingPlayer) { Announce("Kasa Player is starting. Try again shortly."); return; }
        openingPlayer = true;
        try
        {
            var mediaEnvironment = await BrowserEnvironments.PlayerAsync(Data);
            if (IsDisposed || closing.IsCancellationRequested) return;
            player = new MediaPlayerWindow(mediaEnvironment, Data, file is null ? null : [file]);
            player.Show(this);
        }
        catch (Exception)
        {
            if (!IsDisposed) Announce("Could not open Kasa Player. Check WebView2 and try again.");
        }
        finally { openingPlayer = false; }
    }

    // Same URL is not sufficient: a same-address reload or switching away and back can replace
    // the document while an asynchronous accessibility operation is still running.
    internal static bool PageRequestMatches(long page, long selection, string source,
                                            long currentPage, long currentSelection, string currentSource)
        => page == currentPage && selection == currentSelection
           && string.Equals(source, currentSource, StringComparison.Ordinal);

    private Func<bool> CapturePageRequest(WebView2 view)
    {
        if (tabs.SelectedTab?.Tag is not TabState state || state.PageLoading || view.CoreWebView2 is not { } core)
            return () => false;
        long page = state.PageEpoch, selection = selectedTabEpoch;
        string source;
        try { source = core.Source; }
        catch (Exception) { return () => false; }
        return () =>
        {
            if (IsDisposed || closing.IsCancellationRequested || view.IsDisposed || ActiveView != view
                || state.PageLoading || !ReferenceEquals(tabs.SelectedTab?.Tag, state)) return false;
            try { return PageRequestMatches(page, selection, source, state.PageEpoch, selectedTabEpoch, core.Source); }
            catch (Exception) { return false; } // renderer or WebView closed while a request was pending
        };
    }

    private async Task ShowOutline()
    {
        if (outlining) return;
        if (ActiveView is not { CoreWebView2: not null } view)
        { Announce("Open a web page first."); return; }
        outlining = true;
        var Current = CapturePageRequest(view);
        try { if (Current()) await PageOutline.ShowAsync(this, view, Current);
            else Announce("Wait until the page finishes loading."); }
        catch (Exception) { if (Current()) Announce("Could not read the page outline."); }
        finally { outlining = false; }
    }

    private void ShowExtensions()
    {
        if (ActiveView?.CoreWebView2 is not { } core)
        { Announce("Wait until the browser is ready."); return; }
        using var manager = new ExtensionManager(core.Profile);
        manager.ShowDialog(this);
    }

    private void ShowConverter(string? file)
    {
        if (converter is { IsDisposed: false })
        {
            if (file is not null) converter.AddFromOutside(file);
            converter.Activate();
            return;
        }
        converter = new ConvertWindow(file is null ? null : [file], closing.Token);
        converter.Show(this);
    }

    private async Task InspectControls(bool formOnly = false)
    {
        if (inspectingControls || ActiveView is not { CoreWebView2: not null } view) return;
        inspectingControls = true;
        var IsCurrent = CapturePageRequest(view);
        try { if (IsCurrent()) await ControlInspector.InspectAsync(this, view, IsCurrent, RepairDirectory, formOnly);
            else Announce("Wait until the page finishes loading."); }
        catch (InvalidDataException error)
        {
            if (IsCurrent()) MessageBox.Show(this, error.Message, "Page controls");
        }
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

    internal static TabPage CreateDeferredTab(string? location)
    {
        var destination = IsWebAddress(location) ? location : null;
        var caption = destination is not null && Uri.TryCreate(destination, UriKind.Absolute, out var url)
            ? url.Host : "New tab";
        return new TabPage(caption) { Tag = new TabState(destination) { Deferred = true } };
    }

    private void StartSelectedTab()
    {
        if (starting || environment is null || closing.IsCancellationRequested
            || tabs.SelectedTab is not { Tag: TabState { Deferred: true } state } tab) return;
        // Claim the placeholder before any async call so rapidly switching tabs cannot start it twice.
        state.Deferred = false;
        _ = AddTab(state.Address, tab);
    }

    internal static int NextZoom(int current, int delta) =>
        delta == 0 ? 100 : Math.Max(50, Math.Min(300, current + delta));

    private void ChangeZoom(int delta)
    {
        if (tabs.SelectedTab?.Tag is not TabState state) return;
        try
        {
            var view = ActiveView;
            int current = state.Ready && !state.NeedsNewView && view is not null
                ? (int)Math.Round(view.ZoomFactor * 100) : state.ZoomPercent;
            int next = NextZoom(current, delta);
            if (state.Ready && !state.NeedsNewView && view is not null)
                view.ZoomFactor = next / 100.0;
            state.ZoomPercent = next;
            Announce($"Page zoom {next} percent.");
        }
        catch (Exception) { Announce("Could not change page zoom. Try again after the page opens."); }
    }

    private void ReopenClosedTab()
    {
        if (starting || environment is null)
        {
            Announce("Browser is still starting.");
            return;
        }
        if (closedTabs.Take() is not { } location)
        {
            Announce("No recently closed tabs.");
            return;
        }
        _ = AddTab(location);
    }

    private void SaveBookmark()
    {
        var core = ActiveView?.CoreWebView2;
        if (core is null || BrowserBookmarks.SafeUrl(core.Source, true) is null)
        { Announce("Open a regular website before bookmarking it."); return; }
        try
        {
            var entry = BookmarkWindow.Review(this, core.DocumentTitle, core.Source);
            if (entry is null) return;
            int added = bookmarks.Add([entry]);
            Announce(added > 0 ? "Bookmark saved." : "Bookmark already saved, or the bookmark limit was reached.");
        }
        catch (Exception) { Announce("Could not save the bookmark. Check available space and try again."); }
    }

    private void ShowHistory()
    {
        try
        {
            using var window = new BrowserHistoryWindow(history);
            if (window.ShowDialog(this) == DialogResult.OK && window.OpenAddress is { } url)
                _ = AddTab(url);
        }
        catch (Exception) { Announce("Could not open the local browsing history."); }
    }

    private void ShowSearchPreference()
    {
        try { searchPreference.Show(this); }
        catch (Exception) { Announce("Could not save the search engine preference."); }
    }

    private async Task ClearBrowsingData()
    {
        if (clearingData) return;
        if (ActiveView?.CoreWebView2 is not { } core)
        { Announce("Wait for the browser to start."); return; }
        clearingData = true;
        try { await BrowserPrivacy.ShowAsync(this, core.Profile, history, Announce); }
        catch (Exception) { if (!IsDisposed) Announce("Could not clear selected browsing data."); }
        finally { clearingData = false; }
    }

    private void ShowBookmarks()
    {
        try
        {
            using var window = new BookmarkWindow(bookmarks);
            if (window.ShowDialog(this) == DialogResult.OK && window.OpenAddress is { } url)
                _ = AddTab(url);
        }
        catch (Exception) { Announce("Could not open the bookmarks list."); }
    }

    private void ShowFind()
    {
        if (findWindow is { IsDisposed: false }) { findWindow.FocusSearch(); return; }
        if (ActiveView is not { CoreWebView2: not null } view || environment is null)
        { Announce("Open a web page before searching."); return; }
        try
        {
            var Current = CapturePageRequest(view);
            if (!Current()) { Announce("Wait until the page finishes loading."); return; }
            var window = new PageFindWindow(view.CoreWebView2, environment, Current, Announce);
            findWindow = window;
            window.FormClosed += (_, _) => { if (ReferenceEquals(findWindow, window)) findWindow = null; };
            window.Show(this);
        }
        catch (Exception) { Announce("Find on page needs a compatible Microsoft Edge WebView2 Runtime."); }
    }

    private async Task ShowReadingView()
    {
        if (readingPage) return;
        if (ActiveView is not { CoreWebView2: not null } view)
        { Announce("Open a web page before opening its reading view."); return; }
        readingPage = true;
        var Current = CapturePageRequest(view);
        try
        {
            if (!Current()) { Announce("Wait until the page finishes loading."); return; }
            var core = view.CoreWebView2;
            var snapshot = ReadingView.Read(await core.ExecuteScriptAsync(ReadingView.SnapshotScript));
            if (!Current()) return;
            if (string.IsNullOrWhiteSpace(snapshot.Text)) { Announce("No readable page text found."); return; }
            using var reader = new ReadingView(core.DocumentTitle, snapshot);
            reader.ShowDialog(this);
        }
        catch (Exception) { if (Current()) Announce("Could not prepare reading view."); }
        finally { readingPage = false; }
    }

    private async Task ShowMediaAccessibility()
    {
        if (reviewingMedia) return;
        if (ActiveView is not { CoreWebView2: not null } view)
        { Announce("Open a page with video or audio first."); return; }
        reviewingMedia = true;
        var Current = CapturePageRequest(view);
        try { if (Current()) await WebMediaAccessibility.ShowAsync(this, view, Current);
            else Announce("Wait until the page finishes loading."); }
        catch (Exception) { if (Current()) Announce("Could not access media on this page."); }
        finally { reviewingMedia = false; }
    }

    private async Task ShowVisualAids()
    {
        try
        {
            if (!visualAids.Show(this)) return;
            int epoch = ++visualAidEpoch;
            int preference = visualAids.Read();
            bool success = true;
            // Only already-created views; never initialize a background placeholder to apply cosmetic styles.
            var views = tabs.TabPages.Cast<TabPage>().SelectMany(t => t.Controls.OfType<WebView2>()).ToArray();
            foreach (var view in views)
            {
                if (IsDisposed || closing.IsCancellationRequested || epoch != visualAidEpoch) return;
                if (view.IsDisposed || view.CoreWebView2 is not { } core) continue;
                try { if (!await PageVisualAids.ApplyAsync(core, preference)) success = false; }
                catch (Exception) { success = false; }
            }
            if (!IsDisposed && epoch == visualAidEpoch) Announce(success ? "Page visual aids saved." :
                "Visual aids saved, but some page styles could not be applied.");
        }
        catch (Exception) { if (!IsDisposed) Announce("Could not save page visual aids."); }
    }

    private void ShowAppearance()
    {
        if (ActiveView?.CoreWebView2 is not { } core) { Announce("Wait for the browser to start."); return; }
        try { WebsiteAppearance.Show(this, core.Profile); }
        catch (Exception) { Announce("Could not change website appearance on this WebView2 Runtime."); }
    }

    private void SearchTabs()
    {
        var pages = tabs.TabPages.Cast<TabPage>().ToArray();
        if (pages.Length == 0) { Announce("No tabs open."); return; }
        using var dialog = new Form { Text = "Search open tabs", Width = 700, Height = 450,
            StartPosition = FormStartPosition.CenterParent, MinimizeBox = false };
        var filterLabel = new Label { Text = "Search open tabs", Dock = DockStyle.Top, AutoSize = true };
        var filter = new TextBox { Dock = DockStyle.Top, AccessibleName = "Search open tabs", TabIndex = 0 };
        var list = new ListBox { Dock = DockStyle.Fill, AccessibleName = "Matching open tabs", TabIndex = 1 };
        var bar = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true, TabIndex = 2 };
        var go = new Button { Text = "Switch to tab", AutoSize = true, DialogResult = DialogResult.OK };
        var cancel = new Button { Text = "Cancel", AutoSize = true, DialogResult = DialogResult.Cancel };
        bar.Controls.Add(go); bar.Controls.Add(cancel);
        dialog.Controls.Add(list); dialog.Controls.Add(filter); dialog.Controls.Add(filterLabel); dialog.Controls.Add(bar);
        dialog.AcceptButton = go; dialog.CancelButton = cancel;
        var matching = new List<TabPage>();
        void RefreshMatches()
        {
            matching.Clear(); list.BeginUpdate(); list.Items.Clear();
            for (int i = 0; i < pages.Length; i++)
            {
                var tab = pages[i];
                var safe = BrowserBookmarks.SafeUrl((tab.Tag as TabState)?.Address, false);
                string name = $"{i + 1}. {tab.Text}" + (safe is not null ? " — " + new Uri(safe).Host : "");
                if (name.IndexOf(filter.Text, StringComparison.CurrentCultureIgnoreCase) < 0) continue;
                matching.Add(tab); list.Items.Add(name);
            }
            if (matching.Count > 0) list.SelectedIndex = 0;
            list.EndUpdate(); go.Enabled = list.SelectedIndex >= 0;
        }
        filter.TextChanged += (_, _) => RefreshMatches();
        filter.KeyDown += (_, e) => { if (e.KeyCode == Keys.Down && list.Items.Count > 0)
            { list.Focus(); e.SuppressKeyPress = true; } };
        list.SelectedIndexChanged += (_, _) => go.Enabled = list.SelectedIndex >= 0;
        list.DoubleClick += (_, _) => { if (list.SelectedIndex >= 0) dialog.DialogResult = DialogResult.OK; };
        RefreshMatches(); dialog.Shown += (_, _) => filter.Focus();
        if (dialog.ShowDialog(this) == DialogResult.OK && list.SelectedIndex >= 0
            && tabs.TabPages.Contains(matching[list.SelectedIndex]))
        {
            tabs.SelectedTab = matching[list.SelectedIndex]; tabs.Focus();
        }
    }

    private void MoveTab(int step)
    {
        if (tabs.TabCount == 0) return;
        tabs.SelectedIndex = (tabs.SelectedIndex + step + tabs.TabCount) % tabs.TabCount;
        tabs.Focus();
    }

    private bool PageCanReceiveFocus =>
        tabs.SelectedTab?.Tag is TabState { Ready: true, NeedsNewView: false }
        && ActiveView is { IsDisposed: false, CoreWebView2: not null, CanFocus: true };

    private void MoveFocusRegion(int step)
    {
        var view = ActiveView;
        var region = view?.ContainsFocus == true ? 2 : tabs.ContainsFocus ? 1 : 0;
        foreach (int next in BrowserFocusOrder.NextRegions(region, step, tabs.TabCount > 0 && tabs.CanFocus,
                                                           PageCanReceiveFocus))
        {
            bool focused = next switch
            {
                0 => address.Focus(),
                1 => tabs.Focus(),
                2 => TryFocusPage(),
                _ => false
            };
            if (focused) return;
        }
    }

    private bool TryFocusPage()
    {
        return PageCanReceiveFocus && ActiveView is { } view && (view.ContainsFocus || view.Focus());
    }

    private void FocusPage()
    {
        if (!TryFocusPage())
        {
            address.Focus();
            Announce("Page is not ready for keyboard focus.");
        }
    }

    private void SaveSession()
    {
        if (starting || !restoreTabs.Checked || !session.OwnsSession) return;
        var snapshot = TabSession.Capture(tabs.TabPages.Cast<TabPage>()
            .Select(tab => tab.Tag is TabState state ? state.PendingAddress ?? state.Address : null), tabs.SelectedIndex);
        if (!session.Write(snapshot)) status.Text = "Could not save open tabs.";
    }

    private async Task ReloadCurrent()
    {
        if (reopening || tabs.SelectedTab is not { Tag: TabState state } tab) return;
        state.RetryUsed = false;
        if (!state.Ready && !state.NeedsNewView)
        {
            Announce("This tab is still starting.");
            return;
        }
        if (!state.NeedsNewView)
        {
            try
            {
                ActiveView?.CoreWebView2?.Reload();
                return;
            }
            catch (Exception) { state.NeedsNewView = true; }
        }
        reopening = true;
        try
        {
            environment = await BrowserEnvironments.BrowserAsync(Data);
            await AddTab(state.Address, tab);
        }
        catch (Exception)
        {
            status.Text = "Kasa Browser could not reopen this tab. Restart the browser and restore saved tabs.";
        }
        finally { reopening = false; }
    }

    private async Task AddTab(string? location, TabPage? existing = null)
    {
        if (environment is null || IsDisposed || closing.IsCancellationRequested)
        {
            if (!IsDisposed) status.Text = "Browser is still starting. Try again shortly.";
            return;
        }
        if (existing is not null && (existing.IsDisposed || !tabs.TabPages.Contains(existing))) return;
        var tab = existing ?? new TabPage("New tab");
        var previous = existing?.Tag as TabState;
        var state = new TabState(IsWebAddress(location) ? location : null)
        {
            ZoomPercent = previous?.ZoomPercent ?? 100,
            PendingAddress = previous?.PendingAddress
        };
        tab.Tag = state;
        if (existing is not null)
        {
            foreach (var old in tab.Controls.OfType<WebView2>().ToArray())
            {
                tab.Controls.Remove(old);
                old.Dispose();
            }
        }
        var view = new WebView2 { Dock = DockStyle.Fill, AccessibleName = "Web page", TabStop = true };
        tab.Controls.Add(view);
        if (existing is null)
        {
            tabs.TabPages.Add(tab);
            tabs.SelectedTab = tab;
            // Focus only as a direct part of creating the tab, never after asynchronous initialization.
            if (!starting) address.Focus();
        }
        bool Alive() => !IsDisposed && !closing.IsCancellationRequested && !tab.IsDisposed
            && !view.IsDisposed && ReferenceEquals(tab.Tag, state) && tabs.TabPages.Contains(tab);
        try
        {
            await view.EnsureCoreWebView2Async(environment);
            if (!Alive()) return;
            var core = view.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;  // pages can never reach Kasa or the computer
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.IsReputationCheckingRequired = true;  // Microsoft Defender SmartScreen: phishing and malware
            try { core.Profile.PreferredTrackingPreventionLevel = CoreWebView2TrackingPreventionLevel.Balanced; }
            catch (Exception) { }  // older WebView2 runtimes
            AddSafety(core, Alive, () => tabs.SelectedTab == tab);
            Directory.CreateDirectory(DocumentFolder);
            core.SetVirtualHostNameToFolderMapping(DocumentsHost, DocumentFolder, CoreWebView2HostResourceAccessKind.Deny);
            string? opening = null;  // the page this tab is opening (never blocked, even on a listed host)
            ulong? navigationId = null;
            core.NavigationStarting += (_, e) =>
            {
                state.InvalidatePage();
                state.PageLoading = true;
                opening = e.Uri; navigationId = e.NavigationId;
                if (tabs.SelectedTab == tab) findWindow?.Close();
            };
            core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += (_, e) =>
            {
                if (!blockAds.Checked || !Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out var uri)) return;
                // A page you asked for yourself always opens; what it loads from ad servers does not.
                if (e.ResourceContext == CoreWebView2WebResourceContext.Document && e.Request.Uri == opening) return;
                if (BlocksAd(uri.Host))
                    e.Response = environment.CreateWebResourceResponse(null, 403, "Blocked by Kasa", "");
            };
            core.NewWindowRequested += (_, e) =>
            {
                if (!Alive()) { e.Handled = true; return; }
                if (!blockAds.Checked) return;
                e.Handled = true;
                string destination = e.Uri;
                if (e.IsUserInitiated && IsWebAddress(destination))
                    BeginInvoke((Action)(() => { if (Alive() && tabs.SelectedTab == tab) _ = AddTab(destination); }));
            };
            core.DownloadStarting += (_, e) =>
            {
                // Kasa's own downloads list replaces WebView2's pop-up, which a screen reader cannot follow well.
                e.Handled = true;
                string name = Path.GetFileName(e.ResultFilePath);
                if (!SiteSafety.ProgramFiles.Contains(Path.GetExtension(name)))
                {
                    downloads.Track(e.DownloadOperation);
                    return;
                }
                // A program or script: only with a yes, so a page cannot drop one unnoticed.
                string from = Uri.TryCreate(e.DownloadOperation.Uri, UriKind.Absolute, out var u) ? u.Host : "a website";
                var deferral = e.GetDeferral();
                BeginInvoke((Action)(() =>
                {
                    try
                    {
                        var answer = MessageBox.Show(this, $"{name} is a program file from {from}. Programs can harm your "
                            + "computer. Only keep it if you trust this site and meant to download it. Keep it?",
                            "Kasa safety warning", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2);
                        if (answer == DialogResult.Yes) downloads.Track(e.DownloadOperation);
                        else { e.Cancel = true; Announce($"{name} was not downloaded."); }
                    }
                    finally { deferral.Complete(); }
                }));
            };
            core.DocumentTitleChanged += (_, _) =>
            {
                if (!Alive()) return;
                tab.Text = string.IsNullOrWhiteSpace(core.DocumentTitle) ? "Web page" : core.DocumentTitle;
                UpdateTitle();
            };
            core.SourceChanged += async (_, e) =>
            {
                if (!Alive()) return;
                if (state.CanUpdateAddress(tabs.SelectedTab == tab, address.Modified))
                    address.Text = view.Source?.AbsoluteUri ?? "";
                if (!e.IsNewDocument)
                {
                    state.InvalidatePage();
                    if (tabs.SelectedTab == tab) findWindow?.Close();
                    if (IsWebAddress(core.Source)) { state.Address = core.Source; SaveSession();
                        if (tabs.SelectedTab == tab) history.QueueVisit(core.Source); }
                    await ApplySavedLabels(core, tab);
                }
            };
            core.DOMContentLoaded += async (_, e) =>
            {
                if (!Alive() || navigationId != e.NavigationId) return;
                try { await PageVisualAids.ApplyAsync(core, visualAids.Read()); }
                catch (Exception) { } // a site, navigation or renderer may prevent cosmetic styles
            };
            core.NavigationCompleted += async (_, e) =>
            {
                if (!Alive() || navigationId != e.NavigationId) return;
                state.PageLoading = false;
                if (e.IsSuccess && IsWebAddress(core.Source))
                {
                    if (state.Address != core.Source) state.RetryUsed = false;
                    state.Address = core.Source;
                    SaveSession();
                    if (tabs.SelectedTab == tab) history.QueueVisit(core.Source);
                }
                if (tabs.SelectedTab == tab) status.Text = e.IsSuccess ? "Page loaded" : $"Page could not load: {e.WebErrorStatus}";
                if (e.IsSuccess) await ApplySavedLabels(core, tab);
            };
            core.ProcessFailed += (_, e) =>
            {
                if (!Alive()) return;
                state.InvalidatePage();
                state.PageLoading = false;
                if (tabs.SelectedTab == tab) findWindow?.Close();
                if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
                    state.NeedsNewView = true;
                if (!state.NeedsNewView && !state.RetryUsed
                    && e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited
                    && state.Address is not null)
                {
                    state.RetryUsed = true;
                    if (tabs.SelectedTab == tab) status.Text = "The web page closed unexpectedly. Reloading it once.";
                    BeginInvoke((Action)(() =>
                    {
                        if (view.IsDisposed || state.NeedsNewView) return;
                        try { core.Reload(); }
                        catch (Exception)
                        {
                            state.NeedsNewView = true;
                            if (tabs.SelectedTab == tab) status.Text = "Press F5 to reopen the web page.";
                        }
                    }));
                }
                else if (tabs.SelectedTab == tab) status.Text = "The web page stopped responding. Press F5 to reopen it.";
            };
            await core.AddScriptToExecuteOnDocumentCreatedAsync(YoutubeSkip);
            if (!Alive()) return;
            await core.AddScriptToExecuteOnDocumentCreatedAsync(FacebookSponsored);
            if (!Alive()) return;
            await core.AddScriptToExecuteOnDocumentCreatedAsync(LabelRepairScript(repairLabels.Checked));
            if (!Alive()) return;
            blockAds.CheckedChanged += UpdateSkip;
            muteAds.CheckedChanged += UpdateSkip;
            repairLabels.CheckedChanged += UpdateRepair;
            view.Disposed += (_, _) =>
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
                HideAdBoxes();
            };
            void HideAdBoxes()
            {
                // The page's ad boxes, by the lists' element rules: hidden boxes are never read by a screen reader.
                if (!blockAds.Checked || adFilters is not { } filters) return;
                if (!Uri.TryCreate(core.Source, UriKind.Absolute, out var page) || page.Scheme != "https") return;
                string css = filters.HidingCss(page.Host);
                if (css.Length == 0) return;
                _ = core.ExecuteScriptAsync("(() => { if (document.getElementById('kasa-adguard')) return; "
                    + "const s = document.createElement('style'); s.id = 'kasa-adguard'; s.textContent = "
                    + JsString(css) + "; (document.head || document.documentElement).appendChild(s); })()");
            }
            // Native page zoom, not CSS injection. Keep the requested zoom on newly opened or recovered views.
            try { view.ZoomFactor = state.ZoomPercent / 100.0; }
            catch (Exception) { /* Zoom must not prevent the page from opening. */ }
            state.Ready = true;
            string? target = state.TakeInitialAddress(location);
            if (IsWebAddress(target)) core.Navigate(target!);
        }
        catch (Exception)
        {
            if (!Alive()) return;
            bool selected = tabs.SelectedTab == tab;
            if (existing is null)
            {
                tabs.TabPages.Remove(tab);
                tab.Dispose();
            }
            else
            {
                state.NeedsNewView = true;
                state.Ready = false;
                tab.Controls.Remove(view);
                view.Dispose();
            }
            if (selected) Announce(existing is null ? "Could not initialize a browser tab. Try opening it again."
                : "Could not initialize this tab. Press F5 to retry.");
        }
    }

    private async Task ApplySavedLabels(CoreWebView2 core, TabPage tab)
    {
        try
        {
            string? page = RepairProfile.PageKey(core.Source);
            var profile = page is null ? null : RepairProfile.Read(RepairDirectory, page);
            await RepairProfile.Apply(core, profile);
        }
        catch (Exception)
        {
            if (!tab.IsDisposed && tabs.SelectedTab == tab) status.Text = "Kasa could not apply saved page labels.";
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

    internal static bool IsWebAddress(string? value) =>
        Uri.TryCreate(value, UriKind.Absolute, out var uri) && uri.Scheme is "http" or "https";

    /// <summary>A link pasted with words around it, such as a chat message ("https://www.vmix.com/ to quoted
    /// message from ..."), opens the link alone, not the whole message as one address.</summary>
    internal static string AddressFrom(string input)
    {
        input = (input ?? "").Trim();
        if (!input.Any(char.IsWhiteSpace)) return input;
        var words = input.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        foreach (var word in words)
        {
            string w = word.Trim('<', '>', '"', '\'', '(').TrimEnd('.', ',', ';', ':', ')', '!', '?');
            if ((w.StartsWith("http://", StringComparison.OrdinalIgnoreCase) ||
                 w.StartsWith("https://", StringComparison.OrdinalIgnoreCase)) && IsWebAddress(w))
                return w;
        }
        foreach (var word in words)
        {
            string w = word.Trim('<', '>', '"', '\'', '(').TrimEnd('.', ',', ';', ':', ')', '!', '?');
            if (w.StartsWith("www.", StringComparison.OrdinalIgnoreCase) && w.IndexOf('.', 4) > 4)
                return "https://" + w;
        }
        return input;
    }

    private void Navigate(string input)
    {
        if (tabs.SelectedTab?.Tag is not TabState state || starting)
        {
            status.Text = "Browser is still starting. Try again shortly.";
            return;
        }
        var core = ActiveView?.CoreWebView2;
        input = AddressFrom(input);
        if (input.Length == 0) return;
        if (!IsWebAddress(input))
            input = !input.Any(char.IsWhiteSpace) && input.Contains(".") && !input.Contains(":")
                ? "https://" + input
                : BrowserSearchPreference.SearchUrl(searchPreference.Read(), input);
        state.RetryUsed = false;
        if (state.NeedsNewView)
        {
            Announce("This tab needs to be reopened. Press F5.");
            return;
        }
        if (!state.Ready || core is null)
        {
            state.PendingAddress = input;
            address.Modified = false;
            Announce("Opening when the tab is ready.");
            return;
        }
        try
        {
            core.Navigate(input);
            address.Modified = false;
            ActiveView?.Focus();
        }
        catch (Exception) { Announce("Could not open this address. Check it and try again."); }
    }

    private void UpdateTitle() => Text = tabs.SelectedTab is { } tab ? $"{tab.Text} - Kasa Browser" : "Kasa Browser";

    private void CloseTab()
    {
        if (tabs.SelectedTab is not { } tab) { Close(); return; }
        if (tab.Tag is TabState state) closedTabs.Remember(state.PendingAddress ?? state.Address);
        tabs.TabPages.Remove(tab);
        tab.Dispose();
        SaveSession();
        if (tabs.TabCount == 0) Close();
        else tabs.Focus();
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

/// <summary>Window-local recovery only: no browsing history or sensitive query strings are written to disk.</summary>
internal sealed class ClosedTabHistory
{
    private const int Limit = 20;
    private readonly List<string> entries = new();

    internal void Remember(string? location)
    {
        if (location is null || location.Length > 8192 || !Uri.TryCreate(location, UriKind.Absolute, out var uri)
            || uri.Scheme is not ("http" or "https") || !string.IsNullOrEmpty(uri.UserInfo)) return;
        entries.Add(location);
        if (entries.Count > Limit) entries.RemoveAt(0);
    }

    internal string? Take()
    {
        if (entries.Count == 0) return null;
        var last = entries[entries.Count - 1];
        entries.RemoveAt(entries.Count - 1);
        return last;
    }
}
