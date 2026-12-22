internal sealed class TabSession : IDisposable
{
    internal sealed record Snapshot(string[] Addresses, int Selected);
    private readonly string path;
    private readonly FileStream? ownership;

    internal TabSession(string directory)
    {
        path = Path.Combine(directory, "open-tabs.json");
        try
        {
            Directory.CreateDirectory(directory);
            ownership = new FileStream(Path.Combine(directory, "open-tabs.lock"), FileMode.OpenOrCreate,
                FileAccess.ReadWrite, FileShare.None);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    internal bool OwnsSession => ownership is not null;

    internal Snapshot Read()
    {
        if (!OwnsSession) return new([], 0);
        try
        {
            if (!File.Exists(path) || new FileInfo(path).Length > 65536) return new([], 0);
            var saved = Json.Object(Json.Parse(File.ReadAllText(path)));
            var addresses = Json.Array(saved?["Addresses"]);
            return saved is not null && addresses is not null
                ? Capture(addresses.Select(item => item as string), Json.Int(saved["Selected"])) : new([], 0);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException)
        {
            return new([], 0);
        }
    }

    internal bool Write(Snapshot snapshot)
    {
        if (!OwnsSession) return false;
        // Enforce privacy at the storage boundary, even if another caller supplies a raw snapshot.
        snapshot = Capture(snapshot.Addresses, snapshot.Selected);
        string temporary = path + ".tmp";
        try
        {
            File.WriteAllText(temporary, Json.Write(Json.Obj(("Addresses", snapshot.Addresses), ("Selected", snapshot.Selected))));
            Compat.MoveOverwrite(temporary, path);
            return true;
        }
        catch (IOException) { return false; }
        catch (UnauthorizedAccessException) { return false; }
    }

    internal bool Clear()
    {
        if (!OwnsSession) return false;
        try { File.Delete(path); File.Delete(path + ".tmp"); return true; }
        catch (IOException) { return false; }
        catch (UnauthorizedAccessException) { return false; }
    }

    internal static Snapshot Capture(IEnumerable<string?> addresses, int selected)
    {
        var result = new List<string>();
        int position = 0;
        int index = 0;
        foreach (string? address in addresses)
        {
            if (result.Count == 20) break;
            if (SafeAddress(address) is { } safe)
            {
                if (index <= selected) position = result.Count;
                result.Add(safe);
            }
            index++;
        }
        return new(result.ToArray(), position);
    }

    private static string? SafeAddress(string? value)
    {
        if (value is null || value.Length > 2048 || !Uri.TryCreate(value, UriKind.Absolute, out var uri)
            || uri.Scheme is not ("http" or "https") || !string.IsNullOrEmpty(uri.UserInfo))
            return null;
        var safe = new UriBuilder(uri) { Query = "", Fragment = "" };
        if (MediaTools.YoutubeVideo(uri.AbsoluteUri) is { } video) return video;
        return safe.Uri.AbsoluteUri;
    }

    public void Dispose() => ownership?.Dispose();
}
