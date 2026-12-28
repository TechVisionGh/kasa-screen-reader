using System.Globalization;
using System.Speech.Recognition;
using System.Text;

/// <summary>Optional local file speech recognition. No microphone, network or visual-scene claims.</summary>
internal static class CaptionRecognition
{
    internal static List<(string Id, string Label)> Recognizers() =>
        SpeechRecognitionEngine.InstalledRecognizers().Select(r => (r.Id, r.Name + " (" + r.Culture.DisplayName + ")")).ToList();

    internal static Task<List<(double Start, double End, string Text)>> Recognize(string wav, string recognizer, CancellationToken stop) =>
        Task.Run(async () =>
        {
            stop.ThrowIfCancellationRequested();
            using var engine = new SpeechRecognitionEngine(recognizer);
            engine.LoadGrammar(new DictationGrammar());
            engine.SetInputToWaveFile(wav);
            var cues = new List<(double Start, double End, string Text)>();
            var completed = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
            engine.SpeechRecognized += (_, e) =>
            {
                try
                {
                    var result = e.Result;
                    if (result is null || result.Confidence < 0.25f || string.IsNullOrWhiteSpace(result.Text)) return;
                    var audio = result.Audio;
                    if (audio is null) return;
                    double start = audio.AudioPosition.TotalSeconds, end = start + audio.Duration.TotalSeconds;
                    if (start < 0 || end <= start) return;
                    lock (cues) if (cues.Count < 20000) cues.Add((start, end, result.Text.Trim()));
                }
                catch (Exception) { /* invalid recognition timing is not a caption */ }
            };
            engine.RecognizeCompleted += (_, e) =>
            {
                if (e.Error is not null) completed.TrySetException(e.Error);
                else if (e.Cancelled) completed.TrySetCanceled();
                else completed.TrySetResult(true);
            };
            engine.RecognizeAsync(RecognizeMode.Multiple);
            using (stop.Register(() => { try { engine.RecognizeAsyncCancel(); } catch (Exception) {} }))
            {
                var cancelled = Task.Delay(Timeout.Infinite, stop);
                if (await Task.WhenAny(completed.Task, cancelled).ConfigureAwait(false) == cancelled)
                {
                    await Task.WhenAny(completed.Task, Task.Delay(5000)).ConfigureAwait(false);
                    stop.ThrowIfCancellationRequested();
                }
                await completed.Task.ConfigureAwait(false);
            }
            stop.ThrowIfCancellationRequested();
            lock (cues) return cues.OrderBy(c => c.Start).ThenBy(c => c.End).ToList();
        }, stop);

    internal static string FormatSrt(IEnumerable<(double Start, double End, string Text)> cues)
    {
        string Time(double seconds) => TimeSpan.FromSeconds(seconds).ToString(@"hh\:mm\:ss\,fff", CultureInfo.InvariantCulture);
        var text = new StringBuilder();
        int index = 0;
        foreach (var cue in cues)
        {
            if (double.IsNaN(cue.Start) || double.IsNaN(cue.End) || double.IsInfinity(cue.Start) ||
                double.IsInfinity(cue.End) || cue.Start < 0 || cue.End <= cue.Start || cue.End >= 86400) continue;
            text.AppendLine((++index).ToString(CultureInfo.InvariantCulture));
            text.AppendLine(Time(cue.Start) + " --> " + Time(cue.End));
            text.AppendLine(cue.Text.Replace("\r", " ").Replace("\n", " "));
            text.AppendLine();
        }
        return text.ToString();
    }
}
