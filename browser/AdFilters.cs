using System.Net.Http;
using System.Text;

/// <summary>
/// Ad blocking the AdGuard way: the public filter lists that AdGuard and uBlock Origin use (AdGuard Base,
/// AdGuard Social media, EasyList), downloaded to this computer and refreshed every few days.
/// Two kinds of rule are used:
///   network rules  "||ads.example.com^"           the request is never made
///   element rules  "example.com##.sponsored-box"   the box is hidden, so a screen reader never reaches it
/// Exceptions ("@@||...", "#@#") are honoured. Script rules (#%#, ##+js) are never run: lists cannot make Kasa
/// Browser run code. Until the lists are downloaded, Kasa's own short list of ad servers is used.
/// </summary>
internal sealed class AdFilters
{
    internal static readonly (string Name, string Url)[] Lists =
    [
        ("adguard-base.txt", "https://filters.adtidy.org/windows/filters/2.txt"),
        ("adguard-social.txt", "https://filters.adtidy.org/windows/filters/4.txt"),
        ("easylist.txt", "https://easylist.to/easylist/easylist.txt"),
    ];
    private static readonly TimeSpan RefreshAfter = TimeSpan.FromDays(4);
    private const int MaxGeneric = 6000;  // a page gets at most this many general hiding rules

    private readonly HashSet<string> blockedHosts = new(StringComparer.OrdinalIgnoreCase);
    private readonly HashSet<string> allowedHosts = new(StringComparer.OrdinalIgnoreCase);
    private readonly List<string> generic = [];
    private readonly Dictionary<string, List<string>> bySite = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, HashSet<string>> unhide = new(StringComparer.OrdinalIgnoreCase);

    internal int NetworkRules => blockedHosts.Count;
    internal int ElementRules => generic.Count + bySite.Values.Sum(l => l.Count);

    /// <summary>Read filter list text (any number of lists, one after another).</summary>
    internal void Load(string text)
    {
        foreach (var raw in text.Split('\n'))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '!' || line[0] == '[') continue;
            if (line.Contains("#%#") || line.Contains("#$#") || line.Contains("##+js") || line.Contains("#?#")
                || line.Contains("#$?#") || line.Contains("#@%#")) continue;  // scripts and styles: never used
            int at = line.IndexOf("#@#", StringComparison.Ordinal);
            if (at >= 0)
            {
                foreach (string site in Sites(line.Substring(0, at)))
                {
                    if (!unhide.TryGetValue(site, out var set)) unhide[site] = set = [];
                    set.Add(line.Substring(at + 3));
                }
                continue;
            }
            at = line.IndexOf("##", StringComparison.Ordinal);
            if (at >= 0)
            {
                string selector = line.Substring(at + 2);
                if (!SafeSelector(selector)) continue;
                var sites = Sites(line.Substring(0, at)).ToList();
                if (sites.Count == 0)
                {
                    if (generic.Count < MaxGeneric) generic.Add(selector);
                }
                else
                    foreach (string site in sites)
                    {
                        if (!bySite.TryGetValue(site, out var list)) bySite[site] = list = [];
                        list.Add(selector);
                    }
                continue;
            }
            bool allow = line.StartsWith("@@", StringComparison.Ordinal);
            string rule = allow ? line.Substring(2) : line;
            if (!rule.StartsWith("||", StringComparison.Ordinal)) continue;
            int end = rule.IndexOfAny(['^', '/', '$', '*'], 2);
            string host = end < 0 ? rule.Substring(2) : rule.Substring(2, end - 2);
            if (end >= 0 && rule[end] != '^' && rule[end] != '$') continue;  // a path or wildcard: not a whole host
            if (end >= 0 && rule[end] == '^' && end + 1 < rule.Length && rule[end + 1] != '$') continue;
            if (end >= 0 && rule.IndexOf('$', end) is int opt and >= 0 && !PlainOptions(rule.Substring(opt + 1))) continue;
            if (host.Length < 4 || !host.Contains('.') || host.Any(c => !(char.IsLetterOrDigit(c) || c is '.' or '-')))
                continue;
            (allow ? allowedHosts : blockedHosts).Add(host);
        }
    }

    /// <summary>Kasa's own short list, used until the full lists are on this computer.</summary>
    internal void LoadBuiltIn()
    {
        foreach (string host in SiteSafety.AdHosts) blockedHosts.Add(host);
    }

    internal bool Blocks(string host)
    {
        if (string.IsNullOrEmpty(host)) return false;
        for (string h = host; ; )
        {
            if (allowedHosts.Contains(h)) return false;
            if (blockedHosts.Contains(h)) return true;
            int dot = h.IndexOf('.');
            if (dot < 0 || dot == h.Length - 1) return false;
            h = h.Substring(dot + 1);
        }
    }

    /// <summary>The CSS that hides the ad boxes on a page of this site.</summary>
    internal string HidingCss(string host)
    {
        var selectors = new List<string>(generic);
        var skip = new HashSet<string>();
        for (string h = host; h.Length > 0; )
        {
            if (bySite.TryGetValue(h, out var list)) selectors.AddRange(list);
            if (unhide.TryGetValue(h, out var set)) skip.UnionWith(set);
            int dot = h.IndexOf('.');
            if (dot < 0) break;
            h = h.Substring(dot + 1);
        }
        var sb = new StringBuilder();
        var kept = selectors.Where(s => !skip.Contains(s)).Distinct().ToList();
        // In groups, so one rule a browser does not understand only cancels its own group.
        for (int i = 0; i < kept.Count; i += 200)
            sb.Append(string.Join(",", kept.Skip(i).Take(200))).Append("{display:none!important}\n");
        return sb.ToString();
    }

    /// <summary>Load the lists kept on this computer, and download fresh ones when they are old or missing.</summary>
    internal static async Task<AdFilters> LoadAsync(string folder, HttpClient http, CancellationToken cancel)
    {
        Directory.CreateDirectory(folder);
        var filters = new AdFilters();
        bool any = false;
        foreach (var (name, url) in Lists)
        {
            string path = Path.Combine(folder, name);
            bool fresh = File.Exists(path) && DateTime.UtcNow - File.GetLastWriteTimeUtc(path) < RefreshAfter;
            if (!fresh)
            {
                try
                {
                    using var response = await http.GetAsync(url, cancel).ConfigureAwait(false);
                    string text = response.IsSuccessStatusCode ? await response.Content.ReadAsStringAsync().ConfigureAwait(false) : "";
                    if (text.Length > 1000 && text.Contains("||"))  // a real filter list, not an error page
                    {
                        File.WriteAllText(path + ".part", text);
                        Compat.MoveOverwrite(path + ".part", path);
                    }
                }
                catch (Exception) when (!cancel.IsCancellationRequested) { }  // offline: keep the old copy
            }
            if (File.Exists(path))
            {
                filters.Load(File.ReadAllText(path));
                any = true;
            }
        }
        if (!any) filters.LoadBuiltIn();
        return filters;
    }

    private static IEnumerable<string> Sites(string list) =>
        list.Split(',').Select(s => s.Trim()).Where(s => s.Length > 0 && s[0] != '~' && !s.Contains('*'));

    // Hiding rules only ever become CSS; braces, quotes-breaking or HTML would let a list change more than
    // the boxes it names.
    private static bool SafeSelector(string s) =>
        s.Length is > 0 and < 400 && s.IndexOfAny(['{', '}', '<', '>', '\\']) < 0 && !s.Contains(":style(")
        && !s.Contains(":remove(") && !s.Contains(":-abp-") && !s.Contains(":has-text(") && !s.Contains(":xpath(")
        && !s.Contains(":matches-") && !s.Contains(":upward(") && !s.Contains(":contains(");

    private static bool PlainOptions(string options) =>
        options.Split(',').All(o => o is "third-party" or "3p" or "important" or "~third-party" or "script" or "image"
            or "subdocument" or "xmlhttprequest" or "media" or "popup" or "document" or "all");
}
