# TECH ST-480 / ST-500 — Home Assistant Integration

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![GitHub release](https://img.shields.io/github/release/Martin-Humr707/tech_st500.svg)](https://github.com/Martin-Humr707/tech_st500/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Custom integration for Home Assistant to monitor **TECH ST-480** and **ST-500** boiler controllers via the built-in web module.

---

## Features

- Real-time monitoring of boiler state, temperatures, pumps, fans and valves
- Automatic sensor discovery based on register definitions
- Short gaps in register data are bridged with the last value (up to 5 minutes)
- Configurable polling interval
- Outdoor temperature calibration offset
- Dynamic entity icons based on boiler state

## Supported devices

| Device | Status |
|--------|--------|
| TECH ST-480 | ✅ Tested |
| TECH ST-500 (web module) | ✅ Tested |

## Requirements

- Home Assistant **2024.12** or newer
- TECH ST-480 / ST-500 controller with the **ST-500 web module** connected to your local network
- HTTP access to the web module (default port 80)

---

## Installation

### Via HACS (recommended)

1. Open HACS in Home Assistant
2. Go to **Integrations** → three-dot menu → **Custom repositories**
3. Add `https://github.com/Martin-Humr707/tech_st500` as an **Integration**
4. Find **TECH ST-480 / ST-500** and click **Download**
5. Restart Home Assistant

### Manual

1. Copy the `custom_components/st480` folder to your HA `config/custom_components/` directory
2. Restart Home Assistant

---

## Configuration

1. Go to **Settings → Devices & Services → Add integration**
2. Search for **TECH ST-480**
3. Fill in:
   - **Host** — IP address of the ST-500 web module (e.g. `192.168.1.100`)
   - **Username** — HTTP Basic Auth username (default: `user`)
   - **Password** — HTTP Basic Auth password
   - **Scan interval** — polling interval in seconds (default: 5, minimum: 2)
   - **Outdoor temperature offset** — calibration offset in °C (default: 0.0)

### Reconfiguration

After setup you can adjust the scan interval and outdoor temperature offset anytime via:
**Settings → Devices & Services → TECH ST-480 → Configure**

---

## Sensors

| Sensor | Unit | Notes |
|--------|------|-------|
| Boiler state | — | Text description + raw code attribute |
| Boiler outlet temperature | °C | |
| Boiler setpoint temperature | °C | |
| DHW temperature | °C | |
| DHW setpoint | °C | |
| Outdoor temperature | °C | Offset calibration supported |
| Flue gas temperature | °C | Optional sensor |
| Feeder temperature | °C | |
| Fan speed | % | |
| Fuel level | % | |
| Remaining heating time | d | |
| Feeder / Fan / Pump running | — | Binary status |
| Valve opening / setpoint / temperature | % / °C | |
| And more… | | |

---

## Coal tracking

The controller computes its fuel level from screw rotation, between the "full" and "empty" points calibrated in its service menu. The integration turns that into kilograms and also covers what the controller does not know: coal added without confirming "full", and the reserve burnt after it reports 0 %.

Set these under **Configure**, they cannot be read from the controller:

| Setting | Default |
|---------|---------|
| Coal between controller "full" and "empty" | 225 kg |
| Coal left at controller "empty" | 25 kg |
| Coal in one bucket | 20 kg |
| Announce refill before the reserve | 24 h |

- **Coal added / Coal added at / Save added coal** record coal thrown in without confirming "full", also afterwards. **Undo last added coal** takes the last record back.
- The same is available to automations and voice as the `st480.add_coal` action (`amount`, optional `time`).
- Confirming "full" on the controller sets the hopper to full and closes older records.
- Consumption rate and remaining hours appear after about 6 hours of running. Below 0 % coal is estimated from feeder running time, which is learnt while the level is above 0 %.

---

## Changing temperatures

Off by default. Turn on **Allow changing temperatures** under **Configure** to get the boiler, DHW and valve setpoints as editable numbers. Nothing else is ever written. Limits are read from the controller, and every change is read back to confirm it.

If the web module uses another login for changes, enter it in the same dialog.

---

## License

This project is licensed under the [MIT License](LICENSE).

## Disclaimer

This integration is not affiliated with or endorsed by TECH Controllers. Use at your own risk.
