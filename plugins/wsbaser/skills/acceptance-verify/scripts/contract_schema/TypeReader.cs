using System.Reflection;
using System.Text.Json.Nodes;

namespace ContractSchema;

/// <summary>A public property as it appears in JSON: its name and its field spec.</summary>
internal sealed record Field(PropertyInfo Property, string JsonName, JsonObject Spec);

/// <summary>
/// Reads DTO types and enums: which types are emitted, their keys, fields, required flags,
/// nullability and enum encodings. Attributes are matched by type name only.
/// </summary>
internal sealed class TypeReader
{
    private readonly Assembly _assembly;
    private readonly IReadOnlyDictionary<Type, HashSet<string>> _validatorRequired;
    private readonly NullabilityInfoContext _nullability = new();
    private readonly HashSet<Type> _types = [];
    private readonly HashSet<Type> _enums = [];
    private Dictionary<Type, string> _typeKeys = [];
    private Dictionary<Type, string> _enumKeys = [];

    public TypeReader(Assembly assembly, IReadOnlyDictionary<Type, HashSet<string>> validatorRequired)
    {
        _assembly = assembly;
        _validatorRequired = validatorRequired;
    }

    public int TypeCount => _types.Count;

    public int EnumCount => _enums.Count;

    /// <summary>Emits the roots and every type and enum they reference, transitively.</summary>
    public void Discover(IEnumerable<Type> roots)
    {
        var pending = new Queue<Type>(roots);
        while (pending.TryDequeue(out var type))
        {
            if (!_types.Add(type))
            {
                continue;
            }
            foreach (var property in PublicProperties(type).Where(p => !IsIgnored(p)))
            {
                foreach (var referenced in Referenced(property.PropertyType))
                {
                    if (referenced.IsEnum)
                    {
                        _enums.Add(referenced);
                    }
                    else
                    {
                        pending.Enqueue(referenced);
                    }
                }
            }
        }
        _typeKeys = Keys(_types);
        _enumKeys = Keys(_enums);
    }

    public string KeyOf(Type type) => _typeKeys[type];

    public IEnumerable<string> TypeKeys => _typeKeys.Values;

    /// <summary>The JSON fields of an emitted type, in declaration order.</summary>
    public IReadOnlyList<Field> FieldsOf(Type type)
    {
        _validatorRequired.TryGetValue(type, out var ruled);
        var fields = new List<Field>();
        foreach (var property in PublicProperties(type))
        {
            if (IsIgnored(property))
            {
                continue;
            }
            var spec = Spec(
                property.PropertyType,
                _nullability.Create(property),
                required: IsRequired(property) || (ruled?.Contains(property.Name) ?? false),
                stringEnum: IsStringEnumConverter(property));
            fields.Add(new Field(property, JsonName(property), spec));
        }
        return fields;
    }

    public JsonObject TypesNode()
    {
        var node = new JsonObject();
        foreach (var (type, key) in _typeKeys.OrderBy(pair => pair.Value, StringComparer.Ordinal))
        {
            var fields = new JsonObject();
            foreach (var field in FieldsOf(type))
            {
                fields[field.JsonName] = field.Spec;
            }
            node[key] = new JsonObject { ["fields"] = fields };
        }
        return node;
    }

    public JsonObject EnumsNode()
    {
        var node = new JsonObject();
        foreach (var (type, key) in _enumKeys.OrderBy(pair => pair.Value, StringComparer.Ordinal))
        {
            var values = new JsonObject();
            foreach (var member in type.GetFields(BindingFlags.Public | BindingFlags.Static).OrderBy(f => f.MetadataToken))
            {
                values[member.Name] = member.GetRawConstantValue() is ulong big
                    ? JsonValue.Create(big)
                    : JsonValue.Create(Convert.ToInt64(member.GetRawConstantValue()));
            }
            var entry = new JsonObject
            {
                ["encoding"] = IsStringEnumConverter(type) ? "string" : "number",
                ["values"] = values,
            };
            if (HasAttribute(type, "FlagsAttribute"))
            {
                entry["flags"] = true;
            }
            node[key] = entry;
        }
        return node;
    }

    public static string JsonName(PropertyInfo property)
    {
        var renamed = Attribute(property, "JsonPropertyNameAttribute");
        if (renamed is { ConstructorArguments: [{ Value: string name }] })
        {
            return name;
        }
        return char.ToLowerInvariant(property.Name[0]) + property.Name[1..];
    }

    public static bool HasAttribute(MemberInfo member, string name) => Attribute(member, name) is not null;

    public static CustomAttributeData? Attribute(MemberInfo member, string name) =>
        member.GetCustomAttributesData().FirstOrDefault(a => a.AttributeType.Name == name);

    /// <summary>Public readable instance properties, base type first, each in declaration order.</summary>
    private static IEnumerable<PropertyInfo> PublicProperties(Type type)
    {
        var chain = new Stack<Type>();
        for (var current = type; current is not null && current != typeof(object); current = current.BaseType)
        {
            chain.Push(current);
        }
        var seen = new HashSet<string>();
        foreach (var level in chain)
        {
            var declared = level
                .GetProperties(BindingFlags.Public | BindingFlags.Instance | BindingFlags.DeclaredOnly)
                .Where(p => p.GetMethod is not null && p.GetIndexParameters().Length == 0)
                .OrderBy(p => p.MetadataToken);
            foreach (var property in declared)
            {
                if (seen.Add(property.Name))
                {
                    yield return property;
                }
            }
        }
    }

    /// <summary>
    /// [JsonIgnore] drops a property only with no Condition or Condition = Always (1); WhenWritingNull and
    /// WhenWritingDefault only affect serialization, so clients still send the property in a request.
    /// </summary>
    private static bool IsIgnored(PropertyInfo property) =>
        Attribute(property, "JsonIgnoreAttribute") is { } ignore
        && ignore.NamedArguments.FirstOrDefault(a => a.MemberName == "Condition").TypedValue.Value is null or 1;

    private static bool IsRequired(PropertyInfo property) =>
        HasAttribute(property, "RequiredMemberAttribute")
        || HasAttribute(property, "RequiredAttribute")
        || HasAttribute(property, "JsonRequiredAttribute");

    private static bool IsStringEnumConverter(MemberInfo member) =>
        Attribute(member, "JsonConverterAttribute") is { ConstructorArguments: [{ Value: Type converter }] }
        && converter.Name.StartsWith("JsonStringEnumConverter", StringComparison.Ordinal);

    private static Dictionary<Type, string> Keys(IEnumerable<Type> types)
    {
        var list = types.ToList();
        var shared = list.GroupBy(t => t.Name).Where(g => g.Count() > 1).Select(g => g.Key).ToHashSet();
        return list.ToDictionary(t => t, t => shared.Contains(t.Name) ? t.FullName! : t.Name);
    }

    /// <summary>Emittable types (DTOs and enums from the loaded assembly) a property type refers to.</summary>
    private IEnumerable<Type> Referenced(Type type)
    {
        var shape = Classify(type);
        return shape.Kind switch
        {
            Kind.Enum or Kind.Ref => [shape.Type],
            Kind.Array or Kind.Dictionary => Referenced(shape.Type),
            _ => [],
        };
    }

    /// <summary>A field spec; keys in the order type, enum/ref/items/values/format, encoding, required, nullable.</summary>
    private JsonObject Spec(Type type, NullabilityInfo? nullability, bool required = false, bool stringEnum = false)
    {
        var nullable = Nullable.GetUnderlyingType(type) is not null
            || (!type.IsValueType && nullability?.ReadState == NullabilityState.Nullable);
        var shape = Classify(type);
        var spec = new JsonObject();
        switch (shape.Kind)
        {
            case Kind.Primitive:
                spec["type"] = shape.Name;
                if (shape.Format is not null)
                {
                    spec["format"] = shape.Format;
                }
                break;
            case Kind.Enum:
                spec["type"] = "enum";
                spec["enum"] = _enumKeys[shape.Type];
                break;
            case Kind.Ref:
                spec["type"] = "ref";
                spec["ref"] = _typeKeys[shape.Type];
                break;
            case Kind.Array:
                spec["type"] = "array";
                spec["items"] = Spec(shape.Type, ElementNullability(nullability, type));
                break;
            case Kind.Dictionary:
                spec["type"] = "object";
                spec["values"] = Spec(shape.Type, nullability?.GenericTypeArguments.LastOrDefault());
                break;
            default:
                spec["type"] = "any";
                break;
        }
        if (stringEnum && shape.Kind == Kind.Enum)
        {
            spec["encoding"] = "string";
        }
        if (required)
        {
            spec["required"] = true;
        }
        if (nullable)
        {
            spec["nullable"] = true;
        }
        return spec;
    }

    private static NullabilityInfo? ElementNullability(NullabilityInfo? nullability, Type type) =>
        type.IsArray ? nullability?.ElementType
        : nullability?.GenericTypeArguments is [var only] ? only
        : null;

    private enum Kind { Primitive, Enum, Ref, Array, Dictionary, Any }

    /// <summary>How a CLR type maps to a field spec; Type is the enum, ref, item or value type.</summary>
    private sealed record Shape(Kind Kind, Type Type, string? Name = null, string? Format = null);

    private Shape Classify(Type type)
    {
        type = Nullable.GetUnderlyingType(type) ?? type;
        if (type.IsEnum)
        {
            return new Shape(Kind.Enum, type);
        }
        switch (type.FullName)
        {
            case "System.String" or "System.Char" or "System.TimeSpan" or "System.TimeOnly":
                return new Shape(Kind.Primitive, type, "string");
            case "System.Guid":
                return new Shape(Kind.Primitive, type, "string", "uuid");
            case "System.DateOnly":
                return new Shape(Kind.Primitive, type, "string", "date");
            case "System.DateTime" or "System.DateTimeOffset":
                return new Shape(Kind.Primitive, type, "string", "date-time");
            case "System.Byte[]":
                return new Shape(Kind.Primitive, type, "string", "byte");
            case "System.Byte" or "System.SByte" or "System.Int16" or "System.UInt16" or "System.Int32"
                or "System.UInt32" or "System.Int64" or "System.UInt64" or "System.Int128" or "System.UInt128":
                return new Shape(Kind.Primitive, type, "integer");
            case "System.Single" or "System.Double" or "System.Decimal" or "System.Half":
                return new Shape(Kind.Primitive, type, "number");
            case "System.Boolean":
                return new Shape(Kind.Primitive, type, "boolean");
            case "System.Object" or "System.Text.Json.JsonElement":
                return new Shape(Kind.Any, type);
        }
        if (IsJsonNode(type))
        {
            return new Shape(Kind.Any, type);
        }
        if ((GenericInterface(type, "IDictionary`2") ?? GenericInterface(type, "IReadOnlyDictionary`2")) is { } dictionary
            && dictionary.GenericTypeArguments[0].FullName == "System.String")
        {
            return new Shape(Kind.Dictionary, dictionary.GenericTypeArguments[1]);
        }
        if (type.IsArray)
        {
            return new Shape(Kind.Array, type.GetElementType()!);
        }
        if (GenericInterface(type, "IEnumerable`1") is { } enumerable)
        {
            return new Shape(Kind.Array, enumerable.GenericTypeArguments[0]);
        }
        return type.Assembly == _assembly ? new Shape(Kind.Ref, type) : new Shape(Kind.Any, type);
    }

    private static bool IsJsonNode(Type type)
    {
        for (var current = type; current is not null; current = current.BaseType)
        {
            if (current.FullName == "System.Text.Json.Nodes.JsonNode")
            {
                return true;
            }
        }
        return false;
    }

    private static Type? GenericInterface(Type type, string name)
    {
        bool Matches(Type candidate) =>
            candidate.IsGenericType && candidate.GetGenericTypeDefinition().Name == name
            && candidate.Namespace == "System.Collections.Generic";
        return Matches(type) ? type : type.GetInterfaces().FirstOrDefault(Matches);
    }
}
