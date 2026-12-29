using Microsoft.Web.WebView2.WinForms;

internal static class WebMediaAccessibility
{
    internal static string Snapshot(string key) => """
        (() => {
          const clean = s => (s || '').replace(/\s+/g,' ').trim().slice(0,180);
          const visible = e => e.isConnected && !e.closest('[hidden],[inert],[aria-hidden="true"]')
              && (e.tagName === 'AUDIO' || (e.getClientRects().length && getComputedStyle(e).visibility === 'visible'));
          const media = [...document.querySelectorAll('video,audio')].filter(visible).slice(0,30);
          const tracks = media.map(e => Array.from(e.textTracks).filter(t => ['captions','subtitles','descriptions'].includes(t.kind)).slice(0,40));
          const syncKey = Symbol.for('KasaBrowser.interpreterSync');
          let prepared = null;
          function restore() {
            if (prepared) { if (prepared.track.mode === 'hidden' && prepared.original === 'disabled') prepared.track.mode = 'disabled'; prepared=null; }
          }
          function stopPair() {
            if (typeof window[syncKey] === 'function') window[syncKey]();
          }
          window[KEY] = (action, i, j, value) => {
            if (action === 'restore') { restore(); return true; }
            if (action === 'stopPair') { stopPair(); return true; }
            const mediaElement = media[i], track = tracks[i]?.[j];
            if (!mediaElement || !visible(mediaElement)) return false;
            const validTrack = track && Array.from(mediaElement.textTracks).includes(track);
            if (action === 'show' || action === 'hide') {
              if (!validTrack) return false;
              track.mode = action === 'show' ? 'showing' : 'disabled'; return true;
            }
            if (action === 'prepare') {
              restore(); if (!validTrack) return false;
              prepared = {track, original:track.mode};
              if (track.mode === 'disabled') track.mode = 'hidden';
              return true;
            }
            if (action === 'cues') {
              if (!validTrack || !track.cues) return null;
              return Array.from(track.cues).slice(0,500).filter(c => Number.isFinite(c.startTime) && c.startTime >= 0)
                .map(c => ({Start:c.startTime, Text:(c.getCueAsHTML ? c.getCueAsHTML().textContent : c.text || '').trim().slice(0,500)}));
            }
            if (action === 'seek') {
              if (!Number.isFinite(value) || value < 0 || !Number.isFinite(mediaElement.duration) || value > mediaElement.duration) return false;
              try { mediaElement.currentTime = value; return true; } catch { return false; }
            }
            if (action === 'pair') {
              const companion = media[j];
              if (!companion || companion === mediaElement || !visible(companion) || companion.tagName !== 'VIDEO'
                  || mediaElement.tagName !== 'VIDEO' || !Number.isFinite(mediaElement.duration)
                  || !Number.isFinite(companion.duration) || mediaElement.duration <= 0 || companion.duration <= 0) return false;
              stopPair();
              const oldMuted = companion.muted, oldRate = companion.playbackRate;
              let playPending=false, playBlocked=false;
              const events = ['play','pause','ended','seeking','seeked','timeupdate','ratechange'];
              function stop() {
                for (const event of events) mediaElement.removeEventListener(event,sync);
                mediaElement.removeEventListener('emptied',stop); companion.removeEventListener('emptied',stop);
                try { companion.pause(); companion.muted=oldMuted; companion.playbackRate=oldRate; } catch {}
                if (window[syncKey] === stop) delete window[syncKey];
              }
              function sync(event) {
                if (event?.type === 'play') playBlocked=false;
                if (!mediaElement.isConnected || !companion.isConnected) { stop(); return; }
                try {
                  if (Math.abs(companion.currentTime - mediaElement.currentTime) > 0.8)
                    companion.currentTime = Math.min(mediaElement.currentTime,companion.duration);
                  companion.playbackRate=mediaElement.playbackRate;
                  if (mediaElement.paused || mediaElement.ended) companion.pause();
                  else if (companion.paused && !companion.ended && !playPending && !playBlocked) {
                    playPending=true;
                    void companion.play().catch(() => { playBlocked=true; }).finally(() => { playPending=false; });
                  }
                } catch {}
              }
              companion.muted=true;
              window[syncKey]=stop;
              for (const event of events) mediaElement.addEventListener(event,sync);
              mediaElement.addEventListener('emptied',stop); companion.addEventListener('emptied',stop);
              sync(); return true;
            }
            return false;
          };
          return media.map((e,i) => ({
            Name: (e.tagName === 'VIDEO' ? 'Video ' : 'Audio ') + (i+1) + ': ' +
              (clean(e.getAttribute('aria-label')) || clean(e.getAttribute('title')) || 'Unnamed media'),
            Video: e.tagName === 'VIDEO',
            Tracks: tracks[i].map(t => ({Name:clean(t.label)||t.kind, Language:clean(t.language), Kind:t.kind, Mode:t.mode}))
          }));
        })()
        """.Replace("KEY",key);

    private sealed record Track(string Name, string Language, string Kind, string Mode)
    {
        public override string ToString() => $"{Name}, {Kind}, {Language}, {Mode}";
    }
    private sealed record Media(string Name, bool Video, Track[] Tracks)
    {
        public override string ToString() => Name;
    }
    private sealed record Cue(double Start, string Text);

    internal static async Task ShowAsync(Form owner, WebView2 view, Func<bool> current)
    {
        var core = view.CoreWebView2;
        string source = core.Source, key = Json.Quote("kasa-media-" + Guid.NewGuid().ToString("N"));
        bool Same() => current() && core.Source == source;
        Task<string> Call(string action, int i = -1, int j = -1, double value = 0) =>
            core.ExecuteScriptAsync($"window[{key}]?.({Json.Quote(action)},{i},{j},{value.ToString(System.Globalization.CultureInfo.InvariantCulture)})");
        try
        {
            var raw = Json.Array(Json.Parse(await core.ExecuteScriptAsync(Snapshot(key)))) ?? [];
            if (!Same()) return;
            var items = raw.Select(x => Json.Object(x)!).Select(x => new Media(Json.Str(x["Name"]), Json.Bool(x["Video"]),
                (Json.Array(x["Tracks"]) ?? []).Select(v => Json.Object(v)!).Select(v =>
                    new Track(Json.Str(v["Name"]),Json.Str(v["Language"]),Json.Str(v["Kind"]),Json.Str(v["Mode"]))).ToArray())).ToArray();
            if (items.Length == 0) { await Call("stopPair"); if (Same()) MessageBox.Show(owner, "No accessible HTML audio or video found in this page. Embedded players may have their own controls.", "Media accessibility"); return; }
            using var dialog = new Form { Text = "Media accessibility", Width = 720, Height = 520, StartPosition = FormStartPosition.CenterParent };
            var mediaLabel = new Label { Text = "Media on this page", Dock = DockStyle.Top, AutoSize = true };
            var media = new ComboBox { Dock = DockStyle.Top, DropDownStyle = ComboBoxStyle.DropDownList, AccessibleName = "Media on this page", TabIndex = 0 };
            media.Items.AddRange(items.Cast<object>().ToArray());
            var trackLabel = new Label { Text = "Provided caption, subtitle or description tracks", Dock = DockStyle.Top, AutoSize = true };
            var track = new ListBox { Dock = DockStyle.Fill, AccessibleName = "Provided media text tracks", TabIndex = 1 };
            var bar = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true, TabIndex = 2 };
            string action = "";
            Button ActionButton(string title, string name)
            {
                var button = new Button { Text = title, AutoSize = true };
                button.Click += (_, _) => { action = name; dialog.DialogResult = DialogResult.OK; };
                bar.Controls.Add(button); return button;
            }
            var show = ActionButton("Show selected track", "show");
            var hide = ActionButton("Turn off selected track", "hide");
            var transcript = ActionButton("Open transcript", "transcript");
            var pair = ActionButton("Sync a site-provided interpreter video", "pair");
            ActionButton("Stop interpreter sync", "stopPair");
            var close = new Button { Text = "Close", AutoSize = true, DialogResult = DialogResult.Cancel }; bar.Controls.Add(close);
            dialog.CancelButton = close;
            dialog.Controls.Add(track); dialog.Controls.Add(trackLabel); dialog.Controls.Add(media); dialog.Controls.Add(mediaLabel); dialog.Controls.Add(bar);
            void Enable()
            {
                show.Enabled = hide.Enabled = transcript.Enabled = track.SelectedIndex >= 0;
                pair.Enabled = media.SelectedIndex >= 0 && items[media.SelectedIndex].Video && items.Count(x=>x.Video)>1;
            }
            media.SelectedIndexChanged += (_, _) =>
            {
                track.Items.Clear();
                if (media.SelectedIndex >= 0) track.Items.AddRange(items[media.SelectedIndex].Tracks.Cast<object>().ToArray());
                if (track.Items.Count > 0) track.SelectedIndex = 0;
                Enable();
            };
            track.SelectedIndexChanged += (_, _) => Enable();
            media.SelectedIndex = 0; dialog.Shown += (_, _) => media.Focus();
            if (dialog.ShowDialog(owner) != DialogResult.OK || !Same()) return;
            int i = media.SelectedIndex, j = track.SelectedIndex;
            if (action == "pair")
            {
                var indices = Enumerable.Range(0, items.Length).Where(k => k != i && items[k].Video).ToArray();
                using var pick = new Form { Text = "Choose the actual sign-language interpreter video", Width = 600, Height = 360,
                    StartPosition = FormStartPosition.CenterParent };
                var label = new Label { Dock = DockStyle.Top, Height = 64, Text = "Choose an interpreter video already provided by this page. This synchronizes two videos; it does not translate speech or identify a sign language. The companion is muted while synchronized." };
                var list = new ListBox { Dock = DockStyle.Fill, AccessibleName = "Site-provided interpreter video" };
                list.Items.AddRange(indices.Select(k => (object)items[k].Name).ToArray());
                var bottom = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true };
                var okay = new Button { Text = "Start synchronization", AutoSize = true, DialogResult = DialogResult.OK };
                var cancel = new Button { Text = "Cancel", AutoSize = true, DialogResult = DialogResult.Cancel };
                bottom.Controls.Add(okay); bottom.Controls.Add(cancel); pick.Controls.Add(list); pick.Controls.Add(label); pick.Controls.Add(bottom);
                pick.CancelButton = cancel;
                okay.Enabled = false; list.SelectedIndexChanged += (_,_)=>okay.Enabled=list.SelectedIndex>=0;
                if (pick.ShowDialog(owner) != DialogResult.OK || list.SelectedIndex < 0 || !Same()) return;
                var result = await Call("pair", i, indices[list.SelectedIndex]);
                if (Same()) MessageBox.Show(owner, result == "true" ? "Interpreter synchronization enabled for the selected videos. If playback is blocked, start the interpreter on the site. Use Media accessibility to stop synchronization. No translation is generated." : "These videos could not be synchronized. Both must be available with known durations.", "Interpreter video");
            }
            else if (action == "transcript")
            {
                if (j < 0 || await Call("prepare",i,j) != "true") return;
                List<object?>? rows = null;
                try
                {
                    for (int k=0;k<15 && Same();k++)
                    {
                        rows=Json.Array(Json.Parse(await Call("cues",i,j)));
                        if (rows is { Count: > 0 }) break;
                        await Task.Delay(150);
                    }
                }
                finally { if (Same()) await Call("restore"); }
                if (!Same()) return;
                var cues=(rows??[]).Select(x=>Json.Object(x)!).Select(x=>new Cue(x["Start"] is double d ? d : -1, Json.Str(x["Text"])))
                    .Where(x=>x.Start>=0&&x.Start<=864000&&!string.IsNullOrWhiteSpace(x.Text)).ToArray();
                if (cues.Length==0) { MessageBox.Show(owner,"No accessible text cues found. The site may restrict this track or provide captions through a different player.","Transcript"); return; }
                using var reader = new Form { Text = "Provided transcript — first 500 cues", Width=750, Height=500, StartPosition=FormStartPosition.CenterParent };
                var list = new ListBox { Dock=DockStyle.Fill, AccessibleName="Timed transcript cues" };
                list.Items.AddRange(cues.Select(c=>(object)($"{TimeSpan.FromSeconds(c.Start):g} — {c.Text}")).ToArray());
                var bottom=new FlowLayoutPanel { Dock=DockStyle.Bottom,AutoSize=true };
                var seek=new Button{Text="Seek to selected cue",AutoSize=true,DialogResult=DialogResult.OK};
                var cancel=new Button{Text="Close",AutoSize=true,DialogResult=DialogResult.Cancel};
                bottom.Controls.Add(seek);bottom.Controls.Add(cancel);reader.Controls.Add(list);reader.Controls.Add(bottom);
                reader.AcceptButton=seek;reader.CancelButton=cancel;list.SelectedIndex=0;
                if(reader.ShowDialog(owner)==DialogResult.OK && list.SelectedIndex>=0 && Same())
                {
                    var result=await Call("seek",i,j,cues[list.SelectedIndex].Start);
                    if(Same() && result!="true")MessageBox.Show(owner,"The site does not allow seeking to that cue.","Transcript");
                }
            }
            else
            {
                var result = await Call(action,i,j);
                if (Same()) MessageBox.Show(owner, result == "true" ? "Media setting updated." : "This media or track is no longer available.", "Media accessibility");
            }
        }
        finally
        {
            if (Same()) try { await Call("restore"); await core.ExecuteScriptAsync($"delete window[{key}]"); } catch (Exception) { }
        }
    }
}
