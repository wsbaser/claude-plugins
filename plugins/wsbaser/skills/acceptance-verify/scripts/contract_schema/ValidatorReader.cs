using System.Collections;
using System.Reflection;

namespace ContractSchema;

/// <summary>
/// Reads FluentValidation-shaped validators by duck typing: a public non-abstract type whose base chain
/// holds a generic type named AbstractValidator`1 is created and enumerated; each rule has a string
/// PropertyName and an enumerable Components, each with Validator.Name. A component whose HasCondition or
/// HasAsyncCondition is true (.When/.Unless, FluentValidation 11) does not make its property required.
/// Open generic validators (PagedValidator&lt;T&gt;) cannot be created and are not read.
/// </summary>
internal static class ValidatorReader
{
    private static readonly HashSet<string> RequiringValidators = ["NotNullValidator", "NotEmptyValidator"];

    /// <summary>The validated type of every readable validator, with the property names it makes required.</summary>
    public static Dictionary<Type, HashSet<string>> Read(Assembly assembly, out int validatorCount)
    {
        var required = new Dictionary<Type, HashSet<string>>();
        validatorCount = 0;
        foreach (var validator in assembly.GetExportedTypes().Where(t => t.IsClass && !t.IsAbstract && !t.ContainsGenericParameters).OrderBy(t => t.FullName, StringComparer.Ordinal))
        {
            if (TargetOf(validator) is not { } target)
            {
                continue;
            }
            IEnumerable rules;
            try
            {
                rules = (IEnumerable)Activator.CreateInstance(validator)!;
            }
            catch (Exception error) when (error is MissingMethodException or TargetInvocationException or InvalidCastException)
            {
                Console.Error.WriteLine($"warning: skipped validator {validator.FullName}: {(error.InnerException ?? error).Message}");
                continue;
            }
            validatorCount++;
            if (!required.TryGetValue(target, out var names))
            {
                required[target] = names = [];
            }
            foreach (var rule in rules)
            {
                if (Get(rule, "PropertyName") is string property && Requires(Get(rule, "Components")))
                {
                    names.Add(property);
                }
            }
        }
        return required;
    }

    private static Type? TargetOf(Type type)
    {
        for (var current = type.BaseType; current is not null; current = current.BaseType)
        {
            if (current.IsGenericType && current.GetGenericTypeDefinition().Name == "AbstractValidator`1")
            {
                return current.GenericTypeArguments[0];
            }
        }
        return null;
    }

    private static bool Requires(object? components) =>
        components is IEnumerable list
        && list.Cast<object>().Any(c => !Conditional(c)
                                        && Get(Get(c, "Validator"), "Name") is string name && RequiringValidators.Contains(name));

    /// <summary>A .When/.Unless applies to the component; a missing property counts as false.</summary>
    private static bool Conditional(object component) =>
        Get(component, "HasCondition") is true || Get(component, "HasAsyncCondition") is true;

    private static object? Get(object? target, string property) =>
        target?.GetType().GetProperty(property, BindingFlags.Public | BindingFlags.Instance)?.GetValue(target);
}
