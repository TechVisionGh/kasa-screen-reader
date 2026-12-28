using Microsoft.Web.WebView2.WinForms;

/// <summary>Screen-reader-friendly top-document outline. Navigation focuses, never activates, an item.</summary>
internal static class PageOutline
{
    internal static string Snapshot(string key) => """
        (() => {
          const selector = 'h1,h2,h3,h4,h5,h6,[role="heading"],main,nav,aside,header,footer,[role="main"],[role="navigation"],[role="complementary"],[role="banner"],[role="contentinfo"],[role="search"],[role="region"]';
          const refs = [], entries = [];
          const clean = s => (s || '').replace(/\s+/g,' ').trim().slice(0,200);
          function shown(el) {
            return el.isConnected && !el.closest('[hidden],[inert],[aria-hidden="true"]')
              && el.getClientRects().length && getComputedStyle(el).visibility === 'visible';
          }
          for (const el of document.querySelectorAll(selector)) {
            if (entries.length >= 300) break;
            if (!shown(el)) continue;
            const role = el.getAttribute('role') || '';
            const heading = role === 'heading' || /^H[1-6]$/.test(el.tagName);
            const level = heading ? (el.getAttribute('aria-level') || el.tagName.slice(1)) : '';
            // Avoid turning nested section headers/footers into global landmarks.
            if (!heading && !role && /^(HEADER|FOOTER)$/.test(el.tagName)
                && el.parentElement?.closest('article,aside,main,nav,section')) continue;
            const ids = (el.getAttribute('aria-labelledby') || '').trim().split(/\s+/).slice(0,10);
            const named = clean(ids.map(id => document.getElementById(id)?.textContent || '').join(' '))
                       || clean(el.getAttribute('aria-label'));
            const name = named || (heading ? clean(el.textContent) : '');
            const type = heading ? 'Heading ' + (/^[1-9]\d?$/.test(level) ? level : '')
                : 'Landmark ' + (role || ({MAIN:'main',NAV:'navigation',ASIDE:'complementary',HEADER:'banner',FOOTER:'content info'}[el.tagName] || 'region'));
            if (role === 'region' && !name) continue;
            refs.push(el);
            entries.push(type.trim() + (name ? ': ' + name : ''));
          }
          window[KEY] = index => {
            const el = refs[index];
            if (!el || !el.matches(selector) || !shown(el)) return false;
            const temporary = !el.hasAttribute('tabindex') && el.tabIndex < 0;
            if (temporary) el.setAttribute('tabindex','-1');
            const cleanup = () => { if (temporary && el.getAttribute('tabindex') === '-1') el.removeAttribute('tabindex'); };
            if (temporary) el.addEventListener('blur', cleanup, {once:true});
            el.focus();
            if (document.activeElement !== el) { cleanup(); return false; }
            el.scrollIntoView({block:'nearest',inline:'nearest'});
            return true;
          };
          return entries;
        })()
        """.Replace("KEY", key);

    internal static async Task ShowAsync(Form owner, WebView2 view, Func<bool> current)
    {
        var core = view.CoreWebView2;
        var source = core.Source;
        var key = Json.Quote("kasa-outline-" + Guid.NewGuid().ToString("N"));
        bool Same() => current() && core.Source == source;
        try
        {
            string json = await core.ExecuteScriptAsync(Snapshot(key));
            if (!Same()) return;
            var entries = Json.Strings(Json.Parse(json)).Take(300).ToArray();
            if (entries.Length == 0)
            { MessageBox.Show(owner, "No visible headings or landmarks found.", "Page outline"); return; }
            using var dialog = new Form { Text = "Page outline — headings and landmarks", Width = 720, Height = 480,
                StartPosition = FormStartPosition.CenterParent, MinimizeBox = false };
            var search = new TextBox { Dock = DockStyle.Top, AccessibleName = "Filter headings and landmarks", TabIndex = 0 };
            var list = new ListBox { Dock = DockStyle.Fill, AccessibleName = "Headings and landmarks", TabIndex = 1 };
            var bottom = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true, TabIndex = 2 };
            var go = new Button { Text = "Go to selected item", AutoSize = true, DialogResult = DialogResult.OK };
            var cancel = new Button { Text = "Cancel", AutoSize = true, DialogResult = DialogResult.Cancel };
            bottom.Controls.Add(go); bottom.Controls.Add(cancel);
            var filterLabel = new Label { Text = "Filter headings and landmarks", Dock = DockStyle.Top, AutoSize = true };
            dialog.Controls.Add(list); dialog.Controls.Add(search); dialog.Controls.Add(filterLabel); dialog.Controls.Add(bottom);
            dialog.AcceptButton = go; dialog.CancelButton = cancel;
            var indices = new List<int>();
            void Filter()
            {
                indices.Clear(); list.BeginUpdate(); list.Items.Clear();
                for (int i = 0; i < entries.Length; i++)
                    if (entries[i].IndexOf(search.Text, StringComparison.CurrentCultureIgnoreCase) >= 0)
                    { indices.Add(i); list.Items.Add(entries[i]); }
                if (list.Items.Count > 0) list.SelectedIndex = 0;
                list.EndUpdate(); go.Enabled = list.SelectedIndex >= 0;
            }
            search.TextChanged += (_, _) => Filter();
            search.KeyDown += (_, e) => { if (e.KeyCode == Keys.Down && list.Items.Count > 0)
                { list.Focus(); e.SuppressKeyPress = true; } };
            list.SelectedIndexChanged += (_, _) => go.Enabled = list.SelectedIndex >= 0;
            list.DoubleClick += (_, _) => { if (list.SelectedIndex >= 0) dialog.DialogResult = DialogResult.OK; };
            Filter();
            dialog.Shown += (_, _) => search.Focus();
            if (dialog.ShowDialog(owner) != DialogResult.OK || list.SelectedIndex < 0 || !Same()) return;
            int index = indices[list.SelectedIndex];
            view.Focus();
            if (await core.ExecuteScriptAsync($"window[{key}]?.({index}) === true") != "true" && Same())
                MessageBox.Show(owner, "This item changed or could not take focus.", "Page outline");
        }
        finally
        {
            if (Same())
                try { await core.ExecuteScriptAsync($"delete window[{key}]"); } catch (Exception) { }
        }
    }
}
