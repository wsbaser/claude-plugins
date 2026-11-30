using System.Reflection;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ContractSchema;

/// <summary>A route attribute found on a request DTO.</summary>
internal sealed record ReflectedRoute(Type Dto, string Method, string Template);

/// <summary>
/// Reads route attributes (any attribute type named *RouteAttribute), splits a DTO's properties into
/// path params, query params and body, and applies a --routes overlay.
/// </summary>
internal static partial class RouteReader
{
    private static readonly HashSet<string> BodilessMethods = ["GET", "DELETE"];

    public static List<ReflectedRoute> Find(Assembly assembly)
    {
        var routes = new List<ReflectedRoute>();
        foreach (var type in assembly.GetExportedTypes())
        {
            foreach (var attribute in type.GetCustomAttributesData().Where(a => a.AttributeType.Name.EndsWith("RouteAttribute", StringComparison.Ordinal)))
            {
                if (Read(attribute) is { } read)
                {
                    routes.Add(new ReflectedRoute(type, read.Method, read.Template));
                }
            }
        }
        return routes;
    }

    public static JsonObject Build(ReflectedRoute route, TypeReader types)
    {
        var templateParams = TemplateParameters(route.Template);
        var parameters = new JsonObject();
        var query = new JsonObject();
        var bodyless = BodilessMethods.Contains(route.Method);
        var matched = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var field in types.FieldsOf(route.Dto))
        {
            var templateName = templateParams.FirstOrDefault(p => string.Equals(p.Name, field.JsonName, StringComparison.OrdinalIgnoreCase));
            var fromQuery = TypeReader.Attribute(field.Property, "FromQueryAttribute");
            if (templateName is not null)
            {
                parameters[templateName.Name] = field.Spec;
                matched.Add(templateName.Name);
            }
            else if (fromQuery is not null || bodyless)
            {
                query[QueryName(fromQuery) ?? field.JsonName] = field.Spec;
            }
        }
        foreach (var unmatched in templateParams.Where(p => !matched.Contains(p.Name)))
        {
            parameters[unmatched.Name] = new JsonObject { ["type"] = unmatched.IsInteger ? "integer" : "string" };
        }
        var node = new JsonObject
        {
            ["method"] = route.Method,
            ["path"] = route.Template,
            ["params"] = parameters,
            ["query"] = query,
            ["body"] = bodyless ? null : types.KeyOf(route.Dto),
        };
        if (!bodyless)
        {
            var notInBody = new JsonArray();
            foreach (var name in parameters.Select(p => p.Key).Concat(query.Select(q => q.Key)))
            {
                notInBody.Add(name);
            }
            node["notInBody"] = notInBody;
        }
        return node;
    }

    /// <summary>Overlay entries replace reflected routes with the same method and path, or are added.</summary>
    public static void ApplyOverlay(List<JsonObject> routes, string overlayPath, IReadOnlySet<string> typeKeys)
    {
        JsonNode? overlay;
        try
        {
            overlay = JsonNode.Parse(File.ReadAllText(overlayPath));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException)
        {
            throw new EmitterException($"cannot read routes overlay {overlayPath}: {error.Message}");
        }
        if (overlay is not JsonArray entries)
        {
            throw new EmitterException($"routes overlay {overlayPath} must be a JSON list of routes");
        }
        foreach (var (entry, index) in entries.Select((e, i) => (e, i)))
        {
            var route = Validate(entry, index, overlayPath, typeKeys);
            routes.RemoveAll(r => Key(r) == Key(route));
            routes.Add(route);
        }
    }

    public static (string Path, string Method) Key(JsonObject route) =>
        (route["path"]!.GetValue<string>(), route["method"]!.GetValue<string>());

    private static JsonObject Validate(JsonNode? entry, int index, string overlayPath, IReadOnlySet<string> typeKeys)
    {
        string Where() => $"routes overlay {overlayPath} entry {index}";
        if (entry is not JsonObject route
            || route["method"] is not JsonValue method || method.GetValueKind() != JsonValueKind.String
            || route["path"] is not JsonValue path || path.GetValueKind() != JsonValueKind.String
            || route["params"] is not JsonObject
            || route["query"] is not JsonObject
            || !route.ContainsKey("body"))
        {
            throw new EmitterException($"{Where()} needs string method and path, object params and query, and body");
        }
        switch (route["body"])
        {
            case null:
                break;
            case JsonValue body when body.GetValueKind() == JsonValueKind.String:
                if (!typeKeys.Contains(body.GetValue<string>()))
                {
                    throw new EmitterException($"{Where()} body names unknown type {body.GetValue<string>()}");
                }
                break;
            default:
                throw new EmitterException($"{Where()} body must be a type key or null");
        }
        var clone = (JsonObject)route.DeepClone();
        clone["method"] = method.GetValue<string>().ToUpperInvariant(); // "post" matches like the reflected "POST"
        return clone;
    }

    private static (string Method, string Template)? Read(CustomAttributeData attribute)
    {
        var args = attribute.ConstructorArguments.Select(a => a.Value).ToList();
        if (args is [string method, string template])
        {
            return (method.ToUpperInvariant(), template);
        }
        if (args is [string only])
        {
            var named = attribute.NamedArguments.FirstOrDefault(a => a.MemberName == "Method").TypedValue.Value as string;
            return (named?.ToUpperInvariant() ?? "*", only);
        }
        return null;
    }

    private static string? QueryName(CustomAttributeData? fromQuery) =>
        fromQuery?.NamedArguments.FirstOrDefault(a => a.MemberName == "Name").TypedValue.Value as string;

    private sealed record TemplateParameter(string Name, bool IsInteger);

    private static List<TemplateParameter> TemplateParameters(string template) =>
        TemplateParameterPattern().Matches(template)
            .Select(m => new TemplateParameter(
                m.Groups["name"].Value,
                m.Groups["constraint"].Value is "int" or "long"))
            .ToList();

    [GeneratedRegex(@"\{\**(?<name>[^{}:=?]+)(?::(?<constraint>[^{}:=?]+))?[^{}]*\}")]
    private static partial Regex TemplateParameterPattern();
}
