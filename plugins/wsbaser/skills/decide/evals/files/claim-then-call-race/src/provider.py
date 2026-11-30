"""HTTP client for the Unaport e-invoicing provider."""


class ProviderError(Exception):
    pass


class UnaportClient:
    """Calls the Unaport REST API. Both calls go over the network and can
    take seconds; there is no way to ask Unaport to undo a half-done call."""

    def register_party(self, reg_number: str) -> str:
        """Registers the company as a receiving party. Returns the party id.
        Unaport starts billing for the party as soon as it exists."""
        raise NotImplementedError

    def delete_party(self, party_id: str) -> None:
        """Deletes a registered party. Unknown ids raise ProviderError."""
        raise NotImplementedError
