using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.Core;

internal static class RepairProfile
{
    private const int MaxBytes = 65536;
    private const int MaxRules = 150;
    internal sealed record Rule(string Id, string Tag, string Type, string Label);
    internal sealed record Profile(int Version, string Page, Rule[] Rules);
    private static readonly HashSet<string> Tags = new(StringComparer.Ordinal)
        { "BUTTON", "A", "INPUT", "SELECT", "TEXTAREA", "SUMMARY", "DIV", "SPAN", "LI" };

    internal static string? PageKey(string address) =>
        Uri.TryCreate(address, UriKind.Absolute, out var uri) && uri.Scheme == "https"
        && string.IsNullOrEmpty(uri.UserInfo) && (uri.AbsolutePath.Length <= 1024)
            ? uri.GetLeftPart(UriPartial.Path) : null;

    private static string ProfileFile(string directory, string page)
    {
        string key = Compat.Sha256Hex(Encoding.UTF8.GetBytes(page));
        return Path.Combine(directory, key + ".json");
    }

    internal static Profile Read(string directory, string page)
    {
        string path = ProfileFile(directory, page);
        return File.Exists(path) ? Import(path, page) : new(1, page, []);
    }

    internal static Profile Import(string path, string page)
    {
        if (new FileInfo(path).Length > MaxBytes) throw new InvalidDataException("The profile is too large.");
        var profile = FromJson(File.ReadAllText(path, Encoding.UTF8));
        if (profile is not { Version: 1, Rules: not null } || page != PageKey(page)
            || profile.Page != page || profile.Rules.Length > MaxRules
            || profile.Rules.Any(rule => !Valid(rule))
            || profile.Rules.Select(rule => rule.Id).Distinct(StringComparer.Ordinal).Count() != profile.Rules.Length)
            throw new InvalidDataException("This is not a valid label profile for the current page.");
        return profile;
    }

    private static bool Valid(Rule? rule) =>
        rule is { Id: not null, Tag: not null, Type: not null, Label: not null }
        && Regex.IsMatch(rule.Id, @"\A[A-Za-z_][A-Za-z0-9_.:-]{0,99}\z")
        && Tags.Contains(rule.Tag) && Regex.IsMatch(rule.Type, @"\A[a-z-]{0,20}\z")
        && rule.Type is not ("password" or "hidden")
        && rule.Label.Length is > 0 and <= 120 && !string.IsNullOrWhiteSpace(rule.Label)
        && !rule.Label.Any(char.IsControl);

    // Strict reading: unknown properties, wrong types or deep nesting are refused (JsonException).
    private static Profile? FromJson(string text)
    {
        var root = Json.Object(Json.Parse(text.TrimStart('\uFEFF'), maxDepth: 6));
        if (root is null) return null;
        Json.OnlyProperties(root, "Version", "Page", "Rules");
        var rules = Json.Array(root["Rules"])?.Select(item =>
        {
            var rule = Json.Object(item) ?? throw new JsonException("A label rule is empty.");
            Json.OnlyProperties(rule, "Id", "Tag", "Type", "Label");
            return new Rule(Json.StrOrNull(rule["Id"])!, Json.StrOrNull(rule["Tag"])!,
                            Json.StrOrNull(rule["Type"])!, Json.StrOrNull(rule["Label"])!);
        }).ToArray();
        return new Profile(Json.Int(root["Version"]), Json.StrOrNull(root["Page"])!, rules!);
    }

    private static Json.JsonObject? ToJson(Profile? profile) => profile is null ? null : Json.Obj(
        ("Version", profile.Version), ("Page", profile.Page),
        ("Rules", profile.Rules.Select(rule => Json.Obj(
            ("Id", rule.Id), ("Tag", rule.Tag), ("Type", rule.Type), ("Label", rule.Label))).ToList()));

    internal static Profile Change(Profile profile, Rule rule)
    {
        var rules = profile.Rules.Where(existing => existing.Id != rule.Id).ToList();
        if (rule.Label.Length != 0)
        {
            if (rules.Count >= MaxRules || !Valid(rule))
                throw new InvalidDataException("Kasa could not save this control label.");
            rules.Add(rule);
        }
        return profile with { Rules = rules.ToArray() };
    }

    internal static void Save(string directory, Profile profile)
    {
        Directory.CreateDirectory(directory);
        Export(ProfileFile(directory, profile.Page), profile);
    }

    internal static void Export(string path, Profile profile)
    {
        var bytes = new UTF8Encoding(false).GetBytes(Json.Write(ToJson(profile), indented: true));
        if (bytes.Length > MaxBytes) throw new InvalidDataException("The profile is too large.");
        string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllBytes(temporary, bytes);
            Compat.MoveOverwrite(temporary, path);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }

    internal static Task<string> Apply(CoreWebView2 core, Profile? profile)
    {
        using var stream = typeof(RepairProfile).Assembly.GetManifestResourceStream("KasaBrowser.ApplyRepairProfile.js")
            ?? throw new InvalidOperationException("The repair profile script is missing.");
        using var reader = new StreamReader(stream);
        return core.ExecuteScriptAsync(reader.ReadToEnd().Replace("KASA_PROFILE_DATA", Json.Write(ToJson(profile))));
    }
}
