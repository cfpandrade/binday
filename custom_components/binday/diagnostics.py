"""Diagnostics: what the provider answered, with everything personal taken out, to adapt the integration to it."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import BinDayConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: BinDayConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "provider": coordinator.provider.id,
        "endpoints_failed": data.errors,
        "parsed": {
            "collections": len(data.collections),
            "bins": data.bins,
            "lifts": len(data.lifts),
            "balance_found": data.account.balance is not None,
            "last_invoice_found": data.invoice is not None,
            "calendar_url_found": data.calendar_url is not None,
        },
        "answers": coordinator.provider.redact(data.raw),
    }
