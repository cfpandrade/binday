"""The weights of past collections into Home Assistant's statistics, so a graph shows them from the start.

The provider tells the date and weight of every past lift; the recorder would only know them from the
day the integration was installed. Each lift is written as the hourly statistic of its bin's weight
sensor, at the hour it happened.
"""

from __future__ import annotations

from collections.abc import Iterable
import logging

from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.const import UnitOfMass
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .models import Lift

_LOGGER = logging.getLogger(__name__)


def import_weights(hass: HomeAssistant, statistic_id: str, lifts: Iterable[Lift]) -> int:
    """Writes the lifts with a weight as hourly statistics of `statistic_id`; how many."""
    if "recorder" not in hass.config.components:
        return 0
    rows: dict[object, float] = {}
    for lift in lifts:
        if lift.weight is None:
            continue
        when = lift.when if lift.when.tzinfo else lift.when.replace(tzinfo=dt_util.get_default_time_zone())
        rows[dt_util.as_utc(when).replace(minute=0, second=0, microsecond=0)] = lift.weight
    if not rows:
        return 0
    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.ARITHMETIC,
        has_sum=False,
        name=None,
        source="recorder",
        statistic_id=statistic_id,
        unit_class="mass",
        unit_of_measurement=UnitOfMass.KILOGRAMS,
    )
    async_import_statistics(hass, metadata, [StatisticData(start=start, mean=w, min=w, max=w) for start, w in sorted(rows.items())])
    _LOGGER.debug("%s: %d past lifts written to the statistics", statistic_id, len(rows))
    return len(rows)
