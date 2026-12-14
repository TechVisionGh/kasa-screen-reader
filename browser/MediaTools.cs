using System.Diagnostics;
using System.Text.RegularExpressions;

internal static class MediaTools
{
    private static string Tool(string name) => Path.Combine(AppContext.BaseDirectory, "MediaTools", name);

    internal static string? YoutubeVideo(string address)
    {
        if (!Uri.TryCreate(address, UriKind.Absolute, out var url) || url.Scheme is not ("http" or "https")
            || !string.IsNullOrEmpty(url.UserInfo) || !url.IsDefaultPort)
            return null;
        string? id = url.Host.ToLowerInvariant() switch
        {
            "youtu.be" => url.AbsolutePath.Trim('/'),
            "youtube.com" or "www.youtube.com" or "m.youtube.com" when url.AbsolutePath == "/watch" =>
                url.Query.TrimStart('?').Split('&').Where(x => x.StartsWith("v=", StringComparison.Ordinal))
                    .Select(x => x[2..]).FirstOrDefault(),
            "youtube.com" or "www.youtube.com" or "m.youtube.com" when url.AbsolutePath.StartsWith("/shorts/") =>
                url.AbsolutePath[8..].TrimEnd('/'),
            _ => null,
        };
        return id is not null && Regex.IsMatch(id, @"\A[A-Za-z0-9_-]{11}\z")
            ? $"https://www.youtube.com/watch?v={id}" : null;
    }

    internal static async Task<string> DownloadYoutube(string video, string directory, int height, string extension,
                                                        CancellationToken stop)
    {
        string ffmpeg = Tool("ffmpeg.exe");
        var arguments = new List<string>
        {
            "--ignore-config", "--no-playlist", "--no-cache-dir", "--no-progress", "--no-remote-components",
            "--restrict-filenames", "--no-mtime", "--no-overwrites", "--no-check-formats",
            "--ffmpeg-location", ffmpeg, "--js-runtimes", $"deno:{Tool("deno.exe")}",
            "--socket-timeout", "20", "--retries", "2", "--output", Path.Combine(directory, "media.%(ext)s"),
        };
        if (height > 0)
        {
            arguments.AddRange(["--format", $"bestvideo[ext=mp4][height<={height}]+bestaudio[ext=m4a]/best[ext=mp4][height<={height}]",
                "--merge-output-format", "mp4"]);
        }
        else
        {
            arguments.AddRange(["--format", "bestaudio/best", "--extract-audio", "--audio-format", extension.TrimStart('.')]);
        }
        arguments.AddRange(["--", video]);
        await Run("yt-dlp.exe", arguments, stop);
        string output = Path.Combine(directory, "media" + extension);
        if (!File.Exists(output) || new FileInfo(output).Length == 0)
            throw new IOException("No media file was produced.");
        return output;
    }

    internal static Task ConvertAudio(string input, string output, string format, CancellationToken stop)
    {
        string codec = format == ".mp3" ? "libmp3lame" : "pcm_s16le";
        return Run("ffmpeg.exe",
            ["-nostdin", "-hide_banner", "-loglevel", "error", "-n", "-protocol_whitelist", "file",
             "-i", input, "-vn", "-c:a", codec, output], stop);
    }

    internal static async Task SelfTest()
    {
        const string id = "a1B2c3D4e5F";
        string page = $"https://www.youtube.com/watch?v={id}";
        if (YoutubeVideo($"https://youtu.be/{id}?list=ignored") != page
            || YoutubeVideo($"https://www.youtube.com/shorts/{id}") != page
            || YoutubeVideo($"https://youtube.com.example.com/watch?v={id}") is not null)
            throw new InvalidDataException("YouTube address validation failed.");

        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(30));
        string directory = Directory.CreateTempSubdirectory("kasa-media-test-").FullName;
        string wav = Path.Combine(directory, "sample.wav");
        string mp3 = Path.Combine(directory, "sample.mp3");
        string convertedWav = Path.Combine(directory, "converted.wav");
        try
        {
            await Run("yt-dlp.exe", ["--ignore-config", "--no-remote-components", "--version"], timeout.Token);
            await Run("deno.exe", ["--version"], timeout.Token);
            await Run("ffmpeg.exe", ["-nostdin", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.3",
                      "-c:a", "pcm_s16le", wav], timeout.Token);
            await ConvertAudio(wav, mp3, ".mp3", timeout.Token);
            if (new FileInfo(mp3).Length == 0) throw new InvalidDataException("Empty MP3.");
            await ConvertAudio(mp3, convertedWav, ".wav", timeout.Token);
            if (new FileInfo(convertedWav).Length <= 44) throw new InvalidDataException("Empty WAV.");
        }
        finally { Directory.Delete(directory, recursive: true); }
    }

    private static async Task Run(string name, IEnumerable<string> arguments, CancellationToken stop)
    {
        var launch = new ProcessStartInfo(Tool(name))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        foreach (string argument in arguments) launch.ArgumentList.Add(argument);
        stop.ThrowIfCancellationRequested();
        using var process = Process.Start(launch) ?? throw new IOException("Could not start media tool.");
        var output = process.StandardOutput.BaseStream.CopyToAsync(Stream.Null);
        var errors = process.StandardError.BaseStream.CopyToAsync(Stream.Null);
        try
        {
            await process.WaitForExitAsync(stop);
            await Task.WhenAll(output, errors);
            if (process.ExitCode != 0) throw new IOException("Media tool failed.");
        }
        catch (OperationCanceledException)
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
            await process.WaitForExitAsync();
            await Task.WhenAll(output, errors);
            throw;
        }
    }
}
