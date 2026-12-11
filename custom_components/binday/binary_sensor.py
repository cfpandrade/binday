"""On when a bin is collected tomorrow."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .coordinator import BinDayConfigEntry, BinDayCoordinator
from .entity import BinDayEntity


async def async_setup_entry(hass: HomeAssistant, entry: BinDayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([BinDayCollectionTomorrow(entry.runtime_data)])


class BinDayCollectionTomorrow(BinDayEntity, BinarySensorEntity):
    _attr_translation_key = "collection_tomorrow"

    def __init__(self, coordinator: BinDayCoordinator) -> None:
        super().__init__(coordinator, "collection_tomorrow")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # «tomorrow» changes at midnight, not only when the account is read again
        self.async_on_remove(async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=5))

    @callback
    def _midnight(self, _now: Any) -> None:
        self.async_write_ha_state()

    def _tomorrow(self) -> list[str]:
        day = dt_util.now().date() + timedelta(days=1)
        return [c.bin for c in self.coordinator.data.collections if c.day == day]

    @property
    def is_on(self) -> bool:
        return bool(self._tomorrow())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"bins": self._tomorrow()}
