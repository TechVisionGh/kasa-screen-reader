using System.Text.Json;
using Microsoft.Web.WebView2.WinForms;

internal static class ControlInspector
{
    private sealed record Entry(string Role, string Name, string Context, string Id, string Tag, string Type,
                                bool Field, bool Required, string Issue);

    internal static async Task InspectAsync(Form owner, WebView2 webView, Func<bool> isCurrent, string profileDirectory, bool formOnly = false)
    {
        var core = webView.CoreWebView2;
        var page = core.Source;
        string key = JsonSerializer.Serialize("kasa-" + Guid.NewGuid().ToString("N"));
        string script = SnapshotScript(key, formOnly);
        try
        {
            string json = await core.ExecuteScriptAsync(script);
            if (!isCurrent() || core.Source != page) return;
            var entries = JsonSerializer.Deserialize<Entry[]>(json) ?? [];
            string? pageKey = RepairProfile.PageKey(page);
            var (action, index) = Pick(owner, entries, pageKey is not null && !formOnly, formOnly);
            if (action == DialogResult.Cancel || !isCurrent() || core.Source != page) return;
            if (action != DialogResult.OK)
            {
                if (pageKey is null) return;
                var profile = RepairProfile.Read(profileDirectory, pageKey);
                if (action == DialogResult.Yes)
                {
                    using var open = new OpenFileDialog { Title = "Import labels for this page", Filter = "Kasa JSON profile|*.json" };
                    if (open.ShowDialog(owner) != DialogResult.OK) return;
                    profile = RepairProfile.Import(open.FileName, pageKey);
                    if (MessageBox.Show(owner, $"Replace saved labels for this page with {profile.Rules.Length} imported labels?",
                                        "Import page labels", MessageBoxButtons.YesNo) != DialogResult.Yes) return;
                }
                else if (action == DialogResult.No)
                {
                    if (profile.Rules.Length == 0)
                    {
                        MessageBox.Show(owner, "This page has no saved labels to export.", "Export page labels");
                        return;
                    }
                    using var save = new SaveFileDialog { Title = "Export page labels", Filter = "Kasa JSON profile|*.json",
                        FileName = "kasa-page-labels.json", AddExtension = true, DefaultExt = "json" };
                    if (save.ShowDialog(owner) == DialogResult.OK && isCurrent() && core.Source == page)
                        RepairProfile.Export(save.FileName, profile);
                    return;
                }
                else if (action == DialogResult.Retry && index >= 0)
                {
                    var entry = entries[index];
                    string? value = EditLabel(owner, entry, profile.Rules.FirstOrDefault(rule => rule.Id == entry.Id)?.Label);
                    if (value is null || !isCurrent() || core.Source != page
                            || await core.ExecuteScriptAsync($"window[{key}]?.({index}, true) === true") != "true")
                        return;
                    profile = RepairProfile.Change(profile, new(entry.Id, entry.Tag, entry.Type, value));
                }
                else return;

                if (!isCurrent() || core.Source != page) return;
                RepairProfile.Save(profileDirectory, profile);
                await RepairProfile.Apply(core, profile);
                MessageBox.Show(owner, "Page labels saved.", "Kasa Browser");
                return;
            }
            if (index < 0) return;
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

    internal static string SnapshotScript(string quotedKey, bool formOnly = false)
    {
        using var resource = typeof(ControlInspector).Assembly.GetManifestResourceStream("KasaBrowser.InspectControls.js")
            ?? throw new InvalidOperationException("The control inspection script is missing.");
        using var reader = new StreamReader(resource);
        return reader.ReadToEnd().Replace("KASA_INSPECTION_KEY", quotedKey)
            .Replace("KASA_FORM_MODE", formOnly ? "true" : "false");
    }

    private static (DialogResult Action, int Index) Pick(Form owner, Entry[] entries, bool profiles, bool formOnly)
    {
        using var dialog = new Form
        {
            Text = formOnly ? "Form fields" : "Page controls", StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(680, 410), MinimizeBox = false, MaximizeBox = false,
            FormBorderStyle = FormBorderStyle.FixedDialog,
        };
        int errors = entries.Count(entry => entry.Issue.Length > 0);
        string summary = formOnly ? $"{entries.Length} fields found. {errors} need attention."
                                  : "Page controls. Use arrow keys to move.";
        var heading = new Label { Text = summary, AutoSize = true };
        var filter = new CheckBox { Text = formOnly ? "Only fields needing attention" : "Only controls without a label",
                                    TabIndex = 0, AutoSize = true };
        var list = new ListBox { AccessibleName = summary, TabIndex = 1 };
        var focus = new Button { Text = "&Move focus", DialogResult = DialogResult.OK, TabIndex = 2 };
        var edit = new Button { Text = "Edit &label", DialogResult = DialogResult.Retry, TabIndex = 3 };
        var import = new Button { Text = "&Import labels", DialogResult = DialogResult.Yes, TabIndex = 4, Enabled = profiles };
        var export = new Button { Text = "E&xport labels", DialogResult = DialogResult.No, TabIndex = 5, Enabled = profiles };
        var cancel = new Button { Text = "&Cancel", DialogResult = DialogResult.Cancel, TabIndex = 6 };
        var indices = new List<int>();
        void Refresh()
        {
            list.BeginUpdate();
            list.Items.Clear();
            indices.Clear();
            for (int i = 0; i < entries.Length; i++)
            {
                var entry = entries[i];
                if (filter.Checked && (formOnly ? entry.Issue.Length == 0 : entry.Name.Length > 0)) continue;
                indices.Add(i);
                string name = entry.Name.Length > 0 ? entry.Name : "Unlabeled";
                string context = entry.Context.Length > 0 ? $" under {entry.Context}" : "";
                string required = entry.Required ? ", required" : "";
                string error = entry.Issue.Length > 0 ? $". Needs attention. {entry.Issue}" : "";
                list.Items.Add($"{i + 1}. {name}, {entry.Role}{context}{required}{error}");
            }
            focus.Enabled = list.Items.Count > 0;
            if (focus.Enabled) list.SelectedIndex = 0;
            list.EndUpdate();
        }
        heading.SetBounds(12, 10, 640, 20);
        filter.SetBounds(12, 31, 430, 24);
        list.SetBounds(12, 60, 650, 256);
        focus.SetBounds(12, 332, 100, 28);
        edit.SetBounds(122, 332, 100, 28);
        import.SetBounds(232, 332, 112, 28);
        export.SetBounds(354, 332, 112, 28);
        cancel.SetBounds(476, 332, 95, 28);
        list.SelectedIndexChanged += (_, _) =>
            edit.Enabled = profiles && list.SelectedIndex >= 0 && entries[indices[list.SelectedIndex]].Id.Length > 0;
        filter.CheckedChanged += (_, _) => Refresh();
        if (formOnly)
            dialog.Controls.AddRange([heading, filter, list, focus, cancel]);
        else
            dialog.Controls.AddRange([filter, list, focus, edit, import, export, cancel]);
        dialog.AcceptButton = focus;
        dialog.CancelButton = cancel;
        dialog.Shown += (_, _) => { if (list.Items.Count > 0) list.Focus(); };
        edit.Enabled = false;
        Refresh();
        var action = dialog.ShowDialog(owner);
        return (action, list.SelectedIndex >= 0 ? indices[list.SelectedIndex] : -1);
    }

    private static string? EditLabel(Form owner, Entry entry, string? existing)
    {
        using var dialog = new Form
        {
            Text = "Edit page control label", StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(500, 132), FormBorderStyle = FormBorderStyle.FixedDialog,
            MinimizeBox = false, MaximizeBox = false,
        };
        var caption = new Label { Text = $"Label for {entry.Role}. Leave empty to remove a saved label.", AutoSize = true };
        var input = new TextBox { AccessibleName = "Control label. Leave empty to remove.", Text = existing ?? "",
                                  MaxLength = 120, TabIndex = 0 };
        var save = new Button { Text = "&Save label", DialogResult = DialogResult.OK, TabIndex = 1 };
        var cancel = new Button { Text = "&Cancel", DialogResult = DialogResult.Cancel, TabIndex = 2 };
        caption.SetBounds(12, 12, 472, 28);
        input.SetBounds(12, 40, 472, 28);
        save.SetBounds(282, 84, 96, 28);
        cancel.SetBounds(388, 84, 96, 28);
        dialog.Controls.AddRange([caption, input, save, cancel]);
        dialog.AcceptButton = save;
        dialog.CancelButton = cancel;
        return dialog.ShowDialog(owner) == DialogResult.OK ? input.Text.Trim() : null;
    }
}
