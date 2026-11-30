using System.Reflection;
using System.Runtime.Loader;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ContractSchema;

/// <summary>A failure reported as one "error:" line with exit code 2.</summary>
internal sealed class EmitterException(string message) : Exception(message);

/// <summary>
/// contract_schema --assembly &lt;path.dll&gt; [--probe &lt;dir&gt;]... [--routes &lt;overlay.json&gt;]
///                 [--module &lt;name&gt;] [--out &lt;dir&gt;]
/// Writes &lt;out&gt;/&lt;module&gt;.json, the request contract of a 7c.Contracts.* assembly.
/// </summary>
internal static class Program
{
    private const int SchemaVersion = 1;

    private sealed record Options(string Assembly, List<string> Probes, string? Routes, string? Module, string Out);

    public static int Main(string[] args)
    {
        try
        {
            Run(Parse(args));
            return 0;
        }
        catch (EmitterException error)
        {
            Console.Error.WriteLine($"error: {error.Message}");
            return 2;
        }
    }

    private static void Run(Options options)
    {
        var assemblyPath = Path.GetFullPath(options.Assembly);
        if (!File.Exists(assemblyPath))
        {
            throw new EmitterException($"assembly not found: {options.Assembly}");
        }
        var probes = new[] { Path.GetDirectoryName(assemblyPath)! }.Concat(options.Probes.Select(Path.GetFullPath)).ToList();
        var unresolved = new List<string>();
        var context = new AssemblyLoadContext("contract-schema", isCollectible: true);
        context.Resolving += (loader, name) =>
        {
            var found = probes.Select(dir => Path.Combine(dir, name.Name + ".dll")).FirstOrDefault(File.Exists);
            if (found is null)
            {
                unresolved.Add(name.Name!);
                return null;
            }
            return loader.LoadFromAssemblyPath(found);
        };
        try
        {
            var assembly = context.LoadFromAssemblyPath(assemblyPath);
            var assemblyName = assembly.GetName().Name!;
            var module = options.Module ?? assemblyName.Split('.')[^1].ToLowerInvariant();
            var (schema, summary) = Emit(assembly, assemblyName, module, options.Routes);
            Directory.CreateDirectory(options.Out);
            var outPath = Path.Combine(options.Out, module + ".json");
            File.WriteAllText(outPath, Serialize(schema), new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
            Console.WriteLine($"{module}: {summary} -> {outPath}");
        }
        catch (Exception error) when (error is FileNotFoundException or FileLoadException or ReflectionTypeLoadException or TypeLoadException)
        {
            var missing = unresolved.FirstOrDefault() ?? (error as FileNotFoundException)?.FileName ?? error.Message;
            throw new EmitterException($"cannot resolve dependency {missing}; pass --probe <dir> with the folder that holds it");
        }
        finally
        {
            context.Unload();
        }
    }

    private static (JsonObject Schema, string Summary) Emit(Assembly assembly, string assemblyName, string module, string? overlay)
    {
        var validatorRequired = ValidatorReader.Read(assembly, out var validatorCount);
        var reflected = RouteReader.Find(assembly);
        var types = new TypeReader(assembly, validatorRequired);
        types.Discover(reflected.Select(r => r.Dto).Concat(validatorRequired.Keys));

        var routes = reflected.Select(r => RouteReader.Build(r, types)).ToList();
        if (overlay is not null)
        {
            RouteReader.ApplyOverlay(routes, overlay, types.TypeKeys.ToHashSet());
        }
        var routesNode = new JsonArray();
        foreach (var route in routes.OrderBy(r => RouteReader.Key(r).Path, StringComparer.Ordinal)
                     .ThenBy(r => RouteReader.Key(r).Method, StringComparer.Ordinal))
        {
            routesNode.Add(route);
        }
        var schema = new JsonObject
        {
            ["schemaVersion"] = SchemaVersion,
            ["module"] = module,
            ["assembly"] = assemblyName,
            ["routes"] = routesNode,
            ["types"] = types.TypesNode(),
            ["enums"] = types.EnumsNode(),
        };
        var summary = $"{routes.Count} routes, {types.TypeCount} types, {types.EnumCount} enums, {validatorCount} validators";
        return (schema, summary);
    }

    private static string Serialize(JsonNode schema)
    {
        using var buffer = new MemoryStream();
        using (var writer = new Utf8JsonWriter(buffer, new JsonWriterOptions
               {
                   Indented = true,
                   Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
               }))
        {
            schema.WriteTo(writer);
        }
        return Encoding.UTF8.GetString(buffer.ToArray()).Replace("\r\n", "\n") + "\n";
    }

    private static Options Parse(string[] args)
    {
        string? assembly = null, routes = null, module = null, output = "schema";
        var probes = new List<string>();
        for (var i = 0; i < args.Length; i++)
        {
            string Value() => i + 1 < args.Length ? args[++i] : throw new EmitterException($"{args[i]} needs a value");
            switch (args[i])
            {
                case "--assembly": assembly = Value(); break;
                case "--probe": probes.Add(Value()); break;
                case "--routes": routes = Value(); break;
                case "--module": module = Value(); break;
                case "--out": output = Value(); break;
                default: throw new EmitterException($"unknown argument {args[i]}");
            }
        }
        return new Options(assembly ?? throw new EmitterException("--assembly <path.dll> is required"), probes, routes, module, output);
    }
}
