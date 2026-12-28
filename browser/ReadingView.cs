using Microsoft.Web.WebView2.Core;

/// <summary>A local read-only snapshot, not a web scraper or a reconstruction of interactive controls.</summary>
internal sealed class ReadingView : Form
{
    internal sealed record Snapshot(string Text, bool Truncated);
    internal const string SnapshotScript = """
        (() => {
          const root = document.querySelector('main,[role="main"]') ||
              (document.querySelectorAll('article').length === 1 ? document.querySelector('article') : document.body);
          if (!root) return {text:'',truncated:false};
          const exclude = 'script,style,noscript,template,svg,canvas,video,audio,iframe,form,input,textarea,select,button,nav,aside,dialog,[role="navigation"],[role="complementary"],[role="dialog"],[role="form"],[role="search"],[role="toolbar"],[role="button"],[role="textbox"],[hidden],[inert],[aria-hidden="true"],[contenteditable]:not([contenteditable="false"])';
          const blocks = 'h1,h2,h3,h4,h5,h6,[role="heading"],p,li,blockquote,pre,dt,dd,figcaption,td,th,div,section,article,main';
          const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
          const parts = []; let group = null, segment = [], chars = 0, nodes = 0, truncated = false;
          const started = performance.now();
          const visible = new WeakMap();
          function allowed(el) {
            if (!el) return false;
            if (visible.has(el)) return visible.get(el);
            const style = getComputedStyle(el);
            const ok = !el.closest(exclude) && style.visibility === 'visible' && style.display !== 'none'
                && (style.display === 'contents' || el.getClientRects().length > 0);
            visible.set(el, ok); return ok;
          }
          function flush() {
            if (!segment.length) return;
            let prefix = '';
            if (group && (/^H[1-6]$/.test(group.tagName) || group.getAttribute('role') === 'heading')) {
              const level = group.getAttribute('aria-level') || group.tagName.slice(1);
              prefix = 'Heading' + (/^[1-9]\d?$/.test(level) ? ' ' + level : '') + ': ';
            } else if (group?.tagName === 'LI') prefix = '• ';
            parts.push(prefix + segment.join(' ')); segment = [];
          }
          for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            if (++nodes > 20000 || (nodes % 100 === 0 && performance.now() - started > 160) || chars >= 100000) {
              truncated = true; break;
            }
            let value = (node.nodeValue || '').replace(/\s+/g,' ').trim();
            if (!value || !allowed(node.parentElement)) continue;
            let block = node.parentElement.closest(blocks) || root;
            if (group !== block) { flush(); group = block; }
            if (value.length > 100000 - chars) { value = value.slice(0,100000 - chars); truncated = true; }
            if (value) segment.push(value);
            chars += value.length + 1;
          }
          flush();
          return {text:parts.join('\n\n'),truncated};
        })()
        """;

    internal static Snapshot Read(string json)
    {
        var record = Json.Object(Json.Parse(json)) ?? throw new InvalidDataException("Invalid reading view.");
        // Limit renderer-supplied text before displaying it in a native control.
        var text = Json.Str(record["text"]);
        bool truncated = Json.Bool(record["truncated"]) || text.Length > 120000;
        if (text.Length > 120000) text = text.Substring(0, 120000);
        return new(text.Replace("\r\n", "\n").Replace("\r", "\n").Replace("\n", Environment.NewLine), truncated);
    }

    internal ReadingView(string title, Snapshot snapshot)
    {
        Text = "Reading view — " + new string((title ?? "").Where(c => !char.IsControl(c)).Take(180).ToArray());
        Width = 850; Height = 650; StartPosition = FormStartPosition.CenterParent; MinimizeBox = false;
        var body = new TextBox { Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical,
            WordWrap = true, AccessibleName = "Simplified page text", TabIndex = 0,
            Text = snapshot.Text + (snapshot.Truncated ? Environment.NewLine + Environment.NewLine + "Reading view reached its limit. Return to the original page for the remaining content." : "") };
        var controls = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, TabIndex = 1 };
        var size = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, AccessibleName = "Reader text size", Width = 85 };
        size.Items.AddRange(new object[] { "12", "14", "16", "18", "20", "24", "28", "32" }); size.SelectedIndex = 2;
        var contrast = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, AccessibleName = "Reader contrast", Width = 180 };
        contrast.Items.AddRange(new object[] { "System colors", "White on black", "Yellow on black", "Black on white" }); contrast.SelectedIndex = 0;
        controls.Controls.Add(new Label { Text = "Text size", AutoSize = true, Anchor = AnchorStyles.Left });
        controls.Controls.Add(size);
        controls.Controls.Add(new Label { Text = "Contrast", AutoSize = true, Anchor = AnchorStyles.Left });
        controls.Controls.Add(contrast);
        var close = new Button { Text = "Return to original page", AutoSize = true, DialogResult = DialogResult.Cancel };
        controls.Controls.Add(close);
        var note = new Label { Dock = DockStyle.Bottom, AutoSize = true, Text = "Local text snapshot. Forms, interactive controls and images are not included." };
        Controls.Add(body); Controls.Add(note); Controls.Add(controls); CancelButton = close;
        Font? readerFont = null;
        void Display()
        {
            var next = new Font(Font.FontFamily, float.Parse(size.Text, System.Globalization.CultureInfo.InvariantCulture));
            body.Font = next; readerFont?.Dispose(); readerFont = next;
            body.BackColor = contrast.SelectedIndex is 1 or 2 ? Color.Black : contrast.SelectedIndex == 3 ? Color.White : SystemColors.Window;
            body.ForeColor = contrast.SelectedIndex == 1 ? Color.White : contrast.SelectedIndex == 2 ? Color.Yellow :
                contrast.SelectedIndex == 3 ? Color.Black : SystemColors.WindowText;
        }
        size.SelectedIndexChanged += (_, _) => Display();
        contrast.SelectedIndexChanged += (_, _) => Display();
        Display(); Shown += (_, _) => { body.Focus(); body.SelectionStart = 0; };
        FormClosed += (_, _) => readerFont?.Dispose();
    }
}

internal static class WebsiteAppearance
{
    internal static void Show(Form owner, CoreWebView2Profile profile)
    {
        using var dialog = new Form { Text = "Website appearance", Width = 490, Height = 190,
            StartPosition = FormStartPosition.CenterParent, MinimizeBox = false };
        var label = new Label { Text = "Website color preference (supported websites and browser dialogs)", Dock = DockStyle.Top, AutoSize = true };
        var choice = new ComboBox { Dock = DockStyle.Top, DropDownStyle = ComboBoxStyle.DropDownList,
            AccessibleName = "Website color preference" };
        choice.Items.AddRange(new object[] { "Follow Windows", "Light", "Dark" });
        int initial = (int)profile.PreferredColorScheme;
        choice.SelectedIndex = initial is >= 0 and <= 2 ? initial : 0;
        var bar = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true };
        var apply = new Button { Text = "Apply", AutoSize = true, DialogResult = DialogResult.OK };
        var cancel = new Button { Text = "Cancel", AutoSize = true, DialogResult = DialogResult.Cancel };
        bar.Controls.Add(apply); bar.Controls.Add(cancel);
        dialog.Controls.Add(choice); dialog.Controls.Add(label); dialog.Controls.Add(bar);
        dialog.AcceptButton = apply; dialog.CancelButton = cancel;
        dialog.Shown += (_, _) => choice.Focus();
        if (dialog.ShowDialog(owner) == DialogResult.OK)
            profile.PreferredColorScheme = (CoreWebView2PreferredColorScheme)choice.SelectedIndex;
    }
}
