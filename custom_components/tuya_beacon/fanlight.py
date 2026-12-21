"""Pure value mapping for the fan-light profile (no Home Assistant imports)."""

from __future__ import annotations

from typing import Any

MIN_KELVIN = 2700  # temp_value 0 (warm)
MAX_KELVIN = 6500  # temp_value 1000 (cold)
BRIGHT_MIN = 10
BRIGHT_MAX = 1000
TEMP_MAX = 1000
FAN_PRESETS = ["fresh", "nature"]
FAN_DIRECTIONS = ("forward", "reverse")


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def brightness_to_dp(brightness: int) -> int:
    """Map Home Assistant brightness 1..255 to bright_value 10..1000."""
    return _clamp(round(brightness * BRIGHT_MAX / 255), BRIGHT_MIN, BRIGHT_MAX)


def dp_to_brightness(value: int) -> int:
    return _clamp(round(value * 255 / BRIGHT_MAX), 1, 255)


def kelvin_to_dp(kelvin: int) -> int:
    """Map a colour temperature in Kelvin to temp_value (0 warm .. 1000 cold)."""
    kelvin = _clamp(kelvin, MIN_KELVIN, MAX_KELVIN)
    return round((kelvin - MIN_KELVIN) * TEMP_MAX / (MAX_KELVIN - MIN_KELVIN))


def dp_to_kelvin(value: int) -> int:
    return MIN_KELVIN + round(_clamp(value, 0, TEMP_MAX) * (MAX_KELVIN - MIN_KELVIN) / TEMP_MAX)


def mirror_hue(hue: float) -> int:
    """Mirror the hue wheel (green and blue are swapped on this lamp); it is its own inverse."""
    return round(360 - hue) % 360


def light_colour_datapoints(
    current: dict[str, Any], hue: float, saturation: float, brightness: int | None
) -> dict[str, Any]:
    """Datapoints for a colour: HA hue 0..360 / saturation 0..100 to the raw HSV."""
    if brightness is not None:
        value = brightness_to_dp(brightness)
    else:
        known = current.get("colour_data")
        value = known[2] if isinstance(known, list) and len(known) == 3 else BRIGHT_MAX
    return {
        "switch_led": True,
        "work_mode": "colour",
        "colour_data": [mirror_hue(hue), _clamp(round(saturation * 10), 0, 1000), value],
    }


def light_on_datapoints(
    current: dict[str, Any], brightness: int | None, kelvin: int | None
) -> dict[str, Any]:
    """Datapoints for turning the light on; forces white mode when needed."""
    values: dict[str, Any] = {"switch_led": True}
    if brightness is not None or kelvin is not None or current.get("work_mode") != "white":
        values["work_mode"] = "white"
    if brightness is not None:
        values["bright_value"] = brightness_to_dp(brightness)
    if kelvin is not None:
        values["temp_value"] = kelvin_to_dp(kelvin)
    return values
