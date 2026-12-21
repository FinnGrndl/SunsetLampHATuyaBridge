"""Shared base for the fan-light profile entities."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import TuyaBeaconConfigEntry
from .const import DOMAIN


class TuyaBeaconFanlightEntity(CoordinatorEntity):
    """Optimistic entity backed by the bridge's stored datapoints."""

    _attr_has_entity_name = True
    _attr_assumed_state = True
    _suffix = ""

    def __init__(self, entry: TuyaBeaconConfigEntry) -> None:
        super().__init__(entry.runtime_data.coordinator)
        self._entry = entry
        mac = str(self.coordinator.data.get("target_mac", entry.unique_id or "tuya_beacon"))
        base = mac.replace(":", "").lower()
        self._attr_unique_id = f"{base}{self._suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, base)},
            name=entry.title,
            manufacturer="Tuya",
            model="P2 Beacon Fan Light",
        )

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.data.get("ready"))

    @property
    def datapoints(self) -> dict[str, Any]:
        value = self.coordinator.data.get("datapoints")
        return value if isinstance(value, dict) else {}

    async def _write(self, values: dict[str, Any]) -> None:
        result = await self._entry.runtime_data.api.set_datapoints(values)
        data = dict(self.coordinator.data)
        data["datapoints"] = result["datapoints"]
        sequences = result.get("sequences")
        if isinstance(sequences, list) and sequences:
            data["command_counter"] = sequences[-1]
        self.coordinator.async_set_updated_data(data)
