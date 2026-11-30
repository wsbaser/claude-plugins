using _7c.FrontEnd.Infrastructure.Routes;

namespace _7c.FrontEnd.Infrastructure.Services;

public class PayslipListService(IApiClient api)
{
    public Task<List<PayslipDto>> ListAsync() =>
        api.GetAsync<List<PayslipDto>>(DemoRoutes.Payslips);
}
