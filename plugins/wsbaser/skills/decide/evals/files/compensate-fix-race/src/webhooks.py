"""Webhook subscriptions at the Hookline provider.

A project switches delivery on or off. Switching on creates a subscription
at Hookline; switching off deletes it. The row in `subscriptions` mirrors
what Hookline holds, and Hookline bills per active subscription.
"""
import logging

log = logging.getLogger(__name__)


class WebhookService:
    def __init__(self, repo, hookline):
        self._repo = repo
        self._hookline = hookline

    def enable(self, project_id: str, endpoint_url: str) -> None:
        row = self._repo.get(project_id)
        if row is not None and row.status == "Active":
            return
        self._repo.set_status(project_id, "Pending")
        sub_id = self._hookline.create_subscription(endpoint_url)
        row = self._repo.get(project_id)
        if row.status != "Pending":
            log.warning(
                "enable of %s finished after status changed to %s; subscription %s not stored",
                project_id, row.status, sub_id,
            )
            return
        self._repo.store_subscription(project_id, sub_id, "Active")

    def disable(self, project_id: str) -> None:
        row = self._repo.get(project_id)
        if row is None or row.status == "Off":
            return
        if row.subscription_id is not None:
            self._hookline.delete_subscription(row.subscription_id)
        self._repo.set_status(project_id, "Off")
