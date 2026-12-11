"""Reads the account every few hours, whatever the provider."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, UPDATE_INTERVAL
from .models import BinDayData
from .providers.base import Provider, ProviderAuthError, ProviderError

_LOGGER = logging.getLogger(__name__)

type BinDayConfigEntry = ConfigEntry[BinDayCoordinator]


class BinDayCoordinator(DataUpdateCoordinator[BinDayData]):
    """One account with one provider."""

    config_entry: BinDayConfigEntry

    def __init__(self, hass: HomeAssistant, entry: BinDayConfigEntry, provider: Provider) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.provider = provider

    async def _async_update_data(self) -> BinDayData:
        try:
            return await self.provider.fetch(dt_util.now().date())
        except ProviderAuthError as exc:
            raise ConfigEntryAuthFailed(str(exc)) from exc
        except ProviderError as exc:
            raise UpdateFailed(str(exc)) from exc
