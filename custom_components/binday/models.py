"""What every provider gives, the same for all of them. Nothing here depends on Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


@dataclass(frozen=True)
class Collection:
    """A collection to come: which bin, which day."""

    bin: str
    day: date


@dataclass(frozen=True)
class Lift:
    """A bin emptied by the truck, with what it weighed if the provider says."""

    when: datetime
    material: str
    weight: float | None


@dataclass(frozen=True)
class Invoice:
    """An invoice of the account."""

    amount: float | None
    day: date | None
    number: str | None = None


@dataclass(frozen=True)
class Account:
    """What the account says about money."""

    balance: float | None
    last_invoice: Invoice | None


@dataclass
class BinDayData:
    """One read of an account."""

    collections: list[Collection] = field(default_factory=list)
    lifts: list[Lift] = field(default_factory=list)
    account: Account = field(default_factory=lambda: Account(None, None))
    invoice: Invoice | None = None
    calendar_url: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def bins(self) -> list[str]:
        """Every bin type known, from the next collections and the history."""
        return sorted({c.bin for c in self.collections} | {x.material for x in self.lifts if x.material})
