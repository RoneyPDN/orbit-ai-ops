"""Ports for optional ERP/CRM synchronization without coupling the native domain."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SyncResult:
    connector: str
    records_read: int
    records_written: int
    status: str


class BusinessSystemAdapter(Protocol):
    name: str
    def pull_customers(self) -> SyncResult: ...
    def pull_products(self) -> SyncResult: ...
    def push_orders(self) -> SyncResult: ...
    def health(self) -> dict: ...


class NoExternalAdapter:
    """Explicit local-only adapter; proves the port without pretending a sync."""
    name = "native-local"

    def health(self) -> dict:
        return {"adapter": self.name, "configured": False, "connected": False,
                "message": "No external ERP/CRM connector configured"}

    def _disabled(self) -> SyncResult:
        return SyncResult(self.name, 0, 0, "not_configured")

    pull_customers = pull_products = push_orders = _disabled
