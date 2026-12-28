using System.Diagnostics;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

/// <summary>Runs yt-dlp, Deno and FFmpeg. They are not shipped in the installer (they were over 500 MB):
/// Kasa Browser downloads the pinned, checksum-verified copies the first time someone saves media, into
/// %LOCALAPPDATA%\KasaBrowser\MediaTools, where Kasa updates leave them alone.</summary>
internal static class MediaTools
{
    // Pinned releases. Change Set when any pin changes so old copies are replaced.
    private const string Set = "2026.12.12-deno2.9.9-ffmpeg8.1-kasa1";

    private sealed record Asset(string Url, string Sha256, long Bytes);

    private static readonly Asset YtDlpX64 = new(
        "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.exe",
        "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6", 23_676_803);
    private static readonly Asset YtDlpArm64 = new(
        "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp_arm64.exe",
        "3d672ebda85418e572033f6239c9f93f1c93b0db4f85460a84e62333e3e2a229", 0);
    private static readonly Asset DenoX64 = new(
        "https://github.com/denoland/deno/releases/download/v2.9.9/deno-x86_64-pc-windows-msvc.zip",
        "efdeb5d780faba02b4af2dddaaae6b360c188f97f0e43774df56e0240b7aeade", 44_360_302);
    private static readonly Asset DenoArm64 = new(
        "https://github.com/denoland/deno/releases/download/v2.9.9/deno-aarch64-pc-windows-msvc.zip",
        "ff26a561821d20dde72a982a69d5db2dfc70cec75abdfdf620666f4f076d9d41", 0);
    // LGPL "shared" builds: ffmpeg.exe and ffprobe.exe share their libraries, half the size of the static zip.
    // Copied unchanged from BtbN's builds to Kasa's own release: BtbN removes its dated builds after a few weeks,
    // and the old pin's download vanished (25 December), which stopped media saving and the build.
    private static readonly Asset FfmpegX64 = new(
        "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/media-ffmpeg-8.1-1/kasa-ffmpeg-8.1-win64-lgpl-shared.zip",
        "070a4496c0d4855404f29cfffd88843f917b0daf87af9c33666a08b3128ead8e", 83_269_730);
    private static readonly Asset FfmpegArm64 = new(
        "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/media-ffmpeg-8.1-1/kasa-ffmpeg-8.1-winarm64-lgpl-shared.zip",
        "4ac9c9e4baafdc002c09879d4bbf954026732c78c8c6ed2a153b3d0f9b388c4f", 56_830_670);

    private static bool Arm64 => RuntimeInformation.OSArchitecture == Architecture.Arm64;
    private static Asset YtDlp => Arm64 ? YtDlpArm64 : YtDlpX64;
    private static Asset Deno => Arm64 ? DenoArm64 : DenoX64;
    private static Asset Ffmpeg => Arm64 ? FfmpegArm64 : FfmpegX64;

    internal static string Root => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KasaBrowser", "MediaTools");
    internal static string Folder => Path.Combine(Root, Set);
    internal static string Tool(string name) => Path.Combine(Folder, name);
    private static string ReadyMarker => Path.Combine(Folder, "ready.txt");

    internal static bool Installed => File.Exists(ReadyMarker) && File.Exists(Tool("yt-dlp.exe"))
                                      && File.Exists(Tool("deno.exe")) && File.Exists(Tool("ffmpeg.exe")) && File.Exists(Tool("ffprobe.exe"));

    internal static int DownloadMegabytes => Arm64 ? 135 : 150;

    /// <summary>Makes sure the tools are present. Asks first (unless <paramref name="ask"/> is null), downloads
    /// with progress through <paramref name="status"/>, checks every checksum, and only then marks them ready.
    /// Returns false if the person said no.</summary>
    internal static async Task<bool> EnsureAsync(Func<string, bool>? ask, Action<string> status, CancellationToken stop)
    {
        if (Installed) return true;
        if (ask is not null && !ask(
                $"Saving this needs Kasa's media tools (yt-dlp, Deno and FFmpeg). They are a one-time download of about " +
                $"{DownloadMegabytes} megabytes and are kept for next time. Download them now?"))
            return false;

        string work = Path.Combine(Root, ".download-" + Guid.NewGuid().ToString("N"));
        string staging = Path.Combine(Root, ".staging-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(work);
        Directory.CreateDirectory(staging);
        try
        {
            using var client = new HttpClient { Timeout = Timeout.InfiniteTimeSpan };
            client.DefaultRequestHeaders.UserAgent.ParseAdd("KasaBrowser");
            var parts = new[] { ("yt-dlp", YtDlp), ("Deno", Deno), ("FFmpeg", Ffmpeg) };
            for (int i = 0; i < parts.Length; i++)
            {
                var (name, asset) = parts[i];
                string target = Path.Combine(work, Path.GetFileName(new Uri(asset.Url).AbsolutePath));
                await Download(client, asset, target, $"Downloading media tools, part {i + 1} of 3, {name}", status, stop);
            }

            status("Checking and unpacking media tools.");
            File.Copy(Path.Combine(work, Path.GetFileName(new Uri(YtDlp.Url).AbsolutePath)), Path.Combine(staging, "yt-dlp.exe"));
            ExtractMatching(Path.Combine(work, Path.GetFileName(new Uri(Deno.Url).AbsolutePath)), staging,
                entry => entry.Name.Equals("deno.exe", StringComparison.OrdinalIgnoreCase));
            // Only what yt-dlp and Kasa call: ffmpeg, ffprobe and their libraries. ffplay is never used.
            ExtractMatching(Path.Combine(work, Path.GetFileName(new Uri(Ffmpeg.Url).AbsolutePath)), staging, entry =>
                entry.FullName.Replace('\\', '/').Contains("/bin/")
                    && (entry.Name.EndsWith(".dll", StringComparison.OrdinalIgnoreCase)
                        || entry.Name.Equals("ffmpeg.exe", StringComparison.OrdinalIgnoreCase)
                        || entry.Name.Equals("ffprobe.exe", StringComparison.OrdinalIgnoreCase))
                || entry.Name.Equals("LICENSE.txt", StringComparison.OrdinalIgnoreCase));
            string notice = Path.Combine(AppContext.BaseDirectory, "MEDIA_TOOLS.txt");
            if (File.Exists(notice)) File.Copy(notice, Path.Combine(staging, "MEDIA_TOOLS.txt"), overwrite: true);
            foreach (string needed in new[] { "yt-dlp.exe", "deno.exe", "ffmpeg.exe", "ffprobe.exe" })
                if (!File.Exists(Path.Combine(staging, needed)))
                    throw new InvalidDataException($"The media tools download did not contain {needed}.");
            File.WriteAllText(Path.Combine(staging, "ready.txt"), Set);

            if (Directory.Exists(Folder)) Directory.Delete(Folder, recursive: true);
            Directory.Move(staging, Folder);
            RemoveOldSets();
            status("Media tools are ready.");
            return true;
        }
        finally
        {
            TryDelete(work);
            TryDelete(staging);
        }
    }

    private static async Task Download(HttpClient client, Asset asset, string target, string label,
                                       Action<string> status, CancellationToken stop)
    {
        status(label + ".");
        using var response = await client.GetAsync(asset.Url, HttpCompletionOption.ResponseHeadersRead, stop);
        response.EnsureSuccessStatusCode();
        long total = response.Content.Headers.ContentLength ?? asset.Bytes;
        using (var input = await response.Content.ReadAsStreamAsync())
        using (var output = new FileStream(target, FileMode.CreateNew, FileAccess.Write, FileShare.None, 81920, useAsync: true))
        {
            var buffer = new byte[81920];
            long done = 0;
            int lastTenth = 0;
            int read;
            while ((read = await input.ReadAsync(buffer, 0, buffer.Length, stop)) > 0)
            {
                await output.WriteAsync(buffer, 0, read, stop);
                done += read;
                if (total > 0)
                {
                    int tenth = (int)(done * 10 / total);
                    if (tenth > lastTenth && tenth < 10)
                    {
                        lastTenth = tenth;
                        status($"{label}, {tenth * 10} percent.");
                    }
                }
            }
        }
        using var check = File.OpenRead(target);
        if (!Compat.Sha256Hex(check).Equals(asset.Sha256, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("A media tool download failed its safety check and was not used.");
    }

    private static void ExtractMatching(string zip, string destination, Func<ZipArchiveEntry, bool> keep)
    {
        using var archive = ZipFile.OpenRead(zip);
        foreach (var entry in archive.Entries)
        {
            if (entry.Name.Length == 0 || !keep(entry)) continue;
            // Flat copy by file name only: nothing in the archive can choose a path outside the folder.
            string name = Path.GetFileName(entry.Name);
            if (name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0) continue;
            entry.ExtractToFile(Path.Combine(destination, name), overwrite: true);
        }
    }

    private static void RemoveOldSets()
    {
        foreach (string old in Directory.GetDirectories(Root))
            if (!string.Equals(Path.GetFileName(old), Set, StringComparison.OrdinalIgnoreCase))
                TryDelete(old);
    }

    private static void TryDelete(string folder)
    {
        try { if (Directory.Exists(folder)) Directory.Delete(folder, recursive: true); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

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
                    .Select(x => x.Substring(2)).FirstOrDefault(),
            "youtube.com" or "www.youtube.com" or "m.youtube.com" when url.AbsolutePath.StartsWith("/shorts/", StringComparison.Ordinal) =>
                url.AbsolutePath.Substring(8).TrimEnd('/'),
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

    /// <summary>Build check: downloads the tools if needed (no question asked), then converts a test tone.</summary>
    internal static async Task SelfTest()
    {
        const string id = "a1B2c3D4e5F";
        string page = $"https://www.youtube.com/watch?v={id}";
        if (YoutubeVideo($"https://youtu.be/{id}?list=ignored") != page
            || YoutubeVideo($"https://www.youtube.com/shorts/{id}") != page
            || YoutubeVideo($"https://youtube.com.example.com/watch?v={id}") is not null)
            throw new InvalidDataException("YouTube address validation failed.");
        if (Compat.CommandLine(["a b", "c\"d", @"e\", "", @"f\\""g"]) != "\"a b\" \"c\\\"d\" e\\ \"\" \"f\\\\\\\\\\\"g\"")
            throw new InvalidDataException("Command line quoting failed.");

        using (var download = new CancellationTokenSource(TimeSpan.FromMinutes(15)))
            if (!await EnsureAsync(null, Console.WriteLine, download.Token))
                throw new InvalidOperationException("Media tools were not installed.");

        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(60));
        string directory = Compat.CreateTempDirectory("kasa-media-test-");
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
            await ConverterSelfTest(directory);
        }
        finally { Directory.Delete(directory, recursive: true); }
    }

    /// <summary>Build check for the conversion centre: every conversion on real test files, results checked with ffprobe.</summary>
    private static async Task ConverterSelfTest(string directory)
    {
        using var stop = new CancellationTokenSource(TimeSpan.FromMinutes(4));
        var t = stop.Token;
        string tone = Path.Combine(directory, "tone.wav");
        string video = Path.Combine(directory, "clip.mp4");
        string subs = Path.Combine(directory, "words.srt");
        string withSubs = Path.Combine(directory, "lesson.mkv");
        await Run("ffmpeg.exe", ["-nostdin", "-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000",
                                 "-ac", "2", "-c:a", "pcm_s16le", tone], t);
        await Run("ffmpeg.exe", ["-nostdin", "-f", "lavfi", "-i", "testsrc=duration=3:size=640x360:rate=15",
                                 "-f", "lavfi", "-i", "sine=frequency=330:duration=3", "-c:v", "mpeg4", "-c:a", "aac",
                                 "-shortest", video], t);
        File.WriteAllText(subs, "1\r\n00:00:00,500 --> 00:00:02,000\r\nWelcome to the lesson\r\n");
        await Run("ffmpeg.exe", ["-nostdin", "-i", video, "-i", subs, "-map", "0", "-map", "1", "-c", "copy",
                                 "-c:s", "srt", withSubs], t);
        string encoder = await MediaConverter.VideoEncoderAsync(t);
        var o = new MediaConverter.Options();

        async Task<(string Path, MediaConverter.Probe Probe)> Convert(MediaConverter.Kind kind, string input,
            MediaConverter.Options options)
        {
            var source = await MediaConverter.ProbeAsync(input, t);
            string output = MediaConverter.OutputPath(kind, input, options, source.AudioCodec);
            var (args, error) = MediaConverter.Arguments(kind, input, output, options, encoder);
            if (args is null) throw new InvalidDataException($"{kind}: {error}");
            int percent = -1;
            await MediaConverter.RunAsync(args, output, source.Seconds, p => percent = p, t);
            if (percent != 100 || !File.Exists(output) || new FileInfo(output).Length == 0)
                throw new InvalidDataException($"{kind} produced no file or no progress.");
            return (output, kind == MediaConverter.Kind.Subtitles ? source : await MediaConverter.ProbeAsync(output, t));
        }
        void Check(bool ok, string what) { if (!ok) throw new InvalidDataException("Conversion centre: " + what); }

        var mp3 = await Convert(MediaConverter.Kind.ToMp3, video, o);
        Check(mp3.Path.EndsWith("clip.mp3") && !mp3.Probe.HasVideo && mp3.Probe.AudioCodec == "mp3", "MP4 to MP3");
        var wav = await Convert(MediaConverter.Kind.ToWav, mp3.Path, o);
        Check(wav.Probe.AudioCodec == "pcm_s16le", "MP3 to WAV");
        var back = await Convert(MediaConverter.Kind.ToMp3, tone, o);
        Check(back.Probe.AudioCodec == "mp3", "WAV to MP3");
        var m4a = await Convert(MediaConverter.Kind.ToM4a, tone, o);
        Check(m4a.Probe.AudioCodec == "aac", "to M4A");
        var extracted = await Convert(MediaConverter.Kind.ExtractAudio, video, o);
        Check(extracted.Path.EndsWith(".m4a") && extracted.Probe.AudioCodec == "aac" && !extracted.Probe.HasVideo, "extract audio");
        var audioVideo = await Convert(MediaConverter.Kind.AudioToVideo, tone, o);
        Check(audioVideo.Probe.HasVideo && audioVideo.Probe.HasAudio && Math.Abs(audioVideo.Probe.Seconds - 3) < 1,
              "audio to MP4 video");
        var small = await Convert(MediaConverter.Kind.CompressVideo, video, new MediaConverter.Options { Quality = 2 });
        Check(small.Probe.HasVideo && small.Probe.HasAudio && small.Path.EndsWith("clip (smaller).mp4"), "compress video with " + encoder);
        var smallAudio = await Convert(MediaConverter.Kind.CompressAudio, tone, o);
        Check(new FileInfo(smallAudio.Path).Length < new FileInfo(tone).Length, "compress audio");
        var trimmed = await Convert(MediaConverter.Kind.Trim, tone, new MediaConverter.Options { Start = "0.5", End = "0:01.5" });
        Check(Math.Abs(trimmed.Probe.Seconds - 1.0) < 0.15, $"trim gave {trimmed.Probe.Seconds:0.00} seconds");
        var loud = await Convert(MediaConverter.Kind.Normalize, tone, o);
        Check(loud.Probe.HasAudio && loud.Path.EndsWith("tone (normalized).wav"), "normalize");
        var left = await Convert(MediaConverter.Kind.Channel, tone, new MediaConverter.Options { Channel = 1 });
        Check(left.Probe.HasAudio, "left channel");
        var resampled = await Convert(MediaConverter.Kind.SampleRate, tone, new MediaConverter.Options { SampleRate = 16000 });
        string rate = await Capture("ffprobe.exe", ["-v", "error", "-show_entries", "stream=sample_rate,channels", "-of",
                                                    "csv=p=0", resampled.Path], t);
        Check(rate.Trim().StartsWith("16000"), "sample rate: " + rate.Trim());
        string channels = await Capture("ffprobe.exe", ["-v", "error", "-show_entries", "stream=channels", "-of", "csv=p=0",
                                                        left.Path], t);
        Check(channels.Trim() == "1", "one channel: " + channels.Trim());
        var srt = await Convert(MediaConverter.Kind.Subtitles, withSubs, o);
        Check(File.ReadAllText(srt.Path).Contains("Welcome to the lesson"), "subtitles");
        var tagged = await Convert(MediaConverter.Kind.Metadata, mp3.Path, new MediaConverter.Options { Title = "Lesson one", Artist = "Kasa" });
        string tags = await Capture("ffprobe.exe", ["-v", "error", "-show_entries", "format_tags=title,artist", "-of",
                                                    "default=nw=1", tagged.Path], t);
        Check(tags.Contains("Lesson one") && tags.Contains("Kasa"), "metadata: " + tags);
        Check(MediaConverter.OutputPath(MediaConverter.Kind.ToMp3, video, o).EndsWith("clip (2).mp3"), "never overwrites");
        string existing = Path.Combine(directory, "existing.wav");
        File.WriteAllText(existing, "keep me");
        var (collisionArgs, _) = MediaConverter.Arguments(MediaConverter.Kind.ToWav, tone, existing, o);
        bool collisionRejected = false;
        try { await MediaConverter.RunAsync(collisionArgs!, existing, 3, _ => {}, t); }
        catch (IOException) { collisionRejected = true; }
        Check(collisionRejected && File.ReadAllText(existing) == "keep me", "existing output preserved");
        Check(MediaConverter.Arguments(MediaConverter.Kind.Trim, tone, "x.wav", new MediaConverter.Options { Start = "2", End = "1" }).Args is null,
              "end before start refused");
        try
        {
            await Convert(MediaConverter.Kind.Subtitles, video, o);
            throw new InvalidDataException("Conversion centre: subtitles from a file without them did not fail.");
        }
        catch (IOException error) when (error.Message.Contains("no subtitles") || error.Message.Contains("no stream")) { }
        Console.WriteLine($"Conversion centre verified 12 conversions (video encoder {encoder}).");
    }

    private static async Task<string> Capture(string name, IEnumerable<string> arguments, CancellationToken stop)
    {
        var launch = new ProcessStartInfo(Tool(name), Compat.CommandLine(arguments))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
            WorkingDirectory = Folder,
        };
        using var process = Process.Start(launch) ?? throw new IOException("Could not start media tool.");
        var output = process.StandardOutput.ReadToEndAsync();
        var errors = process.StandardError.ReadToEndAsync();
        await process.WaitForExitAsync(stop);
        await errors;
        return await output;
    }

    private static async Task Run(string name, IEnumerable<string> arguments, CancellationToken stop)
    {
        var launch = new ProcessStartInfo(Tool(name), Compat.CommandLine(arguments))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
            RedirectStandardError = true, WorkingDirectory = Folder,
        };
        stop.ThrowIfCancellationRequested();
        using var process = Process.Start(launch) ?? throw new IOException("Could not start media tool.");
        var output = process.StandardOutput.BaseStream.CopyToAsync(Stream.Null);
        var errors = process.StandardError.BaseStream.CopyToAsync(Stream.Null);
        try
        {
            await process.WaitForExitAsync(stop);
            await Task.WhenAll(output, errors);
            process.WaitForExit();
            if (process.ExitCode != 0) throw new IOException("Media tool failed.");
        }
        catch (OperationCanceledException)
        {
            if (!process.HasExited) process.KillTree();
            await process.WaitForExitAsync();
            await Task.WhenAll(output, errors);
            throw;
        }
    }
}
