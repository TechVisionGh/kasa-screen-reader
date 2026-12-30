using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class BrowserSelfTest
{
    internal static int Run(string? log)
    {
        string directory = Compat.CreateTempDirectory("kasa-browser-test-");
        int result = 1;
        using var window = new Form { Text = "Kasa Browser self-test", Width = 640, Height = 480 };
        using var view = new WebView2 { Dock = DockStyle.Fill };
        using var timer = new System.Windows.Forms.Timer { Interval = 60000 };
        window.Controls.Add(view);
        timer.Tick += (_, _) => { Record("Timed out waiting for WebView2."); window.Close(); };
        window.Shown += async (_, _) =>
        {
            timer.Start();
            try
            {
                VerifySession(directory);
                VerifyTabNavigation();
                VerifyBrowserAccessibilityControls();
                VerifyBrowserChrome();
                VerifyBrowserFocusOrder();
                VerifyBookmarks(directory);
                VerifyHistoryAndSearch(directory);
                VerifyVisualAidPreferences(directory);
                VerifyBrowserActivity();
                VerifyBrowserCommandGuide();
                VerifySafety();
                VerifyAdFilters(directory);
                VerifyFiles(directory);
                await Verify(view, directory);
                Record("WebView2 verified missing-label recovery, control focus, and ad settings on local pages.");
                Record("Tab session verified safe URL storage, selected-tab restoration, and exclusive writes.");
                Record("Browser accessibility controls verified deferred tab placeholders, bounded zoom and in-memory closed-tab recovery.");
                Record("Browser focus order verified unique toolbar indices and forward/reverse traversal with unavailable tabs and page.");
                Record("Page outline focus, dynamic label recovery and local extension install, disable, enable and removal verified.");
                Record("Bookmarks verified local persistence, duplicate handling, privacy and safe HTML import/export.");
                Record("Local reading view, native find match count, and WebView2 light/dark website preference verified.");
                Record("Web media authored captions, timed transcript, explicit seek and site-provided interpreter synchronization verified.");
                Record("Opt-in history, stale-visit invalidation, search provider and selected WebView2 site data clearing verified.");
                Record("Optional focus highlight, link underlines and reduced CSS motion verified, including preference persistence and reversible styles.");
                Record("Optional browser status history verified: off by default, bounded, deduplicated, clearable and erased when disabled.");
                Record("Browser command guide verified case-insensitive command and shortcut discovery.");
                Record("Repair profile verified local persistence, restoration, and rejection of mismatched or unexpected data.");
                Record("Dynamic label recovery verified focus-time repair, sensitive-field restoration and author-label preservation.");
                Record("Form guidance verified required fields, error messages, step indicators, linked uploads, and date entry without submission.");
                Record("Component form search, readonly state, protected field exclusion and stale element focus verified.");
                Record("Downloads list verified a real download to completion, its spoken line, and history kept between sessions.");
                Record("Media player verified playback, subtitles, seeking, and the position and bookmark kept between sessions.");
                Record("Site safety verified look-alike, number-address, disguised-name and insecure-password warnings, program-file and ad-server lists.");
                Record("Document workspace verified Word, Excel, EPUB, CSV, RTF and HTML: headings, lists, table headers, text export, and no scripts, frames, links or handlers.");
                Record("File manager verified listing, descriptions, names, search, ZIP and tar extraction, and refusal of archives that write outside their folder.");
                result = 0;
            }
            catch (Exception exception)
            {
                Record(exception.ToString());
            }
            finally { window.Close(); }
        };
        Application.Run(window);
        view.Dispose();
        try { Directory.Delete(directory, recursive: true); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        return result;

        void Record(string message)
        {
            if (!string.IsNullOrEmpty(log)) File.AppendAllText(log, message + Environment.NewLine);
        }
    }

    private static void VerifyBrowserCommandGuide()
    {
        var all = BrowserCommandGuide.Search(null);
        if (all.Length < 30 || all.Select(x => x.Shortcut).Distinct(StringComparer.OrdinalIgnoreCase).Count() != all.Length)
            throw new InvalidOperationException("Missing or duplicate browser shortcut.");
        if (BrowserCommandGuide.Search("STATUS f8").Single().Shortcut != "Ctrl+Shift+F8"
            || BrowserCommandGuide.Search("page outline").Single().Shortcut != "Ctrl+Shift+F9"
            || BrowserCommandGuide.Search("does-not-exist").Length != 0
            || BrowserCommandGuide.Search("  ").Length != all.Length
            || all.Any(x => x.Shortcut == "Ctrl+Alt+N")
            || BrowserCommandGuide.Search("cTrL+ShIfT+F8").Single().Name != "Browser status and activity")
            throw new InvalidOperationException("Browser shortcut search or NVDA startup shortcut isolation failed.");
    }

    private static void VerifyBrowserActivity()
    {
        var activity = new BrowserActivity();
        activity.Record("not retained");
        if (activity.Enabled || activity.Snapshot().Length != 0)
            throw new InvalidOperationException("Browser status history retained data before opt-in.");
        activity.SetEnabled(true);
        activity.Record("download finished"); activity.Record("download finished");
        if (activity.Snapshot().Length != 1)
            throw new InvalidOperationException("Duplicate status messages were retained.");
        for (int i = 0; i < 60; i++) activity.Record("Notice " + i);
        if (activity.Snapshot().Length != BrowserActivity.Limit || activity.Snapshot()[0] != "Notice 59"
            || activity.Snapshot()[49] != "Notice 10")
            throw new InvalidOperationException("Browser activity history exceeded its bound or lost order.");
        activity.Record(new string('a', 2000));
        if (activity.Snapshot()[0].Length != BrowserActivity.MaxText)
            throw new InvalidOperationException("Browser activity message limit failed.");
        activity.Clear();
        if (!activity.Enabled || activity.Snapshot().Length != 0)
            throw new InvalidOperationException("Clearing activity unexpectedly changed its setting.");
        activity.Record("notice after clearing"); activity.SetEnabled(false); activity.Record("not retained");
        if (activity.Enabled || activity.Snapshot().Length != 0)
            throw new InvalidOperationException("Disabling activity did not clear history.");
    }

    private static void VerifyTabNavigation()
    {
        var state = new BrowserWindow.TabState("https://initial.invalid/");
        state.PendingAddress = "https://first.invalid/";
        state.PendingAddress = "https://latest.invalid/";
        if (state.TakeInitialAddress(state.Address) != "https://latest.invalid/" || state.PendingAddress is not null)
            throw new InvalidOperationException("Tab initialization lost the latest requested address.");
        if (state.CanUpdateAddress(true, true) || state.CanUpdateAddress(false, false)
            || !state.CanUpdateAddress(true, false))
            throw new InvalidOperationException("A background tab or load could overwrite the address draft.");
        long page = state.PageEpoch;
        const string source = "https://initial.invalid/";
        if (!BrowserWindow.PageRequestMatches(page, 3, source, page, 3, source))
            throw new InvalidOperationException("Current document request was rejected.");
        state.InvalidatePage();
        if (BrowserWindow.PageRequestMatches(page, 3, source, state.PageEpoch, 3, source)
            || BrowserWindow.PageRequestMatches(page, 3, source, page, 5, source)
            || BrowserWindow.PageRequestMatches(page, 3, source, page, 3, source + "#changed"))
            throw new InvalidOperationException("A same-address reload, tab switch or changed URL left a stale request valid.");
    }

    private static void VerifyBrowserFocusOrder()
    {
        using var toolbar = new FlowLayoutPanel();
        toolbar.Controls.Add(new TextBox { TabIndex = 5 });
        toolbar.Controls.Add(new Button { TabIndex = 5 });
        toolbar.Controls.Add(new CheckBox { TabIndex = 2 });
        BrowserFocusOrder.AssignToolbarIndices(toolbar);
        if (!toolbar.Controls.Cast<Control>().Select(child => child.TabIndex).SequenceEqual(new[] { 0, 1, 2 }))
            throw new InvalidOperationException("Toolbar tab order is not unique or does not follow insertion order.");
        if (!BrowserFocusOrder.NextRegions(0, 1, true, true).SequenceEqual(new[]{1,2,0})
            || !BrowserFocusOrder.NextRegions(0, -1, true, true).SequenceEqual(new[]{2,1,0})
            || !BrowserFocusOrder.NextRegions(1, 1, true, false).SequenceEqual(new[]{0,1})
            || !BrowserFocusOrder.NextRegions(0, -1, true, false).SequenceEqual(new[]{1,0})
            || !BrowserFocusOrder.NextRegions(0, 1, false, false).SequenceEqual(new[]{0}))
            throw new InvalidOperationException("Focus region cycling did not wrap or skip unavailable regions.");
    }

    private static string MenuText(ToolStripItem item) => item.Text.Replace("&","").TrimEnd('.');

    private static void VerifyMenu(Form form, params string[] names)
    {
        if(form.MainMenuStrip is not { } menu || menu.AccessibleName.Length==0 ||
           !menu.Items.Cast<ToolStripItem>().Select(MenuText).SequenceEqual(names))
            throw new InvalidOperationException("Native application menu hierarchy or accessible name is missing.");
        foreach(var group in menu.Items.OfType<ToolStripMenuItem>())
            if(group.DropDownItems.Count==0 ||
               group.DropDownItems.OfType<ToolStripMenuItem>().Any(x=>string.IsNullOrWhiteSpace(MenuText(x))))
                throw new InvalidOperationException("A native menu group contains an inaccessible command.");
    }

    private static void VerifyBrowserChrome()
    {
        using(var browser=new BrowserWindow(null))
        {
            VerifyMenu(browser,"File","Navigate","View","Accessibility","Bookmarks","Media","Settings","Help");
            var toolbar=browser.Controls.Find("NavigationToolbar",true).SingleOrDefault();
            if(toolbar is not TableLayoutPanel || toolbar.Controls.Count!=6 ||
                !toolbar.Controls.Cast<Control>().Select(c=>c.AccessibleName).SequenceEqual(
                    new[]{"Back","Forward","Reload","Address or search","Go","New tab"}) ||
                !toolbar.Controls.Cast<Control>().Select(c=>c.TabIndex).SequenceEqual(Enumerable.Range(0,6)))
                throw new InvalidOperationException("Browser compact toolbar or keyboard order regressed.");
            var all=browser.MainMenuStrip!.Items.OfType<ToolStripMenuItem>()
                .SelectMany(x=>x.DropDownItems.OfType<ToolStripMenuItem>()).ToArray();
            foreach(string command in new[]{"Open document","Files","Save accessible copy","Export text","Focus page",
                "Focus tabs","Page controls","Form fields","Page outline","Download media","Downloads","Open Kasa Player",
                "Convert media","Extensions","Manage bookmarks","Search tabs","Find on page","Reading view","Website appearance",
                "Media accessibility","Browsing history","Search engine","Clear browsing data","Page visual aids",
                "Browser status and activity","Browser command guide","Large browser controls"})
                if(!all.Any(x=>MenuText(x)==command))throw new InvalidOperationException("Menu command missing: "+command);
            foreach(string command in new[]{"Block ads and unwanted pop-ups","Mute detected YouTube ads",
                "Recover missing control labels","Restore tabs at startup","Large browser controls"})
                if(!all.Any(x=>MenuText(x)==command && x.CheckOnClick))throw new InvalidOperationException("Native checked setting missing: "+command);
        }
        using var window=new Form {Text="Menu interaction test"};
        var menu=KasaChrome.Menu(window,"Test application menu");
        int invoked=0;
        var check=KasaChrome.Toggle("Toggle");
        KasaChrome.Group(menu,"&File",KasaChrome.Command("Command",()=>invoked++),check);
        window.Controls.Add(menu);
        window.Show(); Application.DoEvents();
        if(!KasaChrome.OpenFirst(menu) || menu.Items[0] is not ToolStripMenuItem root || !root.DropDown.Visible || invoked!=0)
            throw new InvalidOperationException("Opening a menu did not expose its commands without invoking them.");
        root.HideDropDown();
        check.PerformClick();
        if(!check.Checked || invoked!=0)throw new InvalidOperationException("Native checkable menu command did not toggle.");
        window.Close();
    }

    private static void VerifyPlayerChrome(MediaPlayerWindow player)
    {
        VerifyMenu(player,"File","Playback","Sound","Captions","Bookmarks","Help");
        var transport=player.Controls.Find("PlaybackToolbar",true).SingleOrDefault();
        if(transport is not FlowLayoutPanel || !transport.Controls.OfType<Button>().Select(c=>c.AccessibleName)
           .SequenceEqual(new[]{"Previous","Play / pause","Next","Stop"}))
            throw new InvalidOperationException("Player transport row contains missing or excessive controls.");
        var all=player.MainMenuStrip!.Items.OfType<ToolStripMenuItem>()
            .SelectMany(x=>x.DropDownItems.OfType<ToolStripMenuItem>()).ToArray();
        foreach(string command in new[]{"Add files","Remove selected file","Convert media","Go to time","Sound settings",
            "Volume up","Volume down","Transcript","Load caption or description file","Read embedded captions",
            "Generate speech captions","Cancel caption task","Save captions or descriptions","Save current video frame for description",
            "Add bookmark","Review bookmarks","Keyboard help"})
            if(!all.Any(x=>MenuText(x)==command))throw new InvalidOperationException("Player menu command missing: "+command);
        foreach(string command in new[]{"Repeat","Shuffle","Read subtitles aloud","Lower volume for speech and keys"})
            if(!all.Any(x=>MenuText(x)==command && x.CheckOnClick))throw new InvalidOperationException("Player native checkable command missing: "+command);
    }

    private static void VerifyBrowserAccessibilityControls()
    {
        // Restoring even many saved tabs must not create any WebView2 controls for unselected tabs.
        using var tabs = new TabControl();
        for (int i = 0; i < 20; i++)
            tabs.TabPages.Add(BrowserWindow.CreateDeferredTab($"https://site{i}.invalid/page"));
        foreach (TabPage tab in tabs.TabPages)
            if (tab.Controls.Count != 0 || tab.Tag is not BrowserWindow.TabState { Deferred: true, Ready: false })
                throw new InvalidOperationException("Restored tab eagerly started a browser view.");
        using var blank = BrowserWindow.CreateDeferredTab(null);
        if (blank.Tag is not BrowserWindow.TabState { Address: null, Deferred: true })
            throw new InvalidOperationException("A new deferred tab is not blank.");
        if (BrowserWindow.NextZoom(100, 25) != 125 || BrowserWindow.NextZoom(300, 25) != 300
            || BrowserWindow.NextZoom(50, -25) != 50 || BrowserWindow.NextZoom(250, 0) != 100)
            throw new InvalidOperationException("Page zoom bounds or reset failed.");
        var history = new ClosedTabHistory();
        history.Remember("file:///C:/private.txt");
        history.Remember("https://user:secret@site.invalid/");
        if (history.Take() is not null)
            throw new InvalidOperationException("Closed-tab history retained unsafe URLs.");
        for (int i = 0; i < 21; i++) history.Remember($"https://site.invalid/{i}?q=value");
        for (int i = 20; i >= 1; i--)
            if (history.Take() != $"https://site.invalid/{i}?q=value")
                throw new InvalidOperationException("Closed tabs did not reopen in reverse order.");
        if (history.Take() is not null)
            throw new InvalidOperationException("Closed-tab history exceeded its limit.");
    }

    private static void VerifyHistoryAndSearch(string directory)
    {
        var data=Path.Combine(directory,"history-test");
        var history=new BrowserHistory(data);
        if(history.Enabled || history.Generation() is not null)throw new InvalidOperationException("History recording must default off.");
        history.Record("https://example.com/ignored",null,DateTime.UtcNow);
        if(history.Read().Length!=0)throw new InvalidOperationException("History stored a visit without opt-in.");
        history.SetEnabled(true);
        var generation=history.Generation();
        history.Record("https://example.com/article?secret=one#token",generation,DateTime.UtcNow);
        history.Record("https://user:pass@example.com/",generation,DateTime.UtcNow);
        history.Record("https://kasa-documents.invalid/local.html",generation,DateTime.UtcNow);
        if(history.Read().Length!=1||history.Read()[0].Url!="https://example.com/article")
            throw new InvalidOperationException("History stored an unsafe URL or retained query data.");
        history.Clear();
        history.Record("https://example.com/old-queued",generation,DateTime.UtcNow);
        if(history.Read().Length!=0||history.Generation()==generation)
            throw new InvalidOperationException("A cleared history was recreated by a stale visit.");
        history.Record("https://example.com/new",history.Generation(),DateTime.UtcNow);
        history.Remove("https://example.com/new");
        if(history.Read().Length!=0)throw new InvalidOperationException("Could not remove history entry.");
        generation=history.Generation();history.SetEnabled(false);
        history.Record("https://example.com/after-opt-out",generation,DateTime.UtcNow);
        if(history.Enabled||history.Read().Length!=0)throw new InvalidOperationException("History opt-out failed.");
        var search=new BrowserSearchPreference(data);
        if(search.Read()!="Bing")throw new InvalidOperationException("Default search provider changed.");
        search.Write("DuckDuckGo");
        if(new BrowserSearchPreference(data).Read()!="DuckDuckGo"
            ||BrowserSearchPreference.SearchUrl("DuckDuckGo","A & B")!="https://duckduckgo.com/?q=A%20%26%20B"
            ||BrowserSearchPreference.SearchUrl("Google","test")!="https://www.google.com/search?q=test")
            throw new InvalidOperationException("Search choice was not persisted or query was not safely encoded.");
    }

    private static void VerifyBookmarks(string directory)
    {
        var store = new BrowserBookmarks(Path.Combine(directory, "bookmarks-test"));
        var safe = BrowserBookmarks.SafeUrl("https://example.com/article?token=secret#private", false);
        if (safe != "https://example.com/article"
            || BrowserBookmarks.SafeUrl("https://user:secret@example.com/", true) is not null
            || BrowserBookmarks.SafeUrl("javascript:alert(1)", true) is not null
            || BrowserBookmarks.SafeUrl("https://kasa-documents.invalid/private.html", true) is not null)
            throw new InvalidOperationException("Bookmark URL privacy or scheme validation failed.");
        if (store.Add([new("First", safe!), new("Duplicate", safe!), new("Unsafe", "file:///C:/secret")]) != 1
            || store.Read().Length != 1 || store.Read()[0].Title != "First")
            throw new InvalidOperationException("Bookmark storage did not deduplicate or reject unsafe addresses.");
        string source = Path.Combine(directory, "import-bookmarks.html");
        File.WriteAllText(source, """
            <!DOCTYPE NETSCAPE-Bookmark-file-1>
            <DL><p>
            <DT><A HREF="https://example.com/other?q=one&amp;second=two#part">Second &amp; third</A>
            <DT><A HREF="javascript:alert(1)">Unsafe</A>
            <DT><A HREF="https://example.com/article">Duplicate</A>
            </DL><p>
            """);
        var imported = BrowserBookmarks.ImportHtml(source, false);
        if (imported.Length != 2 || imported[0].Url != "https://example.com/other" || imported[0].Title != "Second & third"
            || store.Add(imported) != 1 || store.Read().Length != 2)
            throw new InvalidOperationException("Bookmark import did not respect privacy and deduplication.");
        var exact = BrowserBookmarks.ImportHtml(source, true);
        if (!exact[0].Url.Contains("?q=one&second=two#part"))
            throw new InvalidOperationException("Explicit preservation of URL parameters failed.");
        string export = Path.Combine(directory, "export-bookmarks.html");
        BrowserBookmarks.ExportHtml(export, store.Read());
        if (BrowserBookmarks.ImportHtml(export, true).Length != 2
            || !File.ReadAllText(export).Contains("Second &amp; third"))
            throw new InvalidOperationException("Bookmark HTML export did not safely round trip.");
        store.Remove(safe!);
        if (store.Read().Length != 1 || new BrowserBookmarks(Path.Combine(directory, "bookmarks-test")).Read().Length != 1)
            throw new InvalidOperationException("Bookmark removal was not durable.");
    }

    private static void VerifySession(string directory)
    {
        var snapshot = TabSession.Capture(
            ["https://first.invalid/article?session=private#token", "about:blank",
             "https://user:password@credentials.invalid/", "https://www.youtube.com/watch?v=a1B2c3D4e5F"], 3);
        using var writer = new TabSession(directory);
        if (!writer.Write(snapshot)) throw new InvalidOperationException("Could not save the tab session.");
        using var secondary = new TabSession(directory);
        if (secondary.OwnsSession || secondary.Write(new([], 0)))
            throw new InvalidOperationException("A second browser window overwrote the first session.");
        var restored = writer.Read();
        if (restored.Selected != 1 || !restored.Addresses.SequenceEqual(
                ["https://first.invalid/article", "https://www.youtube.com/watch?v=a1B2c3D4e5F"]))
            throw new InvalidDataException("Restoring tabs did not preserve the selected page or protect URL details.");
        if (!writer.Write(new(["https://site.invalid/page?token=private#secret", "file:///C:/private.txt"], 99)))
            throw new InvalidOperationException("Could not save the sanitized raw session.");
        string stored = File.ReadAllText(Path.Combine(directory, "open-tabs.json"));
        if (stored.Contains("private") || stored.Contains("secret") || writer.Read().Selected != 0)
            throw new InvalidDataException("Raw session data was not sanitized on write.");
        if (!writer.Clear() || writer.Read().Addresses.Length != 0)
            throw new InvalidOperationException("Turning off session storage did not clear saved URLs.");
    }

    private static void VerifyAdFilters(string directory)
    {
        var filters = new AdFilters();
        filters.Load(string.Join("\n",
            "! a comment", "[Adblock Plus 2.0]",
            "||doubleclick.net^", "||adserver.example^$third-party", "||tracker.example^$domain=only.example",
            "@@||safe.doubleclick.net^", "||example.org/ads/banner.js",
            "##.ad-banner", "kasa-news.example##.sponsored-box", "kasa-news.example#@#.ad-banner",
            "example.com#%#window.evil()", "example.com##+js(nobab)", "##div[class*=\"ad\"]{color:red}",
            "x.example##div:has-text(Ad)"));
        bool ok = filters.Blocks("securepubads.g.doubleclick.net") && filters.Blocks("adserver.example")
            && !filters.Blocks("safe.doubleclick.net") && !filters.Blocks("tracker.example")
            && !filters.Blocks("example.org") && !filters.Blocks("claude.ai");
        if (!ok) throw new InvalidDataException("Ad filters blocked the wrong hosts.");
        string news = filters.HidingCss("www.kasa-news.example");
        string other = filters.HidingCss("www.other.example");
        if (!news.Contains(".sponsored-box") || news.Contains(".ad-banner") || !other.Contains(".ad-banner")
            || other.Contains("evil") || other.Contains("color:red") || other.Contains("has-text"))
            throw new InvalidDataException("Ad filters hid the wrong boxes: " + news + " | " + other);
        if (BrowserWindow.JsString("a\"b</style>") != "\"a\\\"b\\u003c/style>\"")
            throw new InvalidDataException("Hiding rules were not passed to the page safely.");
        // The real lists, where the build machine can reach them (a network problem is not a Kasa fault).
        try
        {
            using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
            http.DefaultRequestHeaders.UserAgent.ParseAdd("KasaBrowser/1.0");
            // On a worker thread: waiting here on the window's own thread would block the download forever.
            var real = Task.Run(() => AdFilters.LoadAsync(Path.Combine(directory, "filters"), http, CancellationToken.None))
                .GetAwaiter().GetResult();
            Console.WriteLine($"Ad filters: {real.NetworkRules} network rules, {real.ElementRules} element rules");
            if (real.NetworkRules > 0 && !real.Blocks("doubleclick.net"))
                throw new InvalidDataException("The real filter lists do not block doubleclick.net.");
        }
        catch (HttpRequestException) { Console.WriteLine("Ad filters: lists not reachable from this machine"); }
    }

    private static void VerifySafety()
    {
        var cases = new (string Address, SiteSafety.Risk Risk)[]
        {
            ("https://mtn-momo-verify.xyz/login", SiteSafety.Risk.Lookalike), ("https://mtnmomo.top/", SiteSafety.Risk.Lookalike),
            ("https://www.mtn.com.gh/momo", SiteSafety.Risk.None), ("https://gramophone.com/", SiteSafety.Risk.None),
            ("https://absalom.org/", SiteSafety.Risk.None), ("https://secureabsa.net/", SiteSafety.Risk.Lookalike),
            ("https://microsoftsupport.help/", SiteSafety.Risk.Lookalike), ("https://login.microsoftonline.com/", SiteSafety.Risk.None),
            ("https://google-docs-login.ru/", SiteSafety.Risk.Lookalike), ("http://192.168.4.20/bank/login", SiteSafety.Risk.IpLogin),
            ("https://xn--pypal-4ve.com/", SiteSafety.Risk.Disguised), ("https://ecobank-online-gh.com/", SiteSafety.Risk.Lookalike),
            ("https://web.whatsapp.com/", SiteSafety.Risk.None), ("https://www.gra.gov.gh/", SiteSafety.Risk.None),
            ("https://gra-refund.com/", SiteSafety.Risk.Lookalike), ("https://claude.ai/", SiteSafety.Risk.None),
        };
        foreach (var (address, risk) in cases)
            if (SiteSafety.Check(address).Risk != risk)
                throw new InvalidDataException($"Site safety judged {address} as {SiteSafety.Check(address).Risk}, expected {risk}.");
        foreach (var (typed, wanted) in new[] {
            ("https://www.vmix.com/ to quoted message from @TechVissionGh: drop that link please", "https://www.vmix.com/"),
            ("see www.vmix.com, it is good", "https://www.vmix.com"),
            ("https://www.vmix.com/", "https://www.vmix.com/"), ("vmix live production", "vmix live production") })
            if (BrowserWindow.AddressFrom(typed) != wanted)
                throw new InvalidDataException($"Address from \"{typed}\" was \"{BrowserWindow.AddressFrom(typed)}\".");
        if (SiteSafety.Check("http://shop.example.com/login", hasPassword: true).Risk != SiteSafety.Risk.InsecurePassword
            || !SiteSafety.ProgramFiles.Contains(".exe") || SiteSafety.ProgramFiles.Contains(".pdf")
            || !SiteSafety.IsAdHost("securepubads.g.doubleclick.net") || SiteSafety.IsAdHost("claude.ai"))
            throw new InvalidDataException("Site safety checks failed.");
    }

    private static async Task Verify(WebView2 view, string directory)
    {
        File.WriteAllText(Path.Combine(directory, "controls.html"), """
            <!doctype html><title>Page controls</title>
            <button id="enable" data-tooltip="Enable"></button>
            <button id="unknown" onclick="this.dataset.activated='true'"></button>
            <input id="password" type="password">
            """);
        File.WriteAllText(Path.Combine(directory, "forms.html"), """
            <!doctype html><title>Form fields</title>
            <nav><span aria-current="step">Step 2 of 3, documents</span></nav>
            <form id="application" onsubmit="this.dataset.submitted='true'; return false">
              <label for="email">Email address</label>
              <input id="email" type="email" required value="invalid">
              <label for="reference">Reference number</label>
              <input id="reference" aria-invalid="true" aria-errormessage="reference-error" value="12">
              <p id="reference-error">Enter six digits.</p>
              <p role="alert">Complete the document step.</p>
              <label for="date">Start date</label>
              <input id="date" type="date" min="2026-01-01" value="2026-05-01">
              <button type="button" aria-controls="resume">Upload CV</button>
              <input id="resume" type="file" accept=".pdf" hidden multiple>
              <input type="password" required>
              <button>Submit</button>
            </form>
            """);
        File.WriteAllText(Path.Combine(directory, "facebook.html"), """
            <!doctype html><title>Sponsored posts</title>
            <section role="feed">
              <div id="sponsored" role="article"><a href="#" aria-label="Sponsored">Sponsored</a></div>
              <div id="normal" role="article"><a href="#">Normal post</a></div>
            </section>
            """);
        File.WriteAllText(Path.Combine(directory, "youtube.html"), """
            <!doctype html><title>Video ad</title>
            <div class="ad-showing"><video></video>
              <button class="ytp-skip-ad-button" onclick="this.dataset.clicked='true'">Skip</button>
            </div>
            """);
        var environment = await BrowserEnvironments.BrowserAsync(Path.Combine(directory, "profile"));
        await view.EnsureCoreWebView2Async(environment);
        var core = view.CoreWebView2;
        foreach (var host in new[] { "kasa-test.invalid", "www.facebook.com", "www.youtube.com" })
            core.SetVirtualHostNameToFolderMapping(host, directory, CoreWebView2HostResourceAccessKind.Deny);
        await core.AddScriptToExecuteOnDocumentCreatedAsync(BrowserWindow.LabelRepairScript(true));
        await core.AddScriptToExecuteOnDocumentCreatedAsync(BrowserWindow.FacebookSponsored);
        await core.AddScriptToExecuteOnDocumentCreatedAsync(BrowserWindow.YoutubeSkip);

        await Navigate(core, "https://kasa-test.invalid/controls.html");
        await WaitUntil(core, "document.querySelector('#enable').getAttribute('aria-label') === 'Enable'");
        const string key = "\"kasa-test-controls\"";
        var snapshot = Json.Array(Json.Parse(await core.ExecuteScriptAsync(ControlInspector.SnapshotScript(key)))) ?? [];
        int index = 0;
        foreach (var entry in snapshot)
        {
            if (Json.Str(Json.Object(entry)!["Name"]) == "") break;
            index++;
        }
        if (snapshot.Count != 2 || index != 1)
            throw new InvalidOperationException("The browser control list omitted a control or exposed a protected field.");
        await Expect(core, $"window[{key}]({index}) && document.activeElement.id === 'unknown' && !document.activeElement.dataset.activated");
        await VerifyRepairProfile(core, directory);
        await core.ExecuteScriptAsync("document.querySelector('#enable').setAttribute('data-tooltip','Disable')");
        await WaitUntil(core, "document.querySelector('#enable').getAttribute('aria-label') === 'Disable'");
        await core.ExecuteScriptAsync("document.querySelector('#enable').setAttribute('aria-label','Author label')");
        await WaitUntil(core, "document.querySelector('#enable').getAttribute('aria-label') === 'Author label'");
        await VerifyDynamicLabels(core);
        await VerifyOutline(core, directory);
        await VerifyReadingAndFind(core, environment, directory);
        await VerifyVisualAids(view, directory);
        await VerifyWebMedia(core, directory);
        await VerifyClearSiteData(core, directory);
        await VerifyExtensions(core, directory);


        await Navigate(core, "https://kasa-test.invalid/forms.html");
        var form = Json.Object(Json.Parse(await core.ExecuteScriptAsync(ControlInspector.SnapshotScript(key, true))))!;
        var fields = (Json.Array(form["Entries"]) ?? []).Select(item => Json.Object(item)!).ToList();
        if (fields.Count != 4 || !Json.Bool(fields[0]["Required"])
            || string.IsNullOrWhiteSpace(Json.Str(fields[0]["Issue"]))
            || Json.Str(fields[1]["Issue"]) != "Enter six digits."
            || !Json.Str(fields[3]["Guidance"]).Contains(".pdf")
            || Json.Strings(form["Steps"]).FirstOrDefault() != "Step 2 of 3, documents"
            || Json.Strings(form["Notes"]).FirstOrDefault() != "Complete the document step.")
            throw new InvalidDataException("Form guidance did not surface both validation errors.");
        await Expect(core, $"window[{key}](1) && document.activeElement.id === 'reference' "
            + "&& document.activeElement.value === '12' && !document.querySelector('form').dataset.submitted");
        await core.ExecuteScriptAsync(ControlInspector.SnapshotScript(key, true));
        await Expect(core, $"typeof window[{key}](2, false, '2025-12-31') === 'string' "
            + "&& document.querySelector('#date').value === '2026-05-01'");
        await core.ExecuteScriptAsync(ControlInspector.SnapshotScript(key, true));
        await Expect(core, $"window[{key}](2, false, '2026-12-31') && document.querySelector('#date').value === '2026-12-31' "
            + "&& !document.querySelector('form').dataset.submitted");
        // Local payment-form fixture: values and protected fields are not included in the inventory.
        await core.ExecuteScriptAsync("""
            (() => {
              const host = document.createElement('div'); host.id = 'payment-component';
              document.body.append(host);
              host.attachShadow({mode:'open'}).innerHTML = '<label id="amount-label" for="amount">Amount to add</label>'
                + '<input id="amount" type="number" aria-labelledby="amount-label">'
                + '<input id="balance" aria-label="Balance" readonly value="PRIVATE-FORM-VALUE">'
                + '<input aria-label="Protected OTP" autocomplete="section-pay one-time-code">'
                + '<input aria-label="Protected Card" autocomplete="section-pay billing cc-number">'
                + '<button aria-label="Pay now" onclick="this.dataset.activated=1">Pay</button>';
              const hidden = document.createElement('div'); hidden.hidden = true;
              document.body.append(hidden);
              hidden.attachShadow({mode:'open'}).innerHTML = '<input aria-label="Hidden payment">';
            })()
            """);
        string componentJson = await core.ExecuteScriptAsync(ControlInspector.SnapshotScript(key, true));
        var component = Json.Object(Json.Parse(componentJson))!;
        var componentFields = (Json.Array(component["Entries"]) ?? []).Select(item => Json.Object(item)!).ToList();
        int amountIndex = componentFields.FindIndex(item => Json.Str(item["Name"]) == "Amount to add");
        int balanceIndex = componentFields.FindIndex(item => Json.Str(item["Name"]) == "Balance");
        if (amountIndex < 0 || balanceIndex < 0 || Json.Str(componentFields[amountIndex]["Role"]) != "number field"
            || Json.Str(componentFields[amountIndex]["Id"]) != "" || !Json.Bool(componentFields[balanceIndex]["ReadOnly"])
            || !Json.Str(componentFields[balanceIndex]["Guidance"]).Contains("Read only")
            || componentJson.Contains("PRIVATE-FORM-VALUE") || componentJson.Contains("Protected OTP")
            || componentJson.Contains("Protected Card") || componentJson.Contains("Hidden payment"))
            throw new InvalidOperationException("Component form field discovery, role, privacy or readonly reporting failed.");
        if (!ControlInspector.MatchesSearch("Amount to add, number field", "AMOUNT number")
            || ControlInspector.MatchesSearch("Balance, read only", "amount")
            || !ControlInspector.MatchesSearch("Balance", " "))
            throw new InvalidOperationException("Form control search failed.");
        await Expect(core, $"window[{key}]({amountIndex}) && document.querySelector('#payment-component').shadowRoot.activeElement.id === 'amount'"
            + " && !document.querySelector('#payment-component').shadowRoot.querySelector('button').dataset.activated");
        await core.ExecuteScriptAsync(ControlInspector.SnapshotScript(key, true));
        await core.ExecuteScriptAsync("document.querySelector('#payment-component').shadowRoot.querySelector('#amount').readOnly=true");
        await Expect(core, $"window[{key}]({amountIndex}) === false");
        await core.ExecuteScriptAsync("document.querySelector('#payment-component').shadowRoot.querySelector('#amount').readOnly=false");
        await core.ExecuteScriptAsync(ControlInspector.SnapshotScript(key, true));
        await core.ExecuteScriptAsync("const a = document.querySelector('#payment-component').shadowRoot.querySelector('#amount'); a.replaceWith(a.cloneNode(true));");
        await Expect(core, $"window[{key}]({amountIndex}) === false");

        await Navigate(core, "https://www.facebook.com/facebook.html");
        await core.ExecuteScriptAsync("dispatchEvent(new CustomEvent('kasa-ad-option', {detail:true}))");
        await Expect(core, "getComputedStyle(document.querySelector('#sponsored')).display === 'none' && getComputedStyle(document.querySelector('#normal')).display !== 'none'");
        await core.ExecuteScriptAsync("dispatchEvent(new CustomEvent('kasa-ad-option', {detail:false}))");
        await Expect(core, "getComputedStyle(document.querySelector('#sponsored')).display !== 'none'");

        await Navigate(core, "https://www.youtube.com/youtube.html");
        await core.ExecuteScriptAsync("dispatchEvent(new CustomEvent('kasa-ad-option', {detail:true})); dispatchEvent(new CustomEvent('kasa-ad-mute', {detail:true}))");
        await WaitUntil(core, "document.querySelector('video').muted && document.querySelector('button').dataset.clicked === 'true'");
        await core.ExecuteScriptAsync("document.querySelector('.ad-showing').classList.remove('ad-showing')");
        await WaitUntil(core, "!document.querySelector('video').muted");
        await VerifyDownloads(core, directory);
        await VerifyPlayer(await BrowserEnvironments.PlayerAsync(directory), directory);
        await VerifyDocuments(core, directory);
    }

    private static async Task VerifyOutline(CoreWebView2 core, string directory)
    {
        File.WriteAllText(Path.Combine(directory, "outline.html"), """
            <!doctype html><title>Outline</title>
            <nav aria-label="Main navigation"><a href="#section">Jump</a></nav>
            <main><h1 id="section">Independent access</h1><h2 hidden>Hidden heading</h2>
            <h2 role="heading" aria-level="3" id="details" onclick="this.dataset.clicked='true'">Details</h2></main>
            """);
        await Navigate(core, "https://kasa-test.invalid/outline.html");
        const string key = "\"kasa-outline-test\"";
        var entries = Json.Strings(Json.Parse(await core.ExecuteScriptAsync(PageOutline.Snapshot(key))));
        int index = Array.IndexOf(entries, "Heading 3: Details");
        if (index < 0 || !entries.Contains("Heading 1: Independent access")
            || !entries.Contains("Landmark navigation: Main navigation") || entries.Any(x => x.Contains("Hidden heading")))
            throw new InvalidOperationException("The page outline missed visible headings or landmarks or included a hidden heading.");
        await Expect(core, $"window[{key}]({index}) && document.activeElement.id === 'details' && !document.activeElement.dataset.clicked");
        await core.ExecuteScriptAsync("document.querySelector('#details').remove()");
        await Expect(core, $"window[{key}]({index}) === false");
    }

    private static async Task VerifyReadingAndFind(CoreWebView2 core, CoreWebView2Environment environment, string directory)
    {
        File.WriteAllText(Path.Combine(directory, "reading.html"), """
            <!doctype html><title>Reading test</title>
            <nav>MENU SECRET</nav><main>
            <h1>Independent access</h1><p>FindToken first.</p><p>FindToken second.</p>
            <p hidden>HIDDEN SECRET</p><div aria-hidden="true">ARIA SECRET</div>
            <form><label>FORM SECRET</label><input type="password" value="PASSWORD SECRET"><textarea>TEXTAREA SECRET</textarea></form>
            </main>
            """);
        await Navigate(core, "https://kasa-test.invalid/reading.html");
        var snapshot = ReadingView.Read(await core.ExecuteScriptAsync(ReadingView.SnapshotScript));
        if (!snapshot.Text.Contains("Heading 1: Independent access") || !snapshot.Text.Contains("FindToken first.")
            || !snapshot.Text.Contains("FindToken second.") || snapshot.Text.Contains("SECRET") || snapshot.Truncated)
            throw new InvalidOperationException("Reading view omitted visible text or included hidden or interactive content.");
        var find = core.Find;
        var options = environment.CreateFindOptions();
        options.FindTerm = "FindToken"; options.IsCaseSensitive = true; options.SuppressDefaultFindDialog = true;
        try
        {
            await find.StartAsync(options);
            for (int i = 0; i < 25 && find.MatchCount != 2; i++) await Task.Delay(80);
            if (find.MatchCount != 2 || PageFindWindow.MatchMessage(2) != "2 matches found.")
                throw new InvalidOperationException("Native find did not report the expected matches.");
            find.FindNext();
            find.FindPrevious();
        }
        finally { find.Stop(); }
        var before = core.Profile.PreferredColorScheme;
        try
        {
            core.Profile.PreferredColorScheme = CoreWebView2PreferredColorScheme.Dark;
            await WaitUntil(core, "matchMedia('(prefers-color-scheme: dark)').matches");
            core.Profile.PreferredColorScheme = CoreWebView2PreferredColorScheme.Light;
            await WaitUntil(core, "matchMedia('(prefers-color-scheme: light)').matches");
        }
        finally { core.Profile.PreferredColorScheme = before; }
    }

    private static void VerifyVisualAidPreferences(string directory)
    {
        var folder = Path.Combine(directory, "visual-aid-test");
        var prefs = new PageVisualAids(folder);
        if (prefs.Read() != 0 || PageVisualAids.Css(0) != "")
            throw new InvalidOperationException("Visual aids must be off by default.");
        prefs.Save(PageVisualAids.Focus | PageVisualAids.Underline | PageVisualAids.ReduceMotion);
        if (new PageVisualAids(folder).Read() != 7) throw new InvalidOperationException("Visual aid preferences not saved.");
        prefs.Save(PageVisualAids.Underline);
        if (prefs.Read() != 2 || PageVisualAids.Css(2).Contains("animation-duration"))
            throw new InvalidOperationException("Visual aid choices must remain independent.");
        File.WriteAllText(Path.Combine(folder, "page-visual-aids"), "99");
        if (prefs.Read() != 0) throw new InvalidOperationException("Invalid visual-aid preference was accepted.");
    }

    private static async Task VerifyVisualAids(WebView2 view, string directory)
    {
        var core = view.CoreWebView2;
        File.WriteAllText(Path.Combine(directory, "visual-aids.html"), """
            <!doctype html><title>Visual aids</title>
            <style>
              a {text-decoration:none}
              input {outline:0}
              #motion {animation: test 5s infinite; transition: opacity 2s}
              @keyframes test {from {opacity: 1} to {opacity: .5}}
            </style>
            <a id="link" href="#motion">Link</a><input id="field" aria-label="Field">
            <div id="motion">Animated text</div>
            """);
        await Navigate(core, "https://kasa-test.invalid/visual-aids.html");
        await Expect(core, "getComputedStyle(document.querySelector('#link')).textDecorationLine === 'none'");
        await Expect(core, "getComputedStyle(document.querySelector('#motion')).animationDuration === '5s'");
        view.Focus();
        await core.ExecuteScriptAsync("document.querySelector('#field').focus()");
        await Expect(core, "document.activeElement.id === 'field'");
        if (!await PageVisualAids.ApplyAsync(core, 7)) throw new InvalidOperationException("Could not apply test visual aids.");
        await Expect(core, "document.querySelector('#field').hasAttribute('data-kasa-visual-focus')");
        string outline = await core.ExecuteScriptAsync("(() => {const e=document.querySelector('#field'),s=getComputedStyle(e);"
            + "return {style:s.outlineStyle,width:s.outlineWidth,colors:s.outlineColor,focus:e.matches(':focus'),"
            + "marker:e.hasAttribute('data-kasa-visual-focus'),rules:Array.from(document.querySelector('style[data-kasa-visual-aids]').sheet.cssRules).map(r=>r.cssText)};})()");
        if (await core.ExecuteScriptAsync("getComputedStyle(document.querySelector('#field')).outlineStyle === 'solid' "
            + "&& parseFloat(getComputedStyle(document.querySelector('#field')).outlineWidth) >= 2") != "true")
            throw new InvalidOperationException("Visual aid focus outline not visible: " + outline);
        await core.ExecuteScriptAsync("document.querySelector('#link').focus()");
        await WaitUntil(core, "document.querySelector('#link').hasAttribute('data-kasa-visual-focus')"
            + " && !document.querySelector('#field').hasAttribute('data-kasa-visual-focus')");
        await Expect(core, "getComputedStyle(document.querySelector('#link')).textDecorationLine.includes('underline')");
        await Expect(core, "getComputedStyle(document.querySelector('#field')).transitionProperty === 'none'"
            + " && getComputedStyle(document.querySelector('#motion')).transitionDuration === '0s'");
        await Expect(core, "(() => { const d = getComputedStyle(document.querySelector('#motion')).animationDuration;"
            + " return (parseFloat(d) * (d.endsWith('ms') ? 1 : 1000)) < 1; })()");
        if (!await PageVisualAids.ApplyAsync(core, PageVisualAids.Underline))
            throw new InvalidOperationException("Could not change individual aid.");
        await Expect(core, "document.querySelectorAll('style[data-kasa-visual-aids]').length === 1"
            + " && getComputedStyle(document.querySelector('#motion')).animationDuration === '5s'"
            + " && getComputedStyle(document.querySelector('#field')).outlineWidth === '0px'"
            + " && !document.querySelector('[data-kasa-visual-focus]')");
        await PageVisualAids.ApplyAsync(core, 0);
        await Expect(core, "document.querySelectorAll('style[data-kasa-visual-aids]').length === 0"
            + " && getComputedStyle(document.querySelector('#link')).textDecorationLine === 'none'");
    }

    private static async Task VerifyClearSiteData(CoreWebView2 core,string directory)
    {
        File.WriteAllText(Path.Combine(directory,"privacy.html"),"<!doctype html><title>Privacy test</title><p>Local fixture</p>");
        await Navigate(core,"https://kasa-test.invalid/privacy.html");
        await core.ExecuteScriptAsync("localStorage.setItem('kasa-test','local')");
        await Expect(core,"localStorage.getItem('kasa-test') === 'local'");
        await core.Profile.ClearBrowsingDataAsync(CoreWebView2BrowsingDataKinds.AllSite);
        await Navigate(core,"https://kasa-test.invalid/privacy.html");
        await Expect(core,"localStorage.getItem('kasa-test') === null");
    }

    private static async Task VerifyWebMedia(CoreWebView2 core, string directory)
    {
        WriteTone(Path.Combine(directory,"media-fixture.wav"), seconds: 4);
        File.WriteAllText(Path.Combine(directory,"media-fixture.html"), """
            <!doctype html><title>Media accessibility test</title>
            <video id="main" aria-label="Main video" width="200" height="100" preload="metadata" src="media-fixture.wav"></video>
            <video id="interpreter" aria-label="Interpreter video" width="200" height="100" preload="metadata" src="media-fixture.wav"></video>
            <script>
            const track=document.querySelector('#main').addTextTrack('captions','English captions','en');
            track.mode='hidden';
            track.addCue(new VTTCue(0,1,'First caption'));
            track.addCue(new VTTCue(1,2,'Second caption'));
            track.mode='disabled';
            </script>
            """);
        await Navigate(core,"https://kasa-test.invalid/media-fixture.html");
        await WaitUntil(core,"Number.isFinite(document.querySelector('#main').duration) && Number.isFinite(document.querySelector('#interpreter').duration)");
        const string key = "\"media-access-test\"";
        var media=Json.Array(Json.Parse(await core.ExecuteScriptAsync(WebMediaAccessibility.Snapshot(key))))??[];
        var first=Json.Object(media.First())!;
        if(media.Count!=2||!Json.Str(first["Name"]).Contains("Main video")|| (Json.Array(first["Tracks"])??[]).Count!=1)
            throw new InvalidOperationException("Media accessibility did not expose authored tracks.");
        await Expect(core,$"window[{key}]('show',0,0) && document.querySelector('#main').textTracks[0].mode === 'showing'");
        await Expect(core,$"window[{key}]('hide',0,0) && document.querySelector('#main').textTracks[0].mode === 'disabled'");
        await Expect(core,$"window[{key}]('prepare',0,0)");
        var cues=Json.Array(Json.Parse(await core.ExecuteScriptAsync($"window[{key}]('cues',0,0)")))??[];
        if(cues.Count!=2||Json.Str(Json.Object(cues[1])!["Text"])!="Second caption")
            throw new InvalidOperationException("Authored transcript did not expose timed cues.");
        await Expect(core,$"window[{key}]('restore') && document.querySelector('#main').textTracks[0].mode === 'disabled'");
        await Expect(core,$"window[{key}]('seek',0,0,1.5)");
        await Expect(core,$"window[{key}]('pair',0,1) && document.querySelector('#interpreter').muted");
        await WaitUntil(core,"Math.abs(document.querySelector('#interpreter').currentTime-1.5)<0.25");
        await Expect(core,$"window[{key}]('stopPair') && !document.querySelector('#interpreter').muted");
        await Expect(core,$"window[{key}]('pair',0,0) === false");
    }

    private static async Task VerifyExtensions(CoreWebView2 core, string directory)
    {
        var folder = Path.Combine(directory, "test-extension");
        Directory.CreateDirectory(folder);
        File.WriteAllText(Path.Combine(folder, "manifest.json"), """
            {"manifest_version":3,"name":"Kasa local extension self-test","version":"1.0","permissions":["storage"]}
            """);
        if (!ExtensionManifest.Review(folder).Contains("permissions: storage"))
            throw new InvalidOperationException("The extension permission review did not identify declared permissions.");
        var extension = await core.Profile.AddBrowserExtensionAsync(folder);
        try
        {
            if (!(await core.Profile.GetBrowserExtensionsAsync()).Any(item => item.Id == extension.Id && item.IsEnabled))
                throw new InvalidOperationException("The test extension did not install.");
            await extension.EnableAsync(false);
            if ((await core.Profile.GetBrowserExtensionsAsync()).Any(item => item.Id == extension.Id && item.IsEnabled))
                throw new InvalidOperationException("The test extension was not disabled.");
            await extension.EnableAsync(true);
            if (!(await core.Profile.GetBrowserExtensionsAsync()).Any(item => item.Id == extension.Id && item.IsEnabled))
                throw new InvalidOperationException("The test extension was not enabled.");
        }
        finally { await extension.RemoveAsync(); }
        if ((await core.Profile.GetBrowserExtensionsAsync()).Any(item => item.Id == extension.Id))
            throw new InvalidOperationException("The test extension remained installed.");
    }

    private static async Task VerifyDownloads(CoreWebView2 core, string directory)
    {
        File.WriteAllText(Path.Combine(directory, "report.txt"), new string('k', 4096));
        File.WriteAllText(Path.Combine(directory, "download.html"),
            "<!doctype html><title>Download</title><a id=\"file\" href=\"report.txt\" download=\"report.txt\">Report</a>");
        string history = Path.Combine(directory, "downloads");
        Directory.CreateDirectory(history);
        var manager = new DownloadManager(history);
        string saved = Path.Combine(directory, "saved-report.txt");
        var spoken = new List<string>();
        manager.Changed += (_, say) => { if (say is not null) lock (spoken) spoken.Add(say); };
        void Starting(object? sender, CoreWebView2DownloadStartingEventArgs e)
        {
            e.ResultFilePath = saved;
            e.Handled = true;
            manager.Track(e.DownloadOperation);
        }
        core.DownloadStarting += Starting;
        try
        {
            await Navigate(core, "https://kasa-test.invalid/download.html");
            await core.ExecuteScriptAsync("document.querySelector('#file').click()");
            for (int i = 0; i < 120 && (manager.Entries.Count == 0 || manager.Entries[0].State != DownloadManager.Status.Done); i++)
                await Task.Delay(100);
        }
        finally { core.DownloadStarting -= Starting; }
        if (manager.Entries.Count != 1 || manager.Entries[0].State != DownloadManager.Status.Done)
            throw new InvalidOperationException("The download did not complete in Kasa's downloads list: "
                + string.Join("; ", manager.Entries.Select(e => e.Line())));
        var entry = manager.Entries[0];
        if (!File.Exists(saved) || new FileInfo(saved).Length != 4096 || entry.Line() != "saved-report.txt, 4 kilobytes, complete")
            throw new InvalidDataException("The finished download was not saved or not described: " + entry.Line());
        lock (spoken)
            if (!spoken.Contains("Downloading saved-report.txt.") || !spoken.Contains("Download complete: saved-report.txt."))
                throw new InvalidDataException("The download was not announced: " + string.Join(" | ", spoken));
        var reopened = new DownloadManager(history);
        if (reopened.Entries.Count != 1 || reopened.Entries[0].State != DownloadManager.Status.Done
            || reopened.Entries[0].FilePath != saved || !DownloadManager.CanOpen(reopened.Entries[0]))
            throw new InvalidDataException("The downloads history was not kept between sessions.");
        if (reopened.ClearFinished() != 1 || new DownloadManager(history).Entries.Count != 0)
            throw new InvalidDataException("Clear finished did not remove the finished download.");
        // A long session keeps active downloads while bounding finished entries in memory.
        for (int i = 0; i < 250; i++)
            reopened.Entries.Add(new DownloadManager.Entry { State = DownloadManager.Status.Done });
        var active = new DownloadManager.Entry { State = DownloadManager.Status.Downloading };
        reopened.Entries.Add(active);
        reopened.TrimHistory();
        if (reopened.Entries.Count != 201 || !reopened.Entries.Contains(active))
            throw new InvalidDataException("Long-session download history lost an active transfer or grew without bound.");
    }

    private static async Task VerifyPlayer(CoreWebView2Environment environment, string directory)
    {
        string media = Path.Combine(directory, "player");
        Directory.CreateDirectory(media);
        string wav = Path.Combine(media, "lesson with spaces.wav");
        WriteTone(wav, seconds: 4);
        if (!Program.IsPlayerExecutable("KasaPlayer.exe") || Program.IsPlayerExecutable("KasaBrowser.exe") ||
            !Program.PlayerFiles([wav]).SequenceEqual(new[] { wav }) ||
            !Program.PlayerFiles(["--player", wav]).SequenceEqual(new[] { wav }))
            throw new InvalidDataException("Kasa Player shell launch arguments failed.");
        File.WriteAllText(Path.Combine(media, "lesson with spaces.srt"), "1\r\n00:00:00,500 --> 00:00:03,000\r\nWelcome to the lesson\r\n");
        string data = Path.Combine(directory, "player-data");
        Directory.CreateDirectory(data);
        // Use a relative path when it can be represented from the process working directory.
        // Shell commands and command-line users can supply relative paths.
        string relative = Path.GetFullPath(wav);
        string cwd = Path.GetFullPath(Environment.CurrentDirectory).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        if (relative.StartsWith(cwd, StringComparison.OrdinalIgnoreCase))
            relative = relative.Substring(cwd.Length);
        else if (string.Equals(Path.GetPathRoot(relative), Path.GetPathRoot(cwd), StringComparison.OrdinalIgnoreCase))
        {
            var from = new Uri(cwd);
            relative = Uri.UnescapeDataString(from.MakeRelativeUri(new Uri(relative)).ToString()).Replace('/', Path.DirectorySeparatorChar);
        }
        using (var player = new MediaPlayerWindow(environment, data, [relative]))
        {
            player.Show();
            VerifyPlayerChrome(player);
            for (int i = 0; i < 150 && !player.Ready; i++) await Task.Delay(100);
            if (!player.Ready || Math.Abs(player.Duration - 4) > 0.3)
                throw new InvalidOperationException($"The media player did not open the file (duration {player.Duration:0.00}): {player.Diagnostic}");
            if (player.CueCount != 1) throw new InvalidDataException("The media player did not read the subtitles.");
            player.SeekTo(2.5);
            await Task.Delay(600);
            if (player.Position < 2.0 || player.Position > 4.0)
                throw new InvalidOperationException($"Seeking went to {player.Position:0.00} seconds instead of 2.5.");
            player.BookmarkHere("key point");
            player.Close();
        }
        var state = Json.Array(Json.Parse(File.ReadAllText(Path.Combine(data, "player.json")))) ?? [];
        var saved = state.Select(Json.Object).FirstOrDefault(o => o is not null && Json.Str(o["File"]) == wav);
        var marks = Json.Array(saved?["Marks"]) ?? [];
        if (saved is null || saved["Position"] is not double where || where < 2.0
            || marks.Count != 1 || Json.Str(Json.Object(marks[0])!["Label"]) != "key point")
            throw new InvalidDataException("The media player did not keep the position and bookmark.");
        if (!PlayerMediaSource.TryRange("bytes=100-199", 1000, out long first, out long last) ||
            first != 100 || last != 199 ||
            !PlayerMediaSource.TryRange("bytes=-10",1000,out first,out last) || first!=990 || last!=999 ||
            PlayerMediaSource.TryRange("bytes=1000-",1000,out _,out _) ||
            PlayerMediaSource.TryRange("bytes=0-3,5-6",1000,out _,out _))
            throw new InvalidDataException("Player media range validation failed.");
        string stereoFile = Path.Combine(media, "stereo check.wav");
        WriteStereoTone(stereoFile);
        using(var player=new MediaPlayerWindow(environment,data,[stereoFile]))
        {
            player.Show();
            for(int i=0;i<150 && !player.Ready;i++) await Task.Delay(100);
            if(!player.Ready || !await player.AudioGraphSelfTest())
                throw new InvalidDataException("Stereo, mono and balance DSP measurement failed.");
            await player.EnableEnhancedForTest();
            for(int i=0;i<100 && !player.EnhancedVerified;i++) await Task.Delay(100);
            if(!player.EnhancedVerified)
                throw new InvalidDataException("Enhanced media source or audio graph did not start: " + player.Diagnostic);
            if(!await player.StereoSignalSelfTest())
                throw new InvalidDataException("Live same-origin stereo signal did not reach both audio channels.");
            player.SeekTo(4);
            await Task.Delay(500);
            if(player.Position<3.5 || !player.EnhancedVerified)
                throw new InvalidDataException("Enhanced stereo playback seek failed.");
            player.Close();
        }
        var cues = MediaPlayerWindow.ParseCues("WEBVTT\n\n00:01.000 --> 00:02.500\n<i>Hello</i> there\n\n1\n00:00:03,000 --> 00:00:04,000\nBye\n");
        if (cues.Count != 2 || cues[0].Text != "Hello there" || Math.Abs(cues[1].Start - 3) > 0.001
            || MediaPlayerWindow.CueAt(cues, 1.5) != "Hello there" || MediaPlayerWindow.CueAt(cues, 2.7) != "")
            throw new InvalidDataException("Subtitle reading failed.");
        var more = MediaPlayerWindow.ParseCues("WEBVTT\n\n00:04.000 --> 00:05.000\nSecond\n \n00:01.000 --> 00:02.500\nFirst &amp; clear\n\n00:02.000 --> 00:01.000\nInvalid\n");
        if (more.Count != 2 || more[0].Text != "First & clear" || MediaPlayerWindow.CueAt(more, 4.5) != "Second")
            throw new InvalidDataException("Caption sorting, entity handling or timing failed.");
        var roundTrip = MediaPlayerWindow.ParseCues(CaptionRecognition.FormatSrt(more));
        if (!roundTrip.SequenceEqual(more)) throw new InvalidDataException("SRT export round trip failed.");
    }

    private static void WriteStereoTone(string path)
    {
        const int rate=48000, samples=rate*10;
        using var file=new BinaryWriter(File.Create(path));
        file.Write(System.Text.Encoding.ASCII.GetBytes("RIFF")); file.Write(36+samples*4);
        file.Write(System.Text.Encoding.ASCII.GetBytes("WAVEfmt "));
        file.Write(16); file.Write((short)1); file.Write((short)2); file.Write(rate); file.Write(rate*4);
        file.Write((short)4); file.Write((short)16);
        file.Write(System.Text.Encoding.ASCII.GetBytes("data")); file.Write(samples*4);
        for(int i=0;i<samples;i++)
        {
            file.Write((short)(Math.Sin(2*Math.PI*440*i/rate)*6000));
            file.Write((short)(Math.Sin(2*Math.PI*880*i/rate)*2000));
        }
    }

    private static void WriteTone(string path, int seconds)
    {
        const int rate = 22050;
        int samples = rate * seconds;
        using var file = new BinaryWriter(File.Create(path));
        file.Write(System.Text.Encoding.ASCII.GetBytes("RIFF"));
        file.Write(36 + samples * 2);
        file.Write(System.Text.Encoding.ASCII.GetBytes("WAVEfmt "));
        file.Write(16); file.Write((short)1); file.Write((short)1); file.Write(rate); file.Write(rate * 2);
        file.Write((short)2); file.Write((short)16);
        file.Write(System.Text.Encoding.ASCII.GetBytes("data"));
        file.Write(samples * 2);
        for (int i = 0; i < samples; i++) file.Write((short)(Math.Sin(2 * Math.PI * 440 * i / rate) * 6000));
    }

    private static void Zip(string path, params (string Name, string Content)[] entries)
    {
        using var zip = System.IO.Compression.ZipFile.Open(path, System.IO.Compression.ZipArchiveMode.Create);
        foreach (var (name, content) in entries)
        {
            using var writer = new StreamWriter(zip.CreateEntry(name).Open());
            writer.Write(content);
        }
    }

    private static async Task VerifyDocuments(CoreWebView2 core, string directory)
    {
        const string w = "xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"";
        string docx = Path.Combine(directory, "report.docx");
        Zip(docx,
            ("word/styles.xml", $"<w:styles {w}><w:style w:styleId=\"Heading1\"><w:name w:val=\"heading 1\"/></w:style>"
                                + $"<w:style w:styleId=\"Heading2\"><w:name w:val=\"heading 2\"/></w:style></w:styles>"),
            ("word/document.xml", $"<w:document {w}><w:body>"
                + "<w:p><w:pPr><w:pStyle w:val=\"Heading1\"/></w:pPr><w:r><w:t>Annual report</w:t></w:r></w:p>"
                + "<w:p><w:r><w:t>Kasa served </w:t></w:r><w:r><w:t>500 learners.</w:t></w:r></w:p>"
                + "<w:p><w:pPr><w:numPr/></w:pPr><w:r><w:t>Braille</w:t></w:r></w:p>"
                + "<w:p><w:pPr><w:numPr/></w:pPr><w:r><w:t>Screen readers</w:t></w:r></w:p>"
                + "<w:p><w:pPr><w:pStyle w:val=\"Heading2\"/></w:pPr><w:r><w:t>Figures</w:t></w:r></w:p>"
                + "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Region</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Learners</w:t></w:r></w:p></w:tc></w:tr>"
                + "<w:tr><w:tc><w:p><w:r><w:t>Ashanti</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>210</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
                + "</w:body></w:document>"));
        const string s = "xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"";
        string xlsx = Path.Combine(directory, "budget.xlsx");
        Zip(xlsx,
            ("xl/workbook.xml", $"<workbook {s} xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\">"
                + "<sheets><sheet name=\"January\" sheetId=\"1\" r:id=\"rId1\"/></sheets></workbook>"),
            ("xl/_rels/workbook.xml.rels", "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
                + "<Relationship Id=\"rId1\" Target=\"worksheets/sheet1.xml\"/></Relationships>"),
            ("xl/sharedStrings.xml", $"<sst {s}><si><t>Item</t></si><si><t>Cost</t></si><si><t>Data bundle</t></si></sst>"),
            ("xl/worksheets/sheet1.xml", $"<worksheet {s}><sheetData>"
                + "<row r=\"1\"><c r=\"A1\" t=\"s\"><v>0</v></c><c r=\"B1\" t=\"s\"><v>1</v></c></row>"
                + "<row r=\"2\"><c r=\"A2\" t=\"s\"><v>2</v></c><c r=\"C2\"><v>45</v></c></row></sheetData></worksheet>"));
        string epub = Path.Combine(directory, "book.epub");
        Zip(epub,
            ("META-INF/container.xml", "<container xmlns=\"urn:oasis:names:tc:opendocument:xmlns:container\"><rootfiles>"
                + "<rootfile full-path=\"OEBPS/content.opf\"/></rootfiles></container>"),
            ("OEBPS/content.opf", "<package xmlns=\"http://www.idpf.org/2007/opf\"><manifest><item id=\"c1\" href=\"one.xhtml\"/></manifest>"
                + "<spine><itemref idref=\"c1\"/></spine></package>"),
            ("OEBPS/one.xhtml", "<html><body><h1>Chapter one</h1><p>It began in Akropong.</p>"
                + "<script>document.title='hacked'</script></body></html>"));
        string csv = Path.Combine(directory, "list.csv");
        File.WriteAllText(csv, "Name,Phone\r\n\"Mensah, Ama\",0240000000\r\nKofi,0500000000\r\n");
        string rtf = Path.Combine(directory, "letter.rtf");
        File.WriteAllText(rtf, "{\\rtf1\\ansi{\\fonttbl{\\f0 Arial;}}\\f0 Dear Ofori,\\par Caf\\'e9 at 10.\\par}");
        string html = Path.Combine(directory, "page.html");
        File.WriteAllText(html, "<html><head><script>alert(1)</script></head><body onload=\"steal()\"><h2>Notice</h2>"
            + "<p style=\"color:red\" onclick=\"x()\">Read <a href=\"javascript:bad()\">this</a>.</p>"
            + "<img src=\"x\" onerror=\"bad()\" alt=\"Logo\"><iframe src=\"https://evil.invalid\"></iframe></body></html>");

        var expect = new (string File, string Check)[]
        {
            (docx, "document.querySelector('h1').textContent === 'Annual report' && document.querySelector('h2').textContent === 'Figures' "
                   + "&& document.querySelectorAll('li').length === 2 && document.querySelector('th').textContent === 'Region' "
                   + "&& document.querySelector('td').textContent === 'Ashanti' && document.body.innerText.includes('Kasa served 500 learners.')"),
            (xlsx, "document.querySelector('h2').textContent === 'January' && document.querySelectorAll('th')[1].textContent === 'Cost' "
                   + "&& document.querySelectorAll('td')[0].textContent === 'Data bundle' && document.querySelectorAll('td')[2].textContent === '45'"),
            (epub, "document.querySelector('h1').textContent === 'Chapter one' && document.title !== 'hacked' && !document.querySelector('script')"),
            (csv, "document.querySelectorAll('th')[0].textContent === 'Name' && document.querySelector('td').textContent === 'Mensah, Ama'"),
            (rtf, "document.querySelectorAll('p')[1].textContent === 'Café at 10.' && !document.body.innerText.includes('Arial')"),
            (html, "document.querySelector('h2').textContent === 'Notice' && !document.querySelector('script,iframe,img,a,[onclick],[onerror],[style]') "
                   + "&& document.body.innerText.includes('[Logo]')"),
        };
        string folder = Path.Combine(directory, "docs");
        Directory.CreateDirectory(folder);
        core.SetVirtualHostNameToFolderMapping("kasa-docs-test.invalid", folder, CoreWebView2HostResourceAccessKind.Deny);
        foreach (var (file, check) in expect)
        {
            var result = DocumentConverter.Convert(file);
            string page = Path.GetFileName(file) + ".html";
            File.WriteAllText(Path.Combine(folder, page), result.Html, System.Text.Encoding.UTF8);
            await Navigate(core, "https://kasa-docs-test.invalid/" + page);
            if (await core.ExecuteScriptAsync(check) != "true")
                throw new InvalidDataException($"Document workspace: {Path.GetFileName(file)} was not converted as expected: "
                    + await core.ExecuteScriptAsync("document.body.innerHTML.slice(0, 400)"));
        }
        if (!DocumentConverter.Convert(docx).Summary.StartsWith("2 headings, 1 table"))
            throw new InvalidDataException("Document summary: " + DocumentConverter.Convert(docx).Summary);
        if (!DocumentConverter.Convert(docx).Text.Contains("Ashanti\t210"))
            throw new InvalidDataException("Document text export lost the table.");
    }

    private static void VerifyFiles(string directory)
    {
        string root = Path.Combine(directory, "files");
        Directory.CreateDirectory(Path.Combine(root, "Lessons", "Week 1"));
        File.WriteAllText(Path.Combine(root, "notes.txt"), "Bring the braille slate.");
        File.WriteAllText(Path.Combine(root, "Lessons", "Week 1", "braille notes.txt"), "Dots one to six.");
        void Check(bool ok, string what) { if (!ok) throw new InvalidDataException("File manager: " + what); }
        var entries = FilesWindow.Entries(root);
        Check(entries.Count == 2 && Directory.Exists(entries[0]), "folders come first");
        Check(FilesWindow.Describe(entries[0]) == "Lessons, folder, 1 item", FilesWindow.Describe(entries[0]));
        Check(FilesWindow.Describe(entries[1]).StartsWith("notes.txt, text file, 24 bytes, changed today at "), FilesWindow.Describe(entries[1]));
        Check(FilesWindow.NameProblem("a:b") is not null && FilesWindow.NameProblem("") is not null && FilesWindow.NameProblem("Report 2026") is null, "names");
        Check(Path.GetFileName(FilesWindow.FreeName(root, "notes.txt")) == "notes (2).txt", "never overwrites");
        var found = FilesWindow.Find(root, "braille", 50, CancellationToken.None);
        Check(found.Count == 1 && found[0].EndsWith("braille notes.txt"), "search finds files in sub-folders");

        string zip = Path.Combine(root, "lesson.zip");
        System.IO.Compression.ZipFile.CreateFromDirectory(Path.Combine(root, "Lessons"), zip);
        string outFolder = Path.Combine(root, "lesson");
        FilesWindow.ExtractTo(zip, outFolder);
        Check(File.Exists(Path.Combine(outFolder, "Week 1", "braille notes.txt")), "ZIP extraction");
        string evil = Path.Combine(root, "evil.zip");
        using (var z = System.IO.Compression.ZipFile.Open(evil, System.IO.Compression.ZipArchiveMode.Create))
            using (var w = new StreamWriter(z.CreateEntry("../../escaped.txt").Open())) w.Write("x");
        try
        {
            FilesWindow.ExtractTo(evil, Path.Combine(root, "evil"));
            throw new InvalidDataException("File manager: an archive wrote outside its folder.");
        }
        catch (InvalidDataException error) when (error.Message.Contains("outside its folder")) { }
        Check(!File.Exists(Path.Combine(directory, "escaped.txt")), "nothing escaped");

        string tar = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "tar.exe");
        if (File.Exists(tar))
        {
            string tgz = Path.Combine(root, "lesson.tar.gz");
            var make = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(tar,
                Compat.CommandLine(["-czf", tgz, "-C", Path.Combine(root, "Lessons"), "Week 1"])) { UseShellExecute = false, CreateNoWindow = true })!;
            make.WaitForExit();
            string tarOut = Path.Combine(root, "from-tar");
            FilesWindow.ExtractTo(tgz, tarOut);
            Check(File.Exists(Path.Combine(tarOut, "Week 1", "braille notes.txt")), "tar.gz extraction with Windows' tar");
        }
        Check(FilesWindow.Kind("a.docx") == "Word document" && FilesWindow.Kind("b.MP3") == "audio" && FilesWindow.IsArchive("c.7z"), "kinds");
    }

    private static async Task VerifyDynamicLabels(CoreWebView2 core)
    {
        // Focus-time discovery does not wait for the next coalesced whole-document scan.
        await core.ExecuteScriptAsync("""
            (() => {
              const field = document.createElement('input'); field.id='dynamic-field';
              field.type='text'; field.dataset.tooltip='Amount entry';
              document.body.append(field); field.focus();
            })()
            """);
        await Expect(core, "document.activeElement.id === 'dynamic-field' && document.activeElement.getAttribute('aria-label') === 'Amount entry'");
        await core.ExecuteScriptAsync("document.querySelector('#dynamic-field').autocomplete='section-login one-time-code'");
        await WaitUntil(core, "!document.querySelector('#dynamic-field').hasAttribute('aria-label')");
        await core.ExecuteScriptAsync("document.querySelector('#dynamic-field').removeAttribute('autocomplete')");
        await WaitUntil(core, "document.querySelector('#dynamic-field').getAttribute('aria-label') === 'Amount entry'");
        await core.ExecuteScriptAsync("document.querySelector('#dynamic-field').type='password'");
        await WaitUntil(core, "!document.querySelector('#dynamic-field').hasAttribute('aria-label')");
        await core.ExecuteScriptAsync("document.querySelector('#dynamic-field').type='text'");
        await WaitUntil(core, "document.querySelector('#dynamic-field').getAttribute('aria-label') === 'Amount entry'");
        await core.ExecuteScriptAsync("""
            (() => {
              const label = document.createElement('label'); label.id='dynamic-label';
              label.textContent='Author amount'; document.body.append(label);
              label.htmlFor='dynamic-field';
            })()
            """);
        await WaitUntil(core, "!document.querySelector('#dynamic-field').hasAttribute('aria-label') && document.querySelector('#dynamic-field').labels.length === 1");
        await core.ExecuteScriptAsync("document.querySelector('#dynamic-label').remove(); document.querySelector('#dynamic-field').remove()");


        await core.ExecuteScriptAsync("""
            (() => {
              const field = document.createElement('input'); field.id='profile-field'; field.type='text';
              field.setAttribute('aria-label','Original');
              document.body.append(field);
            })()
            """);
        var profile = RepairProfile.Change(new RepairProfile.Profile(1,"https://kasa-test.invalid/controls.html",[]),
            new RepairProfile.Rule("profile-field","INPUT","text","Saved amount label"));
        await RepairProfile.Apply(core, profile);
        await Expect(core, "document.querySelector('#profile-field').getAttribute('aria-label') === 'Saved amount label'");
        await core.ExecuteScriptAsync("document.querySelector('#profile-field').autocomplete='section-pay billing cc-number'");
        await WaitUntil(core, "document.querySelector('#profile-field').getAttribute('aria-label') === 'Original'");
        await core.ExecuteScriptAsync("document.querySelector('#profile-field').removeAttribute('autocomplete')");
        await WaitUntil(core, "document.querySelector('#profile-field').getAttribute('aria-label') === 'Saved amount label'");
        await core.ExecuteScriptAsync("document.querySelector('#profile-field').setAttribute('aria-label','Updated author label')");
        await WaitUntil(core, "document.querySelector('#profile-field').getAttribute('aria-label') === 'Updated author label'");
        await core.ExecuteScriptAsync("document.querySelector('#profile-field').setAttribute('title','New website hint')");
        await Task.Delay(300);
        await Expect(core, "document.querySelector('#profile-field').getAttribute('aria-label') === 'Updated author label'");
        await RepairProfile.Apply(core, null);
        await Expect(core, "document.querySelector('#profile-field').getAttribute('aria-label') === 'Updated author label'");
        await core.ExecuteScriptAsync("document.querySelector('#profile-field').remove()");

        // A large page can fill the automatic label pool before the user tabs
        // to a later control. Focused control recovery must still work.
        await core.ExecuteScriptAsync("""
            (() => {
              const container = document.createElement('div');
              container.id = 'repair-cap-fixture';
              for (let i = 0; i < 255; i++) {
                const button = document.createElement('button');
                button.id = 'cap-control-' + i;
                button.dataset.tooltip = 'Control ' + i;
                container.append(button);
              }
              document.body.append(container);
            })()
            """);
        await WaitUntil(core, "document.querySelectorAll('#repair-cap-fixture button[aria-label]').length === 250");
        await Expect(core, "!document.querySelector('#cap-control-254').hasAttribute('aria-label')");
        await core.ExecuteScriptAsync("document.querySelector('#cap-control-254').focus()");
        await Expect(core, "document.activeElement.id === 'cap-control-254' && document.activeElement.getAttribute('aria-label') === 'Control 254' && document.querySelectorAll('#repair-cap-fixture button[aria-label]').length === 250");
        // An asynchronously updated tooltip must retain the focused slot.
        await core.ExecuteScriptAsync("document.querySelector('#cap-control-254').dataset.tooltip = 'Updated control 254'");
        await WaitUntil(core, "document.activeElement.id === 'cap-control-254' && document.activeElement.getAttribute('aria-label') === 'Updated control 254'");
        await Expect(core, "document.querySelectorAll('#repair-cap-fixture button[aria-label]').length === 250");
        await core.ExecuteScriptAsync("document.querySelector('#cap-control-0').focus()");
        await Expect(core, "document.activeElement.id === 'cap-control-0' && document.activeElement.getAttribute('aria-label') === 'Control 0' && document.querySelectorAll('#repair-cap-fixture button[aria-label]').length === 250");
        // The focused button may not have its hint yet when it first appears.
        await core.ExecuteScriptAsync("document.querySelector('#cap-control-253').removeAttribute('data-tooltip'); document.querySelector('#cap-control-253').focus()");
        await Expect(core, "document.activeElement.id === 'cap-control-253' && !document.activeElement.hasAttribute('aria-label')");
        await core.ExecuteScriptAsync("document.activeElement.dataset.tooltip = 'Late control 253'");
        await WaitUntil(core, "document.activeElement.id === 'cap-control-253' && document.activeElement.getAttribute('aria-label') === 'Late control 253'");
        await Expect(core, "document.querySelectorAll('#repair-cap-fixture button[aria-label]').length === 250");
        await core.ExecuteScriptAsync("""
            (() => {
              const protectedField = document.createElement('input');
              protectedField.id = 'cap-protected-field'; protectedField.autocomplete = 'one-time-code';
              protectedField.dataset.tooltip = 'Protected code';
              document.querySelector('#repair-cap-fixture').append(protectedField);
              protectedField.focus();
            })()
            """);
        await Expect(core, "document.activeElement.id === 'cap-protected-field' && !document.activeElement.hasAttribute('aria-label') && document.querySelectorAll('#repair-cap-fixture button[aria-label]').length === 250");
        await core.ExecuteScriptAsync("document.querySelector('#enable').focus()");
        await Expect(core, "document.activeElement.id === 'enable' && document.activeElement.getAttribute('aria-label') === 'Author label' && !document.querySelector('#password').hasAttribute('aria-label') && document.querySelectorAll('#repair-cap-fixture button[aria-label]').length === 250");
        await core.ExecuteScriptAsync("document.querySelector('#repair-cap-fixture').remove()");
    }

    private static async Task VerifyRepairProfile(CoreWebView2 core, string directory)
    {
        const string page = "https://kasa-test.invalid/controls.html";
        string profilePath = Path.Combine(directory, "labels.json");
        var profile = RepairProfile.Change(new RepairProfile.Profile(1, page, []),
            new RepairProfile.Rule("unknown", "BUTTON", "", "Open file"));
        RepairProfile.Export(profilePath, profile);
        var imported = RepairProfile.Import(profilePath, page);
        RepairProfile.Save(directory, imported);
        if (RepairProfile.Read(directory, page).Rules.Single().Label != "Open file")
            throw new InvalidDataException("The imported control label was not saved.");
        await RepairProfile.Apply(core, imported);
        await Expect(core, "document.querySelector('#unknown').getAttribute('aria-label') === 'Open file'");
        await Navigate(core, page);
        await RepairProfile.Apply(core, RepairProfile.Read(directory, page));
        await Expect(core, "document.querySelector('#unknown').getAttribute('aria-label') === 'Open file'");
        await RepairProfile.Apply(core, RepairProfile.Change(imported, imported.Rules[0] with { Label = "" }));
        await Expect(core, "!document.querySelector('#unknown').hasAttribute('aria-label')");

        try
        {
            RepairProfile.Import(profilePath, "https://other.invalid/controls.html");
            throw new InvalidOperationException("A repair profile was accepted on another site.");
        }
        catch (InvalidDataException) { }
        File.WriteAllText(profilePath, Json.Write(Json.Obj(("Version", 1), ("Page", page),
            ("Rules", profile.Rules.Select(rule => Json.Obj(("Id", rule.Id), ("Tag", rule.Tag), ("Type", rule.Type),
                                                             ("Label", rule.Label))).ToList()),
            ("Script", "unexpected field"))));
        try
        {
            RepairProfile.Import(profilePath, page);
            throw new InvalidOperationException("A repair profile accepted an unexpected field.");
        }
        catch (JsonException) { }
    }

    private static async Task Navigate(CoreWebView2 core, string address)
    {
        var load = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        void Complete(object? sender, CoreWebView2NavigationCompletedEventArgs args) => load.TrySetResult(args.IsSuccess);
        core.NavigationCompleted += Complete;
        try
        {
            core.Navigate(address);
            if (!await Compat.WithTimeout(load.Task, TimeSpan.FromSeconds(12)))
                throw new InvalidOperationException("Could not open the local browser fixture.");
        }
        finally { core.NavigationCompleted -= Complete; }
    }

    private static async Task Expect(CoreWebView2 core, string expression)
    {
        if (await core.ExecuteScriptAsync(expression) != "true")
            throw new InvalidOperationException("Browser self-test failed: " + expression);
    }

    private static async Task WaitUntil(CoreWebView2 core, string expression)
    {
        for (int i = 0; i < 25; i++)
        {
            if (await core.ExecuteScriptAsync(expression) == "true") return;
            await Task.Delay(90);
        }
        throw new InvalidOperationException("Browser self-test timed out: " + expression);
    }
}
