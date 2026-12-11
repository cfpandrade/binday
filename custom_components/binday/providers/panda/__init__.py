"""Panda (Ireland), my.panda.ie: collections, lifts with their weight, balance and invoices."""

from __future__ import annotations

from datetime import date
import logging
from typing import Any

from ...models import BinDayData
from ..base import BALANCE, INVOICES, WEIGHTS, Provider, ProviderAuthError, ProviderError
from . import parse
from .api import PandaClient

_LOGGER = logging.getLogger(__name__)

# Read-only endpoints under domestic/Account (GET only); "" is the account itself.
ACCOUNT = ""
NEXT_COLLECTIONS = "next-collections"
LIFTS = "lifts"
TRANSACTIONS = "transactions"
CALENDAR_URL = "calendar-url"
ENDPOINTS = (ACCOUNT, NEXT_COLLECTIONS, LIFTS, TRANSACTIONS, CALENDAR_URL)


class PandaProvider(Provider):
    id = "panda_ie"
    name = "Panda"
    country = "IE"
    website = "https://my.panda.ie/"
    features = frozenset({WEIGHTS, BALANCE, INVOICES})

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.client = PandaClient(self.session, self.credentials["email"], self.credentials["password"], self.login_session)

    async def validate(self) -> None:
        await self.client.login()

    async def fetch(self, today: date) -> BinDayData:
        raw: dict[str, Any] = {}
        errors: dict[str, str] = {}
        for endpoint in ENDPOINTS:
            name = endpoint or "account"
            try:
                raw[name] = await self.client.get(endpoint)
            except ProviderAuthError:
                raise
            except ProviderError as exc:
                errors[name] = str(exc)
                _LOGGER.debug("Panda %s: %s", name, exc)
        if not raw:
            raise ProviderError(f"Panda did not answer: {'; '.join(errors.values())}")
        account = parse.account(raw.get("account"))
        return BinDayData(
            collections=parse.collections(raw.get(NEXT_COLLECTIONS), today),
            lifts=parse.lifts(raw.get(LIFTS)),
            account=account,
            invoice=parse.last_invoice(raw.get(TRANSACTIONS)) or account.last_invoice,
            calendar_url=parse.calendar_url(raw.get(CALENDAR_URL)),
            raw=raw,
            errors=errors,
        )

    @staticmethod
    def redact(raw: Any) -> Any:
        return parse.redact(raw)
