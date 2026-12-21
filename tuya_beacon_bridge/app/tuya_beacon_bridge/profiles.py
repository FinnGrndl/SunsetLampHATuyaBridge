"""Selectable datapoint maps for supported Tuya P2 Beacon device types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .protocol import ProtocolError, dp_bool, dp_enum, dp_hsv_raw, dp_value

DEFAULT_PROFILE = "lamp"


@dataclass(frozen=True, slots=True)
class Datapoint:
    """One writable datapoint of a device profile."""

    dp_id: int
    code: str
    kind: str  # "bool", "value", "enum" or "hsv" (raw colour: [hue, saturation, value])
    minimum: int = 0
    maximum: int = 0
    options: tuple[str, ...] = ()

    def normalize(self, value: Any) -> bool | int | str:
        """Validate a JSON value and return its canonical form."""
        if self.kind == "bool":
            if not isinstance(value, bool):
                raise ValueError(f"{self.code} must be true or false")
            return value
        if self.kind == "hsv":
            if (
                not isinstance(value, (list, tuple))
                or len(value) != 3
                or any(isinstance(item, bool) or not isinstance(item, int) for item in value)
            ):
                raise ValueError(f"{self.code} must be [hue, saturation, value] as integers")
            hue, saturation, brightness = value
            if not 0 <= hue <= 360 or not 0 <= saturation <= 1000 or not 0 <= brightness <= 1000:
                raise ValueError(f"{self.code}: hue 0-360, saturation and value 0-1000")
            return [hue, saturation, brightness]
        if self.kind == "value":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{self.code} must be an integer")
            if not self.minimum <= value <= self.maximum:
                raise ValueError(f"{self.code} must be between {self.minimum} and {self.maximum}")
            return value
        if isinstance(value, str) and value in self.options:
            return value
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < len(self.options):
            return self.options[value]
        raise ValueError(f"{self.code} must be one of {', '.join(self.options)}")

    def encode(self, value: Any) -> bytes:
        """Encode a value in Tuya's compact datapoint format."""
        value = self.normalize(value)
        if self.kind == "bool":
            return dp_bool(self.dp_id, bool(value))
        if self.kind == "value":
            return dp_value(self.dp_id, int(value))
        if self.kind == "hsv":
            return dp_hsv_raw(self.dp_id, *value)
        return dp_enum(self.dp_id, self.options.index(str(value)))


# "lamp" keeps the original verified behaviour (DP 1 and DP 11 through the
# light command) and has no generic datapoints.
# "fanlight" follows the cloud thing model of a category "fsd" ceiling fan
# light, verified on one device (power is learned during training).
PROFILES: dict[str, dict[str, Datapoint]] = {
    DEFAULT_PROFILE: {},
    "fanlight": {
        point.code: point
        for point in (
            Datapoint(20, "switch_led", "bool"),
            Datapoint(21, "work_mode", "enum", options=("white", "colour", "scene", "music")),
            Datapoint(22, "bright_value", "value", 10, 1000),
            Datapoint(23, "temp_value", "value", 0, 1000),
            Datapoint(60, "fan_switch", "bool"),
            Datapoint(61, "fan_mode", "enum", options=("fresh", "nature")),
            Datapoint(62, "fan_speed", "value", 1, 100),
            Datapoint(63, "fan_direction", "enum", options=("forward", "reverse")),
            Datapoint(66, "fan_beep", "bool"),
            Datapoint(104, "colour_data", "hsv"),
        )
    },
}


def get_profile(name: str) -> dict[str, Datapoint]:
    try:
        return PROFILES[name]
    except KeyError as err:
        raise ProtocolError(f"unknown device profile: {name}") from err
