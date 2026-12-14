using System.Diagnostics;
using System.Runtime.InteropServices;

internal static class Program
{
    private const int HotkeyId = 1;
    private const uint WmHotkey = 0x0312;
    private const uint CtrlAltNoRepeat = 0x4003;

    [STAThread]
    private static int Main(string[] args)
    {
        string kasa = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "KasaScreenReader.exe"));
        if (args.Length == 1 && args[0] == "--self-test")
        {
            if (!File.Exists(kasa) || !RegisterHotKey(IntPtr.Zero, HotkeyId, CtrlAltNoRepeat, 'K'))
                return 1;
            return UnregisterHotKey(IntPtr.Zero, HotkeyId) ? 0 : 1;
        }
        using var mutex = new Mutex(true, @"Local\KasaStartupHotkey", out bool first);
        if (!first || !File.Exists(kasa)) return 0;

        // Explorer can retain the registration from an old shortcut briefly after an upgrade.
        while (!RegisterHotKey(IntPtr.Zero, HotkeyId, CtrlAltNoRepeat, 'K'))
            Thread.Sleep(TimeSpan.FromSeconds(5));

        try
        {
            while (GetMessage(out Message message, IntPtr.Zero, 0, 0) > 0)
            {
                if (message.Id != WmHotkey || message.WParam != (UIntPtr)HotkeyId) continue;
                try
                {
                    Process.Start(new ProcessStartInfo(kasa) { UseShellExecute = true })?.Dispose();
                }
                catch (System.ComponentModel.Win32Exception)
                {
                    // Updating can briefly make the executable unavailable. The next key press can retry.
                }
            }
        }
        finally { UnregisterHotKey(IntPtr.Zero, HotkeyId); }
        return 0;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Message
    {
        internal IntPtr Window;
        internal uint Id;
        internal UIntPtr WParam;
        internal IntPtr LParam;
        internal uint Time;
        internal int X;
        internal int Y;
        internal uint Private;
    }

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool RegisterHotKey(IntPtr window, int id, uint modifiers, uint key);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool UnregisterHotKey(IntPtr window, int id);

    [DllImport("user32.dll", EntryPoint = "GetMessageW")]
    private static extern int GetMessage(out Message message, IntPtr window, uint min, uint max);
}
