"""BinDay: bin collections from your waste collection provider, with your own account."""

from __future__ import annotations

import aiohttp

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession, async_get_clientsession

from .const import CONF_PROVIDER
from .coordinator import BinDayConfigEntry, BinDayCoordinator
from .providers import PROVIDERS

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: BinDayConfigEntry) -> bool:
    # sign-ins that keep their state in cookies get a session of their own, apart from Home Assistant's shared one;
    # cookie values go as the server sent them (quoted, Microsoft's sign-in does not recognise its own CSRF cookie)
    login_session = async_create_clientsession(hass, cookie_jar=aiohttp.CookieJar(quote_cookie=False))
    entry.async_on_unload(login_session.close)
    provider = PROVIDERS[entry.data[CONF_PROVIDER]](async_get_clientsession(hass), dict(entry.data), login_session)
    coordinator = BinDayCoordinator(hass, entry, provider)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BinDayConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
