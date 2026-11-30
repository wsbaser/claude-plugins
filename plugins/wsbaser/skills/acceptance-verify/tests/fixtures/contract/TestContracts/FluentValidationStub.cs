using System.Collections;
using System.Linq.Expressions;

namespace FluentValidation;

// The minimum of FluentValidation 11's shape that the contract-schema emitter reads by duck typing.
public abstract class AbstractValidator<T> : IEnumerable<Rule>
{
    private readonly List<Rule> _rules = [];

    protected RuleBuilder RuleFor(Expression<Func<T, object?>> expression)
    {
        var body = expression.Body is UnaryExpression unary ? unary.Operand : expression.Body;
        var rule = new Rule(((MemberExpression)body).Member.Name);
        _rules.Add(rule);
        return new RuleBuilder(rule);
    }

    public IEnumerator<Rule> GetEnumerator() => _rules.GetEnumerator();

    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

public sealed class RuleBuilder(Rule rule)
{
    public RuleBuilder NotNull() => Add("NotNullValidator");

    public RuleBuilder NotEmpty() => Add("NotEmptyValidator");

    // Like FluentValidation's default (ApplyConditionTo.AllValidators): the condition covers every component so far.
    public RuleBuilder When(Func<object, bool> predicate)
    {
        foreach (var component in rule.Components)
        {
            component.HasCondition = true;
        }
        return this;
    }

    private RuleBuilder Add(string validatorName)
    {
        rule.Add(new Component(new Validator(validatorName)));
        return this;
    }
}

public sealed class Rule(string propertyName)
{
    private readonly List<Component> _components = [];

    public string PropertyName { get; } = propertyName;

    public IEnumerable<Component> Components => _components;

    internal void Add(Component component) => _components.Add(component);
}

public sealed class Component(Validator validator)
{
    public Validator Validator { get; } = validator;

    public bool HasCondition { get; internal set; }
}

public sealed class Validator(string name)
{
    public string Name { get; } = name;
}
