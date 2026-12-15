using System.IO.Compression;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml.Linq;

/// <summary>
/// The document workspace's reader: turns a document into a plain, accessible web page (real headings, paragraphs,
/// lists and tables with header rows), so Kasa's browse mode reads it like any page: H for headings, T for
/// tables, Ctrl+Alt+arrows in cells, find, copy. Word (DOCX), Excel (XLSX), CSV, EPUB, RTF, HTML and text. The page
/// can run no scripts and load nothing from the internet (content security policy), so a document cannot act.
/// </summary>
internal static class DocumentConverter
{
    internal static readonly string[] Supported = [".docx", ".xlsx", ".csv", ".epub", ".rtf", ".html", ".htm", ".txt", ".md"];

    private const string Policy = "default-src 'none'; img-src data:; style-src 'unsafe-inline'";
    private static readonly XNamespace W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
    private static readonly XNamespace S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
    private static readonly XNamespace R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";

    internal sealed record Result(string Html, string Text, string Summary);

    internal static Result Convert(string path)
    {
        string ext = Path.GetExtension(path).ToLowerInvariant();
        string title = Path.GetFileNameWithoutExtension(path);
        var body = ext switch
        {
            ".docx" => Docx(path),
            ".xlsx" => Xlsx(path),
            ".csv" => Csv(File.ReadAllText(path)),
            ".epub" => Epub(path),
            ".rtf" => Rtf(File.ReadAllText(path)),
            ".html" or ".htm" => CleanHtml(File.ReadAllText(path)),
            ".txt" or ".md" => Text(File.ReadAllText(path)),
            _ => throw new InvalidDataException("Kasa cannot open this kind of document."),
        };
        string html = Page(title, body);
        string text = PlainText(body);
        return new Result(html, text, Summarize(body));
    }

    internal static string Page(string title, string body) =>
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">" +
        $"<meta http-equiv=\"Content-Security-Policy\" content=\"{Policy}\">" +
        $"<title>{E(title)}</title><style>body{{font:16px/1.6 Segoe UI,sans-serif;max-width:60em;margin:1em auto;padding:0 1em}}" +
        "table{border-collapse:collapse;margin:1em 0}td,th{border:1px solid #888;padding:.2em .5em;text-align:left}</style>" +
        $"</head><body><main>{body}</main></body></html>";

    private static string E(string s) => WebUtility.HtmlEncode(s);

    /// <summary>"12 headings, 3 tables, 140 paragraphs": said when the document opens.</summary>
    internal static string Summarize(string body)
    {
        int Count(string tag) => Regex.Matches(body, $"<{tag}[ >]").Count;
        int headings = Enumerable.Range(1, 6).Sum(n => Count($"h{n}"));
        var parts = new List<string>();
        if (headings > 0) parts.Add($"{headings} heading{(headings == 1 ? "" : "s")}");
        int tables = Count("table");
        if (tables > 0) parts.Add($"{tables} table{(tables == 1 ? "" : "s")}");
        int paragraphs = Count("p") + Count("li");
        parts.Add($"{paragraphs} paragraph{(paragraphs == 1 ? "" : "s")}");
        return string.Join(", ", parts);
    }

    internal static string PlainText(string body)
    {
        string t = Regex.Replace(body, "</(p|h[1-6]|li|tr|caption)>|<br ?/?>", "\n");
        t = Regex.Replace(t, "</t[dh]>", "\t");
        t = Regex.Replace(t, "<[^>]+>", "");
        t = WebUtility.HtmlDecode(t);
        return Regex.Replace(t, "\n{3,}", "\n\n").Trim() + "\n";
    }

    // ------------------------------------------------------------------ text, CSV
    internal static string Text(string text)
    {
        var b = new StringBuilder();
        foreach (string block in Regex.Split(text.Replace("\r\n", "\n").Trim(), "\n\\s*\n"))
        {
            if (block.Trim().Length == 0) continue;
            var heading = Regex.Match(block, "^(#{1,6})\\s+(.+)$");
            if (heading.Success && !block.Contains('\n'))
                b.Append($"<h{heading.Groups[1].Length}>{E(heading.Groups[2].Value.Trim())}</h{heading.Groups[1].Length}>");
            else b.Append("<p>").Append(E(block.Trim()).Replace("\n", "<br>")).Append("</p>");
        }
        return b.ToString();
    }

    internal static List<List<string>> CsvRows(string text)
    {
        var rows = new List<List<string>>();
        var row = new List<string>();
        var cell = new StringBuilder();
        bool quoted = false;
        char sep = text.Split('\n')[0].Count(c => c == ';') > text.Split('\n')[0].Count(c => c == ',') ? ';' : ',';
        for (int i = 0; i < text.Length; i++)
        {
            char c = text[i];
            if (quoted)
            {
                if (c == '"' && i + 1 < text.Length && text[i + 1] == '"') { cell.Append('"'); i++; }
                else if (c == '"') quoted = false;
                else cell.Append(c);
            }
            else if (c == '"') quoted = true;
            else if (c == sep) { row.Add(cell.ToString()); cell.Clear(); }
            else if (c == '\n' || c == '\r')
            {
                if (c == '\r' && i + 1 < text.Length && text[i + 1] == '\n') i++;
                row.Add(cell.ToString()); cell.Clear();
                if (row.Any(x => x.Length > 0)) rows.Add(row);
                row = new List<string>();
            }
            else cell.Append(c);
        }
        row.Add(cell.ToString());
        if (row.Any(x => x.Length > 0)) rows.Add(row);
        return rows;
    }

    internal static string Csv(string text) => Table(CsvRows(text), null);

    /// <summary>A table whose first row is its header row, so each cell can be read with its column name.</summary>
    internal static string Table(List<List<string>> rows, string? caption)
    {
        if (rows.Count == 0) return "<p>The table is empty.</p>";
        int width = rows.Max(r => r.Count);
        var b = new StringBuilder("<table>");
        if (caption is not null) b.Append($"<caption>{E(caption)}</caption>");
        b.Append("<thead><tr>");
        for (int c = 0; c < width; c++) b.Append($"<th scope=\"col\">{E(c < rows[0].Count ? rows[0][c] : "")}</th>");
        b.Append("</tr></thead><tbody>");
        foreach (var r in rows.Skip(1))
        {
            b.Append("<tr>");
            for (int c = 0; c < width; c++) b.Append($"<td>{E(c < r.Count ? r[c] : "")}</td>");
            b.Append("</tr>");
        }
        return b.Append("</tbody></table>").ToString();
    }

    // ------------------------------------------------------------------ Word
    internal static string Docx(string path)
    {
        using var zip = ZipFile.OpenRead(path);
        var doc = Load(zip, "word/document.xml") ?? throw new InvalidDataException("This Word file has no document text.");
        var styles = Load(zip, "word/styles.xml");
        // Style id -> heading level, from the style's name ("heading 1") or its outline level.
        var levels = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        foreach (var st in styles?.Descendants(W + "style") ?? Enumerable.Empty<XElement>())
        {
            string id = (string?)st.Attribute(W + "styleId") ?? "";
            string name = (string?)st.Element(W + "name")?.Attribute(W + "val") ?? "";
            var m = Regex.Match(name, "^heading (\\d)$", RegexOptions.IgnoreCase);
            if (m.Success) levels[id] = int.Parse(m.Groups[1].Value);
            else if (name.Equals("title", StringComparison.OrdinalIgnoreCase)) levels[id] = 1;
            else if (st.Descendants(W + "outlineLvl").FirstOrDefault() is { } ol && int.TryParse((string?)ol.Attribute(W + "val"), out int lv))
                levels[id] = Math.Min(6, lv + 1);
        }
        var b = new StringBuilder();
        var body = doc.Root?.Element(W + "body");
        bool inList = false;
        foreach (var block in body?.Elements() ?? Enumerable.Empty<XElement>())
        {
            if (block.Name == W + "p")
            {
                string text = Runs(block);
                string style = (string?)block.Element(W + "pPr")?.Element(W + "pStyle")?.Attribute(W + "val") ?? "";
                bool list = block.Element(W + "pPr")?.Element(W + "numPr") is not null || style.StartsWith("List", StringComparison.OrdinalIgnoreCase);
                if (list && text.Length > 0)
                {
                    if (!inList) { b.Append("<ul>"); inList = true; }
                    b.Append($"<li>{E(text)}</li>");
                    continue;
                }
                if (inList) { b.Append("</ul>"); inList = false; }
                if (text.Length == 0) continue;
                if (levels.TryGetValue(style, out int level)) b.Append($"<h{level}>{E(text)}</h{level}>");
                else b.Append($"<p>{E(text)}</p>");
            }
            else if (block.Name == W + "tbl")
            {
                if (inList) { b.Append("</ul>"); inList = false; }
                var rows = block.Elements(W + "tr").Select(tr => tr.Elements(W + "tc")
                    .Select(tc => string.Join(" ", tc.Elements(W + "p").Select(Runs).Where(t => t.Length > 0))).ToList()).ToList();
                b.Append(Table(rows, null));
            }
        }
        if (inList) b.Append("</ul>");
        return b.ToString();
    }

    private static string Runs(XElement paragraph)
    {
        var b = new StringBuilder();
        foreach (var e in paragraph.Descendants())
        {
            if (e.Name == W + "t") b.Append(e.Value);
            else if (e.Name == W + "tab") b.Append('\t');
            else if (e.Name == W + "br" || e.Name == W + "cr") b.Append(' ');
        }
        return Regex.Replace(b.ToString(), "\\s+", " ").Trim();
    }

    private static XDocument? Load(ZipArchive zip, string name)
    {
        var entry = zip.GetEntry(name);
        if (entry is null) return null;
        if (entry.Length > 64L << 20) throw new InvalidDataException("This document is too large to open.");
        using var stream = entry.Open();
        var settings = new System.Xml.XmlReaderSettings { DtdProcessing = System.Xml.DtdProcessing.Prohibit, XmlResolver = null };
        using var reader = System.Xml.XmlReader.Create(stream, settings);
        return XDocument.Load(reader);
    }

    // ------------------------------------------------------------------ Excel
    internal static string Xlsx(string path)
    {
        using var zip = ZipFile.OpenRead(path);
        var shared = (Load(zip, "xl/sharedStrings.xml")?.Root?.Elements(S + "si") ?? Enumerable.Empty<XElement>())
            .Select(si => string.Concat(si.Descendants(S + "t").Select(t => t.Value))).ToList();
        var book = Load(zip, "xl/workbook.xml") ?? throw new InvalidDataException("This Excel file has no workbook.");
        var rels = Load(zip, "xl/_rels/workbook.xml.rels");
        var targets = (rels?.Root?.Elements() ?? Enumerable.Empty<XElement>())
            .ToDictionary(r => (string?)r.Attribute("Id") ?? "", r => (string?)r.Attribute("Target") ?? "");
        var b = new StringBuilder();
        foreach (var sheet in book.Descendants(S + "sheet"))
        {
            string name = (string?)sheet.Attribute("name") ?? "Sheet";
            string id = (string?)sheet.Attribute(R + "id") ?? "";
            if (!targets.TryGetValue(id, out string? target)) continue;
            string part = target.StartsWith("/") ? target.TrimStart('/') : "xl/" + target;
            var xml = Load(zip, part);
            if (xml is null) continue;
            var rows = new List<List<string>>();
            foreach (var row in xml.Descendants(S + "row").Take(5000))
            {
                var cells = new List<string>();
                foreach (var c in row.Elements(S + "c"))
                {
                    int col = Column((string?)c.Attribute("r") ?? "");
                    while (col >= 0 && cells.Count < col) cells.Add("");
                    string type = (string?)c.Attribute("t") ?? "";
                    string value = c.Element(S + "v")?.Value ?? c.Element(S + "is")?.Value ?? "";
                    if (type == "s" && int.TryParse(value, out int si) && si < shared.Count) value = shared[si];
                    else if (type == "b") value = value == "1" ? "TRUE" : "FALSE";
                    cells.Add(value);
                }
                rows.Add(cells);
            }
            b.Append($"<h2>{E(name)}</h2>").Append(Table(rows, name));
        }
        return b.Length > 0 ? b.ToString() : "<p>This workbook has no sheets with data.</p>";
    }

    /// <summary>"C7" -> 2 (columns from 0); -1 when unknown.</summary>
    internal static int Column(string reference)
    {
        int n = 0;
        foreach (char ch in reference)
        {
            if (!char.IsLetter(ch)) break;
            n = n * 26 + (char.ToUpperInvariant(ch) - 'A' + 1);
        }
        return n - 1;
    }

    // ------------------------------------------------------------------ EPUB, HTML, RTF
    internal static string Epub(string path)
    {
        using var zip = ZipFile.OpenRead(path);
        var container = Load(zip, "META-INF/container.xml") ?? throw new InvalidDataException("This is not an EPUB book.");
        string opfPath = container.Descendants().FirstOrDefault(e => e.Name.LocalName == "rootfile")?.Attribute("full-path")?.Value
                         ?? throw new InvalidDataException("This EPUB book has no contents list.");
        var opf = Load(zip, opfPath) ?? throw new InvalidDataException("This EPUB book has no contents list.");
        string folder = opfPath.Contains('/') ? opfPath.Substring(0, opfPath.LastIndexOf('/') + 1) : "";
        var manifest = opf.Descendants().Where(e => e.Name.LocalName == "item")
            .ToDictionary(e => (string?)e.Attribute("id") ?? "", e => (string?)e.Attribute("href") ?? "");
        var b = new StringBuilder();
        foreach (var item in opf.Descendants().Where(e => e.Name.LocalName == "itemref"))
        {
            if (!manifest.TryGetValue((string?)item.Attribute("idref") ?? "", out string? href)) continue;
            var entry = zip.GetEntry(folder + Uri.UnescapeDataString(href.Split('#')[0]));
            if (entry is null || entry.Length > 16L << 20) continue;
            using var reader = new StreamReader(entry.Open());
            b.Append("<section>").Append(CleanHtml(reader.ReadToEnd())).Append("</section>");
        }
        return b.ToString();
    }

    private static readonly string[] KeptTags =
        ["h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "li", "table", "thead", "tbody", "tr", "th", "td", "caption",
         "blockquote", "pre", "code", "em", "strong", "b", "i", "br", "section", "article", "figure", "figcaption", "dl", "dt", "dd"];

    /// <summary>Only the structure of an HTML document (headings, paragraphs, lists, tables), with every script, style,
    /// form, frame, link, attribute and event handler removed.</summary>
    internal static string CleanHtml(string html)
    {
        var bodyMatch = Regex.Match(html, "<body[^>]*>(.*)</body>", RegexOptions.Singleline | RegexOptions.IgnoreCase);
        string s = bodyMatch.Success ? bodyMatch.Groups[1].Value : html;
        s = Regex.Replace(s, "<(script|style|noscript|iframe|object|embed|svg|math|template|form|head)\\b.*?</\\1\\s*>", "",
                          RegexOptions.Singleline | RegexOptions.IgnoreCase);
        s = Regex.Replace(s, "<!--.*?-->", "", RegexOptions.Singleline);
        s = Regex.Replace(s, "<img\\b[^>]*?alt\\s*=\\s*([\"'])(.*?)\\1[^>]*>", m => m.Groups[2].Value.Length > 0 ? $"[{m.Groups[2].Value}]" : "",
                          RegexOptions.IgnoreCase);
        s = Regex.Replace(s, "</?([a-zA-Z0-9]+)\\b[^>]*>", m =>
        {
            string tag = m.Groups[1].Value.ToLowerInvariant();
            if (!KeptTags.Contains(tag)) return tag is "div" or "tr" ? " " : "";
            bool closing = m.Value.StartsWith("</");
            return closing ? $"</{tag}>" : tag == "br" ? "<br>" : $"<{tag}>";
        });
        return s.Trim();
    }

    /// <summary>The text of an RTF document, paragraph by paragraph (formatting is left out).</summary>
    internal static string Rtf(string rtf)
    {
        if (!rtf.TrimStart().StartsWith("{\\rtf")) return Text(rtf);
        var b = new StringBuilder();
        int depth = 0, skipDepth = -1;
        for (int i = 0; i < rtf.Length; i++)
        {
            char c = rtf[i];
            if (c == '{') { depth++; continue; }
            if (c == '}') { if (depth == skipDepth) skipDepth = -1; depth--; continue; }
            if (skipDepth >= 0) continue;
            if (c == '\\')
            {
                if (i + 1 < rtf.Length && (rtf[i + 1] is '\\' or '{' or '}')) { b.Append(rtf[++i]); continue; }
                if (i + 1 < rtf.Length && rtf[i + 1] == '*') { skipDepth = depth; i++; continue; }
                if (i + 1 < rtf.Length && rtf[i + 1] == '\'' && i + 3 < rtf.Length)
                {
                    b.Append((char)System.Convert.ToInt32(rtf.Substring(i + 2, 2), 16));
                    i += 3;
                    continue;
                }
                var m = Regex.Match(rtf.Substring(i + 1, Math.Min(40, rtf.Length - i - 1)), "^([a-zA-Z]+)(-?\\d+)? ?");
                if (!m.Success) continue;
                string word = m.Groups[1].Value;
                i += m.Length;
                if (word is "par" or "line") b.Append('\n');
                else if (word == "tab") b.Append('\t');
                else if (word == "u" && m.Groups[2].Success) { b.Append((char)int.Parse(m.Groups[2].Value)); if (i + 1 < rtf.Length && rtf[i + 1] == '?') i++; }
                else if (word is "fonttbl" or "colortbl" or "stylesheet" or "info" or "pict" or "header" or "footer") skipDepth = depth;
                continue;
            }
            if (c is '\r' or '\n') continue;
            b.Append(c);
        }
        return string.Concat(Regex.Split(b.ToString(), "\n").Where(l => l.Trim().Length > 0).Select(l => $"<p>{E(l.Trim())}</p>"));
    }
}
