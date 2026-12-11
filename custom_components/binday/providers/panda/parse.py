"""Turns the answers of Panda's portal API (my.panda.ie) into the shared models.

Only the transactions and lifts answers are known field by field; for the account, the next
collections and the calendar link the fields are looked up by name, tolerantly, so that a small
change on Panda's side does not break the integration. Nothing here does I/O.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
import re
from typing import Any

from ...models import Account, Collection, Invoice, Lift
from ..base import ProviderError


class PandaApiError(ProviderError):
    """The portal answered, but not with data."""


def unwrap(body: Any) -> Any:
    """The `data` of the portal's envelope ({apiHttpStatus, apiMessages, data})."""
    if isinstance(body, dict) and "apiHttpStatus" in body:
        if body.get("apiHttpStatus") not in (200, "200"):
            raise PandaApiError(f"apiHttpStatus {body.get('apiHttpStatus')}: {body.get('apiMessages')}")
        return body.get("data")
    return body


def _norm(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())


def _get(item: dict[str, Any], *names: str) -> Any:
    """The first of `names` present in `item` (case and separators ignored)."""
    keys = {_norm(k): k for k in item}
    for name in names:
        if _norm(name) in keys:
            value = item[keys[_norm(name)]]
            if value not in (None, ""):
                return value
    return None


def _containing(item: dict[str, Any], word: str) -> Iterable[tuple[str, Any]]:
    return ((k, v) for k, v in item.items() if word in _norm(k) and v not in (None, ""))


def to_number(value: Any) -> float | None:
    """12.3, "12.30", "€12.30", "-€5" -> float; anything else -> None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.replace("€", "").replace(",", "").strip()
        try:
            return float(text)
        except ValueError:
            return None
    return None


def to_datetime(value: Any) -> datetime | None:
    """ISO date or date-time (with or without offset), "dd/mm/yyyy" or "/Date(ms)/"; naive if it came naive."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    ms = re.fullmatch(r"/Date\((-?\d+)[^)]*\)/", text)
    if ms:
        return datetime.fromtimestamp(int(ms.group(1)) / 1000)
    dmy = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if dmy:
        return datetime(int(dmy.group(3)), int(dmy.group(2)), int(dmy.group(1)))
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def to_date(value: Any) -> date | None:
    when = to_datetime(value)
    return when.date() if when else None


def _items(data: Any, *names: str) -> list[dict[str, Any]]:
    """The list of records in `data`: itself, the list under one of `names`, or the only list inside."""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        named = _get(data, *names)
        if isinstance(named, list):
            return [x for x in named if isinstance(x, dict)]
        lists = [v for v in data.values() if isinstance(v, list)]
        if len(lists) == 1:
            return [x for x in lists[0] if isinstance(x, dict)]
        return [data]
    return []


BIN_KEYS = ("material", "binType", "bin", "binName", "containerType", "container", "wasteType", "serviceName",
            "service", "productName", "description", "name", "type")
COLLECTION_DATE_KEYS = ("collectionDate", "nextCollectionDate", "nextCollection", "scheduledDate", "liftDate", "date")


def collections(data: Any, today: date | None = None) -> list[Collection]:
    """The collections to come, soonest first; from `today` on when it is given."""
    out = set()
    for item in _items(data, "collections", "nextCollections", "items"):
        day = to_date(_get(item, *COLLECTION_DATE_KEYS))
        if day is None:
            day = next((d for _k, v in _containing(item, "date") if (d := to_date(v))), None)
        bin_ = _get(item, *BIN_KEYS)
        if day is None or not isinstance(bin_, (str, int)):
            continue
        if today is None or day >= today:
            out.add(Collection(str(bin_).strip(), day))
    return sorted(out, key=lambda c: (c.day, c.bin))


def lifts(data: Any) -> list[Lift]:
    """The collection history ({liftDate, material, weight, ...}), oldest first."""
    out = []
    for item in _items(data, "lifts", "items"):
        when = to_datetime(_get(item, "liftDate", "date", "collectionDate"))
        if when is None:
            continue
        material = _get(item, *BIN_KEYS)
        out.append(Lift(when, str(material).strip() if material is not None else "", to_number(_get(item, "weight", "weightKg", "kg"))))
    return sorted(out, key=lambda x: x.when)


def last_invoice(data: Any) -> Invoice | None:
    """The newest invoice among the transactions ({transactionType: "Invoice", transactionDate, transactionAmount, ...})."""
    best: tuple[datetime, Invoice] | None = None
    for item in _items(data, "transactions", "items"):
        if str(_get(item, "transactionType", "type") or "").lower() != "invoice":
            continue
        when = to_datetime(_get(item, "transactionDate", "date"))
        if when is None:
            continue
        number = _get(item, "transactionNumber", "invoiceNumber", "number")
        inv = Invoice(to_number(_get(item, "transactionAmount", "amount", "total")), when.date(), str(number) if number is not None else None)
        if best is None or when.replace(tzinfo=None) > best[0].replace(tzinfo=None):
            best = (when, inv)
    return best[1] if best else None


def account(data: Any) -> Account:
    """Balance and last invoice from the account answer, whatever their exact names."""
    item = data if isinstance(data, dict) else {}
    if len(item) == 1 and isinstance(next(iter(item.values())), dict):
        item = next(iter(item.values()))
    balance = to_number(_get(item, "balance", "accountBalance", "currentBalance", "balanceAmount"))
    if balance is None:
        balance = next((n for _k, v in _containing(item, "balance") if (n := to_number(v)) is not None), None)
    invoice = None
    nested = _get(item, "lastInvoice", "latestInvoice", "invoice")
    if isinstance(nested, dict):
        number = _get(nested, "invoiceNumber", "transactionNumber", "number")
        invoice = Invoice(to_number(_get(nested, "amount", "invoiceAmount", "transactionAmount", "total")),
                          to_date(_get(nested, "date", "invoiceDate", "transactionDate")), str(number) if number is not None else None)
    else:
        amount = to_number(_get(item, "lastInvoiceAmount", "latestInvoiceAmount", "invoiceAmount"))
        day = to_date(_get(item, "lastInvoiceDate", "latestInvoiceDate", "invoiceDate"))
        if amount is not None or day is not None:
            invoice = Invoice(amount, day)
    return Account(balance, invoice)


def calendar_url(data: Any) -> str | None:
    """The link of the collection calendar (a string, or a record with a url)."""
    if isinstance(data, str) and data.startswith("http"):
        return data
    if isinstance(data, dict):
        value = _get(data, "calendarUrl", "url", "link", "icsUrl")
        if isinstance(value, str) and value.startswith("http"):
            return value
    return None


SENSITIVE = ("name", "address", "email", "phone", "mobile", "eircode", "postcode", "account", "customer", "iban", "url",
             "uri", "token", "street", "town", "county", "number", "id")


def redact(data: Any) -> Any:
    """`data` with every value whose key looks personal replaced, for diagnostics."""
    if isinstance(data, dict):
        return {k: "**REDACTED**" if any(w in _norm(k) for w in SENSITIVE) and not isinstance(v, (dict, list)) else redact(v)
                for k, v in data.items()}
    if isinstance(data, list):
        return [redact(x) for x in data]
    return data
