using Microsoft.Web.WebView2.Core;

/// <summary>
/// Kasa Browser's own download list: every download (pages and media) with its progress, pause, resume, cancel,
/// download again, open and show in folder, and a history kept between sessions. Each line reads as one sentence
/// ("report.pdf, 45 percent, 2.3 of 5.1 megabytes, downloading"), so a screen reader needs no table to follow it.
/// </summary>
internal sealed class DownloadManager
{
    internal enum Status { Downloading, Paused, Done, Failed, Cancelled }

    internal sealed class Entry
    {
        internal string Name = "";
        internal string FilePath = "";
        internal string Uri = "";
        internal long Received;
        internal long? Total;
        internal Status State = Status.Downloading;
        internal string Reason = "";
        internal DateTime Started = DateTime.Now;
        internal CoreWebView2DownloadOperation? Operation;

        internal int? Percent => Total is > 0 ? (int)Math.Min(100, Received * 100 / Total.Value) : null;

        internal string Line()
        {
            string size = Total is > 0 ? $"{Size(Received)} of {Size(Total.Value)}" : Size(Received);
            return State switch
            {
                Status.Downloading => Percent is { } p ? $"{Name}, {p} percent, {size}, downloading"
                                                         : $"{Name}, {size}, downloading",
                Status.Paused => Percent is { } p ? $"{Name}, paused at {p} percent" : $"{Name}, paused",
                Status.Done => $"{Name}, {Size(Total ?? Received)}, complete",
                Status.Cancelled => $"{Name}, cancelled",
                _ => string.IsNullOrEmpty(Reason) ? $"{Name}, failed" : $"{Name}, failed: {Reason}",
            };
        }
    }

    internal static string Size(long bytes) => bytes switch
    {
        >= 1L << 30 => $"{bytes / (double)(1L << 30):0.#} gigabytes",
        >= 1L << 20 => $"{bytes / (double)(1L << 20):0.#} megabytes",
        >= 1L << 10 => $"{bytes / 1024} kilobytes",
        _ => $"{bytes} bytes",
    };

    /// <summary>Words a user can act on, from WebView2's interrupt reason (NetworkFailed: "network problem").</summary>
    internal static string ReasonWords(string reason) => reason switch
    {
        "FileNoSpace" => "the disk is full",
        "FileAccessDenied" or "FileBlockedByPolicy" => "Windows did not allow saving the file",
        "FileMalicious" or "FileSecurityCheckFailed" => "Windows security blocked a harmful file",
        "FileNameTooLong" => "the file name is too long",
        "FileTooLarge" => "the file is too large",
        "NetworkFailed" or "NetworkDisconnected" => "the connection was lost",
        "NetworkTimeout" => "the network did not answer in time",
        "NetworkServerDown" or "ServerFailed" => "the website's server failed",
        "ServerUnauthorized" or "ServerForbidden" => "the website refused the download",
        "ServerCertificateProblem" => "the website's security certificate is not valid",
        "UserShutdown" => "the browser was closed",
        "DownloadProcessCrashed" => "the download stopped unexpectedly",
        _ => "an error",
    };

    private const int HistoryLimit = 200;
    private readonly string historyPath;
    internal readonly List<Entry> Entries = new();

    /// <summary>Raised on the download's thread for every change; the text is set when something should be said.</summary>
    internal event Action<Entry, string?>? Changed;

    internal DownloadManager(string directory)
    {
        historyPath = Path.Combine(directory, "downloads.json");
        Load();
    }

    internal Entry Track(CoreWebView2DownloadOperation operation)
    {
        var entry = new Entry
        {
            Operation = operation,
            Uri = operation.Uri,
            FilePath = operation.ResultFilePath,
            Name = Path.GetFileName(operation.ResultFilePath),
            Total = (long?)operation.TotalBytesToReceive,
        };
        if (string.IsNullOrEmpty(entry.Name)) entry.Name = "Download";
        operation.BytesReceivedChanged += (_, _) =>
        {
            entry.Received = operation.BytesReceived;
            entry.Total = (long?)operation.TotalBytesToReceive ?? entry.Total;
            Changed?.Invoke(entry, null);
        };
        operation.StateChanged += (_, _) => Update(entry, operation);
        Entries.Insert(0, entry);
        Save();
        Changed?.Invoke(entry, $"Downloading {entry.Name}.");
        return entry;
    }

    private void Update(Entry entry, CoreWebView2DownloadOperation operation)
    {
        entry.Received = operation.BytesReceived;
        entry.FilePath = operation.ResultFilePath;
        string? say = null;
        switch (operation.State)
        {
            case CoreWebView2DownloadState.Completed:
                entry.State = Status.Done;
                entry.Total = entry.Received;
                entry.Operation = null;
                say = $"Download complete: {entry.Name}.";
                break;
            case CoreWebView2DownloadState.Interrupted:
                string reason = operation.InterruptReason.ToString();
                if (reason == "UserPaused") { entry.State = Status.Paused; say = $"Paused {entry.Name}."; }
                else if (reason == "UserCanceled") { entry.State = Status.Cancelled; entry.Operation = null; say = $"Cancelled {entry.Name}."; }
                else
                {
                    entry.State = Status.Failed;
                    entry.Reason = ReasonWords(reason);
                    if (!operation.CanResume) entry.Operation = null;
                    say = $"Download failed: {entry.Name}, {entry.Reason}.";
                }
                break;
            default:
                entry.State = Status.Downloading;
                break;
        }
        Save();
        Changed?.Invoke(entry, say);
    }

    /// <summary>A finished download made another way (Kasa's media download), kept in the same history.</summary>
    internal void Record(string filePath, string uri)
    {
        long size = 0;
        try { size = new FileInfo(filePath).Length; } catch (IOException) { } catch (UnauthorizedAccessException) { }
        var entry = new Entry { Name = Path.GetFileName(filePath), FilePath = filePath, Uri = uri, Received = size,
                                Total = size, State = Status.Done };
        Entries.Insert(0, entry);
        Save();
        Changed?.Invoke(entry, null);
    }

    internal string PauseOrResume(Entry entry)
    {
        var op = entry.Operation;
        if (op is null) return "This download cannot be paused or resumed. Use Download again.";
        try
        {
            if (entry.State == Status.Downloading) { op.Pause(); return ""; }
            if (op.CanResume) { op.Resume(); entry.State = Status.Downloading; Changed?.Invoke(entry, $"Resumed {entry.Name}."); return ""; }
        }
        catch (Exception) { }
        return "This download cannot be resumed. Use Download again.";
    }

    internal void Cancel(Entry entry)
    {
        try { entry.Operation?.Cancel(); } catch (Exception) { }
    }

    internal void Remove(Entry entry)
    {
        if (entry.State is Status.Downloading or Status.Paused) Cancel(entry);
        Entries.Remove(entry);
        Save();
    }

    internal int ClearFinished()
    {
        int removed = Entries.RemoveAll(e => e.State is Status.Done or Status.Failed or Status.Cancelled);
        Save();
        return removed;
    }

    internal static bool CanOpen(Entry entry) => entry.State == Status.Done && File.Exists(entry.FilePath);

    private void Load()
    {
        try
        {
            if (!File.Exists(historyPath) || new FileInfo(historyPath).Length > 1 << 20) return;
            foreach (var item in Json.Array(Json.Parse(File.ReadAllText(historyPath))) ?? new List<object?>())
            {
                if (Json.Object(item) is not { } o) continue;
                var state = Enum.TryParse<Status>(Json.Str(o["State"]), out var s) ? s : Status.Failed;
                if (state is Status.Downloading or Status.Paused) state = Status.Failed;  // the browser was closed
                Entries.Add(new Entry
                {
                    Name = Json.Str(o["Name"]), FilePath = Json.Str(o["Path"]), Uri = Json.Str(o["Uri"]),
                    Received = Bytes(o["Received"]), Total = Bytes(o["Total"]), State = state,
                    Reason = state == Status.Failed && string.IsNullOrEmpty(Json.Str(o["Reason"]))
                        ? "the browser was closed" : Json.Str(o["Reason"]),
                    Started = DateTime.TryParse(Json.Str(o["Started"]), out var when) ? when : DateTime.Now,
                });
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException) { }
    }

    private static long Bytes(object? value) =>
        long.TryParse(value as string, System.Globalization.NumberStyles.None,
                      System.Globalization.CultureInfo.InvariantCulture, out long n) ? n : 0;

    // Keep all active/resumable transfers. Bound completed history during long browser sessions, not just on disk.
    internal void TrimHistory()
    {
        int finished = 0;
        Entries.RemoveAll(e => e.Operation is null && e.State is not (Status.Downloading or Status.Paused)
            && ++finished > HistoryLimit);
    }

    private void Save()
    {
        TrimHistory();
        try
        {
            var items = Entries.Take(HistoryLimit).Select(e => (object?)Json.Obj(
                ("Name", e.Name), ("Path", e.FilePath), ("Uri", e.Uri), ("Received", e.Received.ToString(System.Globalization.CultureInfo.InvariantCulture)),
                ("Total", (e.Total ?? 0).ToString(System.Globalization.CultureInfo.InvariantCulture)), ("State", e.State.ToString()), ("Reason", e.Reason),
                ("Started", e.Started.ToString("o")))).ToList();
            string temporary = historyPath + ".tmp";
            File.WriteAllText(temporary, Json.Write(items));
            Compat.MoveOverwrite(temporary, historyPath);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}
