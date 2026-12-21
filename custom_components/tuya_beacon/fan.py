"""Optimistic fan entity for the fan-light profile."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TuyaBeaconConfigEntry
from .const import PROFILE_FANLIGHT
from .entity import TuyaBeaconFanlightEntity
from .fanlight import FAN_DIRECTIONS, FAN_PRESETS


async def async_setup_entry(
    _hass: Any,
    entry: TuyaBeaconConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.coordinator.data.get("profile") == PROFILE_FANLIGHT:
        async_add_entities([TuyaBeaconFan(entry)])


class TuyaBeaconFan(TuyaBeaconFanlightEntity, FanEntity):
    _attr_name = "Fan"
    _suffix = "_fan"
    _attr_speed_count = 100
    _attr_preset_modes = FAN_PRESETS
    _attr_supported_features = (
        FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
        | FanEntityFeature.SET_SPEED
        | FanEntityFeature.DIRECTION
        | FanEntityFeature.PRESET_MODE
    )

    @property
    def is_on(self) -> bool:
        return bool(self.datapoints.get("fan_switch"))

    @property
    def percentage(self) -> int | None:
        if not self.is_on:
            return 0
        speed = self.datapoints.get("fan_speed")
        return speed if isinstance(speed, int) else None

    @property
    def preset_mode(self) -> str | None:
        return self.datapoints.get("fan_mode")

    @property
    def current_direction(self) -> str | None:
        return self.datapoints.get("fan_direction")

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **_kwargs: Any,
    ) -> None:
        values: dict[str, Any] = {"fan_switch": True}
        if preset_mode is not None:
            values["fan_mode"] = preset_mode
        if percentage is not None:
            values["fan_speed"] = max(1, min(100, percentage))
        await self._write(values)

    async def async_turn_off(self, **_kwargs: Any) -> None:
        await self._write({"fan_switch": False})

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage <= 0:
            await self.async_turn_off()
        else:
            await self.async_turn_on(percentage=percentage)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self._write({"fan_mode": preset_mode})

    async def async_set_direction(self, direction: str) -> None:
        if direction not in FAN_DIRECTIONS:
            raise ValueError(f"unsupported direction: {direction}")
        await self._write({"fan_direction": direction})
