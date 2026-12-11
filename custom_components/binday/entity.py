"""What every BinDay entity shares: the device of the account."""

from __future__ import annotations

import re

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import BinDayCoordinator


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "bin"


class BinDayEntity(CoordinatorEntity[BinDayCoordinator]):
    """An entity of one account."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BinDayCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        provider = coordinator.provider
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(entry.unique_id))},
            name=provider.name,
            manufacturer=provider.name,
            model="BinDay",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=provider.website,
        )
