"""Panda's answers turned into the shared models, without Home Assistant."""

from datetime import date, datetime
import importlib
from pathlib import Path
import sys
import types

import pytest

# The packages are registered by hand so that importing a provider does not import Home Assistant.
ROOT = Path(__file__).parents[1] / "custom_components" / "binday"
for name, path in (("binday", ROOT), ("binday.providers", ROOT / "providers"), ("binday.providers.panda", ROOT / "providers" / "panda")):
    if name not in sys.modules:
        pkg = types.ModuleType(name)
        pkg.__path__ = [str(path)]
        sys.modules[name] = pkg
parse = importlib.import_module("binday.providers.panda.parse")
base = importlib.import_module("binday.providers.base")


def test_api_errors_are_provider_errors():
    assert issubclass(parse.PandaApiError, base.ProviderError)


def test_unwrap_takes_data_and_refuses_errors():
    assert parse.unwrap({"apiHttpStatus": 200, "data": [1]}) == [1]
    assert parse.unwrap([1]) == [1]
    with pytest.raises(parse.PandaApiError):
        parse.unwrap({"apiHttpStatus": 400, "apiMessages": ["no"], "data": None})


@pytest.mark.parametrize("value,expected", [
    ("2026-12-15", date(2026, 12, 15)), ("2026-12-15T07:00:00", date(2026, 12, 15)), ("2026-12-15T07:00:00Z", date(2026, 12, 15)),
    ("15/12/2026", date(2026, 12, 15)), ("/Date(1797292800000)/", datetime.fromtimestamp(1797292800).date()), ("soon", None), (None, None)])
def test_dates(value, expected):
    assert parse.to_date(value) == expected


@pytest.mark.parametrize("value,expected", [(12, 12.0), ("12.30", 12.3), ("€1,012.30", 1012.3), ("-€5", -5.0), ("x", None), (True, None)])
def test_numbers(value, expected):
    assert parse.to_number(value) == expected


def test_collections_in_several_shapes_soonest_first_and_only_from_today():
    today = date(2026, 12, 11)
    shapes = [
        [{"material": "General Waste", "collectionDate": "2026-12-18T00:00:00"}, {"material": "Recycling", "collectionDate": "2026-12-15"},
         {"material": "Compost", "collectionDate": "2026-12-01"}],
        {"collections": [{"binType": "Recycling", "nextCollectionDate": "15/12/2026"}, {"binType": "General Waste", "date": "2026-12-18"}]},
        {"items": [{"serviceName": "Recycling", "scheduledDateUtc": "2026-12-15T00:00:00Z"}, {"Bin": "General Waste", "Date": "2026-12-18"}]},
    ]
    for data in shapes:
        got = parse.collections(data, today)
        assert [(c.bin, c.day) for c in got] == [("Recycling", date(2026, 12, 15)), ("General Waste", date(2026, 12, 18))], data


def test_lifts_oldest_first_with_weight():
    got = parse.lifts([{"liftDate": "2026-12-09T08:12:00", "material": "Recycling", "weight": 7.5},
                       {"liftDate": "2026-12-02T08:00:00", "material": "General Waste", "weight": "12"},
                       {"material": "no date"}])
    assert [(x.material, x.weight) for x in got] == [("General Waste", 12.0), ("Recycling", 7.5)]


def test_last_invoice_from_transactions():
    inv = parse.last_invoice([
        {"transactionType": "Invoice", "transactionDate": "2026-10-01T00:00:00", "transactionAmount": 40.1, "transactionNumber": 1},
        {"transactionType": "Payment", "transactionDate": "2026-12-01T00:00:00", "transactionAmount": -40.1, "transactionNumber": 3},
        {"transactionType": "Invoice", "transactionDate": "2026-11-01T00:00:00", "transactionAmount": "35.20", "transactionNumber": 2}])
    assert inv == parse.Invoice(35.2, date(2026, 11, 1), "2")
    assert parse.last_invoice([]) is None


def test_account_balance_and_invoice_whatever_the_names():
    a = parse.account({"accountBalance": "-12.50", "lastInvoice": {"invoiceAmount": 30, "invoiceDate": "2026-11-30"}})
    assert a.balance == -12.5 and a.last_invoice == parse.Invoice(30.0, date(2026, 11, 30), None)
    b = parse.account({"account": {"currentBalanceEur": 4, "lastInvoiceAmount": 9.9, "lastInvoiceDate": "2026-11-01"}})
    assert b.balance == 4.0 and b.last_invoice == parse.Invoice(9.9, date(2026, 11, 1))
    assert parse.account(None) == parse.Account(None, None)


def test_calendar_url():
    assert parse.calendar_url("https://x/cal.ics") == "https://x/cal.ics"
    assert parse.calendar_url({"url": "https://x/cal.ics"}) == "https://x/cal.ics"
    assert parse.calendar_url({"url": "nope"}) is None


def test_redact_takes_out_what_is_personal_and_keeps_the_shape():
    got = parse.redact({"customerName": "A B", "address": {"street": "1 Main St", "eircode": "D01"}, "balance": 3,
                        "lifts": [{"liftDate": "2026-12-01", "material": "Recycling", "weight": 5}], "calendarUrl": "https://x"})
    assert got["customerName"] == got["calendarUrl"] == "**REDACTED**"
    assert got["address"] == {"street": "**REDACTED**", "eircode": "**REDACTED**"}
    assert got["balance"] == 3 and got["lifts"][0] == {"liftDate": "2026-12-01", "material": "Recycling", "weight": 5}
