using _7c.FrontEnd.Infrastructure.Routes;

namespace _7c.FrontEnd.Infrastructure.Services;

public class PayslipService(IApiClient api)
{
    public Task<PreviewDto> PreviewAsync(int employeeId, PreviewRequest request) =>
        api.PostAsync<PreviewDto>(string.Format(DemoRoutes.PreviewPayslip, employeeId), request);
}
