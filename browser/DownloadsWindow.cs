using System.Diagnostics;
using System.Windows.Forms.Automation;

/// <summary>
/// The downloads list (Ctrl+J): one line per download that says everything (name, percent, size, state), and
/// buttons for what can be done with the selected one. Enter opens a finished file, Space pauses or resumes,
/// Delete removes it from the list. Progress is refreshed once a second without moving your place, and
/// "Download complete" or "failed" is announced through Windows' notification events, which Kasa reads.
/// </summary>
internal sealed class DownloadsWindow : Form
{
    private readonly DownloadManager manager;
    private readonly Action<string> downloadAgain;
    private readonly Action<string> convertFile;
    private readonly Action<string> playFile;
    private readonly ListBox list = new() { AccessibleName = "Downloads", IntegralHeight = false, TabIndex = 0 };
    private readonly Label empty = new() { Text = "No downloads yet.", AutoSize = true, Visible = false };
    private readonly Button open, play, folder, pause, cancel, again, convert, remove, clear, close;
    private readonly System.Windows.Forms.Timer timer = new() { Interval = 1000 };
    private bool dirty;

    internal DownloadsWindow(DownloadManager manager, Action<string> downloadAgain, Action<string> convertFile,
                             Action<string> playFile)
    {
        this.playFile = playFile;
        this.manager = manager;
        this.downloadAgain = downloadAgain;
        this.convertFile = convertFile;
        Text = "Downloads - Kasa Browser";
        ClientSize = new Size(640, 420);
        StartPosition = FormStartPosition.CenterParent;
        KeyPreview = true;
        var caption = new Label { Text = "&Downloads:", AutoSize = true, Location = new Point(10, 10) };
        list.SetBounds(10, 30, 620, 300);
        list.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
        empty.Location = new Point(14, 34);
        var buttons = new FlowLayoutPanel
        {
            Location = new Point(10, 340), Size = new Size(620, 72), TabIndex = 1,
            Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right,
        };
        open = Add(buttons, "&Open", OpenSelected);
        play = Add(buttons, "Pla&y", () => { if (Selected is { } e && DownloadManager.CanOpen(e)) playFile(e.FilePath); });
        folder = Add(buttons, "Show in &folder", ShowInFolder);
        pause = Add(buttons, "&Pause", PauseOrResume);
        cancel = Add(buttons, "&Cancel download", CancelSelected);
        again = Add(buttons, "Download &again", DownloadAgain);
        convert = Add(buttons, "Con&vert...", () => { if (Selected is { } e && DownloadManager.CanOpen(e)) convertFile(e.FilePath); });
        remove = Add(buttons, "&Remove from list", RemoveSelected);
        clear = Add(buttons, "C&lear finished", ClearFinished);
        close = Add(buttons, "Close", Close);
        CancelButton = close;
        Controls.AddRange(new Control[] { caption, empty, list, buttons });
        list.SelectedIndexChanged += (_, _) => UpdateButtons();
        list.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Enter) { OpenSelected(); e.Handled = e.SuppressKeyPress = true; }
            else if (e.KeyCode == Keys.Space) { PauseOrResume(); e.Handled = e.SuppressKeyPress = true; }
            else if (e.KeyCode == Keys.Delete) { RemoveSelected(); e.Handled = e.SuppressKeyPress = true; }
        };
        manager.Changed += OnChanged;
        FormClosed += (_, _) => { manager.Changed -= OnChanged; timer.Dispose(); };
        timer.Tick += (_, _) => { if (dirty) Fill(); };
        timer.Start();
        Fill();
        if (list.Items.Count > 0) list.SelectedIndex = 0;
        Shown += (_, _) => list.Focus();
    }

    private static Button Add(FlowLayoutPanel panel, string text, Action action)
    {
        var button = new Button { Text = text, AutoSize = true };
        button.Click += (_, _) => action();
        panel.Controls.Add(button);
        return button;
    }

    private DownloadManager.Entry? Selected =>
        list.SelectedIndex >= 0 && list.SelectedIndex < manager.Entries.Count ? manager.Entries[list.SelectedIndex] : null;

    private void OnChanged(DownloadManager.Entry entry, string? say)
    {
        if (IsDisposed) return;
        try
        {
            BeginInvoke((Action)(() =>
            {
                dirty = true;
                if (say is not null) { Fill(); Announce(say); }
            }));
        }
        catch (InvalidOperationException) { }
    }

    /// <summary>Rewrite the lines in place: the selected line stays selected, so progress never moves you.</summary>
    private void Fill()
    {
        dirty = false;
        int keep = list.SelectedIndex;
        list.BeginUpdate();
        var lines = manager.Entries.Select(e => e.Line()).ToList();
        while (list.Items.Count > lines.Count) list.Items.RemoveAt(list.Items.Count - 1);
        for (int i = 0; i < lines.Count; i++)
        {
            if (i < list.Items.Count) { if ((string)list.Items[i] != lines[i]) list.Items[i] = lines[i]; }
            else list.Items.Add(lines[i]);
        }
        list.EndUpdate();
        if (list.Items.Count > 0) list.SelectedIndex = Math.Max(0, Math.Min(keep, list.Items.Count - 1));
        empty.Visible = list.Items.Count == 0;
        UpdateButtons();
    }

    private void UpdateButtons()
    {
        var e = Selected;
        bool active = e is { State: DownloadManager.Status.Downloading or DownloadManager.Status.Paused };
        open.Enabled = e is not null && DownloadManager.CanOpen(e);
        folder.Enabled = e is not null && !string.IsNullOrEmpty(e.FilePath);
        pause.Enabled = e?.Operation is not null && active;
        pause.Text = e?.State == DownloadManager.Status.Paused ? "Res&ume" : "&Pause";
        cancel.Enabled = active;
        again.Enabled = e is not null && !active && Uri.TryCreate(e.Uri, UriKind.Absolute, out var u)
                        && u.Scheme is "http" or "https";
        convert.Enabled = e is not null && DownloadManager.CanOpen(e);
        play.Enabled = e is not null && DownloadManager.CanOpen(e)
                       && MediaPlayerWindow.Playable.Contains(Path.GetExtension(e.FilePath).ToLowerInvariant());
        remove.Enabled = e is not null;
        clear.Enabled = manager.Entries.Any(x => x.State is DownloadManager.Status.Done or DownloadManager.Status.Failed
                                                   or DownloadManager.Status.Cancelled);
    }

    private void Announce(string text) =>
        list.AccessibilityObject.RaiseAutomationNotification(AutomationNotificationKind.Other,
            AutomationNotificationProcessing.ImportantMostRecent, text);

    private void OpenSelected()
    {
        if (Selected is not { } e) return;
        if (!DownloadManager.CanOpen(e)) { Announce("This file is not ready or was moved."); return; }
        try { Process.Start(new ProcessStartInfo(e.FilePath) { UseShellExecute = true }); }
        catch (Exception) { Announce("Windows could not open this file."); }
    }

    private void ShowInFolder()
    {
        if (Selected is not { } e || string.IsNullOrEmpty(e.FilePath)) return;
        try
        {
            string args = File.Exists(e.FilePath) ? $"/select,\"{e.FilePath}\"" : $"\"{Path.GetDirectoryName(e.FilePath)}\"";
            Process.Start(new ProcessStartInfo("explorer.exe", args) { UseShellExecute = true });
        }
        catch (Exception) { Announce("Windows could not open the folder."); }
    }

    private void PauseOrResume()
    {
        if (Selected is not { } e) return;
        string said = manager.PauseOrResume(e);
        if (said.Length > 0) Announce(said);
        Fill();
    }

    private void CancelSelected()
    {
        if (Selected is { } e) manager.Cancel(e);
    }

    private void DownloadAgain()
    {
        if (Selected is not { } e || !Uri.TryCreate(e.Uri, UriKind.Absolute, out var u) || u.Scheme is not ("http" or "https"))
            return;
        downloadAgain(e.Uri);
        Announce($"Downloading {e.Name} again.");
    }

    private void RemoveSelected()
    {
        if (Selected is not { } e) return;
        manager.Remove(e);
        Fill();
        Announce($"Removed {e.Name} from the list.");
    }

    private void ClearFinished()
    {
        int n = manager.ClearFinished();
        Fill();
        Announce(n == 1 ? "Removed 1 finished download." : $"Removed {n} finished downloads.");
    }
}
