using System.Globalization;
using Microsoft.Web.WebView2.WinForms;

internal static class ControlInspector
{
    private sealed record Entry(string Role, string Name, string Context, string Id, string Tag, string Type,
                                bool Field, bool Required, string Issue, string Guidance, bool DateEditable);
    private sealed record FormReview(Entry[] Entries, string[] Steps, string[] Notes);

    internal static async Task InspectAsync(Form owner, WebView2 webView, Func<bool> isCurrent, string profileDirectory, bool formOnly = false)
    {
        var core = webView.CoreWebView2;
        var page = core.Source;
        string key = Json.Quote("kasa-" + Guid.NewGuid().ToString("N"));
        string script = SnapshotScript(key, formOnly);
        try
        {
            string json = await core.ExecuteScriptAsync(script);
            if (!isCurrent() || core.Source != page) return;
            var review = formOnly ? ReadReview(json) : null;
            var entries = formOnly ? review?.Entries ?? [] : ReadEntries(Json.Parse(json));
            string? pageKey = RepairProfile.PageKey(page);
            var (action, index) = Pick(owner, entries, pageKey is not null && !formOnly, review);
            if (action == DialogResult.Cancel || !isCurrent() || core.Source != page) return;
            if (action == DialogResult.Abort && index >= 0 && entries[index].DateEditable)
            {
                string? date = EnterDate(owner, entries[index].Name);
                if (date is null || !isCurrent() || core.Source != page) return;
                string result = await core.ExecuteScriptAsync($"window[{key}]?.({index}, false, {Json.Quote(date)})");
                if (isCurrent() && core.Source == page)
                    MessageBox.Show(owner, result == "true" ? "Date entered." :
                        (result.StartsWith("\"", StringComparison.Ordinal) ? Json.Str(Json.Parse(result)) : "The date field changed."),
                        "Enter date");
                return;
            }
            if (action != DialogResult.OK)
            {
                if (pageKey is null) return;
                var profile = RepairProfile.Read(profileDirectory, pageKey);
                if (action == DialogResult.Yes)
                {
                    using var open = new OpenFileDialog { Title = "Import labels for this page", Filter = "Kasa JSON profile|*.json" };
                    if (open.ShowDialog(owner) != DialogResult.OK || !isCurrent() || core.Source != page) return;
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
                if (isCurrent() && core.Source == page)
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

    private static Entry[] ReadEntries(object? value) =>
        (Json.Array(value) ?? []).Select(item => Json.Object(item)).Where(item => item is not null).Select(item => new Entry(
            Json.Str(item!["Role"]), Json.Str(item["Name"]), Json.Str(item["Context"]), Json.Str(item["Id"]),
            Json.Str(item["Tag"]), Json.Str(item["Type"]), Json.Bool(item["Field"]), Json.Bool(item["Required"]),
            Json.Str(item["Issue"]), Json.Str(item["Guidance"]), Json.Bool(item["DateEditable"]))).ToArray();

    private static FormReview? ReadReview(string json)
    {
        var root = Json.Object(Json.Parse(json));
        return root is null ? null
            : new FormReview(ReadEntries(root["Entries"]), Json.Strings(root["Steps"]), Json.Strings(root["Notes"]));
    }

    internal static string SnapshotScript(string quotedKey, bool formOnly = false)
    {
        using var resource = typeof(ControlInspector).Assembly.GetManifestResourceStream("KasaBrowser.InspectControls.js")
            ?? throw new InvalidOperationException("The control inspection script is missing.");
        using var reader = new StreamReader(resource);
        return reader.ReadToEnd().Replace("KASA_INSPECTION_KEY", quotedKey)
            .Replace("KASA_FORM_MODE", formOnly ? "true" : "false");
    }

    internal static bool MatchesSearch(string words, string? query) => (query ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries)
        .All(term => words.IndexOf(term, StringComparison.OrdinalIgnoreCase) >= 0);

    private static (DialogResult Action, int Index) Pick(Form owner, Entry[] entries, bool profiles, FormReview? review)
    {
        bool formOnly = review is not null;
        using var dialog = new Form
        {
            Text = formOnly ? "Form fields" : "Page controls", StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(680, 454), MinimizeBox = false, MaximizeBox = false,
            FormBorderStyle = FormBorderStyle.FixedDialog,
        };
        int errors = entries.Count(entry => entry.Issue.Length > 0);
        string summary = formOnly ? $"{entries.Length} fields found. {errors} need attention. {review!.Notes.Length} form messages."
                                  : "Page controls. Use arrow keys to move.";
        var heading = new Label { Text = summary, AutoSize = true };
        var query = new TextBox { AccessibleName = formOnly ? "Search form fields" : "Search page controls", TabIndex = 0 };
        var searchLabel = new Label { Text = formOnly ? "Search form fields" : "Search page controls", AutoSize = true };
        var filter = new CheckBox { Text = formOnly ? "Only fields needing attention" : "Only controls without a label",
                                    TabIndex = 1, AutoSize = true };
        var list = new ListBox { AccessibleName = summary, TabIndex = 2 };
        var focus = new Button { Text = "&Move focus", DialogResult = DialogResult.OK, TabIndex = 3 };
        var edit = new Button { Text = "Edit &label", DialogResult = DialogResult.Retry, TabIndex = 4 };
        var import = new Button { Text = "&Import labels", DialogResult = DialogResult.Yes, TabIndex = 5, Enabled = profiles };
        var export = new Button { Text = "E&xport labels", DialogResult = DialogResult.No, TabIndex = 6, Enabled = profiles };
        var date = new Button { Text = "Enter &date", DialogResult = DialogResult.Abort, TabIndex = 4 };
        var cancel = new Button { Text = "&Cancel", DialogResult = DialogResult.Cancel, TabIndex = 7 };
        var indices = new List<int>();
        bool Matches(string words) => MatchesSearch(words, query.Text);
        void AddNotice(string words)
        {
            if (!Matches(words)) return;
            indices.Add(-1);
            list.Items.Add(words);
        }
        void Refresh()
        {
            list.BeginUpdate();
            list.Items.Clear();
            indices.Clear();
            if (review is not null)
            {
                foreach (string step in review.Steps)
                {
                    AddNotice($"Current step. {step}");
                }
                foreach (string note in review.Notes)
                {
                    AddNotice($"Form message. {note}");
                }
            }
            for (int i = 0; i < entries.Length; i++)
            {
                var entry = entries[i];
                if (filter.Checked && (formOnly ? entry.Issue.Length == 0 : entry.Name.Length > 0)) continue;
                string name = entry.Name.Length > 0 ? entry.Name : "Unlabeled";
                string context = entry.Context.Length > 0 ? $" under {entry.Context}" : "";
                string required = entry.Required ? ", required" : "";
                string error = entry.Issue.Length > 0 ? $". Needs attention. {entry.Issue}" : "";
                string words = $"{i + 1}. {name}, {entry.Role}{context}{required}{error} {entry.Guidance}".TrimEnd();
                if (!Matches(words)) continue;
                indices.Add(i);
                list.Items.Add(words);
            }
            list.AccessibleDescription = $"{list.Items.Count} matching entries.";
            if (list.Items.Count > 0) list.SelectedIndex = 0;
            SelectionChanged();
            list.EndUpdate();
        }
        heading.SetBounds(12, 10, 640, 20);
        searchLabel.SetBounds(12, 31, 160, 22);
        query.SetBounds(185, 30, 475, 24);
        filter.SetBounds(12, 58, 430, 24);
        list.SetBounds(12, 87, 650, 272);
        focus.SetBounds(12, 375, 100, 28);
        edit.SetBounds(122, 375, 100, 28);
        import.SetBounds(232, 375, 112, 28);
        export.SetBounds(354, 375, 112, 28);
        cancel.SetBounds(476, 375, 95, 28);
        date.SetBounds(122, 375, 100, 28);
        void SelectionChanged()
        {
            int selected = list.SelectedIndex >= 0 ? indices[list.SelectedIndex] : -1;
            focus.Enabled = selected >= 0;
            edit.Enabled = profiles && selected >= 0 && entries[selected].Id.Length > 0;
            date.Enabled = formOnly && selected >= 0 && entries[selected].DateEditable;
        }
        list.SelectedIndexChanged += (_, _) => SelectionChanged();
        filter.CheckedChanged += (_, _) => Refresh();
        query.TextChanged += (_, _) => Refresh();
        query.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Down && list.Items.Count > 0)
            { list.SelectedIndex = 0; list.Focus(); e.SuppressKeyPress = true; }
            if (e.KeyCode == Keys.Enter) { if (list.Items.Count > 0) list.Focus(); e.SuppressKeyPress = true; }
        };
        if (formOnly)
            dialog.Controls.AddRange([heading, searchLabel, query, filter, list, focus, date, cancel]);
        else
            dialog.Controls.AddRange([searchLabel, query, filter, list, focus, edit, import, export, cancel]);
        dialog.AcceptButton = focus;
        query.Enter += (_, _) => dialog.AcceptButton = null;
        query.Leave += (_, _) => dialog.AcceptButton = focus;
        dialog.CancelButton = cancel;
        dialog.Shown += (_, _) => query.Focus();
        edit.Enabled = false;
        Refresh();
        var action = dialog.ShowDialog(owner);
        return (action, list.SelectedIndex >= 0 ? indices[list.SelectedIndex] : -1);
    }

    private static string? EnterDate(Form owner, string name)
    {
        using var dialog = new Form
        {
            Text = "Enter date", StartPosition = FormStartPosition.CenterParent, ClientSize = new Size(490, 142),
            FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false,
        };
        var caption = new Label { Text = $"Date for {name}. Use YYYY-MM-DD.", AutoSize = true };
        var input = new TextBox { AccessibleName = "Date in year, month, day format", MaxLength = 10, TabIndex = 0 };
        var apply = new Button { Text = "&Enter date", TabIndex = 1 };
        var cancel = new Button { Text = "&Cancel", DialogResult = DialogResult.Cancel, TabIndex = 2 };
        caption.SetBounds(12, 12, 460, 24);
        input.SetBounds(12, 42, 460, 27);
        apply.SetBounds(266, 87, 100, 28);
        cancel.SetBounds(374, 87, 98, 28);
        apply.Click += (_, _) =>
        {
            if (DateTime.TryParseExact(input.Text, "yyyy-MM-dd", CultureInfo.InvariantCulture,
                                      DateTimeStyles.None, out _))
                dialog.DialogResult = DialogResult.OK;
            else
            {
                MessageBox.Show(dialog, "Enter a valid date using YYYY-MM-DD.", "Enter date");
                input.Focus();
            }
        };
        dialog.Controls.AddRange([caption, input, apply, cancel]);
        dialog.AcceptButton = apply;
        dialog.CancelButton = cancel;
        return dialog.ShowDialog(owner) == DialogResult.OK ? input.Text : null;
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
