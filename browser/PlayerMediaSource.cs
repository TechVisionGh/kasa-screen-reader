using System.Globalization;
using System.Text;
using Microsoft.Web.WebView2.Core;

// Same-origin local media with bounded range responses. No HTTP listener or external requests.
// Only the exact opaque route for the currently selected file can be opened.
internal sealed class PlayerMediaSource : IDisposable
{
    internal const string Origin = "https://kasa-player.invalid";
    internal const string PageUrl = Origin + "/player";
    private readonly CoreWebView2 core;
    private readonly CoreWebView2Environment environment;
    private readonly string page;
    private readonly List<RangeStream> streams = new();
    private string path = "", route = "";
    internal PlayerMediaSource(CoreWebView2 core, CoreWebView2Environment environment, string page)
    {
        this.core = core; this.environment = environment; this.page = page;
        core.AddWebResourceRequestedFilter(Origin + "/*", CoreWebView2WebResourceContext.All);
        core.WebResourceRequested += Request;
    }

    internal string Select(string file)
    {
        Clear();
        path = Path.GetFullPath(file);
        route = Origin + "/media/" + Guid.NewGuid().ToString("N");
        return route;
    }

    internal void Clear()
    {
        route = ""; path = "";
        foreach (var stream in streams) stream.Dispose();
        streams.Clear();
    }

    private void Request(object? sender, CoreWebView2WebResourceRequestedEventArgs e)
    {
        string url = e.Request.Uri;
        if (url == PageUrl && e.Request.Method == "GET")
        {
            byte[] bytes = Encoding.UTF8.GetBytes(page);
            e.Response = environment.CreateWebResourceResponse(new MemoryStream(bytes), 200, "OK",
                "Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\n" +
                "Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; media-src 'self'; connect-src 'none'; frame-src 'none'; base-uri 'none'");
            return;
        }
        if (url != route || route.Length == 0 || e.Request.Method != "GET")
        {
            e.Response = environment.CreateWebResourceResponse(null, 404, "Not found", "Cache-Control: no-store");
            return;
        }
        FileStream? file = null;
        try
        {
            streams.RemoveAll(s => s.Closed);
            if (streams.Count >= 24) throw new IOException("Too many media requests.");
            file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            long length = file.Length;
            string range = e.Request.Headers.Contains("Range") ? e.Request.Headers.GetHeader("Range") : "";
            if (!TryRange(range, length, out long first, out long last))
            {
                e.Response = environment.CreateWebResourceResponse(null, 416, "Range not satisfiable",
                    "Content-Range: bytes */" + length.ToString(CultureInfo.InvariantCulture));
                return;
            }
            bool partial = range.Length != 0;
            long count = last-first+1;
            var body = new RangeStream(file, first, count);
            file = null;
            streams.Add(body);
            string headers = "Content-Type: " + Mime(path) + "\r\nAccept-Ranges: bytes\r\nCache-Control: no-store\r\n" +
                             "Content-Length: " + count.ToString(CultureInfo.InvariantCulture);
            if (partial) headers += FormattableString.Invariant($"\r\nContent-Range: bytes {first}-{last}/{length}");
            e.Response = environment.CreateWebResourceResponse(body, partial ? 206 : 200,
                partial ? "Partial Content" : "OK", headers);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException)
        { e.Response = environment.CreateWebResourceResponse(null, 404, "Media unavailable", "Cache-Control: no-store"); }
        finally { file?.Dispose(); }
    }

    internal static bool TryRange(string header,long length,out long first,out long last)
    {
        first=0; last=length-1;
        if (length<=0) return false;
        if (header.Length==0) return true;
        if (!header.StartsWith("bytes=",StringComparison.OrdinalIgnoreCase) || header.Contains(",")) return false;
        var parts=header.Substring(6).Split('-');
        if (parts.Length!=2) return false;
        bool Parse(string x,out long n) => long.TryParse(x,NumberStyles.None,CultureInfo.InvariantCulture,out n);
        if (parts[0].Length==0)
        {
            if (!Parse(parts[1],out long suffix) || suffix<=0) return false;
            first=Math.Max(0,length-suffix); return true;
        }
        if (!Parse(parts[0],out first) || first<0 || first>=length) return false;
        if (parts[1].Length==0) return true;
        if (!Parse(parts[1],out last) || last<first) return false;
        last=Math.Min(length-1,last); return true;
    }

    private static string Mime(string file) => Path.GetExtension(file).ToLowerInvariant() switch
    {
        ".mp3" => "audio/mpeg", ".wav" => "audio/wav", ".flac" => "audio/flac",
        ".aac" => "audio/aac", ".m4a" => "audio/mp4", ".ogg" or ".oga" or ".opus" => "audio/ogg",
        ".mp4" or ".m4v" => "video/mp4", ".mov" => "video/quicktime", ".webm" => "video/webm",
        _ => "application/octet-stream"
    };

    public void Dispose()
    {
        Clear();
        try { core.WebResourceRequested -= Request; core.RemoveWebResourceRequestedFilter(Origin + "/*", CoreWebView2WebResourceContext.All); }
        catch (Exception) { /* WebView may already be disposed. */ }
    }

    private sealed class RangeStream : Stream
    {
        private readonly FileStream file;
        private readonly long start, length;
        private long position;
        internal bool Closed { get; private set; }
        internal RangeStream(FileStream file,long start,long length)
        { this.file=file; this.start=start; this.length=length; file.Position=start; }
        public override bool CanRead => !Closed;
        public override bool CanSeek => !Closed;
        public override bool CanWrite => false;
        public override long Length => length;
        public override long Position { get => position; set => Seek(value,SeekOrigin.Begin); }
        public override int Read(byte[] buffer,int offset,int count)
        {
            if (Closed || position>=length) return 0;
            int n=file.Read(buffer,offset,(int)Math.Min(count,length-position)); position+=n; return n;
        }
        public override long Seek(long offset,SeekOrigin origin)
        {
            long next=origin==SeekOrigin.Begin?offset:origin==SeekOrigin.Current?checked(position+offset):checked(length+offset);
            if (next<0 || next>length || Closed) throw new IOException("Invalid media range.");
            file.Position=start+next; return position=next;
        }
        public override void Flush() {}
        public override void SetLength(long value)=>throw new NotSupportedException();
        public override void Write(byte[] buffer,int offset,int count)=>throw new NotSupportedException();
        protected override void Dispose(bool disposing)
        { if (!Closed) { Closed=true; if(disposing) file.Dispose(); } base.Dispose(disposing); }
    }
}
