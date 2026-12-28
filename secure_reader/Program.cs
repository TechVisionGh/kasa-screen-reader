// A small read-only Windows secure-desktop assistive technology. No network,
// settings, file reads, key injection, elevation decisions or normal Kasa plugins.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Speech.Synthesis;
using System.Text;
using System.Threading;
using System.Windows.Automation;

internal static class Program
{
    [DllImport("kernel32.dll")] private static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] private static extern IntPtr GetThreadDesktop(uint tid);
    [DllImport("user32.dll")] private static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
    [DllImport("user32.dll")] private static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern bool GetUserObjectInformationW(IntPtr handle, int index, StringBuilder name,
        uint bytes, out uint needed);
    [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();

    private static bool IsSecureName(string name) =>
        String.Equals(name, "Winlogon", StringComparison.OrdinalIgnoreCase);

    private static string DesktopName(IntPtr desktop)
    {
        if (desktop == IntPtr.Zero) return "";
        var name = new StringBuilder(128);
        return GetUserObjectInformationW(desktop, 2, name, (uint)(name.Capacity * 2), out _)
            ? name.ToString() : "";
    }

    private static bool InputSecure()
    {
        IntPtr desktop = OpenInputDesktop(0, false, 1);
        if (desktop == IntPtr.Zero) return false;
        try { return IsSecureName(DesktopName(desktop)); }
        finally { CloseDesktop(desktop); }
    }

    private static string Clean(string text)
    {
        if (String.IsNullOrWhiteSpace(text)) return "";
        var sb = new StringBuilder();
        foreach (char c in text)
        {
            if (sb.Length >= 400) break;
            if (!Char.IsControl(c)) sb.Append(c);
            else if (c == '\n' || c == '\r' || c == '\t') sb.Append(' ');
        }
        return sb.ToString().Trim();
    }

    private static string Describe(AutomationElement node)
    {
        // Do not retrieve ValuePattern, TextPattern or a password field's name.
        if (node.Current.IsPassword) return "Protected edit field.";
        var type = node.Current.ControlType;
        string role = type == ControlType.Button ? "button" :
            type == ControlType.Edit ? "edit field" :
            type == ControlType.CheckBox ? "check box" :
            type == ControlType.ComboBox ? "combo box" :
            type == ControlType.Hyperlink ? "link" : "";
        string name = Clean(node.Current.Name);
        return (name + (role.Length == 0 ? "" : ", " + role)).Trim(' ', ',');
    }

    private static bool IsConsent(AutomationElement root)
    {
        try
        {
            using (Process p = Process.GetProcessById(root.Current.ProcessId))
                return String.Equals(p.ProcessName, "consent", StringComparison.OrdinalIgnoreCase);
        }
        catch { return false; }
    }

    // Bounded walk of the actual consent window only; no discovery of unrelated windows.
    private static string ConsentText(AutomationElement root)
    {
        var words = new List<string>();
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var walker = TreeWalker.ControlViewWalker;
        var stack = new Stack<Tuple<AutomationElement, int>>();
        stack.Push(Tuple.Create(root, 0));
        int left = 100;
        while (stack.Count != 0 && left-- > 0 && words.Count < 16)
        {
            var pair = stack.Pop();
            var node = pair.Item1;
            try
            {
                if (node.Current.IsPassword) continue; // never visit protected descendants
                var type = node.Current.ControlType;
                if (type == ControlType.Edit || type == ControlType.Document) continue;
                if (type == ControlType.Text || type == ControlType.Window || type == ControlType.Button ||
                    type == ControlType.Hyperlink)
                {
                    string line = Describe(node);
                    if (line.Length > 0 && seen.Add(line)) words.Add(line);
                }
                if (pair.Item2 >= 8) continue;
                var children = new List<AutomationElement>();
                var child = walker.GetFirstChild(node);
                while (child != null && children.Count < 32 && children.Count < left)
                {
                    children.Add(child);
                    child = walker.GetNextSibling(child);
                }
                for (int i = children.Count - 1; i >= 0; --i)
                    stack.Push(Tuple.Create(children[i], pair.Item2 + 1));
            }
            catch (ElementNotAvailableException) { }
            catch (COMException) { }
        }
        return String.Join(". ", words);
    }

    [MTAThread]
    private static int Main(string[] args)
    {
        // CI can verify the executable without speaking or entering a secure desktop.
        if (args.Length == 1 && args[0] == "--self-test")
            return IsSecureName("Winlogon") && !IsSecureName("Default") &&
                !IsSecureName("") && Clean("Yes\nNo") == "Yes No" ? 0 : 1;
        if (args.Length != 0 || !IsSecureName(DesktopName(GetThreadDesktop(GetCurrentThreadId()))))
            return 0;
        // Windows can launch an AT just before activating the secure input desktop.
        for (int i = 0; i < 30 && !InputSecure(); ++i) Thread.Sleep(100);
        if (!InputSecure()) return 0;

        // Exit even if an accessibility provider stalls when Windows returns to the normal desktop.
        var watcher = new Thread(() =>
        {
            while (InputSecure()) Thread.Sleep(150);
            Environment.Exit(0);
        }) { IsBackground = true };
        watcher.Start();

        try
        {
            using (var voice = new SpeechSynthesizer())
            using (var mutex = new Mutex(true, @"Local\TechVisionGh.Kasa.SecureReader", out bool owns))
            {
                if (!owns) return 0;
                voice.SetOutputToDefaultAudioDevice();
                IntPtr previous = IntPtr.Zero;
                string lastFocus = "";
                string lastWords = "";
                bool intro = false;
                while (InputSecure())
                {
                    try
                    {
                        IntPtr hwnd = GetForegroundWindow();
                        if (hwnd != IntPtr.Zero)
                        {
                            var root = AutomationElement.FromHandle(hwnd);
                            string prompt = hwnd != previous ? (IsConsent(root) ? ConsentText(root) :
                                Clean(root.Current.Name)) : "";
                            string focusWords = "", focusId = "";
                            try
                            {
                                var focus = AutomationElement.FocusedElement;
                                if (focus != null)
                                {
                                    focusWords = Describe(focus);
                                    var id = focus.GetRuntimeId();
                                    if (id != null) focusId = String.Join(".", id);
                                }
                            }
                            catch { /* The prompt can still be read when focus is unavailable. */ }
                            string words = (prompt + ". " + focusWords).Trim(' ', '.');
                            if (InputSecure() && words.Length > 0 &&
                                (hwnd != previous || focusId != lastFocus || focusWords != lastWords))
                            {
                                voice.SpeakAsyncCancelAll();
                                voice.SpeakAsync(words);
                                previous = hwnd;
                                lastFocus = focusId;
                                lastWords = focusWords;
                                intro = true;
                            }
                        }
                    }
                    catch { /* provider is not ready; keep trying, never simulate input */ }
                    if (!intro && InputSecure())
                    {
                        voice.SpeakAsync("Windows security screen. Use Tab to review the controls.");
                        intro = true;
                    }
                    Thread.Sleep(150);
                }
            }
        }
        catch { return 1; }
        return 0;
    }
}
