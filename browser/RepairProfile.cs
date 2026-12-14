using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.Core;

internal static class RepairProfile
{
    private const int MaxBytes = 65536;
    private const int MaxRules = 150;
    internal sealed record Rule(string Id, string Tag, string Type, string Label);
    internal sealed record Profile(int Version, string Page, Rule[] Rules);
    private static readonly JsonSerializerOptions Format = new()
    {
        WriteIndented = true,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        MaxDepth = 6,
    };
    private static readonly HashSet<string> Tags = new(StringComparer.Ordinal)
        { "BUTTON", "A", "INPUT", "SELECT", "TEXTAREA", "SUMMARY", "DIV", "SPAN", "LI" };

    internal static string? PageKey(string address) =>
        Uri.TryCreate(address, UriKind.Absolute, out var uri) && uri.Scheme == "https"
        && string.IsNullOrEmpty(uri.UserInfo) && (uri.AbsolutePath.Length <= 1024)
            ? uri.GetLeftPart(UriPartial.Path) : null;

    private static string ProfileFile(string directory, string page)
    {
        string key = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(Encoding.UTF8.GetBytes(page)));
        return Path.Combine(directory, key + ".json");
    }

    internal static Profile Read(string directory, string page)
    {
        string path = ProfileFile(directory, page);
        return File.Exists(path) ? Import(path, page) : new(1, page, []);
    }

    internal static Profile Import(string path, string page)
    {
        using var stream = File.OpenRead(path);
        if (stream.Length > MaxBytes) throw new InvalidDataException("The profile is too large.");
        var profile = JsonSerializer.Deserialize<Profile>(stream, Format);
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
        var bytes = JsonSerializer.SerializeToUtf8Bytes(profile, Format);
        if (bytes.Length > MaxBytes) throw new InvalidDataException("The profile is too large.");
        string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllBytes(temporary, bytes);
            File.Move(temporary, path, overwrite: true);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }

    internal static Task<string> Apply(CoreWebView2 core, Profile? profile)
    {
        using var stream = typeof(RepairProfile).Assembly.GetManifestResourceStream("KasaBrowser.ApplyRepairProfile.js")
            ?? throw new InvalidOperationException("The repair profile script is missing.");
        using var reader = new StreamReader(stream);
        return core.ExecuteScriptAsync(reader.ReadToEnd().Replace("KASA_PROFILE_DATA", JsonSerializer.Serialize(profile)));
    }
}
