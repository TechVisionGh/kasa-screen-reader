using Microsoft.Web.WebView2.Core;

internal sealed class PageFindWindow : Form
{
    private readonly CoreWebView2Find find;
    private readonly CoreWebView2Environment environment;
    private readonly Func<bool> current;
    private readonly Action<string> announce;
    private readonly TextBox query = new() { Width = 260, MaxLength = 256, AccessibleName = "Find text on page", TabIndex = 0 };
    private readonly CheckBox caseSensitive = new() { Text = "Match case", AutoSize = true, TabIndex = 1 };
    private readonly Button search = new() { Text = "Find", AutoSize = true, TabIndex = 2 };
    private readonly Button previous = new() { Text = "Previous match", AutoSize = true, TabIndex = 3 };
    private readonly Button next = new() { Text = "Next match", AutoSize = true, TabIndex = 4 };
    private readonly Label status = new() { Text = "Enter text to find.", Dock = DockStyle.Bottom, Height = 30, AccessibleName = "Find results" };
    private bool active, busy, closed;
    private bool awaitingFirstCount;

    internal PageFindWindow(CoreWebView2 core, CoreWebView2Environment environment, Func<bool> current, Action<string> announce)
    {
        find = core.Find; this.environment = environment; this.current = current; this.announce = announce;
        Text = "Find on page"; Width = 580; Height = 160; StartPosition = FormStartPosition.CenterParent; MinimizeBox = false;
        var items = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoScroll = true };
        var close = new Button { Text = "Close", AutoSize = true, TabIndex = 5 };
        items.Controls.Add(new Label { Text = "Find text", AutoSize = true, Anchor = AnchorStyles.Left });
        items.Controls.Add(query); items.Controls.Add(caseSensitive); items.Controls.Add(search);
        items.Controls.Add(previous); items.Controls.Add(next); items.Controls.Add(close);
        Controls.Add(items); Controls.Add(status); AcceptButton = search;
        query.TextChanged += (_, _) => ResetQuery();
        caseSensitive.CheckedChanged += (_, _) => ResetQuery();
        search.Click += async (_, _) => await SearchAsync();
        next.Click += (_, _) => Step(true); previous.Click += (_, _) => Step(false); close.Click += (_, _) => Close();
        find.MatchCountChanged += OnCountChanged;
        Shown += (_, _) => FocusSearch();
        FormClosed += (_, _) =>
        {
            closed = true;
            try { find.MatchCountChanged -= OnCountChanged; find.Stop(); } catch (Exception) { }
        };
        UpdateButtons();
    }

    protected override bool ProcessCmdKey(ref Message message, Keys key)
    {
        if (key == Keys.Escape) { Close(); return true; }
        if (key == Keys.F3 || key == (Keys.Shift | Keys.F3)) { Step(key == Keys.F3); return true; }
        return base.ProcessCmdKey(ref message, key);
    }

    internal void FocusSearch() { Activate(); query.Focus(); query.SelectAll(); }

    private void UpdateButtons()
    {
        query.Enabled = caseSensitive.Enabled = !busy;
        search.Enabled = !busy && !string.IsNullOrWhiteSpace(query.Text);
        next.Enabled = previous.Enabled = !busy && active;
    }

    private void ResetQuery()
    {
        awaitingFirstCount = false;
        if (active) { active = false; try { find.Stop(); } catch (Exception) { } }
        status.Text = "Enter text, then press Find."; UpdateButtons();
    }

    private void OnCountChanged(object? sender, object args)
    {
        if (!closed && active && current())
            try
            {
                int count = find.MatchCount;
                if (awaitingFirstCount && count > 0) { awaitingFirstCount = false; Say(MatchMessage(count)); }
                else status.Text = MatchMessage(count);
            }
            catch (Exception) { }
    }

    internal static string MatchMessage(int count) => count == 0 ? "No matches found." : $"{count} match{(count == 1 ? "" : "es")} found.";

    private void Say(string message)
    {
        if (closed || !current()) return;
        status.Text = message;
        announce(message);
    }

    private async Task SearchAsync()
    {
        if (busy || closed || !current()) return;
        string term = query.Text;
        if (string.IsNullOrWhiteSpace(term)) return;
        busy = true; active = false; UpdateButtons();
        try
        {
            var options = environment.CreateFindOptions();
            options.FindTerm = term; options.IsCaseSensitive = caseSensitive.Checked; options.SuppressDefaultFindDialog = true;
            await find.StartAsync(options);
            if (closed || !current()) return;
            active = true; int count = find.MatchCount;
            awaitingFirstCount = count == 0;
            Say(MatchMessage(count));
        }
        catch (Exception) { Say("Could not search this page."); }
        finally { busy = false; if (!closed) UpdateButtons(); }
    }

    internal void Step(bool forward)
    {
        if (closed || busy || !active || !current()) return;
        try
        {
            int count = find.MatchCount;
            if (count == 0) { Say(MatchMessage(0)); return; }
            if (forward) find.FindNext(); else find.FindPrevious();
            Say((forward ? "Next match. " : "Previous match. ") + MatchMessage(count));
        }
        catch (Exception) { Say("Search stopped. Find the text again."); active = false; UpdateButtons(); }
    }
}
