"""Read a whole PDF with text recognition, every page in order, even pages you have not scrolled to
(Kasa+Alt+P). For scanned PDFs, where the viewer has no text to give a screen reader.

Windows itself opens the PDF (Windows.Data.Pdf) and recognises each page (Windows.Media.Ocr), offline: the
file never leaves the computer and is never changed. Page 1 is ready to read while later pages are still being
recognised. Lines come back in reading order, and a page in two columns is read left column first.
"""
from __future__ import annotations

import os
import queue
import tempfile
import base64
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence

PDF_SCRIPT = r'''
$ErrorActionPreference = "Stop"
[Console]::InputEncoding = [Text.Encoding]::UTF8
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$methods = [System.WindowsRuntimeSystemExtensions].GetMethods()
$asTaskOp = ($methods | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$asTaskAction = ($methods | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
# Windows wraps every failure in "One or more errors occurred": unwrap it so the log says what really went wrong.
function Inner($e) { while ($e.InnerException -ne $null) { $e = $e.InnerException }; $e.Message + " (0x" + ("{0:X8}" -f $e.HResult) + ")" }
function Await($op, [Type]$t) {
    $task = $asTaskOp.MakeGenericMethod($t).Invoke($null, @($op))
    try { $task.Wait(-1) | Out-Null } catch { throw (Inner $_.Exception) }
    $task.Result
}
function AwaitAction($op) {
    $task = $asTaskAction.Invoke($null, @($op))
    try { $task.Wait(-1) | Out-Null } catch { throw (Inner $_.Exception) }
}
function Say($s) { [Console]::Out.WriteLine($s); [Console]::Out.Flush() }
try {
    # The file's path arrives as base64 of UTF-16, so names with &, brackets or any language arrive intact.
    $path = [Text.Encoding]::Unicode.GetString([Convert]::FromBase64String([Console]::In.ReadLine().Trim()))
    $pageMode = [Console]::In.ReadLine()
    $textPages = @{}
    foreach ($n in ($pageMode -split ',')) {
        if ($n -match '^\d+$') { $textPages[[int]$n] = $true }
    }
    if (-not [IO.File]::Exists($path)) { Say "ERR The PDF file was not found where Word or the browser said it is"; exit 1 }
    $engine = $null
    $max = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
    $doc = $null; $copy = $null
    try {
        $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $doc = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
    } catch {
        # Some folders (OneDrive, synced or protected ones) refuse Windows' file broker: read the bytes ourselves.
        $copy = Join-Path $env:KASA_PDF_TEMP "copy.pdf"
        [IO.File]::Copy($path, $copy, $true)
        $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($copy)) ([Windows.Storage.StorageFile])
        $doc = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
        Say "NOTE opened from a temporary copy"
    }
    Say ("PAGES " + $doc.PageCount)
    for ($i = 0; $i -lt $doc.PageCount; $i++) {
        if ($textPages.ContainsKey($i + 1)) {
            Say ("PAGE " + ($i + 1) + " 0")
            Say ("DONE " + ($i + 1))
            continue
        }
        if ($pageMode -ne 'images' -and $null -eq $engine) {
            $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
            if ($null -eq $engine) {
                Say ("PAGE " + ($i + 1) + " 0")
                Say ("L`t0`t0`tNo Windows text recognition language is installed for this page.")
                Say ("DONE " + ($i + 1))
                continue
            }
        }
        $page = $doc.GetPage($i)
        $w = $page.Size.Width; $h = $page.Size.Height
        if ($pageMode -eq 'images') { $max = [Math]::Min($max, 1800) }
        $scale = [Math]::Min(2.5, [Math]::Min($max / [Math]::Max($w, 1), $max / [Math]::Max($h, 1)))
        $opt = New-Object Windows.Data.Pdf.PdfPageRenderOptions
        $opt.DestinationWidth = [uint32]([Math]::Max(1, $w * $scale))
        $opt.DestinationHeight = [uint32]([Math]::Max(1, $h * $scale))
        $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
        AwaitAction ($page.RenderToStreamAsync($stream, $opt))
        $stream.Seek(0)
        if ($pageMode -eq 'images') {
            $size = [uint32]$stream.Size
            $data = [Windows.Storage.Streams.DataReader]::new($stream.GetInputStreamAt(0))
            try {
                $read = Await ($data.LoadAsync($size)) ([uint32])
                if ($read -ne $size) { throw 'A PDF page image could not be read.' }
                $bytes = New-Object byte[] $size
                $data.ReadBytes($bytes)
                Say ("PAGE " + ($i + 1) + " " + $opt.DestinationWidth)
                Say ("IMAGE " + [Convert]::ToBase64String($bytes))
                Say ("DONE " + ($i + 1))
            } finally {
                $data.Dispose(); $stream.Dispose(); $page.Dispose()
            }
            continue
        }
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $sb = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res = Await ($engine.RecognizeAsync($sb)) ([Windows.Media.Ocr.OcrResult])
        Say ("PAGE " + ($i + 1) + " " + $opt.DestinationWidth)
        foreach ($l in $res.Lines) {
            $minx = 1e9; $miny = 1e9
            foreach ($wd in $l.Words) { $r = $wd.BoundingRect; if ($r.X -lt $minx) { $minx = $r.X }; if ($r.Y -lt $miny) { $miny = $r.Y } }
            Say ("L`t" + [int]$minx + "`t" + [int]$miny + "`t" + $l.Text.Replace("`t", " "))
        }
        Say ("DONE " + ($i + 1))
        $sb.Dispose(); $stream.Dispose(); $page.Dispose()
    }
    Say "FINISHED"
    if ($copy) { try { $doc = $null; [GC]::Collect(); Remove-Item $copy -ErrorAction SilentlyContinue } catch {} }
} catch {
    Say ("ERR " + ("$_").Replace("`r", " ").Replace("`n", " "))
}
'''


@dataclass
class PageLine:
    x: int
    y: int
    text: str


def order_lines(lines: Sequence[PageLine], page_width: int) -> List[str]:
    """Reading order for one page: top to bottom, and for a page in two columns, the left column first.

    A page counts as two columns when many lines start in the right half and few lines cross the middle."""
    if not lines:
        return []
    width = max(page_width, max(ln.x for ln in lines) + 1)
    middle = width / 2
    right = [ln for ln in lines if ln.x >= middle * 0.92]
    left = [ln for ln in lines if ln.x < middle * 0.92]
    two_columns = len(right) >= 4 and len(left) >= 4 and len(right) >= 0.25 * len(lines)
    if two_columns:
        # Lines above the first right-column line (a title across the page) stay first.
        first_right = min(ln.y for ln in right)
        head = sorted((ln for ln in left if ln.y < first_right - 5), key=lambda ln: (ln.y, ln.x))
        rest_left = sorted((ln for ln in left if ln.y >= first_right - 5), key=lambda ln: (ln.y, ln.x))
        ordered = head + rest_left + sorted(right, key=lambda ln: (ln.y, ln.x))
    else:
        ordered = sorted(lines, key=lambda ln: (ln.y // 8, ln.x))  # same row within a few pixels: left to right
    return [ln.text.strip() for ln in ordered if ln.text.strip()]


def pdf_path_from_address(address: str) -> Optional[str]:
    """A local PDF's path from a browser's address bar: file:///C:/x/y.pdf, C:/x/y.pdf or C:\\x\\y.pdf."""
    a = (address or "").strip()
    if not a:
        return None
    if a.lower().startswith("file:"):
        a = urllib.parse.unquote(re.sub(r"^file:/*", "", a, flags=re.IGNORECASE))
    a = a.split("#")[0].split("?")[0]
    if re.match(r"^[A-Za-z]:[\\/]", a) and a.lower().endswith(".pdf"):
        return a.replace("/", "\\")
    return None


def pdf_name_from_title(title: str) -> Optional[str]:
    """'Report 2026.pdf - Adobe Acrobat Reader (64-bit)' -> 'Report 2026.pdf'."""
    m = re.search(r"([^\\/:*?\"<>|]+?\.pdf)\b", title or "", re.IGNORECASE)
    return m.group(1).strip() if m else None


def find_by_name(name: str, folders: Iterable[Path], max_depth: int = 4) -> Optional[str]:
    """The most recently changed file with this name in the usual folders (Downloads, Documents, Desktop)."""
    best, best_time = None, -1.0
    want = name.lower()
    for root in folders:
        if not root.is_dir():
            continue
        base_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            if len(Path(dirpath).parts) - base_depth >= max_depth:
                dirnames[:] = []
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "AppData")]
            for f in filenames:
                if f.lower() == want:
                    p = os.path.join(dirpath, f)
                    try:
                        t = os.path.getmtime(p)
                    except OSError:
                        continue
                    if t > best_time:
                        best, best_time = p, t
    return best


def usual_folders() -> List[Path]:
    home = Path(os.path.expanduser("~"))
    names = ["Downloads", "Documents", "Desktop", "OneDrive", "OneDrive/Documents", "OneDrive/Desktop"]
    return [home / n for n in names]


def embedded_page_lines(page) -> List[str]:
    """Use the text layer on text-only pages. Let OCR handle scanned or hybrid pages once."""
    try:
        if len(page.images):
            return []
        text = page.extract_text() or ""
    except Exception:
        return []
    if "\ufffd" in text or not any(char.isalnum() for char in text):
        return []
    return text.splitlines()


def read_embedded_pages(path: str, stopped: Callable[[], bool]) -> dict[int, List[str]]:
    try:
        from pypdf import PdfReader as TextReader
        with open(path, "rb") as source:
            pdf = TextReader(source)
            if pdf.is_encrypted:
                return {}
            pages = {}
            deadline = time.monotonic() + 1.0
            for number, page in enumerate(pdf.pages, 1):
                if stopped() or time.monotonic() >= deadline:
                    break
                lines = embedded_page_lines(page)
                if lines:
                    pages[number] = lines
            return pages
    except Exception:
        return {}


class PdfReader:  # pragma: no cover - Windows only (the parsing above is unit tested)
    """Runs one PDF through Windows' PDF renderer and text recognition, page by page."""

    def __init__(self, path: str, on_page: Callable[[int, int, List[str]], None],
                 on_end: Callable[[Optional[str]], None], cache_dir: Optional[Path] = None,
                 image_reader: Callable[[bytes, Callable[[], bool]], List[str]] | None = None) -> None:
        self.path, self.on_page, self.on_end = path, on_page, on_end
        self.image_reader = image_reader
        self.pages = 0
        self.done = 0
        self._proc: Optional[subprocess.Popen] = None
        self._stopped = False
        self.note = ""
        self.embedded_pages: set[int] = set()
        if cache_dir is None:
            from ..core.settings import default_config_dir
            cache_dir = default_config_dir()
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.script = cache_dir / "kasa_pdf_helper.ps1"
        if not self.script.exists() or self.script.read_text(encoding="utf-8-sig") != PDF_SCRIPT:
            self.script.write_text(PDF_SCRIPT, encoding="utf-8-sig")

    def start(self) -> None:
        threading.Thread(target=self._run, name="kasa-pdf", daemon=True).start()

    def stop(self) -> None:
        self._stopped = True
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.kill()
            except OSError:
                pass  # helper may have exited at the same moment

    def _read_stream(self, stream, embedded) -> Optional[str]:
        """Validate the helper's page protocol before publishing a page or claiming completion."""
        page_no, width, lines = 0, 0, []
        active = image_seen = False
        for raw in stream:
            if self._stopped:
                return None
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("PAGES "):
                if self.pages or active:
                    raise ValueError("Unexpected PDF page count.")
                self.pages = int(line[6:])
                if self.pages <= 0:
                    raise ValueError("PDF contains no readable pages.")
            elif line.startswith("PAGE "):
                parts = line.split()
                if active or len(parts) != 3:
                    raise ValueError("Invalid PDF page header.")
                page_no, width = int(parts[1]), int(parts[2])
                if page_no != self.done + 1 or not 1 <= page_no <= self.pages or width < 0:
                    raise ValueError("PDF page sequence is incomplete.")
                lines, active, image_seen = [], True, False
            elif line.startswith("L\t"):
                if not active or self.image_reader:
                    raise ValueError("Unexpected PDF text record.")
                bits = line.split("\t", 3)
                if len(bits) != 4:
                    raise ValueError("Invalid PDF text record.")
                lines.append(PageLine(int(bits[1]), int(bits[2]), bits[3]))
            elif line.startswith("IMAGE "):
                if not active or not self.image_reader or image_seen:
                    raise ValueError("Unexpected PDF image record.")
                lines = self.image_reader(base64.b64decode(line[6:], validate=True), lambda: self._stopped)
                image_seen = True
            elif line.startswith("DONE "):
                if not active or int(line[5:]) != page_no or (self.image_reader and not image_seen):
                    raise ValueError("Incomplete PDF page.")
                if self._stopped:
                    return None
                page_text = lines if self.image_reader else (
                    embedded[page_no] if page_no in embedded else order_lines(lines, width))
                self.done = page_no
                active = False
                self.on_page(page_no, self.pages, page_text)
            elif line.startswith("NOTE "):
                self.note = line[5:]
            elif line.startswith("ERR "):
                return "PDF recognition helper reported an error."
            elif line == "FINISHED":
                return None if self.pages and self.done == self.pages and not active else "PDF reading ended before every page was ready."
            elif line:
                raise ValueError("Unexpected PDF helper response.")
        return None if self._stopped else "PDF recognition ended unexpectedly."

    def _timed_stream(self, source, closed, timeout=60.0):
        """A stuck PDF renderer must not leave recognition and its UI busy indefinitely."""
        pending = queue.Queue(maxsize=8)
        end = object()

        def offer(value):
            while not closed.is_set() and not self._stopped:
                try:
                    pending.put(value, timeout=0.1)
                    return
                except queue.Full:
                    pass

        def pump():
            try:
                for raw in source:
                    if closed.is_set() or self._stopped:
                        break
                    offer(raw)
            finally:
                offer(end)

        threading.Thread(target=pump, name="kasa-pdf-output", daemon=True).start()
        while not closed.is_set() and not self._stopped:
            deadline = time.monotonic() + timeout
            while not self._stopped and not closed.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("PDF recognition helper stopped responding.")
                try:
                    item = pending.get(timeout=min(0.2, remaining))
                except queue.Empty:
                    continue
                if item is end:
                    return
                yield item
                break

    def _run(self) -> None:
        if sys.platform != "win32":
            if not self._stopped:
                self.on_end("Reading PDFs needs Windows 10 or 11.")
            return
        ps = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                          "powershell.exe")
        error = None
        closed = threading.Event()
        try:
            embedded = {} if self.image_reader else read_embedded_pages(self.path, lambda: self._stopped)
            if self._stopped:
                return
            self.embedded_pages = set(embedded)
            with tempfile.TemporaryDirectory(prefix="kasa-pdf-") as temporary:
                env = dict(os.environ, KASA_PDF_TEMP=temporary)
                try:
                    self._proc = subprocess.Popen([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(self.script)],
                                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                  creationflags=0x08000000, env=env)
                    if self._stopped:
                        return
                    mode = b"images" if self.image_reader else ",".join(str(n) for n in embedded).encode("ascii")
                    self._proc.stdin.write(base64.b64encode(self.path.encode("utf-16-le")) + b"\n" + mode + b"\n")
                    self._proc.stdin.close()
                    error = self._read_stream(self._timed_stream(self._proc.stdout, closed), embedded)
                finally:
                    closed.set()
                    if self._proc is not None:
                        if self._proc.poll() is None:
                            self._proc.kill()
                        self._proc.wait(timeout=5)
        except Exception as exc:
            error = "PDF recognition failed: " + type(exc).__name__
        if not self._stopped:
            self.on_end(error)
