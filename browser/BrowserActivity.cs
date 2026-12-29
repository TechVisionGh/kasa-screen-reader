/// <summary>Optional, bounded, in-memory browser status history. Never records page content directly.</summary>
internal sealed class BrowserActivity
{
    internal const int Limit = 50, MaxText = 700;
    private readonly List<string> entries = new();
    internal bool Enabled { get; private set; }
    internal void SetEnabled(bool enabled)
    {
        Enabled = enabled;
        if (!enabled) entries.Clear();
    }
    internal void Clear() => entries.Clear();

    internal void Record(string? message)
    {
        if (!Enabled || message is null || string.IsNullOrWhiteSpace(message)) return;
        string text = message.Trim();
        if (text.Length > MaxText) text = text.Substring(0, MaxText - 1) + "…";
        if (entries.Count > 0 && entries[0] == text) return;
        entries.Insert(0, text);
        if (entries.Count > Limit) entries.RemoveAt(entries.Count - 1);
    }

    internal string[] Snapshot() => entries.ToArray();

    internal void Show(Form owner, Func<string> latest)
    {
        using var dialog = new Form { Text = "Browser status and activity", Width = 720, Height = 540,
            StartPosition = FormStartPosition.CenterParent, MinimizeBox = false };
        var main = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 6, Padding = new Padding(10) };
        main.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        main.RowStyles.Add(new RowStyle(SizeType.Absolute, 70));
        main.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        main.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        main.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        main.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        var currentLabel = new Label { Text = "Current browser status", AutoSize = true };
        var current = new TextBox { AccessibleName = "Current browser status", Multiline = true, ReadOnly = true,
            Dock = DockStyle.Fill, ScrollBars = ScrollBars.Vertical, TabIndex = 0 };
        var remember = new CheckBox { Text = "Remember status messages in this window", AutoSize = true,
            Checked = Enabled, TabIndex = 1 };
        var note = new Label { Text = "Off by default. Up to 50 app status messages, newest first, kept only until "
            + "this browser window closes. Notices may contain file names or addresses. Turning this off clears the list.",
            AutoSize = true, MaximumSize = new Size(650, 0) };
        var list = new ListBox { Dock = DockStyle.Fill, AccessibleName = "Recent browser status messages",
            TabIndex = 2, HorizontalScrollbar = true };
        var buttons = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true };
        var refresh = new Button { Text = "Refresh status and list", AutoSize = true, TabIndex = 3 };
        var clear = new Button { Text = "Clear status history", AutoSize = true, TabIndex = 4 };
        var close = new Button { Text = "Close", AutoSize = true, DialogResult = DialogResult.Cancel, TabIndex = 5 };
        buttons.Controls.Add(refresh); buttons.Controls.Add(clear); buttons.Controls.Add(close);
        main.Controls.Add(currentLabel, 0, 0); main.Controls.Add(current, 0, 1);
        main.Controls.Add(remember, 0, 2); main.Controls.Add(note, 0, 3);
        main.Controls.Add(list, 0, 4); main.Controls.Add(buttons, 0, 5);
        dialog.Controls.Add(main); dialog.CancelButton = close;
        void Refresh()
        {
            current.Text = latest();
            list.BeginUpdate();
            list.Items.Clear();
            list.Items.AddRange(Snapshot());
            list.EndUpdate();
            if (list.Items.Count > 0) list.SelectedIndex = 0;
            clear.Enabled = list.Items.Count > 0;
        }
        remember.CheckedChanged += (_, _) => { SetEnabled(remember.Checked); Refresh(); };
        refresh.Click += (_, _) => Refresh();
        clear.Click += (_, _) => { Clear(); Refresh(); };
        Refresh();
        dialog.Shown += (_, _) => current.Focus();
        dialog.ShowDialog(owner);
    }
}
