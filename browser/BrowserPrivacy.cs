using Microsoft.Web.WebView2.Core;

internal sealed class BrowserHistory
{
    internal sealed record Entry(string Url, string When);
    private const int Limit = 200;
    private readonly string marker, path, lockPath;
    private readonly object queueGate = new();
    private string? lastQueuedUrl;
    private DateTime lastQueuedAt;
    internal BrowserHistory(string data)
    {
        marker = Path.Combine(data, "record-history");
        path = Path.Combine(data, "history.json");
        lockPath = Path.Combine(data, "history.lock");
    }
    internal bool Enabled => File.Exists(marker);
    internal string? Generation()
    {
        try { return File.Exists(marker) ? File.ReadAllText(marker) : null; }
        catch (IOException) { return null; } catch (UnauthorizedAccessException) { return null; }
    }
    private FileStream Acquire()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        return new FileStream(lockPath, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
    }
    internal void SetEnabled(bool enabled)
    {
        using var guard = Acquire();
        if (enabled)
        {
            File.WriteAllText(marker, Guid.NewGuid().ToString("N"));
        }
        else
        {
            File.Delete(marker);
            File.Delete(path);
        }
    }
    internal void Clear()
    {
        using var guard = Acquire();
        // Invalidate all queued visits made before clear, including visits queued in other windows.
        if (Enabled) File.WriteAllText(marker, Guid.NewGuid().ToString("N"));
        File.Delete(path);
    }
    private List<Entry> ReadUnlocked()
    {
        if (!File.Exists(path)) return [];
        if (new FileInfo(path).Length > 1500000) throw new InvalidDataException("History file is too large.");
        var raw = Json.Array(Json.Parse(File.ReadAllText(path))) ?? throw new InvalidDataException("Invalid history file.");
        if (raw.Count > Limit) throw new InvalidDataException("History limit exceeded.");
        var items=new List<Entry>();
        foreach(var entry in raw)
        {
            var obj=Json.Object(entry)??throw new InvalidDataException("Invalid history entry.");
            var url=BrowserBookmarks.SafeUrl(Json.Str(obj["Url"]),false)??throw new InvalidDataException("Invalid history URL.");
            var when=Json.Str(obj["When"]);
            if(!DateTime.TryParseExact(when,"O",System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.RoundtripKind,out _))throw new InvalidDataException("Invalid history date.");
            items.Add(new(url,when));
        }
        return items;
    }
    internal Entry[] Read()
    {
        using var guard=Acquire();
        return ReadUnlocked().ToArray();
    }
    private void Write(List<Entry> items)
    {
        string temp=path+".tmp";
        try
        {
            File.WriteAllText(temp,Json.Write(items.Select(e=>Json.Obj(("Url",e.Url),("When",e.When))).ToList()));
            Compat.MoveOverwrite(temp,path);
        }
        finally { try{File.Delete(temp);}catch(IOException){}catch(UnauthorizedAccessException){} }
    }
    internal void Remove(string address)
    {
        using var guard=Acquire();
        if(Enabled)File.WriteAllText(marker,Guid.NewGuid().ToString("N"));
        var items=ReadUnlocked();
        if(items.RemoveAll(e=>e.Url==address)>0)Write(items);
    }
    internal void Record(string? address,string? generation,DateTime time)
    {
        if(generation is null||BrowserBookmarks.SafeUrl(address,false) is not { } safe)return;
        using var guard=Acquire();
        if(Generation()!=generation)return;
        var entries=ReadUnlocked();
        string stamp=time.ToUniversalTime().ToString("O",System.Globalization.CultureInfo.InvariantCulture);
        var old=entries.FirstOrDefault(e=>e.Url==safe);
        if(old is not null&&string.CompareOrdinal(old.When,stamp)>=0)return;
        entries.RemoveAll(e=>e.Url==safe);
        entries.Add(new(safe,stamp));
        Write(entries.OrderByDescending(e=>e.When,StringComparer.Ordinal).Take(Limit).ToList());
    }
    internal void QueueVisit(string url)
    {
        // The default-off check avoids work during ordinary browsing. Store no query, fragment or title.
        if(!Enabled||BrowserBookmarks.SafeUrl(url,false) is not { } safe)return;
        var generation=Generation();
        if(generation is null)return;
        var when=DateTime.UtcNow;
        lock(queueGate)
        {
            if(lastQueuedUrl==safe&&(when-lastQueuedAt).TotalSeconds<5)return;
            lastQueuedUrl=safe;lastQueuedAt=when;
        }
        _=Task.Run(()=>
        {
            for(int i=0;i<3;i++)
            {
                try{Record(url,generation,when);return;}
                catch(IOException){if(i<2)System.Threading.Thread.Sleep(25);}
                catch(Exception){return;} // optional history never interrupts page navigation
            }
        });
    }
}

internal sealed class BrowserHistoryWindow : Form
{
    private readonly BrowserHistory history;
    private readonly TextBox filter=new(){Dock=DockStyle.Top,AccessibleName="Search local history",TabIndex=0};
    private readonly ListBox list=new(){Dock=DockStyle.Fill,AccessibleName="Local browsing history",TabIndex=1};
    private readonly Label state=new(){Dock=DockStyle.Bottom,Height=38,AccessibleName="Recording status"};
    private readonly Button toggle=new(){AutoSize=true};
    private readonly Button open=new(){Text="Open in new tab",AutoSize=true};
    private readonly Button remove=new(){Text="Remove selected",AutoSize=true};
    private readonly List<BrowserHistory.Entry> matching=new();
    private BrowserHistory.Entry[] items=[];
    internal string? OpenAddress{get;private set;}
    internal BrowserHistoryWindow(BrowserHistory history)
    {
        this.history=history;
        Text="Kasa local browsing history";Width=780;Height=485;StartPosition=FormStartPosition.CenterParent;
        var label=new Label{Text="Search website addresses (queries and fragments excluded)",Dock=DockStyle.Top,AutoSize=true};
        var bar=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true,TabIndex=2};
        var clear=new Button{Text="Clear local history",AutoSize=true};
        var close=new Button{Text="Close",AutoSize=true,DialogResult=DialogResult.Cancel};
        bar.Controls.Add(toggle);bar.Controls.Add(open);bar.Controls.Add(remove);bar.Controls.Add(clear);bar.Controls.Add(close);
        Controls.Add(list);Controls.Add(filter);Controls.Add(label);Controls.Add(state);Controls.Add(bar);
        AcceptButton=open;CancelButton=close;
        open.Click+=(_,_)=>OpenSelected();list.DoubleClick+=(_,_)=>OpenSelected();
        filter.TextChanged+=(_,_)=>RefreshList();
        filter.KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Down&&list.Items.Count>0){list.Focus();e.SuppressKeyPress=true;}};
        list.SelectedIndexChanged+=(_,_)=>open.Enabled=remove.Enabled=Selected()!=null;
        toggle.Click+=(_,_)=>Run(()=>
        {
            bool enable=!history.Enabled;
            string message=enable?
                "Record successful active-tab website addresses on this computer? Query strings, fragments and page titles are excluded, but paths may contain private information. This is not private browsing; WebView2 has separate profile data.":
                "Turn off Kasa local history and delete the saved entries? This does not clear other WebView2 profile data.";
            if(MessageBox.Show(this,message,"Local history",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            history.SetEnabled(enable);Reload();
        });
        remove.Click+=(_,_)=>Run(()=>
        {
            if(Selected() is not { } entry||MessageBox.Show(this,"Remove this history entry?","Local history",MessageBoxButtons.YesNo,
                MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            history.Remove(entry.Url);Reload();
        });
        clear.Click+=(_,_)=>Run(()=>
        {
            if(MessageBox.Show(this,"Delete all Kasa local history entries?","Local history",MessageBoxButtons.YesNo,
                MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            history.Clear();Reload();
        });
        Shown+=(_,_)=>{Run(Reload);filter.Focus();};
    }
    private BrowserHistory.Entry? Selected()=>list.SelectedIndex>=0&&list.SelectedIndex<matching.Count?matching[list.SelectedIndex]:null;
    private void OpenSelected(){if(Selected() is { } entry){OpenAddress=entry.Url;DialogResult=DialogResult.OK;}}
    private void Run(Action action)
    {
        try{action();}catch(Exception){MessageBox.Show(this,"Could not update local history. Try again.","Local history");}
    }
    private void Reload(){items=history.Read();RefreshList();}
    private void RefreshList()
    {
        matching.Clear();list.BeginUpdate();list.Items.Clear();
        foreach(var entry in items)
        {
            if(entry.Url.IndexOf(filter.Text,StringComparison.CurrentCultureIgnoreCase)<0)continue;
            matching.Add(entry);list.Items.Add($"{entry.Url} — {DateTime.Parse(entry.When,System.Globalization.CultureInfo.InvariantCulture,System.Globalization.DateTimeStyles.RoundtripKind).ToLocalTime():g}");
        }
        if(matching.Count>0)list.SelectedIndex=0;
        list.EndUpdate();open.Enabled=remove.Enabled=Selected()!=null;
        toggle.Text=history.Enabled?"Disable and clear local history":"Enable local history";
        state.Text=$"Local history {(history.Enabled?"on":"off")}. {matching.Count} results. WebView2 profile data is separate.";
    }
}

internal sealed class BrowserSearchPreference
{
    private readonly string path;
    internal BrowserSearchPreference(string data)=>path=Path.Combine(data,"search-provider");
    internal static readonly string[] Providers=["Bing","Google","DuckDuckGo"];
    internal string Read()
    {
        try
        {
            if(File.Exists(path)&&new FileInfo(path).Length<=64)
            {var value=File.ReadAllText(path).Trim();if(Providers.Contains(value))return value;}
        }
        catch(IOException){}catch(UnauthorizedAccessException){}
        return "Bing";
    }
    internal void Write(string provider)
    {
        if(!Providers.Contains(provider))throw new InvalidDataException("Unknown provider.");
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
        try{File.WriteAllText(temp,provider);Compat.MoveOverwrite(temp,path);}
        finally{try{File.Delete(temp);}catch(IOException){}catch(UnauthorizedAccessException){}}
    }
    internal static string SearchUrl(string provider,string query)=>(provider switch
    {
        "Google"=>"https://www.google.com/search?q=",
        "DuckDuckGo"=>"https://duckduckgo.com/?q=",
        _=>"https://www.bing.com/search?q="
    })+Uri.EscapeDataString(query);

    internal void Show(Form owner)
    {
        using var dialog=new Form{Text="Search engine",Width=480,Height=200,StartPosition=FormStartPosition.CenterParent};
        var label=new Label{Text="Search provider for address-bar queries",Dock=DockStyle.Top,AutoSize=true};
        var select=new ComboBox{Dock=DockStyle.Top,DropDownStyle=ComboBoxStyle.DropDownList,AccessibleName="Search provider"};
        select.Items.AddRange(Providers.Cast<object>().ToArray());select.SelectedItem=Read();
        var note=new Label{Text="Search terms are sent to the selected provider. Website addresses still open directly.",Dock=DockStyle.Top,Height=44};
        var bar=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true};
        var save=new Button{Text="Apply",AutoSize=true,DialogResult=DialogResult.OK};
        var cancel=new Button{Text="Cancel",AutoSize=true,DialogResult=DialogResult.Cancel};
        bar.Controls.Add(save);bar.Controls.Add(cancel);dialog.Controls.Add(note);dialog.Controls.Add(select);dialog.Controls.Add(label);dialog.Controls.Add(bar);
        dialog.AcceptButton=save;dialog.CancelButton=cancel;dialog.Shown+=(_,_)=>select.Focus();
        if(dialog.ShowDialog(owner)==DialogResult.OK&&select.SelectedItem is string choice)Write(choice);
    }
}

internal static class BrowserPrivacy
{
    internal static async Task ShowAsync(Form owner, CoreWebView2Profile profile, BrowserHistory history, Action<string> announce)
    {
        using var dialog=new Form{Text="Clear selected browsing data",Width=680,Height=350,StartPosition=FormStartPosition.CenterParent};
        var choices=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,AutoScroll=true};
        choices.Controls.Add(new Label{Text="Choose only the data you want removed from this browser profile.",AutoSize=true});
        var cache=new CheckBox{Text="Cached web resources",AutoSize=true};
        var site=new CheckBox{Text="Cookies and site data (can sign you out and delete offline site content)",AutoSize=true};
        var native=new CheckBox{Text="WebView2 browsing history",AutoSize=true};
        var local=new CheckBox{Text="Kasa local browsing history",AutoSize=true};
        foreach(var checkbox in new[]{cache,site,native,local})choices.Controls.Add(checkbox);
        choices.Controls.Add(new Label{Text="Bookmarks, downloaded files, saved passwords and Kasa Player's separate profile are not selected. Open sites may recreate data.",AutoSize=true,MaximumSize=new System.Drawing.Size(610,0)});
        var bar=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true};
        var clear=new Button{Text="Clear selected data",AutoSize=true,DialogResult=DialogResult.OK,Enabled=false};
        var cancel=new Button{Text="Cancel",AutoSize=true,DialogResult=DialogResult.Cancel};
        foreach(var box in new[]{cache,site,native,local})box.CheckedChanged+=(_,_)=>clear.Enabled=cache.Checked||site.Checked||native.Checked||local.Checked;
        bar.Controls.Add(clear);bar.Controls.Add(cancel);dialog.Controls.Add(choices);dialog.Controls.Add(bar);dialog.CancelButton=cancel;
        if(dialog.ShowDialog(owner)!=DialogResult.OK||!clear.Enabled)return;
        string selected=string.Join(", ",new[]{cache,site,native,local}.Where(b=>b.Checked).Select(b=>b.Text));
        if(MessageBox.Show(owner,"Permanently clear these selected categories? "+selected,
            "Confirm clearing browsing data",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        CoreWebView2BrowsingDataKinds kinds=0;
        if(cache.Checked)kinds|=CoreWebView2BrowsingDataKinds.DiskCache;
        if(site.Checked)kinds|=CoreWebView2BrowsingDataKinds.AllSite;
        if(native.Checked)kinds|=CoreWebView2BrowsingDataKinds.BrowsingHistory;
        var completed=new List<string>();var failed=new List<string>();
        if(kinds!=0)
        {
            try{await profile.ClearBrowsingDataAsync(kinds);completed.Add("Selected WebView2 data cleared.");}
            catch(Exception){failed.Add("Could not clear selected WebView2 data.");}
        }
        if(local.Checked)
        {
            try{history.Clear();completed.Add("Kasa local history cleared.");}
            catch(Exception){failed.Add("Could not clear Kasa local history.");}
        }
        announce(string.Join(" ",completed.Concat(failed)));
    }
}
