"""Next collection, one date per bin and, when the provider gives them, weight of the last lift, balance and last invoice."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import UnitOfMass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BinDayConfigEntry, BinDayCoordinator
from .models import BinDayData, Lift
from .providers.base import BALANCE, INVOICES, WEIGHTS
from .entity import BinDayEntity, slug
from .history import import_weights

CURRENCY = "EUR"


@dataclass(frozen=True, kw_only=True)
class BinDaySensorDescription(SensorEntityDescription):
    value: Callable[[BinDayData], Any]
    needs: str | None = None
    attrs: Callable[[BinDayData], dict[str, Any]] = lambda _d: {}


def _next(d: BinDayData) -> date | None:
    return d.collections[0].day if d.collections else None


def _next_attrs(d: BinDayData) -> dict[str, Any]:
    if not d.collections:
        return {}
    first = d.collections[0].day
    return {"bins": [c.bin for c in d.collections if c.day == first],
            "upcoming": [{"bin": c.bin, "date": c.day.isoformat()} for c in d.collections[:10]]}


def _last_lift_attrs(d: BinDayData) -> dict[str, Any]:
    if not d.lifts:
        return {}
    last = d.lifts[-1]
    return {"bin": last.material, "date": last.when.isoformat()}


def _invoice_attrs(d: BinDayData) -> dict[str, Any]:
    inv = d.invoice
    return {"date": inv.day.isoformat() if inv and inv.day else None, "number": inv.number if inv else None} if inv else {}


SENSORS = (
    BinDaySensorDescription(key="next_collection", translation_key="next_collection", device_class=SensorDeviceClass.DATE,
                           value=_next, attrs=_next_attrs),
    BinDaySensorDescription(key="last_lift_weight", translation_key="last_lift_weight", device_class=SensorDeviceClass.WEIGHT,
                           native_unit_of_measurement=UnitOfMass.KILOGRAMS, state_class=SensorStateClass.MEASUREMENT,
                           suggested_display_precision=1, needs=WEIGHTS, value=lambda d: d.lifts[-1].weight if d.lifts else None,
                           attrs=_last_lift_attrs),
    BinDaySensorDescription(key="balance", translation_key="balance", device_class=SensorDeviceClass.MONETARY,
                           native_unit_of_measurement=CURRENCY, suggested_display_precision=2, needs=BALANCE,
                            value=lambda d: d.account.balance),
    BinDaySensorDescription(key="last_invoice", translation_key="last_invoice", device_class=SensorDeviceClass.MONETARY,
                           native_unit_of_measurement=CURRENCY, suggested_display_precision=2, needs=INVOICES,
                           value=lambda d: d.invoice.amount if d.invoice else None, attrs=_invoice_attrs),
)


async def async_setup_entry(hass: HomeAssistant, entry: BinDayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    features = coordinator.provider.features
    async_add_entities(BinDaySensor(coordinator, d) for d in SENSORS if d.needs is None or d.needs in features)
    known: set[str] = set()

    @callback
    def add_bins() -> None:
        """A date sensor for each bin type, also for one that appears later."""
        new = [b for b in coordinator.data.bins if slug(b) not in known]
        known.update(slug(b) for b in new)
        if new:
            async_add_entities(BinDayBinSensor(coordinator, b) for b in new)
            if WEIGHTS in features:
                async_add_entities(BinDayBinWeightSensor(coordinator, b) for b in new)

    add_bins()
    entry.async_on_unload(coordinator.async_add_listener(add_bins))


class BinDaySensor(BinDayEntity, SensorEntity):
    entity_description: BinDaySensorDescription

    def __init__(self, coordinator: BinDayCoordinator, description: BinDaySensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.entity_description.attrs(self.coordinator.data)


class BinDayBinSensor(BinDayEntity, SensorEntity):
    """The next collection of one bin type."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_translation_key = "bin_collection"

    def __init__(self, coordinator: BinDayCoordinator, bin_: str) -> None:
        super().__init__(coordinator, f"bin_{slug(bin_)}")
        self._bin = bin_
        self._attr_translation_placeholders = {"bin": bin_}

    @property
    def native_value(self) -> date | None:
        return next((c.day for c in self.coordinator.data.collections if c.bin == self._bin), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        lifts = [x for x in self.coordinator.data.lifts if x.material == self._bin]
        if not lifts:
            return {"bin": self._bin}
        return {"bin": self._bin, "last_lift": lifts[-1].when.isoformat(), "last_weight_kg": lifts[-1].weight}


class BinDayBinWeightSensor(BinDayEntity, SensorEntity):
    """What one bin type weighed the last time it was emptied; its past lifts go into the statistics, for the graph."""

    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_translation_key = "bin_weight"

    def __init__(self, coordinator: BinDayCoordinator, bin_: str) -> None:
        super().__init__(coordinator, f"bin_{slug(bin_)}_weight")
        self._bin = bin_
        self._attr_translation_placeholders = {"bin": bin_}
        self._written: set[datetime] = set()

    def _lifts(self) -> list[Lift]:
        return [x for x in self.coordinator.data.lifts if x.material == self._bin and x.weight is not None]

    def _write_history(self) -> None:
        new = [x for x in self._lifts() if x.when not in self._written]
        if new and import_weights(self.hass, self.entity_id, new):
            self._written.update(x.when for x in new)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._write_history()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._write_history()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float | None:
        lifts = self._lifts()
        return lifts[-1].weight if lifts else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        lifts = self._lifts()
        if not lifts:
            return {"bin": self._bin}
        return {"bin": self._bin, "date": lifts[-1].when.isoformat(), "lifts": len(lifts),
                "history": [{"date": x.when.date().isoformat(), "kg": x.weight} for x in lifts[-12:]]}
