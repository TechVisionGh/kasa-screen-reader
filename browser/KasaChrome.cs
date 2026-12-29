/// <summary>Shared native window chrome. Real Windows controls, menus and focus,
/// not custom-drawn pseudo-controls. The OS owns high-contrast presentation.</summary>
internal static class KasaChrome
{
    private static readonly Color Paper = Color.FromArgb(248, 250, 252);
    private static readonly Color Ink = Color.FromArgb(25, 42, 60);
    private static readonly Color Border = Color.FromArgb(190, 204, 218);
    private static readonly Color Accent = Color.FromArgb(20, 83, 105);

    internal static MenuStrip Menu(Form owner, string accessibleName)
    {
        var menu = new MenuStrip { Name="ApplicationMenu", AccessibleName=accessibleName, Dock=DockStyle.Top,
            GripStyle=ToolStripGripStyle.Hidden, TabStop=false, CanOverflow=true, LayoutStyle=ToolStripLayoutStyle.HorizontalStackWithOverflow, Padding=new Padding(8,3,8,3) };
        owner.MainMenuStrip=menu;
        return menu;
    }

    internal static ToolStripMenuItem Command(string title, Action run, string shortcut="")
    {
        var item = new ToolStripMenuItem(title) { ShortcutKeyDisplayString=shortcut, ShowShortcutKeys=shortcut.Length>0 };
        item.Click += (_,_) => run();
        return item;
    }

    internal static ToolStripMenuItem Toggle(string title, bool value=false) =>
        new(title) { CheckOnClick=true, Checked=value };

    internal static ToolStripMenuItem Group(MenuStrip menu,string title, params ToolStripItem[] commands)
    {
        var group=new ToolStripMenuItem(title);
        group.DropDownItems.AddRange(commands);
        menu.Items.Add(group);
        return group;
    }

    internal static ToolStripSeparator Separator()=>new();

    internal static Button Button(string title, Action run, bool primary=false)
    {
        var button=new Button { Text=title, AccessibleName=title.Replace("&",""), AutoSize=true,
            AutoSizeMode=AutoSizeMode.GrowAndShrink, MinimumSize=new Size(0,32),
            Margin=new Padding(3,2,3,2), Padding=new Padding(8,2,8,2), Tag=primary };
        button.Click+=(_,_)=>run();
        return button;
    }

    internal static Label Heading(string title)=>new() { Text=title, AutoSize=true, Margin=new Padding(3,6,3,4) };

    internal static void Apply(Form owner,MenuStrip menu,params Control[] chrome)
    {
        bool contrast=SystemInformation.HighContrast;
        Color bg=contrast?SystemColors.Control:Paper, fg=contrast?SystemColors.ControlText:Ink;
        owner.BackColor=bg; owner.ForeColor=fg;
        menu.Renderer=contrast?new ToolStripSystemRenderer():new ToolStripProfessionalRenderer(new ChromeColors());
        menu.BackColor=contrast?SystemColors.Menu:bg; menu.ForeColor=contrast?SystemColors.MenuText:fg;
        foreach(ToolStripMenuItem item in menu.Items.OfType<ToolStripMenuItem>())
            StyleItem(item,fg,contrast);
        void StyleItem(ToolStripMenuItem item,Color color,bool hc)
        {
            item.ForeColor=hc?Color.Empty:color;
            foreach(var child in item.DropDownItems.OfType<ToolStripMenuItem>()) StyleItem(child,color,hc);
        }
        foreach(var control in chrome) Style(control);
        void Style(Control c)
        {
            // Text boxes, list boxes and WebView2 retain their native content colours.
            if(c is Panel || c is Label) { c.BackColor=bg; c.ForeColor=fg; }
            if(c is Button b)
            {
                if(contrast) { b.FlatStyle=FlatStyle.System; b.UseVisualStyleBackColor=true; b.ForeColor=SystemColors.ControlText; }
                else
                {
                    bool primary=b.Tag is true;
                    b.FlatStyle=FlatStyle.Flat; b.UseVisualStyleBackColor=false;
                    b.BackColor=primary?Accent:Color.White; b.ForeColor=primary?Color.White:Ink;
                    b.FlatAppearance.BorderColor=primary?Accent:Border;
                    b.FlatAppearance.MouseOverBackColor=primary?Color.FromArgb(15,64,82):Color.FromArgb(229,239,246);
                    b.FlatAppearance.MouseDownBackColor=primary?Color.FromArgb(11,52,68):Color.FromArgb(212,226,238);
                }
            }
            foreach(Control child in c.Controls) Style(child);
        }
    }

    internal static void FollowSystemContrast(Form owner,MenuStrip menu,params Control[] chrome)
    {
        void Update(object? sender,Microsoft.Win32.UserPreferenceChangedEventArgs e)
        {
            if(owner.IsDisposed || !owner.IsHandleCreated) return;
            try { owner.BeginInvoke((Action)(()=>{if(!owner.IsDisposed)Apply(owner,menu,chrome);})); }
            catch(InvalidOperationException) { }
        }
        try
        {
            Microsoft.Win32.SystemEvents.UserPreferenceChanged+=Update;
            // Disposed also runs for windows created/closed by the automated UI smoke check.
            owner.Disposed+=(_,_)=>Microsoft.Win32.SystemEvents.UserPreferenceChanged-=Update;
        }
        catch(InvalidOperationException) { /* system events unavailable: use initial system colours */ }
        Apply(owner,menu,chrome);
    }

    internal static bool OpenFirst(MenuStrip menu)
    {
        if(menu.Items.Count==0 || menu.Items[0] is not ToolStripMenuItem first || !first.Enabled) return false;
        first.Select(); first.ShowDropDown(); return true;
    }

    private sealed class ChromeColors : ProfessionalColorTable
    {
        public override Color MenuStripGradientBegin=>Paper;
        public override Color MenuStripGradientEnd=>Paper;
        public override Color ToolStripDropDownBackground=>Color.White;
        public override Color ImageMarginGradientBegin=>Paper;
        public override Color ImageMarginGradientMiddle=>Paper;
        public override Color ImageMarginGradientEnd=>Paper;
        public override Color MenuItemSelected=>Color.FromArgb(220,235,243);
        public override Color MenuItemSelectedGradientBegin=>MenuItemSelected;
        public override Color MenuItemSelectedGradientEnd=>MenuItemSelected;
        public override Color MenuItemPressedGradientBegin=>MenuItemSelected;
        public override Color MenuItemPressedGradientMiddle=>MenuItemSelected;
        public override Color MenuItemPressedGradientEnd=>MenuItemSelected;
        public override Color MenuItemBorder=>Border;
        public override Color MenuBorder=>Border;
        public override Color CheckBackground=>MenuItemSelected;
        public override Color CheckSelectedBackground=>MenuItemSelected;
        public override Color CheckPressedBackground=>MenuItemSelected;
    }
}
