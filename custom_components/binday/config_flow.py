"""Set up from Settings > Devices & services: choose the provider, then sign in with your own account."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .const import CONF_PROVIDER, DOMAIN
from .providers import PROVIDERS
from .providers.base import Provider, ProviderAuthError, ProviderError

_LOGGER = logging.getLogger(__name__)

SELECTORS = {
    "email": TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")),
    "username": TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT, autocomplete="username")),
    "password": TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")),
}


def _login_of(provider: type[Provider], data: Mapping[str, Any]) -> str:
    """What identifies the account: its email or username."""
    key = next((f for f in provider.fields if f != "password"), "")
    return str(data.get(key, "")).strip()


class BinDayConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per account and provider."""

    VERSION = 1

    def __init__(self) -> None:
        self._provider: type[Provider] | None = None

    async def _check(self, provider: type[Provider], data: dict[str, Any]) -> str | None:
        """None if the provider accepts the account; otherwise the error key for the form."""
        try:
            await provider(async_get_clientsession(self.hass), data).validate()
        except ProviderAuthError:
            return "invalid_auth"
        except ProviderError as exc:
            _LOGGER.warning("%s sign-in failed: %s", provider.name, exc)
            return "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error signing in to %s", provider.name)
            return "unknown"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._provider = PROVIDERS[user_input[CONF_PROVIDER]]
            return await self.async_step_account()
        options = [SelectOptionDict(value=p.id, label=f"{p.name} ({p.country})") for p in PROVIDERS.values()]
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(CONF_PROVIDER): SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)),
        }))

    async def async_step_account(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        provider = self._provider
        assert provider is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {k: v.strip() if k != "password" else v for k, v in user_input.items()}
            login = _login_of(provider, data)
            await self.async_set_unique_id(f"{provider.id}:{login.lower()}")
            self._abort_if_unique_id_configured()
            error = await self._check(provider, data)
            if error is None:
                return self.async_create_entry(title=f"{provider.name} ({login})", data={CONF_PROVIDER: provider.id, **data})
            errors["base"] = error
        schema = vol.Schema({vol.Required(f): SELECTORS[f] for f in provider.fields})
        return self.async_show_form(step_id="account", data_schema=schema, errors=errors,
                                    description_placeholders={"provider": provider.name, "website": provider.website})

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        provider = PROVIDERS[entry.data[CONF_PROVIDER]]
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._check(provider, {**entry.data, "password": user_input["password"]})
            if error is None:
                return self.async_update_reload_and_abort(entry, data_updates={"password": user_input["password"]})
            errors["base"] = error
        return self.async_show_form(step_id="reauth_confirm", data_schema=vol.Schema({vol.Required("password"): SELECTORS["password"]}),
                                    description_placeholders={"provider": provider.name, "account": _login_of(provider, entry.data)},
                                    errors=errors)
