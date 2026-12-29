/// <summary>Read-only, local discovery of browser commands. Never invokes the selected command.</summary>
internal static class BrowserCommandGuide
{
    internal sealed record Entry(string Name, string Shortcut, string Context)
    {
        public override string ToString() => Name + " — " + Shortcut + ". " + Context;
    }

    private static readonly Entry[] Commands =
    {
        new("Browser command guide", "F1", "Open this help."),
        new("Application menus", "Alt or F10", "Open File, Navigate, View, Accessibility, Bookmarks, Media, Settings and Help. Use arrow keys, Enter and Escape."),
        new("Address bar", "Ctrl+L", "Focus and select the address."),
        new("New tab", "Ctrl+T", "Open a tab."),
        new("Close tab", "Ctrl+W", "Close the selected tab."),
        new("Reopen closed tab", "Ctrl+Shift+T", "Restore a recently closed tab."),
        new("Next tab", "Ctrl+Tab", "Switch to the next tab."),
        new("Previous tab", "Ctrl+Shift+Tab", "Switch to the previous tab."),
        new("Search open tabs", "Ctrl+Shift+A", "Search by title or address."),
        new("Back", "Alt+Left", "Go back if available."),
        new("Forward", "Alt+Right", "Go forward if available."),
        new("Reload", "F5", "Reload the current page."),
        new("Next focus region", "F6", "Move between browser controls and page."),
        new("Previous focus region", "Shift+F6", "Move between regions in reverse."),
        new("Zoom in", "Ctrl+Plus", "Increase page zoom."),
        new("Zoom out", "Ctrl+Minus", "Decrease page zoom."),
        new("Reset zoom", "Ctrl+0", "Return to normal page zoom."),
        new("Find on page", "Ctrl+F", "Open page search."),
        new("Next find result", "F3", "When the Find window is open."),
        new("Previous find result", "Shift+F3", "When the Find window is open."),
        new("Inspect page controls", "F9", "Review accessible page controls."),
        new("Inspect form fields", "Ctrl+F9", "Review form fields."),
        new("Page outline", "Ctrl+Shift+F9", "Review headings and landmarks."),
        new("Reading view", "Ctrl+Alt+R", "Open a local readable page snapshot."),
        new("Page visual aids", "Ctrl+Alt+V", "Choose focus highlighting, link underlining or reduced motion."),
        new("Browser status and activity", "Ctrl+Shift+F8", "Review notices without needing speech."),
        new("Bookmark page", "Ctrl+D", "Save the current page."),
        new("Bookmarks", "Ctrl+Shift+B", "Review bookmarks."),
        new("Browsing history", "Ctrl+H", "Review optional history."),
        new("Clear browsing data", "Ctrl+Shift+Delete", "Choose categories to clear; confirmation required."),
        new("Extensions", "Ctrl+Shift+X", "Manage compatible unpacked extensions."),
        new("Downloads", "Ctrl+J", "Review downloads."),
        new("Download media", "F8", "Open available media download options."),
        new("Media accessibility", "Ctrl+Alt+M", "Review authored captions, transcripts and available interpreter video."),
        new("Converter", "Ctrl+Shift+M", "Open media conversion."),
        new("Player", "Ctrl+Shift+P", "Open Kasa Player."),
        new("Open document", "Ctrl+O", "Choose a local document."),
        new("Files", "Ctrl+Shift+E", "Open browser file tools.")
    };

    internal static Entry[] Search(string? query)
    {
        string[] terms = (query ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        return Commands.Where(entry => terms.All(term =>
            entry.ToString().IndexOf(term, StringComparison.OrdinalIgnoreCase) >= 0)).ToArray();
    }

    internal static void Show(Form owner)
    {
        using var dialog = new Form { Text = "Browser command guide", Width = 790, Height = 560,
            StartPosition = FormStartPosition.CenterParent, MinimizeBox = false };
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 5, Padding = new Padding(12) };
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        var hint = new Label { AutoSize = true, MaximumSize = new Size(730, 0),
            Text = "Search by command or key. Press Down to move into results; Escape closes. "
                + "This guide does not run commands. These are browser keys, not screen-reader profile commands. "
                + "If a website or screen reader intercepts a key, press Control+L to focus browser chrome, then use the application menu." };
        var query = new TextBox { AccessibleName = "Search browser commands", Dock = DockStyle.Top, TabIndex = 0 };
        var count = new Label { AutoSize = true };
        var list = new ListBox { AccessibleName = "Matching browser commands", Dock = DockStyle.Fill,
            HorizontalScrollbar = true, TabIndex = 1 };
        var close = new Button { Text = "Close", AutoSize = true, DialogResult = DialogResult.Cancel, TabIndex = 2 };
        layout.Controls.Add(hint, 0, 0); layout.Controls.Add(query, 0, 1); layout.Controls.Add(count, 0, 2);
        layout.Controls.Add(list, 0, 3); layout.Controls.Add(close, 0, 4);
        dialog.Controls.Add(layout); dialog.CancelButton = close;
        void Refresh()
        {
            var entries = Search(query.Text);
            list.BeginUpdate();
            list.Items.Clear();
            list.Items.AddRange(entries);
            list.EndUpdate();
            count.Text = entries.Length == 1 ? "1 command" : entries.Length + " commands";
            list.AccessibleDescription = count.Text;
        }
        query.TextChanged += (_, _) => Refresh();
        query.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Down && list.Items.Count > 0)
            {
                list.SelectedIndex = 0; list.Focus(); e.SuppressKeyPress = true;
            }
        };
        Refresh();
        dialog.Shown += (_, _) => query.Focus();
        dialog.ShowDialog(owner);
    }
}
