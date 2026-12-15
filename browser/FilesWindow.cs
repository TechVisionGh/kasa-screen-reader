using System.Diagnostics;
using System.IO.Compression;
using System.Windows.Forms.Automation;
using Microsoft.VisualBasic.FileIO;

/// <summary>
/// Kasa's file manager (Ctrl+Shift+E in Kasa Browser). One sentence per item ("report.docx, Word document,
/// 24 kilobytes, changed 14 December"), the keys of Windows Explorer, and every result said in words:
/// Enter opens, Backspace goes up, F2 renames, Delete sends to the Recycle Bin after a question, Ctrl+C, Ctrl+X
/// and Ctrl+V copy and move, Ctrl+Shift+N makes a folder, Ctrl+Z undoes, Ctrl+F searches, Alt+Enter gives the
/// properties, Space previews, Ctrl+E extracts an archive (ZIP, 7z, RAR, TAR, GZ) and Ctrl+Shift+Z makes a ZIP.
/// </summary>
internal sealed class FilesWindow : Form
{
    private readonly TextBox where = new() { AccessibleName = "Folder", TabIndex = 0 };
    private readonly ListBox list = new() { AccessibleName = "Files", IntegralHeight = false, HorizontalScrollbar = true, TabIndex = 1 };
    private readonly Action<string> openDocument, playMedia;
    private readonly List<string> paths = new();
    private readonly Stack<(string Kind, string A, string B)> undo = new();
    private string folder;
    private (string[] Paths, bool Cut)? clipboard;
    private CancellationTokenSource? searching;
    private bool searchResults;

    internal FilesWindow(string? start, Action<string> openDocument, Action<string> playMedia)
    {
        this.openDocument = openDocument;
        this.playMedia = playMedia;
        folder = Directory.Exists(start) ? start! : Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
        Text = "Files - Kasa Browser";
        ClientSize = new Size(760, 520);
        StartPosition = FormStartPosition.CenterParent;
        KeyPreview = true;
        var caption = new Label { Text = "F&older:", AutoSize = true, Location = new Point(10, 12) };
        where.SetBounds(70, 8, 680, 24);
        where.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        var listCaption = new Label { Text = "&Files:", AutoSize = true, Location = new Point(10, 40) };
        list.SetBounds(10, 60, 740, 450);
        list.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
        Controls.AddRange(new Control[] { caption, where, listCaption, list });
        where.KeyDown += (_, e) =>
        {
            if (e.KeyCode != Keys.Enter) return;
            e.Handled = e.SuppressKeyPress = true;
            string typed = Environment.ExpandEnvironmentVariables(where.Text.Trim());
            if (Directory.Exists(typed)) { ShowFolder(typed); list.Focus(); }
            else Say("That folder does not exist.");
        };
        list.DoubleClick += (_, _) => OpenSelected();
        Shown += (_, _) => { ShowFolder(folder); list.Focus(); };
    }

    private void Say(string text) =>
        list.AccessibilityObject.RaiseAutomationNotification(AutomationNotificationKind.Other,
            AutomationNotificationProcessing.ImportantMostRecent, text);

    private string? Selected => list.SelectedIndex >= 0 && list.SelectedIndex < paths.Count ? paths[list.SelectedIndex] : null;

    // ------------------------------------------------------------------ the list
    internal static string Describe(string path, bool withFolder = false)
    {
        string name = Path.GetFileName(path.TrimEnd('\\'));
        if (name.Length == 0) name = path;
        string place = withFolder ? $", in {Path.GetDirectoryName(path)}" : "";
        try
        {
            if (Directory.Exists(path))
            {
                int count;
                try { count = Directory.EnumerateFileSystemEntries(path).Take(1000).Count(); }
                catch (Exception) { return $"{name}, folder{place}"; }
                return $"{name}, folder, {(count >= 1000 ? "1000 or more" : count.ToString())} item{(count == 1 ? "" : "s")}{place}";
            }
            var info = new FileInfo(path);
            return $"{name}, {Kind(path)}, {DownloadManager.Size(info.Length)}, changed {When(info.LastWriteTime)}{place}";
        }
        catch (Exception) { return name + place; }
    }

    internal static string When(DateTime t) =>
        t.Date == DateTime.Today ? $"today at {t:HH:mm}" : t.Date == DateTime.Today.AddDays(-1) ? $"yesterday at {t:HH:mm}"
        : t.Year == DateTime.Today.Year ? t.ToString("d MMMM") : t.ToString("d MMMM yyyy");

    internal static string Kind(string path) => Path.GetExtension(path).ToLowerInvariant() switch
    {
        ".docx" or ".doc" => "Word document", ".xlsx" or ".xls" => "Excel workbook", ".pptx" or ".ppt" => "PowerPoint",
        ".pdf" => "PDF document", ".txt" => "text file", ".csv" => "CSV table", ".rtf" => "rich text document",
        ".epub" => "e-book", ".html" or ".htm" => "web page", ".md" => "text file",
        ".mp3" or ".wav" or ".m4a" or ".aac" or ".flac" or ".ogg" or ".opus" or ".wma" => "audio",
        ".mp4" or ".mkv" or ".webm" or ".mov" or ".avi" or ".m4v" or ".wmv" => "video",
        ".jpg" or ".jpeg" or ".png" or ".gif" or ".bmp" or ".webp" or ".heic" => "picture",
        ".zip" or ".7z" or ".rar" or ".tar" or ".gz" or ".tgz" or ".bz2" or ".xz" => "archive",
        ".exe" or ".msi" => "program", ".lnk" => "shortcut", "" => "file",
        var e => e.TrimStart('.').ToUpperInvariant() + " file",
    };

    internal static List<string> Entries(string folder)
    {
        var folders = new List<string>();
        var files = new List<string>();
        try
        {
            foreach (string d in Directory.EnumerateDirectories(folder))
                if ((new DirectoryInfo(d).Attributes & (FileAttributes.Hidden | FileAttributes.System)) == 0) folders.Add(d);
            foreach (string f in Directory.EnumerateFiles(folder))
                if ((File.GetAttributes(f) & (FileAttributes.Hidden | FileAttributes.System)) == 0) files.Add(f);
        }
        catch (Exception) { }
        folders.Sort(StringComparer.CurrentCultureIgnoreCase);
        files.Sort(StringComparer.CurrentCultureIgnoreCase);
        return folders.Concat(files).ToList();
    }

    private void ShowFolder(string target, string? select = null)
    {
        searching?.Cancel();
        searchResults = false;
        folder = target;
        where.Text = target;
        Text = $"{Path.GetFileName(target.TrimEnd('\\'))} - Files - Kasa Browser";
        Fill(Entries(target), select);
        Say(paths.Count == 0 ? $"{Path.GetFileName(target.TrimEnd('\\'))}, empty folder."
                             : $"{Path.GetFileName(target.TrimEnd('\\'))}, {paths.Count} item{(paths.Count == 1 ? "" : "s")}.");
    }

    private void Fill(List<string> items, string? select, bool withFolder = false)
    {
        list.BeginUpdate();
        list.Items.Clear();
        paths.Clear();
        foreach (string p in items)
        {
            paths.Add(p);
            list.Items.Add(Describe(p, withFolder));
        }
        list.EndUpdate();
        int i = select is null ? 0 : Math.Max(0, paths.FindIndex(p => p.Equals(select, StringComparison.OrdinalIgnoreCase)));
        if (paths.Count > 0) list.SelectedIndex = Math.Min(i, paths.Count - 1);
    }

    private void Reload(string? select = null)
    {
        if (searchResults) return;
        Fill(Entries(folder), select ?? Selected);
    }

    // ------------------------------------------------------------------ actions
    private void OpenSelected()
    {
        if (Selected is not { } p) return;
        if (Directory.Exists(p)) { ShowFolder(p); return; }
        string ext = Path.GetExtension(p).ToLowerInvariant();
        if (DocumentConverter.Supported.Contains(ext) || ext == ".pdf") { openDocument(p); return; }
        if (MediaPlayerWindow.Playable.Contains(ext)) { playMedia(p); return; }
        if (SiteSafety.ProgramFiles.Contains(ext)
            && MessageBox.Show(this, $"{Path.GetFileName(p)} is a program. Run it?", "Files", MessageBoxButtons.YesNo,
                               MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
            return;
        try { Process.Start(new ProcessStartInfo(p) { UseShellExecute = true }); }
        catch (Exception) { Say("Windows has no program to open this file."); }
    }

    private void Up()
    {
        if (searchResults) { ShowFolder(folder); return; }
        var parent = Directory.GetParent(folder.TrimEnd('\\'));
        if (parent is null) { Say("This is the top of the drive."); return; }
        ShowFolder(parent.FullName, select: folder.TrimEnd('\\'));
    }

    private string? Ask(string question, string title, string value)
    {
        using var form = new Form { Text = title, ClientSize = new Size(440, 110), FormBorderStyle = FormBorderStyle.FixedDialog,
                                    StartPosition = FormStartPosition.CenterParent, MinimizeBox = false, MaximizeBox = false };
        var label = new Label { Text = question, AutoSize = false, Bounds = new Rectangle(10, 8, 420, 34) };
        var box = new TextBox { Bounds = new Rectangle(10, 44, 420, 24), AccessibleName = question, Text = value };
        var ok = new Button { Text = "OK", DialogResult = DialogResult.OK, Bounds = new Rectangle(270, 76, 75, 26) };
        var cancel = new Button { Text = "Cancel", DialogResult = DialogResult.Cancel, Bounds = new Rectangle(355, 76, 75, 26) };
        form.Controls.AddRange(new Control[] { label, box, ok, cancel });
        form.AcceptButton = ok;
        form.CancelButton = cancel;
        form.Shown += (_, _) =>
        {
            box.Focus();
            int dot = Path.GetExtension(value).Length;  // select the name, not the extension, as Explorer does
            box.Select(0, value.Length - (dot > 0 && dot < value.Length ? dot : 0));
        };
        return form.ShowDialog(this) == DialogResult.OK ? box.Text.Trim() : null;
    }

    internal static string? NameProblem(string name)
    {
        if (name.Length == 0) return "The name cannot be empty.";
        if (name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0) return "A name cannot contain \\ / : * ? \" < > or |.";
        if (name.Trim('.').Length == 0) return "That name is not allowed.";
        return null;
    }

    private void Rename()
    {
        if (Selected is not { } p) return;
        string old = Path.GetFileName(p.TrimEnd('\\'));
        string? name = Ask($"New name for {old}:", "Rename", old);
        if (name is null || name == old) return;
        if (NameProblem(name) is { } problem) { Say(problem); return; }
        string target = Path.Combine(Path.GetDirectoryName(p.TrimEnd('\\'))!, name);
        if (File.Exists(target) || Directory.Exists(target)) { Say($"{name} already exists here."); return; }
        try
        {
            if (Directory.Exists(p)) Directory.Move(p, target); else File.Move(p, target);
            undo.Push(("move", target, p));
            Reload(target);
            Say($"Renamed to {name}.");
        }
        catch (Exception error) { Say("Could not rename: " + error.Message); }
    }

    private void NewFolder()
    {
        if (searchResults) return;
        string? name = Ask("Name for the new folder:", "New folder", "New folder");
        if (name is null) return;
        if (NameProblem(name) is { } problem) { Say(problem); return; }
        string target = Path.Combine(folder, name);
        if (Directory.Exists(target) || File.Exists(target)) { Say($"{name} already exists here."); return; }
        try
        {
            Directory.CreateDirectory(target);
            undo.Push(("newfolder", target, ""));
            Reload(target);
            Say($"Folder {name} made.");
        }
        catch (Exception error) { Say("Could not make the folder: " + error.Message); }
    }

    private void Delete()
    {
        if (Selected is not { } p) return;
        string name = Path.GetFileName(p.TrimEnd('\\'));
        string what = Directory.Exists(p) ? $"the folder {name} and everything in it" : name;
        if (MessageBox.Show(this, $"Send {what} to the Recycle Bin?", "Delete", MessageBoxButtons.YesNo,
                            MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
            return;
        try
        {
            if (Directory.Exists(p))
                FileSystem.DeleteDirectory(p, UIOption.OnlyErrorDialogs, RecycleOption.SendToRecycleBin);
            else
                FileSystem.DeleteFile(p, UIOption.OnlyErrorDialogs, RecycleOption.SendToRecycleBin);
            int at = list.SelectedIndex;
            Reload();
            if (paths.Count > 0) list.SelectedIndex = Math.Min(at, paths.Count - 1);
            Say($"{name} is in the Recycle Bin. You can restore it from there.");
        }
        catch (Exception error) { Say("Could not delete: " + error.Message); }
    }

    private void Copy(bool cut)
    {
        if (Selected is not { } p) return;
        clipboard = (new[] { p }, cut);
        Say($"{(cut ? "Cut" : "Copied")} {Path.GetFileName(p.TrimEnd('\\'))}. Go to a folder and press Control V.");
    }

    internal static string FreeName(string folder, string name)
    {
        string target = Path.Combine(folder, name);
        string stem = Path.GetFileNameWithoutExtension(name), ext = Path.GetExtension(name);
        for (int n = 2; File.Exists(target) || Directory.Exists(target); n++)
            target = Path.Combine(folder, $"{stem} ({n}){ext}");
        return target;
    }

    private async void Paste()
    {
        if (clipboard is not { } c || searchResults) { Say("Nothing to paste. Copy or cut something first."); return; }
        string? last = null;
        foreach (string source in c.Paths)
        {
            string name = Path.GetFileName(source.TrimEnd('\\'));
            if (!File.Exists(source) && !Directory.Exists(source)) { Say($"{name} is no longer there."); continue; }
            if (c.Cut && Path.GetDirectoryName(source.TrimEnd('\\'))!.Equals(folder.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
            { Say($"{name} is already in this folder."); continue; }
            if (Directory.Exists(source) && (folder + "\\").StartsWith(source.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
            { Say("A folder cannot go inside itself."); continue; }
            string target = FreeName(folder, name);
            Say($"{(c.Cut ? "Moving" : "Copying")} {name}.");
            try
            {
                await Task.Run(() =>
                {
                    if (c.Cut)
                    {
                        if (Directory.Exists(source)) FileSystem.MoveDirectory(source, target, UIOption.OnlyErrorDialogs);
                        else FileSystem.MoveFile(source, target, UIOption.OnlyErrorDialogs);
                    }
                    else if (Directory.Exists(source)) FileSystem.CopyDirectory(source, target, UIOption.OnlyErrorDialogs);
                    else File.Copy(source, target);
                });
                undo.Push(c.Cut ? ("move", target, source) : ("copy", target, ""));
                last = target;
                Say($"{(c.Cut ? "Moved" : "Copied")} {Path.GetFileName(target)}.");
            }
            catch (Exception error) { Say($"Could not {(c.Cut ? "move" : "copy")} {name}: {error.Message}"); }
        }
        if (c.Cut) clipboard = null;
        Reload(last);
    }

    private void Undo()
    {
        if (undo.Count == 0) { Say("Nothing to undo."); return; }
        var (kind, a, b) = undo.Pop();
        try
        {
            switch (kind)
            {
                case "move":
                    if (File.Exists(b) || Directory.Exists(b)) { Say($"Cannot undo: {Path.GetFileName(b)} exists again."); return; }
                    if (Directory.Exists(a)) Directory.Move(a, b); else File.Move(a, b);
                    Say($"Undone: {Path.GetFileName(b)} is back in {Path.GetFileName(Path.GetDirectoryName(b))}.");
                    break;
                case "copy":
                    if (Directory.Exists(a)) FileSystem.DeleteDirectory(a, UIOption.OnlyErrorDialogs, RecycleOption.SendToRecycleBin);
                    else FileSystem.DeleteFile(a, UIOption.OnlyErrorDialogs, RecycleOption.SendToRecycleBin);
                    Say($"Undone: the copy {Path.GetFileName(a)} went to the Recycle Bin.");
                    break;
                case "newfolder":
                    if (Directory.EnumerateFileSystemEntries(a).Any()) { Say("Cannot undo: the new folder is no longer empty."); return; }
                    Directory.Delete(a);
                    Say($"Undone: removed the folder {Path.GetFileName(a)}.");
                    break;
            }
            Reload();
        }
        catch (Exception error) { Say("Could not undo: " + error.Message); }
    }

    private async void Search()
    {
        string? words = Ask($"Search in {Path.GetFileName(folder.TrimEnd('\\'))} and its folders for names containing:", "Search", "");
        if (string.IsNullOrWhiteSpace(words)) return;
        searching?.Cancel();
        searching = new CancellationTokenSource();
        var stop = searching.Token;
        Say($"Searching for {words}.");
        var found = await Task.Run(() => Find(folder, words!, 500, stop));
        if (stop.IsCancellationRequested) return;
        searchResults = true;
        Fill(found, null, withFolder: true);
        Text = $"Search for {words} - Files - Kasa Browser";
        Say(found.Count == 0 ? $"Nothing named {words} was found. Backspace returns to the folder."
            : $"{found.Count}{(found.Count == 500 ? " or more" : "")} found. Backspace returns to the folder.");
    }

    internal static List<string> Find(string root, string words, int limit, CancellationToken stop)
    {
        var found = new List<string>();
        var pending = new Queue<string>();
        pending.Enqueue(root);
        while (pending.Count > 0 && found.Count < limit && !stop.IsCancellationRequested)
        {
            string dir = pending.Dequeue();
            try
            {
                foreach (string entry in Directory.EnumerateFileSystemEntries(dir))
                {
                    if (Path.GetFileName(entry).IndexOf(words, StringComparison.CurrentCultureIgnoreCase) >= 0) found.Add(entry);
                    if (Directory.Exists(entry) && (File.GetAttributes(entry) & FileAttributes.ReparsePoint) == 0) pending.Enqueue(entry);
                    if (found.Count >= limit) break;
                }
            }
            catch (Exception) { }  // folders you may not open are skipped
        }
        return found;
    }

    private void Properties()
    {
        if (Selected is not { } p) return;
        try
        {
            var lines = new List<string> { $"Name: {Path.GetFileName(p.TrimEnd('\\'))}", $"Location: {Path.GetDirectoryName(p.TrimEnd('\\'))}" };
            if (Directory.Exists(p))
            {
                var info = new DirectoryInfo(p);
                long size = 0;
                int files = 0;
                foreach (var f in info.EnumerateFiles("*", System.IO.SearchOption.AllDirectories).Take(20000)) { size += f.Length; files++; }
                lines.Add($"Type: folder, {files} file{(files == 1 ? "" : "s")}, {DownloadManager.Size(size)}");
                lines.Add($"Created: {info.CreationTime:f}");
            }
            else
            {
                var info = new FileInfo(p);
                lines.Add($"Type: {Kind(p)}");
                lines.Add($"Size: {DownloadManager.Size(info.Length)}");
                lines.Add($"Created: {info.CreationTime:f}");
                lines.Add($"Changed: {info.LastWriteTime:f}");
                if (info.IsReadOnly) lines.Add("Read only");
            }
            MessageBox.Show(this, string.Join("\n", lines), "Properties");
        }
        catch (Exception error) { Say("Could not read the properties: " + error.Message); }
    }

    private void Preview()
    {
        if (Selected is not { } p) return;
        if (Directory.Exists(p)) { Say(Describe(p) + ". Enter opens it."); return; }
        string ext = Path.GetExtension(p).ToLowerInvariant();
        try
        {
            if (ext is ".txt" or ".md" or ".csv" or ".log" or ".json" or ".xml" or ".ini")
            {
                using var reader = new StreamReader(p);
                var buffer = new char[400];
                int n = reader.Read(buffer, 0, buffer.Length);
                Say(new string(buffer, 0, n).Replace("\r", "").Replace("\n", ". ") + (n == 400 ? "..." : ""));
            }
            else if (ext is ".jpg" or ".jpeg" or ".png" or ".gif" or ".bmp")
            {
                using var image = System.Drawing.Image.FromFile(p);
                Say($"Picture, {image.Width} by {image.Height} pixels. Kasa plus Shift plus I describes it once it is open.");
            }
            else if (MediaPlayerWindow.Playable.Contains(ext)) Say($"{Kind(p)}. Enter plays it in the media player.");
            else if (DocumentConverter.Supported.Contains(ext) || ext == ".pdf") Say($"{Kind(p)}. Enter opens it in the document workspace.");
            else if (IsArchive(p)) Say("Archive. Control E extracts it.");
            else Say(Describe(p));
        }
        catch (Exception) { Say(Describe(p)); }
    }

    internal static bool IsArchive(string path) =>
        Path.GetExtension(path).ToLowerInvariant() is ".zip" or ".7z" or ".rar" or ".tar" or ".gz" or ".tgz" or ".bz2" or ".xz";

    private async void Extract()
    {
        if (Selected is not { } p || !IsArchive(p)) { Say("Choose an archive first: ZIP, 7z, RAR, TAR or GZ."); return; }
        string target = FreeName(Path.GetDirectoryName(p)!, Path.GetFileNameWithoutExtension(p).Replace(".tar", ""));
        Say($"Extracting {Path.GetFileName(p)}.");
        try
        {
            await Task.Run(() => ExtractTo(p, target));
            undo.Push(("copy", target, ""));
            Reload(target);
            Say($"Extracted into the folder {Path.GetFileName(target)}.");
        }
        catch (Exception error) { Say("Could not extract: " + error.Message); }
    }

    /// <summary>ZIP with .NET; 7z, RAR, TAR and GZ with Windows' own tar (libarchive). Entries that would land
    /// outside the target folder are refused.</summary>
    internal static void ExtractTo(string archive, string target)
    {
        Directory.CreateDirectory(target);
        string root = Path.GetFullPath(target).TrimEnd('\\') + "\\";
        if (Path.GetExtension(archive).Equals(".zip", StringComparison.OrdinalIgnoreCase))
        {
            using var zip = ZipFile.OpenRead(archive);
            foreach (var entry in zip.Entries)
            {
                string dest = Path.GetFullPath(Path.Combine(target, entry.FullName));
                if (!dest.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("The archive tries to write outside its folder.");
                if (entry.FullName.EndsWith("/")) { Directory.CreateDirectory(dest); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
                entry.ExtractToFile(dest, overwrite: false);
            }
            return;
        }
        string tar = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "tar.exe");
        if (!File.Exists(tar)) throw new IOException("Windows' archive tool is not available on this computer.");
        var start = new ProcessStartInfo(tar, Compat.CommandLine(["-xf", archive, "-C", target]))
        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true };
        using var process = Process.Start(start)!;
        string errors = process.StandardError.ReadToEnd();
        process.WaitForExit();
        if (process.ExitCode != 0) throw new IOException(errors.Trim().Split('\n').FirstOrDefault() ?? "the archive could not be read");
    }

    private async void Compress()
    {
        if (Selected is not { } p) return;
        string target = FreeName(Path.GetDirectoryName(p.TrimEnd('\\'))!, Path.GetFileNameWithoutExtension(p.TrimEnd('\\')) + ".zip");
        Say($"Making {Path.GetFileName(target)}.");
        try
        {
            await Task.Run(() =>
            {
                if (Directory.Exists(p)) ZipFile.CreateFromDirectory(p, target, CompressionLevel.Optimal, includeBaseDirectory: true);
                else
                {
                    using var zip = ZipFile.Open(target, ZipArchiveMode.Create);
                    zip.CreateEntryFromFile(p, Path.GetFileName(p), CompressionLevel.Optimal);
                }
            });
            undo.Push(("copy", target, ""));
            Reload(target);
            Say($"Made {Path.GetFileName(target)}, {DownloadManager.Size(new FileInfo(target).Length)}.");
        }
        catch (Exception error) { Say("Could not make the ZIP: " + error.Message); }
    }

    protected override bool ProcessCmdKey(ref Message message, Keys key)
    {
        if (ActiveControl == where) return base.ProcessCmdKey(ref message, key);
        switch (key)
        {
            case Keys.Enter: OpenSelected(); return true;
            case Keys.Back: Up(); return true;
            case Keys.Alt | Keys.Up: Up(); return true;
            case Keys.F2: Rename(); return true;
            case Keys.Delete: Delete(); return true;
            case Keys.Control | Keys.C: Copy(false); return true;
            case Keys.Control | Keys.X: Copy(true); return true;
            case Keys.Control | Keys.V: Paste(); return true;
            case Keys.Control | Keys.Z: Undo(); return true;
            case Keys.Control | Keys.Shift | Keys.N: NewFolder(); return true;
            case Keys.Control | Keys.F: Search(); return true;
            case Keys.Alt | Keys.Enter: Properties(); return true;
            case Keys.Space: Preview(); return true;
            case Keys.Control | Keys.E: Extract(); return true;
            case Keys.Control | Keys.Shift | Keys.Z: Compress(); return true;
            case Keys.F5: Reload(); Say("Refreshed."); return true;
            case Keys.Control | Keys.L: where.Focus(); where.SelectAll(); return true;
            case Keys.Escape: if (searchResults) ShowFolder(folder); else Close(); return true;
        }
        return base.ProcessCmdKey(ref message, key);
    }
}
