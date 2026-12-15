using System.Globalization;
using System.Net;

/// <summary>
/// Kasa's own checks before a page opens, on top of Edge's SmartScreen. A blind person cannot see a padlock, a
/// strange address or a copied logo, so Kasa says plainly when a page looks like a trick: a bank or mobile money
/// name on a site that is not theirs, a login on a bare IP address, a disguised international name, or a password
/// page without HTTPS. Only warnings: you can always go on.
/// </summary>
internal static class SiteSafety
{
    /// <summary>Brands people are tricked with, and the only domains that are really theirs.</summary>
    internal static readonly (string Brand, string[] Domains)[] Brands =
    [
        ("mtn", ["mtn.com", "mtn.com.gh", "mtnonline.com", "mtn.co.za", "mtn.ng", "mtnmomo.com"]),
        ("momo", ["mtn.com.gh", "mtnmomo.com", "mtn.com"]),
        ("telecel", ["telecel.com.gh", "telecelgroup.com"]),
        ("vodafone", ["vodafone.com", "vodafone.com.gh", "vodafone.co.uk"]),
        ("airteltigo", ["airteltigo.com.gh"]),
        ("ecobank", ["ecobank.com"]),
        ("stanbic", ["stanbicbank.com.gh", "stanbic.com", "standardbank.com"]),
        ("absa", ["absa.com.gh", "absa.co.za", "absa.africa"]),
        ("gcb", ["gcbbank.com.gh"]),
        ("calbank", ["calbank.net"]),
        ("zenith", ["zenithbank.com.gh", "zenithbank.com"]),
        ("ghanapay", ["ghanapay.com.gh"]),
        ("paypal", ["paypal.com", "paypal.me"]),
        ("paystack", ["paystack.com", "paystack.co"]),
        ("flutterwave", ["flutterwave.com"]),
        ("google", ["google.com", "google.com.gh", "googleusercontent.com", "gstatic.com", "youtube.com", "gmail.com"]),
        ("gmail", ["gmail.com", "google.com"]),
        ("microsoft", ["microsoft.com", "live.com", "microsoftonline.com", "office.com", "outlook.com", "windows.com"]),
        ("outlook", ["outlook.com", "live.com", "office.com", "microsoft.com"]),
        ("facebook", ["facebook.com", "fb.com", "messenger.com", "meta.com"]),
        ("whatsapp", ["whatsapp.com", "whatsapp.net", "wa.me"]),
        ("instagram", ["instagram.com"]),
        ("apple", ["apple.com", "icloud.com"]),
        ("amazon", ["amazon.com", "amazon.co.uk"]),
        ("netflix", ["netflix.com"]),
        ("binance", ["binance.com"]),
        ("gra", ["gra.gov.gh"]),
        ("ssnit", ["ssnit.org.gh"]),
    ];

    internal enum Risk { None, Lookalike, IpLogin, Disguised, InsecurePassword }

    /// <summary>The site's registrable domain, roughly: the last two labels, or three for second-level suffixes
    /// like .com.gh, .co.uk, .gov.gh.</summary>
    internal static string Registrable(string host)
    {
        var labels = host.TrimEnd('.').ToLowerInvariant().Split('.');
        if (labels.Length <= 2) return string.Join(".", labels);
        string second = labels[labels.Length - 2];
        bool twoPart = second is "com" or "co" or "gov" or "org" or "edu" or "net" or "ac" or "mil";
        int take = twoPart && labels[labels.Length - 1].Length == 2 ? 3 : 2;
        return string.Join(".", labels.Skip(labels.Length - take));
    }

    /// <summary>What looks wrong about an address before it opens, and the words to say. Risk.None when nothing.</summary>
    internal static (Risk Risk, string Warning) Check(string address, bool hasPassword = false)
    {
        if (!Uri.TryCreate(address, UriKind.Absolute, out var uri) || uri.Scheme is not ("http" or "https"))
            return (Risk.None, "");
        string host = uri.Host.ToLowerInvariant();
        if (host.EndsWith(".invalid") || host == "localhost") return (Risk.None, "");
        if (host.Split('.').Any(l => l.StartsWith("xn--")))
            return (Risk.Disguised, $"This address uses international letters that can imitate another site: {Unicode(host)}. "
                                    + "Check the address before you sign in or pay.");
        bool ip = IPAddress.TryParse(host.Trim('[', ']'), out _);
        string words = (host + " " + uri.AbsolutePath).ToLowerInvariant();
        bool loginWords = new[] { "login", "signin", "sign-in", "verify", "account", "secure", "update", "wallet", "bank",
                                  "password", "otp", "momo", "pin" }.Any(words.Contains);
        if (ip && loginWords)
            return (Risk.IpLogin, $"This sign-in page is on a bare number address, {host}, not a named website. Real banks and "
                                  + "services never ask you to sign in like this.");
        string site = Registrable(host);
        foreach (var (brand, domains) in Brands)
        {
            if (!Mentions(host, brand)) continue;
            if (domains.Any(d => site == d || host == d || host.EndsWith("." + d))) return (Risk.None, "");
            return (Risk.Lookalike, $"This site, {site}, uses the name {Title(brand)} but does not belong to {Title(brand)}. "
                                    + "It may be a trick to take your password, PIN or money.");
        }
        if (uri.Scheme == "http" && hasPassword)
            return (Risk.InsecurePassword, "This page asks for a password without a secure connection. Anyone on the "
                                           + "network could read what you type.");
        return (Risk.None, "");
    }

    private static readonly HashSet<string> Bait = new(StringComparer.Ordinal)
    {
        "login", "signin", "verify", "secure", "account", "update", "online", "bank", "pay", "momo", "support", "help",
        "service", "wallet", "gh", "app", "auth", "mobile", "money", "portal", "id", "web",
    };

    /// <summary>Whether a host names a brand: as a whole word ("mtn-verify.xyz"), joined to a bait word
    /// ("mtnmomo.top", "secureabsa.net"), or, for names of seven letters or more, anywhere ("microsoftsupport.help").
    /// So "gramophone.com" is not the GRA and "absalom.org" is not Absa.</summary>
    internal static bool Mentions(string host, string brand)
    {
        foreach (string token in host.ToLowerInvariant().Split('.', '-', '_'))
        {
            if (token == brand) return true;
            if (brand.Length >= 7 && token.Contains(brand)) return true;
            if (token.Length > brand.Length && token.StartsWith(brand, StringComparison.Ordinal)
                && Bait.Contains(token.Substring(brand.Length))) return true;
            if (token.Length > brand.Length && token.EndsWith(brand, StringComparison.Ordinal)
                && Bait.Contains(token.Substring(0, token.Length - brand.Length))) return true;
        }
        return false;
    }

    private static string Title(string brand) => brand switch
    {
        "mtn" => "MTN", "momo" => "MTN Mobile Money", "gcb" => "GCB Bank", "gra" => "the Ghana Revenue Authority",
        "ssnit" => "SSNIT", "absa" => "Absa",
        _ => CultureInfo.InvariantCulture.TextInfo.ToTitleCase(brand),
    };

    private static string Unicode(string host)
    {
        try { return new IdnMapping().GetUnicode(host); } catch (ArgumentException) { return host; }
    }

    /// <summary>Program and script files: saving one needs a yes, so a page cannot drop one unnoticed.</summary>
    internal static readonly HashSet<string> ProgramFiles = new(StringComparer.OrdinalIgnoreCase)
    {
        ".exe", ".msi", ".msix", ".appx", ".bat", ".cmd", ".com", ".scr", ".pif", ".ps1", ".vbs", ".vbe", ".js", ".jse",
        ".wsf", ".wsh", ".hta", ".jar", ".lnk", ".reg", ".cpl", ".dll", ".iso", ".img", ".vhd",
    };

    /// <summary>Ad and tracking servers refused before they load (a page's own content is never blocked).</summary>
    internal static readonly string[] AdHosts =
    [
        "doubleclick.net", "googlesyndication.com", "googleadservices.com", "amazon-adsystem.com", "adnxs.com",
        "rubiconproject.com", "pubmatic.com", "openx.net", "criteo.com", "criteo.net", "taboola.com", "outbrain.com",
        "adsrvr.org", "casalemedia.com", "smartadserver.com", "advertising.com", "adform.net", "bidswitch.net",
        "media.net", "moatads.com", "scorecardresearch.com", "quantserve.com", "3lift.com", "sharethrough.com",
        "yieldmo.com", "teads.tv", "zemanta.com", "revcontent.com", "mgid.com", "propellerads.com", "popads.net",
        "popcash.net", "adcash.com", "exoclick.com", "juicyads.com", "trafficjunky.net", "hotjar.com", "adroll.com",
        "lijit.com", "sovrn.com", "indexww.com", "33across.com", "gumgum.com", "undertone.com", "spotxchange.com",
        "springserve.com", "onetag-sys.com", "amxrtb.com", "contextweb.com", "yieldlab.net",
    ];

    internal static bool IsAdHost(string host) =>
        AdHosts.Any(d => host.Equals(d, StringComparison.OrdinalIgnoreCase) || host.EndsWith("." + d, StringComparison.OrdinalIgnoreCase));
}
