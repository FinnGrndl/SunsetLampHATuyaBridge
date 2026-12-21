"""Fan beep switch for the fan-light profile."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TuyaBeaconConfigEntry
from .const import PROFILE_FANLIGHT
from .entity import TuyaBeaconFanlightEntity


async def async_setup_entry(
    _hass: Any,
    entry: TuyaBeaconConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.coordinator.data.get("profile") == PROFILE_FANLIGHT:
        async_add_entities([TuyaBeaconFanBeep(entry)])


class TuyaBeaconFanBeep(TuyaBeaconFanlightEntity, SwitchEntity):
    _attr_name = "Fan beep"
    _attr_entity_category = EntityCategory.CONFIG
    _suffix = "_fan_beep"

    @property
    def is_on(self) -> bool:
        return bool(self.datapoints.get("fan_beep"))

    async def async_turn_on(self, **_kwargs: Any) -> None:
        await self._write({"fan_beep": True})

    async def async_turn_off(self, **_kwargs: Any) -> None:
        await self._write({"fan_beep": False})
