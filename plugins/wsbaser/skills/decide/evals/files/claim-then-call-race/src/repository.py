"""Persistence for activation rows."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class ActivationRow:
    company_id: str
    status: str  # "Off" | "Pending" | "Active"
    party_id: Optional[str]


class ActivationRepository:
    """One row per company in the `activations` table. Plain UPDATEs; the
    table has no version column."""

    def get(self, company_id: str) -> Optional[ActivationRow]:
        raise NotImplementedError

    def set_status(self, company_id: str, status: str) -> None:
        raise NotImplementedError

    def store_party(self, company_id: str, party_id: str, status: str) -> None:
        raise NotImplementedError
