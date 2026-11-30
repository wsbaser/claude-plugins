using System.Text.Json.Serialization;

namespace SevenC.Contracts.Demo;

[AttributeUsage(AttributeTargets.Class, AllowMultiple = true)]
public sealed class ContractRouteAttribute(string method, string template) : Attribute
{
    public string Method { get; } = method;
    public string Template { get; } = template;
}

[AttributeUsage(AttributeTargets.Property)]
public sealed class FromQueryAttribute : Attribute
{
    public string? Name { get; set; }
}

public enum PayKind
{
    Regular = 0,
    Bonus = 1,
    Overtime = 2,
}

[JsonConverter(typeof(JsonStringEnumConverter))]
public enum Currency
{
    ISK,
    EUR,
}

[ContractRoute("POST", "api/demo/payslips/{employeeId:int}/preview")]
public sealed class PreviewPayslipRequest
{
    public int EmployeeId { get; set; }

    [FromQuery]
    public required string Period { get; set; }

    public required decimal GrossPay { get; set; }

    public PayKind Kind { get; set; }

    public Currency Currency { get; set; }

    public List<PayslipLine> Lines { get; set; } = [];

    public string? Note { get; set; }

    [JsonPropertyName("hours")]
    public double HoursWorked { get; set; }

    public string? ApiToken { get; set; }

    [JsonIgnore]
    public string Internal { get; set; } = "";
}

public sealed class PayslipLine
{
    public required int Code { get; set; }

    public decimal Amount { get; set; }

    public Guid? RefId { get; set; }
}

[ContractRoute("GET", "api/demo/payslips")]
public sealed class ListPayslipsRequest
{
    public required string Period { get; set; }

    public PayKind? Kind { get; set; }

    public int Page { get; set; }
}

public sealed class PreviewPayslipValidator : FluentValidation.AbstractValidator<PreviewPayslipRequest>
{
    public PreviewPayslipValidator()
    {
        RuleFor(x => x.Kind).NotNull();
        // Conditional: must not make Note required (demo.json keeps note optional).
        RuleFor(x => x.Note).NotEmpty().When(x => ((PreviewPayslipRequest)x).Kind == PayKind.Bonus);
    }
}
