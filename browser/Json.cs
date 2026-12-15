using System.Globalization;
using System.Text;

/// <summary>Malformed or unexpected JSON. Named like System.Text.Json's exception so callers read the same.</summary>
internal sealed class JsonException(string message) : Exception(message);

/// <summary>A small, strict JSON reader and writer, so Kasa Browser needs no extra libraries on .NET Framework.
/// Objects become <see cref="JsonObject"/> (property order kept, duplicate names rejected), arrays become
/// <see cref="List{T}"/>, numbers become <see cref="double"/>, plus string, bool and null.</summary>
internal static class Json
{
    internal sealed class JsonObject : List<KeyValuePair<string, object?>>
    {
        internal bool Has(string name) => this.Any(pair => pair.Key == name);
        internal object? this[string name] => this.FirstOrDefault(pair => pair.Key == name).Value;
    }

    internal static object? Parse(string text, int maxDepth = 64)
    {
        var reader = new Reader(text, maxDepth);
        reader.SkipSpace();
        object? value = reader.Value(0);
        reader.SkipSpace();
        if (!reader.AtEnd) throw new JsonException("Unexpected text after the JSON value.");
        return value;
    }

    // Typed helpers. Missing or null values give the fallback; a value of the wrong type is an error.
    internal static string Str(object? value, string fallback = "") => value switch
    {
        null => fallback,
        string text => text,
        _ => throw new JsonException("Expected a string."),
    };

    internal static string? StrOrNull(object? value) => value switch
    {
        null => null,
        string text => text,
        _ => throw new JsonException("Expected a string."),
    };

    internal static bool Bool(object? value) => value switch
    {
        null => false,
        bool flag => flag,
        _ => throw new JsonException("Expected true or false."),
    };

    internal static int Int(object? value)
    {
        if (value is null) return 0;
        if (value is double number && number == Math.Floor(number) && number >= int.MinValue && number <= int.MaxValue)
            return (int)number;
        throw new JsonException("Expected a whole number.");
    }

    internal static List<object?>? Array(object? value) => value switch
    {
        null => null,
        List<object?> list => list,
        _ => throw new JsonException("Expected an array."),
    };

    internal static JsonObject? Object(object? value) => value switch
    {
        null => null,
        JsonObject obj => obj,
        _ => throw new JsonException("Expected an object."),
    };

    internal static string[] Strings(object? value) =>
        Array(value)?.Select(item => Str(item)).ToArray() ?? [];

    /// <summary>Rejects properties other than the expected ones, like UnmappedMemberHandling.Disallow.</summary>
    internal static void OnlyProperties(JsonObject obj, params string[] allowed)
    {
        foreach (var pair in obj)
            if (System.Array.IndexOf(allowed, pair.Key) < 0)
                throw new JsonException($"Unexpected property '{pair.Key}'.");
    }

    // ---------------------------------------------------------------- writing

    /// <summary>Writes a JSON string. Like System.Text.Json's default encoder, it escapes HTML-sensitive
    /// characters and everything outside ASCII, so the result is safe to place inside a script.</summary>
    internal static string Quote(string? value)
    {
        if (value is null) return "null";
        var text = new StringBuilder(value.Length + 2);
        text.Append('"');
        foreach (char c in value)
        {
            switch (c)
            {
                case '"': text.Append("\\\""); break;
                case '\\': text.Append("\\\\"); break;
                case '\n': text.Append("\\n"); break;
                case '\r': text.Append("\\r"); break;
                case '\t': text.Append("\\t"); break;
                case '\b': text.Append("\\b"); break;
                case '\f': text.Append("\\f"); break;
                default:
                    if (c < 0x20 || c > 0x7E || c is '<' or '>' or '&' or '\'' or '+' or '`')
                        text.Append("\\u").Append(((int)c).ToString("X4", CultureInfo.InvariantCulture));
                    else text.Append(c);
                    break;
            }
        }
        return text.Append('"').ToString();
    }

    /// <summary>Writes string, bool, int, double, null, arrays/lists and <see cref="JsonObject"/> values.</summary>
    internal static string Write(object? value, bool indented = false)
    {
        var text = new StringBuilder();
        WriteValue(text, value, indented, 0);
        return text.ToString();
    }

    internal static JsonObject Obj(params (string Name, object? Value)[] properties)
    {
        var obj = new JsonObject();
        foreach (var (name, value) in properties) obj.Add(new(name, value));
        return obj;
    }

    private static void WriteValue(StringBuilder text, object? value, bool indented, int depth)
    {
        switch (value)
        {
            case null: text.Append("null"); break;
            case string s: text.Append(Quote(s)); break;
            case bool b: text.Append(b ? "true" : "false"); break;
            case int i: text.Append(i.ToString(CultureInfo.InvariantCulture)); break;
            case double d: text.Append(d.ToString("R", CultureInfo.InvariantCulture)); break;
            case JsonObject obj:
                text.Append('{');
                for (int index = 0; index < obj.Count; index++)
                {
                    if (index > 0) text.Append(',');
                    NewLine(text, indented, depth + 1);
                    text.Append(Quote(obj[index].Key)).Append(indented ? ": " : ":");
                    WriteValue(text, obj[index].Value, indented, depth + 1);
                }
                if (obj.Count > 0) NewLine(text, indented, depth);
                text.Append('}');
                break;
            case System.Collections.IEnumerable list:
                text.Append('[');
                int count = 0;
                foreach (object? item in list)
                {
                    if (count++ > 0) text.Append(',');
                    NewLine(text, indented, depth + 1);
                    WriteValue(text, item, indented, depth + 1);
                }
                if (count > 0) NewLine(text, indented, depth);
                text.Append(']');
                break;
            default: throw new JsonException("This value cannot be written as JSON.");
        }
    }

    private static void NewLine(StringBuilder text, bool indented, int depth)
    {
        if (indented) text.Append('\n').Append(' ', depth * 2);
    }

    // ---------------------------------------------------------------- reading

    private sealed class Reader(string text, int maxDepth)
    {
        private int position;
        internal bool AtEnd => position >= text.Length;

        internal void SkipSpace()
        {
            while (position < text.Length && text[position] is ' ' or '\t' or '\n' or '\r') position++;
        }

        private char Next() => position < text.Length ? text[position] : throw new JsonException("The JSON ended early.");

        internal object? Value(int depth)
        {
            if (depth > maxDepth) throw new JsonException("The JSON is nested too deeply.");
            char c = Next();
            switch (c)
            {
                case '{': return ReadObject(depth + 1);
                case '[': return ReadArray(depth + 1);
                case '"': return ReadString();
                case 't': Literal("true"); return true;
                case 'f': Literal("false"); return false;
                case 'n': Literal("null"); return null;
                default:
                    if (c == '-' || (c >= '0' && c <= '9')) return ReadNumber();
                    throw new JsonException("Unexpected character in JSON.");
            }
        }

        private void Literal(string word)
        {
            if (string.CompareOrdinal(text, position, word, 0, word.Length) != 0)
                throw new JsonException("Unexpected word in JSON.");
            position += word.Length;
        }

        private JsonObject ReadObject(int depth)
        {
            var result = new JsonObject();
            var names = new HashSet<string>(StringComparer.Ordinal);
            position++;
            SkipSpace();
            if (Next() == '}') { position++; return result; }
            while (true)
            {
                SkipSpace();
                if (Next() != '"') throw new JsonException("Expected a property name.");
                string name = ReadString();
                if (!names.Add(name)) throw new JsonException($"Property '{name}' appears twice.");
                SkipSpace();
                if (Next() != ':') throw new JsonException("Expected ':' in JSON.");
                position++;
                SkipSpace();
                result.Add(new(name, Value(depth)));
                SkipSpace();
                char c = Next();
                position++;
                if (c == '}') return result;
                if (c != ',') throw new JsonException("Expected ',' or '}' in JSON.");
            }
        }

        private List<object?> ReadArray(int depth)
        {
            var result = new List<object?>();
            position++;
            SkipSpace();
            if (Next() == ']') { position++; return result; }
            while (true)
            {
                SkipSpace();
                result.Add(Value(depth));
                SkipSpace();
                char c = Next();
                position++;
                if (c == ']') return result;
                if (c != ',') throw new JsonException("Expected ',' or ']' in JSON.");
            }
        }

        private string ReadString()
        {
            position++;
            var result = new StringBuilder();
            while (true)
            {
                char c = Next();
                position++;
                if (c == '"') return result.ToString();
                if (c < 0x20) throw new JsonException("Control character inside a JSON string.");
                if (c != '\\') { result.Append(c); continue; }
                char escape = Next();
                position++;
                switch (escape)
                {
                    case '"': result.Append('"'); break;
                    case '\\': result.Append('\\'); break;
                    case '/': result.Append('/'); break;
                    case 'b': result.Append('\b'); break;
                    case 'f': result.Append('\f'); break;
                    case 'n': result.Append('\n'); break;
                    case 'r': result.Append('\r'); break;
                    case 't': result.Append('\t'); break;
                    case 'u':
                        if (position + 4 > text.Length || !int.TryParse(text.Substring(position, 4), NumberStyles.AllowHexSpecifier,
                                CultureInfo.InvariantCulture, out int code))
                            throw new JsonException("Bad \\u escape in JSON.");
                        result.Append((char)code);
                        position += 4;
                        break;
                    default: throw new JsonException("Bad escape in JSON.");
                }
            }
        }

        private double ReadNumber()
        {
            int start = position;
            if (text[position] == '-') position++;
            while (position < text.Length && (char.IsDigit(text[position]) || text[position] is '.' or 'e' or 'E' or '+' or '-'))
                position++;
            if (!double.TryParse(text.Substring(start, position - start), NumberStyles.Float,
                                 CultureInfo.InvariantCulture, out double value))
                throw new JsonException("Bad number in JSON.");
            return value;
        }
    }
}
