"""What a provider is. To add one: a module or package in `providers/` with a `Provider` subclass, listed in
`providers/__init__.py`. Nothing here depends on Home Assistant."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import TYPE_CHECKING, Any, ClassVar

if TYPE_CHECKING:
    import aiohttp

    from ..models import BinDayData

# What a provider can give besides the collections (the entities that need it are created only then).
WEIGHTS = "weights"
BALANCE = "balance"
INVOICES = "invoices"


class ProviderError(Exception):
    """The provider could not be reached or answered something unexpected."""


class ProviderAuthError(ProviderError):
    """The provider refused the credentials."""


class Provider(ABC):
    """One account with one provider."""

    id: ClassVar[str]
    name: ClassVar[str]
    country: ClassVar[str]
    website: ClassVar[str]
    # Fields asked in the setup form, among "email", "password" and "username".
    fields: ClassVar[tuple[str, ...]] = ("email", "password")
    features: ClassVar[frozenset[str]] = frozenset()

    def __init__(self, session: aiohttp.ClientSession, credentials: dict[str, str],
                 login_session: aiohttp.ClientSession | None = None) -> None:
        """`session`: Home Assistant's shared one; `login_session`: one with its own cookies, for sign-ins that need them."""
        self.session = session
        self.credentials = credentials
        self.login_session = login_session

    @abstractmethod
    async def validate(self) -> None:
        """Signs in once: raises ProviderAuthError if the credentials are refused, ProviderError if it cannot."""

    @abstractmethod
    async def fetch(self, today: date) -> BinDayData:
        """Reads the account; collections from `today` on. ProviderAuthError if the credentials stop working."""

    @staticmethod
    def redact(raw: Any) -> Any:
        """`raw` without anything personal, for the diagnostics."""
        return "**REDACTED**"
