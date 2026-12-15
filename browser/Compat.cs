using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

namespace System.Runtime.CompilerServices
{
    // Lets records and init accessors compile for .NET Framework 4.8.
    [EditorBrowsable(EditorBrowsableState.Never)]
    internal static class IsExternalInit { }
}

/// <summary>Small replacements for .NET 8 APIs, so Kasa Browser runs on the .NET Framework 4.8 built into
/// Windows 10 and 11 instead of shipping its own 160 MB runtime.</summary>
internal static class Compat
{
    private const uint MoveReplaceExisting = 0x1;
    private const uint MoveCopyAllowed = 0x2;
    private const uint MoveWriteThrough = 0x8;

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "MoveFileExW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool MoveFileEx(string existing, string replacement, uint flags);

    /// <summary>Same as File.Move(source, destination, overwrite: true) on .NET 8.</summary>
    internal static void MoveOverwrite(string source, string destination)
    {
        if (!MoveFileEx(Path.GetFullPath(source), Path.GetFullPath(destination),
                        MoveReplaceExisting | MoveCopyAllowed | MoveWriteThrough))
            throw new IOException("Could not move the file.", new Win32Exception(Marshal.GetLastWin32Error()));
    }

    internal static string CreateTempDirectory(string prefix)
    {
        string path = Path.Combine(Path.GetTempPath(), prefix + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(path);
        return path;
    }

    internal static string Hex(byte[] bytes)
    {
        var text = new StringBuilder(bytes.Length * 2);
        foreach (byte value in bytes) text.Append(value.ToString("X2"));
        return text.ToString();
    }

    internal static string Sha256Hex(byte[] data)
    {
        using var sha = System.Security.Cryptography.SHA256.Create();
        return Hex(sha.ComputeHash(data));
    }

    internal static string Sha256Hex(Stream data)
    {
        using var sha = System.Security.Cryptography.SHA256.Create();
        return Hex(sha.ComputeHash(data));
    }

    /// <summary>Quotes arguments the way ProcessStartInfo.ArgumentList does (Windows CommandLineToArgvW rules).</summary>
    internal static string CommandLine(IEnumerable<string> arguments)
    {
        var line = new StringBuilder();
        foreach (string argument in arguments)
        {
            if (line.Length > 0) line.Append(' ');
            if (argument.Length > 0 && argument.IndexOfAny([' ', '\t', '\n', '\v', '"']) < 0)
            {
                line.Append(argument);
                continue;
            }
            line.Append('"');
            int slashes = 0;
            foreach (char c in argument)
            {
                if (c == '\\') { slashes++; continue; }
                if (c == '"') line.Append('\\', slashes * 2 + 1);
                else line.Append('\\', slashes);
                slashes = 0;
                line.Append(c);
            }
            line.Append('\\', slashes * 2);
            line.Append('"');
        }
        return line.ToString();
    }

    internal static Task WaitForExitAsync(this Process process, CancellationToken stop = default)
    {
        var done = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        process.EnableRaisingEvents = true;
        process.Exited += (_, _) => done.TrySetResult(true);
        if (process.HasExited) done.TrySetResult(true);
        if (!stop.CanBeCanceled) return done.Task;
        var registration = stop.Register(() => done.TrySetCanceled(stop));
        return done.Task.ContinueWith(task => { registration.Dispose(); return task; },
            TaskScheduler.Default).Unwrap();
    }

    /// <summary>Same as Process.Kill(entireProcessTree: true) on .NET 8.</summary>
    internal static void KillTree(this Process process)
    {
        try
        {
            using var killer = Process.Start(new ProcessStartInfo(
                Path.Combine(Environment.SystemDirectory, "taskkill.exe"), $"/PID {process.Id} /T /F")
            { UseShellExecute = false, CreateNoWindow = true });
            killer?.WaitForExit(10000);
        }
        catch (Win32Exception) { }
        try { if (!process.HasExited) process.Kill(); }
        catch (InvalidOperationException) { }
        catch (Win32Exception) { }
    }

    internal static async Task<bool> WithTimeout(Task<bool> task, TimeSpan limit)
    {
        var finished = await Task.WhenAny(task, Task.Delay(limit));
        if (finished != task) throw new TimeoutException();
        return await task;
    }
}
