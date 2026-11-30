"""E-invoicing registration at the Lemon network.

A company is registered as a receiving party under a participant id derived
from its registration number. The network routes incoming invoices by that
id and bills per registered party.
"""


def make_party_id(reg_number: str) -> str:
    """Participant id on the Lemon network, e.g. 0196:5302696029."""
    return "0196:" + reg_number.replace("-", "")


class EInvoicingService:
    def __init__(self, companies, registrations, provider):
        self._companies = companies
        self._registrations = registrations
        self._provider = provider

    def activate(self, company_id: str) -> None:
        company = self._companies.get(company_id)
        self._provider.register_party(make_party_id(company.reg_number))
        self._registrations.set_status(company_id, "Active")

    def deactivate(self, company_id: str) -> None:
        company = self._companies.get(company_id)
        self._provider.delete_party(make_party_id(company.reg_number))
        self._registrations.set_status(company_id, "Off")

    def status(self, company_id: str) -> str:
        company = self._companies.get(company_id)
        return self._provider.party_status(make_party_id(company.reg_number))
