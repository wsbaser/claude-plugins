"""Company master data. Admins edit companies through PUT /companies/{id}."""


class CompanyService:
    def __init__(self, companies):
        self._companies = companies

    def update(self, company_id: str, data: dict) -> None:
        """Handles PUT /companies/{id}. Admins use it to fix typos in any
        field, including the registration number."""
        company = self._companies.get(company_id)
        company.name = data.get("name", company.name)
        company.reg_number = data.get("reg_number", company.reg_number)
        company.address = data.get("address", company.address)
        self._companies.save(company)
