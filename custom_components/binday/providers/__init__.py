"""The providers BinDay knows. A new one goes in its own module here and in PROVIDERS."""

from __future__ import annotations

from .base import Provider
from .panda import PandaProvider

PROVIDERS: dict[str, type[Provider]] = {p.id: p for p in (PandaProvider,)}
