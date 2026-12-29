using Microsoft.Web.WebView2.Core;

/// <summary>Opt-in, reversible top-document CSS aids. Stores only three preference bits, never page content.</summary>
internal sealed class PageVisualAids
{
    internal const int Focus = 1, Underline = 2, ReduceMotion = 4;
    private const int All = Focus | Underline | ReduceMotion;
    private readonly string path;
    internal PageVisualAids(string directory) => path = Path.Combine(directory, "page-visual-aids");

    internal int Read()
    {
        try
        {
            if (!File.Exists(path) || new FileInfo(path).Length > 16) return 0;
            return int.TryParse(File.ReadAllText(path), out int value) && value >= 0 && value <= All ? value : 0;
        }
        catch (IOException) { return 0; }
        catch (UnauthorizedAccessException) { return 0; }
    }

    internal void Save(int value)
    {
        if (value < 0 || value > All) throw new ArgumentOutOfRangeException(nameof(value));
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllText(temporary, value.ToString(System.Globalization.CultureInfo.InvariantCulture));
            if (File.Exists(path)) File.Replace(temporary, path, null);
            else File.Move(temporary, path);
        }
        finally { try { File.Delete(temporary); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }

    internal static string Css(int value)
    {
        var css = new System.Text.StringBuilder();
        if ((value & Focus) != 0)
            css.AppendLine(":focus-visible { outline: 3px solid Highlight !important; outline-offset: 2px !important;"
                + " box-shadow: 0 0 0 5px Canvas !important; }");
        if ((value & Underline) != 0)
            css.AppendLine("a[href], [role='link'] { text-decoration-line: underline !important;"
                + " text-underline-offset: 0.16em !important; }");
        if ((value & ReduceMotion) != 0)
            css.AppendLine("*, *::before, *::after { animation-duration: 0.01ms !important;"
                + " animation-iteration-count: 1 !important; transition-duration: 0.01ms !important;"
                + " scroll-behavior: auto !important; }");
        return css.ToString();
    }

    internal static string Script(int value) => """
        (() => {
          const key = Symbol.for('techvisiongh.kasa.visual-aids');
          const old = window[key];
          if (old instanceof HTMLStyleElement && old.ownerDocument === document) old.remove();
          delete window[key];
          const css = CSS_TEXT;
          if (!css) return true;
          const host = document.head || document.documentElement;
          if (!host) return false;
          const style = document.createElement('style');
          style.dataset.kasaVisualAids = 'true';
          style.textContent = css;
          host.appendChild(style);
          window[key] = style;
          return !!style.sheet;
        })()
        """.Replace("CSS_TEXT", Json.Quote(Css(value)));

    internal static async Task<bool> ApplyAsync(CoreWebView2 core, int value)
    {
        // These are cosmetic aids for regular web pages, not the internal document or media player profile.
        if (!Uri.TryCreate(core.Source, UriKind.Absolute, out var uri)
            || (uri.Scheme != "https" && uri.Scheme != "http")
            || uri.Host.Equals(BrowserWindow.DocumentsHost, StringComparison.OrdinalIgnoreCase)) return true;
        return await core.ExecuteScriptAsync(Script(value)) == "true";
    }

    internal bool Show(Form owner)
    {
        int before = Read();
        using var dialog = new Form { Text = "Page visual aids", Width = 570, Height = 330,
            StartPosition = FormStartPosition.CenterParent, MinimizeBox = false, MaximizeBox = false };
        var layout = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, Dock = DockStyle.Fill,
            WrapContents = false, AutoScroll = true, Padding = new Padding(12) };
        var focus = new CheckBox { Text = "Highlight keyboard focus", AutoSize = true,
            Checked = (before & Focus) != 0, TabIndex = 0 };
        var underline = new CheckBox { Text = "Underline page links", AutoSize = true,
            Checked = (before & Underline) != 0, TabIndex = 1 };
        var motion = new CheckBox { Text = "Reduce CSS animations, transitions and smooth scrolling", AutoSize = true,
            Checked = (before & ReduceMotion) != 0, TabIndex = 2 };
        var note = new Label { AutoSize = true, MaximumSize = new Size(510, 0),
            Text = "Optional visual aids for browser pages. Some sites may override them or block injected styles. "
                + "Reduced motion does not stop video, animated images, or script-driven motion; turn it off if a site behaves incorrectly." };
        var apply = new Button { Text = "Apply", AutoSize = true, DialogResult = DialogResult.OK, TabIndex = 3 };
        var cancel = new Button { Text = "Cancel", AutoSize = true, DialogResult = DialogResult.Cancel, TabIndex = 4 };
        layout.Controls.Add(focus); layout.Controls.Add(underline); layout.Controls.Add(motion);
        layout.Controls.Add(note); layout.Controls.Add(apply); layout.Controls.Add(cancel);
        dialog.Controls.Add(layout); dialog.AcceptButton = apply; dialog.CancelButton = cancel;
        dialog.Shown += (_, _) => focus.Focus();
        if (dialog.ShowDialog(owner) != DialogResult.OK) return false;
        Save((focus.Checked ? Focus : 0) | (underline.Checked ? Underline : 0) | (motion.Checked ? ReduceMotion : 0));
        return true;
    }
}
