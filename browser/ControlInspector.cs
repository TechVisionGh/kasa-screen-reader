using System.Text.Json;
using Microsoft.Web.WebView2.WinForms;

internal static class ControlInspector
{
    private sealed record Entry(string Role, string Name, string Context);

    internal static async Task InspectAsync(Form owner, WebView2 webView, Func<bool> isCurrent)
    {
        var core = webView.CoreWebView2;
        var page = core.Source;
        string key = JsonSerializer.Serialize("kasa-" + Guid.NewGuid().ToString("N"));
        string script = SnapshotScript(key);
        try
        {
            string json = await core.ExecuteScriptAsync(script);
            if (!isCurrent() || core.Source != page) return;
            var entries = JsonSerializer.Deserialize<Entry[]>(json) ?? [];
            if (entries.Length == 0)
            {
                MessageBox.Show(owner, "Kasa found no visible controls it could move to on this page.",
                    "Page controls", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            int index = Pick(owner, entries);
            if (index < 0 || !isCurrent() || core.Source != page) return;
            webView.Focus();
            var focused = await core.ExecuteScriptAsync($"window[{key}]?.({index}) === true");
            if (focused != "true" && isCurrent())
                MessageBox.Show(owner, "That control changed or could not take keyboard focus.", "Page controls");
        }
        finally
        {
            if (isCurrent() && core.Source == page)
                await core.ExecuteScriptAsync($"delete window[{key}]");
        }
    }

    internal static string SnapshotScript(string quotedKey)
    {
        using var resource = typeof(ControlInspector).Assembly.GetManifestResourceStream("KasaBrowser.InspectControls.js")
            ?? throw new InvalidOperationException("The control inspection script is missing.");
        using var reader = new StreamReader(resource);
        return reader.ReadToEnd().Replace("KASA_INSPECTION_KEY", quotedKey);
    }

    private static int Pick(Form owner, Entry[] entries)
    {
        using var dialog = new Form
        {
            Text = "Page controls", StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(680, 380), MinimizeBox = false, MaximizeBox = false,
            FormBorderStyle = FormBorderStyle.FixedDialog,
        };
        var filter = new CheckBox { Text = "Only controls without a label", TabIndex = 0, AutoSize = true };
        var list = new ListBox { AccessibleName = "Page controls. Use arrow keys to move.", TabIndex = 1 };
        var focus = new Button { Text = "&Move focus", DialogResult = DialogResult.OK, TabIndex = 2 };
        var cancel = new Button { Text = "&Cancel", DialogResult = DialogResult.Cancel, TabIndex = 3 };
        var indices = new List<int>();
        void Refresh()
        {
            list.BeginUpdate();
            list.Items.Clear();
            indices.Clear();
            for (int i = 0; i < entries.Length; i++)
            {
                var entry = entries[i];
                if (filter.Checked && entry.Name.Length > 0) continue;
                indices.Add(i);
                string name = entry.Name.Length > 0 ? entry.Name : "Unlabeled";
                string context = entry.Context.Length > 0 ? $" under {entry.Context}" : "";
                list.Items.Add($"{i + 1}. {name}, {entry.Role}{context}");
            }
            focus.Enabled = list.Items.Count > 0;
            if (focus.Enabled) list.SelectedIndex = 0;
            list.EndUpdate();
        }
        filter.SetBounds(12, 12, 430, 26);
        list.SetBounds(12, 46, 650, 270);
        focus.SetBounds(464, 332, 95, 28);
        cancel.SetBounds(569, 332, 95, 28);
        filter.CheckedChanged += (_, _) => Refresh();
        dialog.Controls.AddRange([filter, list, focus, cancel]);
        dialog.AcceptButton = focus;
        dialog.CancelButton = cancel;
        dialog.Shown += (_, _) => { if (list.Items.Count > 0) list.Focus(); };
        Refresh();
        return dialog.ShowDialog(owner) == DialogResult.OK && list.SelectedIndex >= 0
            ? indices[list.SelectedIndex] : -1;
    }
}
