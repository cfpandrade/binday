"""The Panda provider reads every endpoint, survives one failing and passes on a refused sign-in. No network."""

import asyncio
from datetime import date
import importlib
import importlib.util
from pathlib import Path
import sys
import types

import pytest

ROOT = Path(__file__).parents[1] / "custom_components" / "binday"
for name, path in (("binday", ROOT), ("binday.providers", ROOT / "providers"), ("binday.providers.panda", ROOT / "providers" / "panda")):
    if name not in sys.modules:
        pkg = types.ModuleType(name)
        pkg.__path__ = [str(path)]
        sys.modules[name] = pkg
if "aiohttp" not in sys.modules:                       # only what the client module touches when it is imported
    fake = types.ModuleType("aiohttp")
    fake.ClientTimeout = lambda **k: None
    fake.ClientError = type("ClientError", (Exception,), {})
    fake.ClientSession = object
    fake.CookieJar = object
    sys.modules["aiohttp"] = fake
base = importlib.import_module("binday.providers.base")
spec = importlib.util.spec_from_file_location("binday.providers.panda", ROOT / "providers" / "panda" / "__init__.py",
                                              submodule_search_locations=[str(ROOT / "providers" / "panda")])
panda = importlib.util.module_from_spec(spec)
sys.modules["binday.providers.panda"] = panda
spec.loader.exec_module(panda)

ANSWERS = {
    "": {"accountBalance": "-10.00"},
    "next-collections": [{"material": "Recycling", "collectionDate": "2026-12-15"}, {"material": "General Waste", "collectionDate": "2026-12-10"}],
    "lifts": [{"liftDate": "2026-12-08T08:00:00", "material": "Recycling", "weight": 6.5}],
    "transactions": [{"transactionType": "Invoice", "transactionDate": "2026-12-01T00:00:00", "transactionAmount": 42, "transactionNumber": 7}],
}


def _provider(get):
    p = panda.PandaProvider(None, {"email": "someone@example.com", "password": "x"})
    p.client.get = get
    return p


def test_reads_everything_and_one_failing_endpoint_is_noted():
    async def get(endpoint):
        if endpoint == "calendar-url":
            raise base.ProviderError("calendar-url: HTTP 500")
        return ANSWERS[endpoint]
    data = asyncio.run(_provider(get).fetch(date(2026, 12, 11)))
    assert [(c.bin, c.day) for c in data.collections] == [("Recycling", date(2026, 12, 15))]      # the past one is left out
    assert data.lifts[-1].weight == 6.5 and data.account.balance == -10.0
    assert data.invoice.amount == 42.0 and data.invoice.number == "7"
    assert data.calendar_url is None and "calendar-url" in data.errors
    assert data.bins == ["Recycling"]


def test_a_refused_sign_in_is_passed_on():
    async def get(endpoint):
        raise base.ProviderAuthError("refused")
    with pytest.raises(base.ProviderAuthError):
        asyncio.run(_provider(get).fetch(date(2026, 12, 11)))


def test_nothing_answered_is_an_error():
    async def get(endpoint):
        raise base.ProviderError("down")
    with pytest.raises(base.ProviderError):
        asyncio.run(_provider(get).fetch(date(2026, 12, 11)))


def test_every_provider_says_who_it_is():
    spec_ = importlib.util.spec_from_file_location("binday.providers", ROOT / "providers" / "__init__.py",
                                                   submodule_search_locations=[str(ROOT / "providers")])
    providers = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(providers)
    for pid, cls in providers.PROVIDERS.items():
        assert pid == cls.id and cls.name and cls.country and cls.website.startswith("https://")
        assert set(cls.fields) <= {"email", "username", "password"} and "password" in cls.fields
