using System.Diagnostics;
using System.Globalization;

/// <summary>
/// The conversion centre's work: what each conversion asks of ffmpeg, where the result goes, how long the source
/// is, how big the result may be, and progress while ffmpeg runs. Kept apart from the window so the build check
/// can run every conversion on test files.
/// </summary>
internal static class MediaConverter
{
    internal enum Kind
    {
        ToMp3, ToWav, ToM4a, ExtractAudio, CompressVideo, CompressAudio, Trim, Normalize, Channel, SampleRate,
        Subtitles, Metadata, AudioToVideo,
    }

    /// <summary>The words for each conversion, as the window lists them.</summary>
    internal static readonly (Kind Kind, string Label)[] Kinds =
    [
        (Kind.ToMp3, "Convert to MP3 audio (also takes the sound from a video)"),
        (Kind.ToWav, "Convert to WAV audio"),
        (Kind.ToM4a, "Convert to M4A audio"),
        (Kind.ExtractAudio, "Extract the audio from a video, keeping its quality"),
        (Kind.CompressVideo, "Compress a video to a smaller file"),
        (Kind.CompressAudio, "Compress audio to a smaller file"),
        (Kind.Trim, "Trim: keep from a start time to an end time"),
        (Kind.Normalize, "Normalize the volume"),
        (Kind.Channel, "Choose the audio channel: left, right or mono"),
        (Kind.SampleRate, "Change the sample rate"),
        (Kind.Subtitles, "Extract subtitles to a text file (SRT)"),
        (Kind.Metadata, "Edit title, artist and album"),
        (Kind.AudioToVideo, "Create an MP4 video from audio (black background)"),
    ];

    internal static readonly string[] Qualities = ["High quality", "Standard", "Smallest file"];
    internal static readonly string[] Channels = ["Mono (both channels mixed)", "Left channel only", "Right channel only"];
    internal static readonly int[] SampleRates = [8000, 16000, 22050, 32000, 44100, 48000];

    internal sealed class Options
    {
        internal int Quality = 1;          // index into Qualities
        internal string Start = "";        // trim start, as typed: 90, 1:30 or 0:01:30
        internal string End = "";
        internal int Channel;              // index into Channels
        internal int SampleRate = 44100;
        internal string Title = "", Artist = "", Album = "";
        internal string OutputFolder = ""; // empty: beside the source file
    }

    private static readonly HashSet<string> AudioExtensions =
        new(StringComparer.OrdinalIgnoreCase) { ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma" };

    internal static bool IsAudioFile(string path) => AudioExtensions.Contains(Path.GetExtension(path));

    /// <summary>Seconds from what a person types: "90", "1:30", "0:01:30" or "1:30.5". Null when it is not a time.</summary>
    internal static double? ParseTime(string text)
    {
        text = (text ?? "").Trim();
        if (text.Length == 0) return null;
        double total = 0;
        foreach (string part in text.Split(':'))
        {
            if (!double.TryParse(part, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out double n) || n < 0)
                return null;
            total = total * 60 + n;
        }
        return text.Split(':').Length <= 3 ? total : null;
    }

    internal static string Clock(double seconds)
    {
        var t = TimeSpan.FromSeconds(Math.Max(0, seconds));
        return t.TotalHours >= 1 ? $"{(int)t.TotalHours}:{t.Minutes:00}:{t.Seconds:00}" : $"{t.Minutes}:{t.Seconds:00}";
    }

    /// <summary>The extension a conversion writes; for kinds that keep the format, the source's own.</summary>
    internal static string OutputExtension(Kind kind, string input, string audioCodec = "") => kind switch
    {
        Kind.ToMp3 or Kind.CompressAudio => ".mp3",
        Kind.ToWav => ".wav",
        Kind.ToM4a => ".m4a",
        Kind.CompressVideo or Kind.AudioToVideo => ".mp4",
        Kind.Subtitles => ".srt",
        Kind.ExtractAudio => audioCodec switch
        {
            "aac" => ".m4a", "mp3" => ".mp3", "opus" => ".opus", "vorbis" => ".ogg", "flac" => ".flac",
            "pcm_s16le" or "pcm_s24le" => ".wav", _ => ".mka",
        },
        _ => IsAudioFile(input) ? Path.GetExtension(input).ToLowerInvariant() : Path.GetExtension(input).ToLowerInvariant() is ""
            ? ".mp4" : Path.GetExtension(input).ToLowerInvariant(),
    };

    private static string Suffix(Kind kind) => kind switch
    {
        Kind.CompressVideo or Kind.CompressAudio => " (smaller)",
        Kind.AudioToVideo => " (audio video)",
        Kind.Trim => " (trimmed)",
        Kind.Normalize => " (normalized)",
        Kind.Channel => " (channel)",
        Kind.SampleRate => " (resampled)",
        Kind.Metadata => " (tagged)",
        _ => "",
    };

    /// <summary>A new file beside the source (or in the chosen folder), never over an existing one.</summary>
    internal static string OutputPath(Kind kind, string input, Options options, string audioCodec = "")
    {
        string folder = string.IsNullOrEmpty(options.OutputFolder) ? Path.GetDirectoryName(input)! : options.OutputFolder;
        string stem = Path.GetFileNameWithoutExtension(input) + Suffix(kind);
        string extension = OutputExtension(kind, input, audioCodec);
        string path = Path.Combine(folder, stem + extension);
        for (int n = 2; File.Exists(path) || path.Equals(input, StringComparison.OrdinalIgnoreCase); n++)
            path = Path.Combine(folder, $"{stem} ({n}){extension}");
        return path;
    }

    private static string AudioCodecFor(string extension) => extension switch
    {
        ".mp3" => "libmp3lame",
        ".wav" => "pcm_s16le",
        ".flac" => "flac",
        ".opus" or ".ogg" => "libopus",
        _ => "aac",
    };

    private static string AudioBitrate(int quality, bool small = false) =>
        small ? (quality switch { 0 => "128k", 1 => "96k", _ => "64k" })
              : (quality switch { 0 => "256k", 1 => "192k", _ => "128k" });

    /// <summary>The ffmpeg arguments for one file (input and output included), or an error a person can act on.</summary>
    internal static (List<string>? Args, string Error) Arguments(Kind kind, string input, string output, Options o,
        string videoEncoder = "mpeg4")
    {
        var a = new List<string> { "-nostdin", "-hide_banner", "-loglevel", "error", "-n", "-protocol_whitelist", "file" };
        double? start = ParseTime(o.Start), end = ParseTime(o.End);
        if (kind == Kind.Trim)
        {
            if (start is null && end is null) return (null, "Type a start time, an end time, or both, like 1:30.");
            if ((o.Start.Trim().Length > 0 && start is null) || (o.End.Trim().Length > 0 && end is null))
                return (null, "Times are written as seconds, or minutes and seconds like 1:30, or 1:02:30.");
            if (start is not null && end is not null && end <= start) return (null, "The end time must be after the start time.");
            if (start is not null) a.AddRange(["-ss", start.Value.ToString("0.###", CultureInfo.InvariantCulture)]);
            if (end is not null) a.AddRange(["-to", end.Value.ToString("0.###", CultureInfo.InvariantCulture)]);
        }
        a.AddRange(["-i", input]);
        string ext = Path.GetExtension(output).ToLowerInvariant();
        bool audioOut = AudioExtensions.Contains(ext) || ext == ".mka";
        switch (kind)
        {
            case Kind.ToMp3:
                a.AddRange(["-vn", "-c:a", "libmp3lame", "-b:a", AudioBitrate(o.Quality)]);
                break;
            case Kind.ToWav:
                a.AddRange(["-vn", "-c:a", "pcm_s16le"]);
                break;
            case Kind.ToM4a:
                a.AddRange(["-vn", "-c:a", "aac", "-b:a", AudioBitrate(o.Quality)]);
                break;
            case Kind.ExtractAudio:
                a.AddRange(["-vn", "-c:a", "copy"]);
                break;
            case Kind.CompressAudio:
                a.AddRange(["-vn", "-c:a", "libmp3lame", "-b:a", AudioBitrate(o.Quality, small: true)]);
                break;
            case Kind.AudioToVideo:
                // Generate only a plain black picture; preserve the selected source audio.
                a.AddRange(["-f", "lavfi", "-i", "color=c=black:s=640x360:r=15", "-map", "1:v:0", "-map", "0:a:0",
                            "-c:v", videoEncoder, "-pix_fmt", "yuv420p", "-b:v", "300k",
                            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart"]);
                break;
            case Kind.CompressVideo:
            {
                string height = o.Quality switch { 0 => "1080", 1 => "720", _ => "480" };
                string rate = o.Quality switch { 0 => "2500k", 1 => "1200k", _ => "600k" };
                a.AddRange(["-vf", $"scale=-2:'min({height},ih)'", "-c:v", videoEncoder, "-b:v", rate,
                            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]);
                break;
            }
            case Kind.Trim:
                if (audioOut) a.AddRange(["-vn", "-c:a", AudioCodecFor(ext)]);
                else a.AddRange(["-c", "copy"]);  // video: fast, cut at the nearest key frames
                break;
            case Kind.Normalize:
                a.AddRange(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]);
                a.AddRange(audioOut ? ["-vn", "-c:a", AudioCodecFor(ext)] : ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]);
                break;
            case Kind.Channel:
                a.AddRange(["-af", o.Channel switch { 1 => "pan=mono|c0=FL", 2 => "pan=mono|c0=FR", _ => "pan=mono|c0=0.5*FL+0.5*FR" }]);
                a.AddRange(audioOut ? ["-vn", "-c:a", AudioCodecFor(ext)] : ["-c:v", "copy", "-c:a", "aac", "-b:a", "128k"]);
                break;
            case Kind.SampleRate:
                if (!SampleRates.Contains(o.SampleRate)) return (null, "Choose a sample rate from the list.");
                a.AddRange(["-ar", o.SampleRate.ToString(CultureInfo.InvariantCulture)]);
                a.AddRange(audioOut ? ["-vn", "-c:a", AudioCodecFor(ext)] : ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]);
                break;
            case Kind.Subtitles:
                a.AddRange(["-map", "0:s:0", "-c:s", "srt"]);
                break;
            case Kind.Metadata:
                if (o.Title.Trim().Length + o.Artist.Trim().Length + o.Album.Trim().Length == 0)
                    return (null, "Type a title, an artist or an album.");
                a.AddRange(["-map", "0", "-c", "copy"]);
                foreach (var (key, value) in new[] { ("title", o.Title), ("artist", o.Artist), ("album", o.Album) })
                    if (value.Trim().Length > 0) a.AddRange(["-metadata", $"{key}={value.Trim()}"]);
                break;
        }
        a.AddRange(["-progress", "pipe:1", "-nostats", output]);
        return (a, "");
    }

    /// <summary>About how big the result will be, in bytes, or null when it cannot be told in advance.</summary>
    internal static long? EstimateBytes(Kind kind, double seconds, Options o, long sourceBytes)
    {
        if (seconds <= 0) return null;
        double? start = ParseTime(o.Start), end = ParseTime(o.End);
        double length = kind == Kind.Trim ? Math.Max(0, (end ?? seconds) - (start ?? 0)) : seconds;
        double kbps = kind switch
        {
            Kind.ToMp3 or Kind.ToM4a => o.Quality switch { 0 => 256, 1 => 192, _ => 128 },
            Kind.CompressAudio => o.Quality switch { 0 => 128, 1 => 96, _ => 64 },
            Kind.ToWav => 1411,
            Kind.AudioToVideo => 492,
            Kind.CompressVideo => o.Quality switch { 0 => 2628, 1 => 1328, _ => 728 },
            Kind.Trim => sourceBytes * 8 / 1000.0 / seconds,
            Kind.Metadata or Kind.ExtractAudio or Kind.Normalize or Kind.SampleRate or Kind.Channel => -1,
            _ => -1,
        };
        if (kbps < 0) return kind == Kind.Metadata ? sourceBytes : null;
        return (long)(kbps * 1000 / 8 * length);
    }

    internal sealed record Probe(double Seconds, bool HasVideo, bool HasAudio, bool HasSubtitles, string AudioCodec);

    internal static async Task<Probe> ProbeAsync(string input, CancellationToken stop)
    {
        string json = await Capture("ffprobe.exe",
            ["-v", "error", "-protocol_whitelist", "file", "-show_entries", "format=duration:stream=codec_type,codec_name",
             "-of", "json", input], stop);
        var root = Json.Object(Json.Parse(json));
        double seconds = 0;
        if (Json.Object(root?["format"]) is { } format)
            double.TryParse(Json.StrOrNull(format["duration"]) ?? "", NumberStyles.Float, CultureInfo.InvariantCulture, out seconds);
        bool video = false, audio = false, subs = false;
        string codec = "";
        foreach (var item in Json.Array(root?["streams"]) ?? new List<object?>())
        {
            if (Json.Object(item) is not { } stream) continue;
            switch (Json.StrOrNull(stream["codec_type"]))
            {
                case "video":
                    string name = Json.StrOrNull(stream["codec_name"]) ?? "";
                    if (name is not ("mjpeg" or "png")) video = true;  // cover art is not a video
                    break;
                case "audio":
                    if (!audio) codec = Json.StrOrNull(stream["codec_name"]) ?? "";
                    audio = true;
                    break;
                case "subtitle": subs = true; break;
            }
        }
        return new Probe(seconds, video, audio, subs, codec);
    }

    private static string? encoder;

    /// <summary>The best H.264 encoder in this ffmpeg build: OpenH264, then Windows' Media Foundation, else MPEG-4.</summary>
    internal static async Task<string> VideoEncoderAsync(CancellationToken stop)
    {
        if (encoder is not null) return encoder;
        string list = await Capture("ffmpeg.exe", ["-hide_banner", "-encoders"], stop);
        encoder = list.Contains(" libopenh264 ") ? "libopenh264" : list.Contains(" h264_mf ") ? "h264_mf" : "mpeg4";
        return encoder;
    }

    /// <summary>Runs one conversion, reporting whole percents. The half-written file is removed on failure or cancel.</summary>
    internal static async Task RunAsync(IEnumerable<string> args, string output, double seconds, Action<int> percent,
        CancellationToken stop)
    {
        stop.ThrowIfCancellationRequested();
        // Write a unique staging file beside the destination, then publish without overwriting.
        // On a race with another program, never delete or replace its existing file.
        var arguments = args.ToList();
        if (arguments.Count == 0 || !string.Equals(arguments.Last(), output, StringComparison.Ordinal))
            throw new ArgumentException("Conversion output does not match the command.");
        if (File.Exists(output)) throw new IOException("The output file already exists.");
        string staging = Path.Combine(Path.GetDirectoryName(Path.GetFullPath(output))!,
            ".kasa-" + Guid.NewGuid().ToString("N") + Path.GetExtension(output));
        arguments[arguments.Count - 1] = staging;
        var launch = new ProcessStartInfo(MediaTools.Tool("ffmpeg.exe"), Compat.CommandLine(arguments))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
            WorkingDirectory = MediaTools.Folder,
        };
        using var process = Process.Start(launch) ?? throw new IOException("Could not start ffmpeg.");
        var errors = process.StandardError.ReadToEndAsync();
        int last = -1;
        try
        {
            using (stop.Register(() => { try { if (!process.HasExited) process.KillTree(); } catch (Exception) { } }))
            {
                string? line;
                while ((line = await process.StandardOutput.ReadLineAsync()) is not null)
                {
                    if (seconds > 0 && line.StartsWith("out_time_us=", StringComparison.Ordinal)
                        && long.TryParse(line.Substring(12), out long us) && us >= 0)
                    {
                        int p = (int)Math.Min(99, us / 1e6 / seconds * 100);
                        if (p != last) percent(last = p);
                    }
                }
                await process.WaitForExitAsync(CancellationToken.None);
            }
            stop.ThrowIfCancellationRequested();
            string detail = (await errors).Trim();
            if (process.ExitCode != 0 || !File.Exists(staging) || new FileInfo(staging).Length == 0)
                throw new IOException(Explain(detail));
            File.Move(staging, output); // .NET Framework does not overwrite an existing destination.
            percent(100);
        }
        catch
        {
            try { if (File.Exists(staging)) File.Delete(staging); } catch (IOException) { } catch (UnauthorizedAccessException) { }
            throw;
        }
    }

    /// <summary>ffmpeg's error in words a person can act on.</summary>
    internal static string Explain(string detail)
    {
        string d = detail.ToLowerInvariant();
        if (d.Contains("matches no streams") || d.Contains("stream specifier")) return "the file has no stream of that kind, for example no subtitles";
        if (d.Contains("invalid data") || d.Contains("moov atom not found")) return "the file is damaged or not a media file";
        if (d.Contains("permission denied")) return "Windows did not allow writing the new file";
        if (d.Contains("no space")) return "the disk is full";
        if (d.Contains("does not contain any stream") || d.Contains("output file is empty")) return "there was nothing to convert";
        return "ffmpeg could not convert it";
    }

    private static async Task<string> Capture(string tool, IEnumerable<string> args, CancellationToken stop)
    {
        var launch = new ProcessStartInfo(MediaTools.Tool(tool), Compat.CommandLine(args))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
            WorkingDirectory = MediaTools.Folder,
        };
        using var process = Process.Start(launch) ?? throw new IOException($"Could not start {tool}.");
        var output = process.StandardOutput.ReadToEndAsync();
        var errors = process.StandardError.ReadToEndAsync();
        using (stop.Register(() => { try { if (!process.HasExited) process.KillTree(); } catch (Exception) { } }))
            await process.WaitForExitAsync(CancellationToken.None);
        stop.ThrowIfCancellationRequested();
        await errors;
        return await output;
    }
}
