from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import logging
from pathlib import Path

import pytest
from tuya_beacon_bridge.bridge import BridgeConfig, TuyaBeaconBridge
from tuya_beacon_bridge.profiles import PROFILES
from tuya_beacon_bridge.protocol import (
    ProtocolError,
    build_p2_frame,
    decode_datapoints,
    dp_bool,
    dp_enum,
    dp_on_off,
    dp_value,
    parse_p2_frame,
    split_datapoints,
)

LOCAL_KEY = b"YOURLOCALKEY1234"
BEACON_KEY = bytes.fromhex("00112233445566778899aabbccddeeff")

_spec = importlib.util.spec_from_file_location(
    "fanlight_mapping",
    Path(__file__).parents[1] / "custom_components" / "tuya_beacon" / "fanlight.py",
)
assert _spec is not None and _spec.loader is not None
mapping = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mapping)


def _config(path: Path, profile: str = "fanlight") -> BridgeConfig:
    return BridgeConfig(
        target_mac="02:00:00:00:00:04",
        local_key=LOCAL_KEY,
        beacon_key=BEACON_KEY,
        api_token="a" * 24,
        target_node_id=4,
        source_id=0x7FFE,
        controller_index=0,
        scan_enabled=True,
        advertising_instance=12,
        advertising_interval_ms=100,
        tx_power_dbm=7,
        force_legacy_advertising=False,
        transmit_seconds=0.01,
        control_enabled=True,
        listen_host="127.0.0.1",
        listen_port=8099,
        state_path=path,
        provisioning_path=path.with_name("provisioning.json"),
        confirmation_source="test_captures",
        device_profile=profile,
    )


class RecordingAdvertiser:
    def __init__(self) -> None:
        self.emitted: list[bytes] = []

    def emit(self, advertising_data: bytes) -> None:
        self.emitted.append(advertising_data)


def _payloads(advertiser: RecordingAdvertiser) -> list[bytes]:
    payloads = []
    for data in advertiser.emitted:
        frame = parse_p2_frame(data[5:], encryption_key=LOCAL_KEY, beacon_key=BEACON_KEY)
        assert frame is not None
        payloads.append(frame.payload)
    return payloads


def test_compact_encoding_of_value_enum_and_bool() -> None:
    assert dp_bool(60, True).hex() == "3c1101"
    assert dp_bool(1, False) == dp_on_off(False)
    assert dp_value(22, 1000).hex() == "16240000" + "03e8"
    assert dp_value(23, 0).hex() == "172400000000"
    assert dp_enum(21, 0).hex() == "154100"
    assert dp_enum(63, 1).hex() == "3f4101"


def test_encoded_datapoints_decode_to_tuya_types() -> None:
    payload = dp_bool(20, True) + dp_value(22, 500) + dp_enum(21, 0)
    assert decode_datapoints(payload.ljust(16, b"\x00")) == {
        20: (1, b"\x01"),
        22: (2, (500).to_bytes(4, "big")),
        21: (4, b"\x00"),
    }


def test_encoders_reject_out_of_range_input() -> None:
    with pytest.raises(ProtocolError):
        dp_bool(0, True)
    with pytest.raises(ProtocolError):
        dp_value(22, -1)
    with pytest.raises(ProtocolError):
        dp_value(22, 1 << 32)
    with pytest.raises(ProtocolError):
        dp_enum(21, 256)


def test_split_datapoints_fills_16_byte_blocks_in_order() -> None:
    items = [dp_bool(20, True), dp_enum(21, 0), dp_value(22, 500), dp_value(23, 100)]
    groups = split_datapoints(items)
    assert [len(b"".join(group)) for group in groups] == [12, 6]
    assert [item for group in groups for item in group] == items
    assert split_datapoints([]) == []


def test_fanlight_known_answer_frame() -> None:
    payload = dp_bool(20, True) + dp_enum(21, 0) + dp_value(22, 500)
    assert payload.hex() == "141101" + "154100" + "162400" + "0001f4"
    packet = build_p2_frame(
        source_id="1234",
        destination_id="0004",
        sequence=0x42,
        payload=payload,
        local_key=LOCAL_KEY,
        beacon_key=BEACON_KEY,
    )
    # Pinned from this implementation (existing crypto helpers); unverified on hardware.
    assert packet.hex() == "0b1234000400420570c67dbe6221eb6dc5c6f8702363a8a4a3d0"
    frame = parse_p2_frame(packet, encryption_key=LOCAL_KEY, beacon_key=BEACON_KEY)
    assert frame is not None
    assert frame.payload == payload.ljust(16, b"\x00")


def test_default_profile_is_lamp_and_unknown_profile_is_rejected(tmp_path: Path) -> None:
    options = {
        "target_mac": "02:00:00:00:00:04",
        "local_key": LOCAL_KEY.decode(),
        "api_token": "a" * 24,
    }
    assert BridgeConfig.from_options(options, tmp_path).device_profile == "lamp"
    options["device_profile"] = "fanlight"
    assert BridgeConfig.from_options(options, tmp_path).device_profile == "fanlight"
    options["device_profile"] = "nope"
    with pytest.raises(ValueError, match="unknown device profile"):
        BridgeConfig.from_options(options, tmp_path)


def test_profile_datapoint_ids_match_thing_model() -> None:
    ids = {code: point.dp_id for code, point in PROFILES["fanlight"].items()}
    assert ids == {
        "switch_led": 20,
        "work_mode": 21,
        "bright_value": 22,
        "temp_value": 23,
        "fan_switch": 60,
        "fan_mode": 61,
        "fan_speed": 62,
        "fan_direction": 63,
        "fan_beep": 66,
        "colour_data": 104,
    }


def test_set_datapoints_sends_one_frame_per_datapoint(tmp_path: Path) -> None:
    bridge = TuyaBeaconBridge(_config(tmp_path / "state.json"))
    advertiser = RecordingAdvertiser()
    bridge.advertiser = advertiser  # type: ignore[assignment]

    result = bridge.set_datapoints(
        {
            "datapoints": {
                "switch_led": True,
                "work_mode": "white",
                "bright_value": 500,
                "temp_value": 250,
            }
        }
    )

    assert result["sequences"] == [0, 1, 2, 3]
    assert result["datapoints"] == {
        "switch_led": True,
        "work_mode": "white",
        "bright_value": 500,
        "temp_value": 250,
    }
    assert _payloads(advertiser) == [
        bytes.fromhex("141101").ljust(16, b"\x00"),
        bytes.fromhex("154100").ljust(16, b"\x00"),
        bytes.fromhex("1624000001f4").ljust(16, b"\x00"),
        bytes.fromhex("17240000" "00fa").ljust(16, b"\x00"),
    ]
    status = bridge.status()
    assert status["profile"] == "fanlight"
    assert status["datapoints"]["temp_value"] == 250
    assert status["command_counter"] == 3


def test_set_datapoints_fan_values_and_enum_index(tmp_path: Path) -> None:
    bridge = TuyaBeaconBridge(_config(tmp_path / "state.json"))
    advertiser = RecordingAdvertiser()
    bridge.advertiser = advertiser  # type: ignore[assignment]

    result = bridge.set_datapoints(
        {"datapoints": {"fan_switch": True, "fan_speed": 40, "fan_mode": 1, "fan_direction": "reverse"}}
    )

    assert result["sequences"] == [0, 1, 2, 3]
    assert result["datapoints"]["fan_mode"] == "nature"
    assert _payloads(advertiser) == [
        bytes.fromhex("3c1101").ljust(16, b"\x00"),
        bytes.fromhex("3e2400000028").ljust(16, b"\x00"),
        bytes.fromhex("3d4101").ljust(16, b"\x00"),
        bytes.fromhex("3f4101").ljust(16, b"\x00"),
    ]


@pytest.mark.parametrize(
    "datapoints",
    [
        {},
        {"unknown": True},
        {"bright_value": 9},
        {"bright_value": 1001},
        {"fan_speed": 0},
        {"fan_speed": True},
        {"switch_led": 1},
        {"work_mode": "disco"},
        {"fan_direction": 2},
    ],
)
def test_set_datapoints_rejects_invalid_input_without_transmitting(
    tmp_path: Path, datapoints: dict
) -> None:
    bridge = TuyaBeaconBridge(_config(tmp_path / "state.json"))
    advertiser = RecordingAdvertiser()
    bridge.advertiser = advertiser  # type: ignore[assignment]
    with pytest.raises(ValueError):
        bridge.set_datapoints({"datapoints": datapoints})
    assert advertiser.emitted == []
    assert bridge.status()["command_counter"] == -1


def test_profiles_do_not_cross_command_paths(tmp_path: Path) -> None:
    lamp = TuyaBeaconBridge(_config(tmp_path / "lamp.json", "lamp"))
    with pytest.raises(ValueError, match="no generic datapoints"):
        lamp.set_datapoints({"datapoints": {"switch_led": True}})
    fan = TuyaBeaconBridge(_config(tmp_path / "fan.json"))
    with pytest.raises(ValueError, match="datapoints"):
        fan.command({"state": "on"})


def test_brightness_and_colour_temperature_mapping() -> None:
    assert mapping.brightness_to_dp(1) == 10
    assert mapping.brightness_to_dp(255) == 1000
    assert mapping.dp_to_brightness(10) == 3
    assert mapping.dp_to_brightness(1000) == 255
    assert mapping.kelvin_to_dp(2700) == 0
    assert mapping.kelvin_to_dp(6500) == 1000
    assert mapping.kelvin_to_dp(1000) == 0
    assert mapping.kelvin_to_dp(4600) == 500
    assert mapping.dp_to_kelvin(0) == 2700
    assert mapping.dp_to_kelvin(1000) == 6500


def test_light_on_forces_white_mode_unless_known() -> None:
    assert mapping.light_on_datapoints({}, None, None) == {
        "switch_led": True,
        "work_mode": "white",
    }
    assert mapping.light_on_datapoints({"work_mode": "white"}, None, None) == {"switch_led": True}
    assert mapping.light_on_datapoints({"work_mode": "scene"}, 255, 4600) == {
        "switch_led": True,
        "work_mode": "white",
        "bright_value": 1000,
        "temp_value": 500,
    }
    assert list(mapping.light_on_datapoints({"work_mode": "white"}, 128, None)) == [
        "switch_led",
        "work_mode",
        "bright_value",
    ]


def _training_config(path: Path, profile: str) -> BridgeConfig:
    return dataclasses.replace(
        _config(path, profile), beacon_key=None, target_node_id=None
    )


def _phone_frame(payload: bytes, sequence: int) -> bytes:
    return build_p2_frame(
        source_id="1234",
        destination_id="0004",
        sequence=sequence,
        payload=payload,
        local_key=LOCAL_KEY,
        beacon_key=BEACON_KEY,
    )


def test_fanlight_training_learns_power_dp(tmp_path: Path, caplog) -> None:
    caplog.set_level(logging.INFO)
    config = _training_config(tmp_path / "state.json", "fanlight")
    bridge = TuyaBeaconBridge(config)
    bridge.on_packet(_phone_frame(dp_bool(20, False), 1), "AA")
    assert bridge.status()["protocol_confirmed"] is False
    assert "observed OFF on DP 20" in caplog.text
    bridge.on_packet(_phone_frame(dp_bool(20, True), 2), "AA")
    status = bridge.status()
    assert status["protocol_confirmed"] is True
    assert status["power_dp"] == 20
    assert status["target_node_id"] == "0004"

    restored = TuyaBeaconBridge(config)
    assert restored.status()["power_dp"] == 20
    assert restored.status()["protocol_confirmed"] is True

    secrets = [LOCAL_KEY.decode(), BEACON_KEY.hex(), _phone_frame(dp_bool(20, True), 2).hex()]
    for record in caplog.records:
        message = record.getMessage()
        assert not any(secret in message for secret in secrets)


def test_fanlight_training_requires_same_dp_for_both_states(tmp_path: Path) -> None:
    bridge = TuyaBeaconBridge(_training_config(tmp_path / "state.json", "fanlight"))
    bridge.on_packet(_phone_frame(dp_bool(20, False), 1), "AA")
    bridge.on_packet(_phone_frame(dp_bool(60, True), 2), "AA")
    assert bridge.status()["protocol_confirmed"] is False


def test_lamp_training_ignores_non_dp1_commands(tmp_path: Path) -> None:
    bridge = TuyaBeaconBridge(_training_config(tmp_path / "state.json", "lamp"))
    bridge.on_packet(_phone_frame(dp_bool(20, False), 1), "AA")
    bridge.on_packet(_phone_frame(dp_bool(20, True), 2), "AA")
    assert bridge.status()["protocol_confirmed"] is False
    assert bridge.status()["power_dp"] is None


def test_lamp_training_still_works_and_stores_no_power_dp(tmp_path: Path) -> None:
    config = _training_config(tmp_path / "state.json", "lamp")
    bridge = TuyaBeaconBridge(config)
    bridge.on_packet(_phone_frame(dp_on_off(False), 1), "AA")
    bridge.on_packet(_phone_frame(dp_on_off(True), 2), "AA")
    assert bridge.status()["protocol_confirmed"] is True
    assert "power_dp" not in json.loads(config.provisioning_path.read_text(encoding="utf-8"))


def test_old_provisioning_file_loads_without_power_dp(tmp_path: Path) -> None:
    config = _training_config(tmp_path / "state.json", "fanlight")
    config.provisioning_path.write_text(
        json.dumps(
            {
                "version": 1,
                "local_key_fingerprint": hashlib.sha256(LOCAL_KEY).hexdigest(),
                "beacon_key": BEACON_KEY.hex(),
                "target_node_id": "0004",
            }
        ),
        encoding="utf-8",
    )
    status = TuyaBeaconBridge(config).status()
    assert status["protocol_confirmed"] is True
    assert status["power_dp"] is None


def test_learned_power_dp_is_used_for_switch_led(tmp_path: Path) -> None:
    config = _training_config(tmp_path / "state.json", "fanlight")
    bridge = TuyaBeaconBridge(config)
    bridge.on_packet(_phone_frame(dp_bool(14, False), 1), "AA")
    bridge.on_packet(_phone_frame(dp_bool(14, True), 2), "AA")
    advertiser = RecordingAdvertiser()
    bridge.advertiser = advertiser  # type: ignore[assignment]
    bridge.set_datapoints({"datapoints": {"switch_led": True}})
    assert _payloads(advertiser)[0].startswith(dp_bool(14, True))


def test_phone_frame_log_shows_datapoints_without_secrets(tmp_path: Path, caplog) -> None:
    caplog.set_level(logging.INFO)
    bridge = TuyaBeaconBridge(_config(tmp_path / "state.json"))
    bridge.on_packet(_phone_frame(dp_bool(14, True) + dp_value(3, 500), 1), "AA")
    assert "Phone frame: dp14 type=bool value=01, dp3 type=value value=000001f4" in caplog.text
    assert BEACON_KEY.hex() not in caplog.text
    assert LOCAL_KEY.decode() not in caplog.text


def test_hsv_colour_datapoint_encoding() -> None:
    from tuya_beacon_bridge.profiles import get_profile

    point = get_profile("fanlight")["colour_data"]
    assert point.encode([240, 1000, 1000]) == bytes.fromhex("6806" "00f0" "03e8" "03e8")
    assert point.encode([0, 1000, 1000]) == bytes.fromhex("6806" "0000" "03e8" "03e8")
    with pytest.raises(ValueError):
        point.normalize([361, 0, 0])


def test_colour_hue_is_mirrored_for_swapped_green_and_blue() -> None:
    mirror_hue = mapping.mirror_hue
    light_colour_datapoints = mapping.light_colour_datapoints

    assert [mirror_hue(h) for h in (0, 60, 120, 240, 360)] == [0, 300, 240, 120, 0]
    assert light_colour_datapoints({}, 240, 100, None)["colour_data"] == [120, 1000, 1000]
