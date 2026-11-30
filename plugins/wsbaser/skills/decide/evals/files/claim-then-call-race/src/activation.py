"""E-invoicing activation for the billing app.

A company switches electronic invoicing on or off. Switching on registers the
company as a party at the Unaport provider; switching off deletes the party
there. The row in `activations` mirrors what the provider holds, and Unaport
bills per registered party.
"""
import logging

from .provider import UnaportClient
from .repository import ActivationRepository

log = logging.getLogger(__name__)


class ActivationService:
    def __init__(self, repo: ActivationRepository, provider: UnaportClient):
        self._repo = repo
        self._provider = provider

    def activate(self, company_id: str, reg_number: str) -> None:
        row = self._repo.get(company_id)
        if row is not None and row.status == "Active":
            return
        self._repo.set_status(company_id, "Pending")
        party_id = self._provider.register_party(reg_number)
        row = self._repo.get(company_id)
        if row.status != "Pending":
            log.warning(
                "activation of %s finished after status changed to %s; party %s not stored",
                company_id, row.status, party_id,
            )
            return
        self._repo.store_party(company_id, party_id, "Active")

    def deactivate(self, company_id: str) -> None:
        row = self._repo.get(company_id)
        if row is None or row.status == "Off":
            return
        if row.party_id is not None:
            self._provider.delete_party(row.party_id)
        self._repo.set_status(company_id, "Off")
