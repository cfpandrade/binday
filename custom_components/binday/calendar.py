"""The collections as an all-day calendar: the ones to come and, with their weight, the ones done."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import BinDayConfigEntry, BinDayCoordinator
from .entity import BinDayEntity


async def async_setup_entry(hass: HomeAssistant, entry: BinDayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([BinDayCalendar(entry.runtime_data)])


def _event(day: date, summary: str, description: str = "") -> CalendarEvent:
    return CalendarEvent(start=day, end=day + timedelta(days=1), summary=summary, description=description or None)


class BinDayCalendar(BinDayEntity, CalendarEntity):
    _attr_translation_key = "collections"

    def __init__(self, coordinator: BinDayCoordinator) -> None:
        super().__init__(coordinator, "calendar")

    def _events(self) -> list[CalendarEvent]:
        data = self.coordinator.data
        upcoming = [_event(c.day, f"{c.bin} collection") for c in data.collections]
        today = dt_util.now().date()
        done = [_event(x.when.date(), f"{x.material or 'Bin'} collected",
                       f"Weight: {x.weight:g} kg" if x.weight is not None else "")
                for x in data.lifts if x.when.date() < today]
        return sorted(done + upcoming, key=lambda e: (e.start, e.summary))

    @property
    def event(self) -> CalendarEvent | None:
        today = dt_util.now().date()
        return next((e for e in self._events() if isinstance(e.start, date) and e.start >= today), None)

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        start, end = dt_util.as_local(start_date).date(), dt_util.as_local(end_date).date()
        return [e for e in self._events() if isinstance(e.start, date) and start <= e.start <= end]
