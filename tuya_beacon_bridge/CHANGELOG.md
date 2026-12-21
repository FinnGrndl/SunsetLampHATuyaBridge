# Changelog

## Unreleased

- Add `device_profile` (`lamp` default, `fanlight`).
- With `fanlight`, automatic OFF/ON training tries every boolean datapoint id
  (1-255) as the power command, stores the learned `power_dp` next to the
  beacon key and node ID, and logs decoded phone frames (datapoint id, type,
  value) to help discover a device's datapoints. The `lamp` profile is
  unchanged.
- Encode bool, value, enum and raw-colour datapoints and send one P2 frame
  per datapoint, as the phone app does.
- Add the token-authenticated `POST /v1/datapoints` endpoint; report
  `profile`, `power_dp` and `datapoints` in the bridge status.

## 0.3.2

- Add `tx_power_dbm` to request a per-advertisement transmit power (default
  `7` dBm) without changing the adapter's global power.
- Add `force_legacy_advertising` as a compatibility mode that uses the older
  legacy MGMT command instead of the interval-aware extended path.
- Report both settings in the bridge status.

## 0.3.0

- Add automatic, local Beacon Key and target-node training from Smart Life OFF
  and ON commands.
- Combine power and colour/brightness into one P2 packet.
- Reduce the default advertising window from 1.2 seconds to 0.35 seconds.
- Request an explicit 100 ms advertising interval, with a legacy-kernel fallback.
- Add aarch64 support and public repository metadata.
- Keep existing manual OFF/ON capture configuration as a migration path.

## 0.2.1

- Implement the verified Tuya P2 Beacon XXTEA and XOR-mask protocol.
- Add safe shared scanning and dedicated advertising-instance handling.
