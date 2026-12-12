# FlashForge 3D Printer

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

[![hacs][hacsbadge]][hacs]

_Integration for FlashForge 3D printers in Home Assistant._

Requires Home Assistant 2024.11 or newer. This is a fork of [joseffallman/hass_flashforge](https://github.com/joseffallman/hass_flashforge), the original integration by Josef Fällman.

## Features

The integration creates a Home Assistant device for each printer and exposes the following entities and controls, depending on the printer model and connection protocol:

| Platform | Features |
| --- | --- |
| Sensors | Bed and extruder current/target temperatures; printer status; print progress, file and layer information. The HTTP API also provides time remaining and print duration, door state and error code, job and lifetime filament usage, lifetime print time, print speed, speed factor, infill, and material information. Optional diagnostic sensors include nozzle size, Z offset, free storage, auto shutdown, fan speeds, print-head position and TVOC. |
| Camera | Live printer camera stream and still images, when supported by the printer. |
| Buttons | Pause, resume, abort, print the selected file, and (on supported printers) clear the build plate. |
| Select | File list for selecting a stored printer file to print. |
| Light | Control the printer's built-in light, when supported. |

Some sensors are created only when the printer reports the corresponding data. Fan, position and TVOC diagnostics are disabled by default; enable them from the entity settings if desired. Diagnostic data is also available on the device page through **Download diagnostics**. Sensitive values such as the serial number, check code, IP address and MAC address are removed from the downloaded diagnostics.

## Installation

### HACS

1. In HACS, open the menu and choose **Custom repositories**.
2. Add `tombanbury-cyber/hass_flashforge` with the category **Integration**.
3. Install FlashForge and restart Home Assistant.

### Manual installation

1. Open your Home Assistant configuration directory (the one containing `configuration.yaml`).
2. Create `custom_components/flashforge` if it does not exist.
3. Copy all files from this repository's `custom_components/flashforge/` directory into it.
4. Restart Home Assistant.

## Setup

1. In Home Assistant, go to **Settings → Devices & services → Add integration** and search for **FlashForge**.
2. Enter the printer's IP address and port, or leave the address empty to discover printers on your network. If multiple unconfigured printers are found, select one; repeat setup to add others.
3. For supported Adventurer 5M, 5M Pro and AD5X printers, choose whether to use the newer HTTP API by entering the check code shown on the printer under **Settings** (Network or About). Leave the check code empty to use the legacy connection on port 8899.

The Adventurer 5M, 5M Pro and AD5X support the newer HTTP API on port 8898 as well as the legacy protocol on port 8899. Using the check code enables additional data and controls, including material station slots on the AD5X, active material and colour, filament statistics, and the clear-platform button. The HTTP API lists only files most recently used on the printer.

To change an existing printer's connection, open the integration and choose **Reconfigure**. Enter the check code to switch to HTTP, or leave it empty to use the legacy protocol. Existing entities are retained. If the check code changes, Home Assistant will ask you to enter the updated code.

## Using multiple printers

Each printer is a separate device. Services support a device, entity or area target; select the intended printer when more than one is configured. Without a target, a service can use the only loaded printer, preserving single-printer automations. For example:

```yaml
action: flashforge.print_file
target:
  device_id: <your printer's device id>
data:
  file_name: benchy.gcode
```

## Services

The `flashforge` services are:

| Service | Description |
| --- | --- |
| `flashforge.pause` | Pause the current print. |
| `flashforge.continue_print` | Resume the current print. |
| `flashforge.abort` | Abort the current print. |
| `flashforge.get_file_names` | Return the names of files stored on the printer. This service returns a response containing a `files` list. |
| `flashforge.print_file` | Print a stored file. Requires `file_name` (without the `/data/` prefix); the printer must be ready. |

Example to list files in an automation or script:

```yaml
action: flashforge.get_file_names
target:
  device_id: <your printer's device id>
response_variable: printer_files
```

The file-list select and **Print file** button offer an alternative to calling the print service. Select a file in **File list**, then press **Print file**. On supported printers, **Clear platform** tells the printer that the build plate is empty after a print.

## Contributions

Contributions are welcome. Please read the [contribution guidelines](CONTRIBUTING.md).

***

[flashforge]: https://github.com/tombanbury-cyber/hass_flashforge
[commits-shield]: https://img.shields.io/github/commit-activity/y/tombanbury-cyber/hass_flashforge.svg?style=for-the-badge
[commits]: https://github.com/tombanbury-cyber/hass_flashforge/commits/main
[hacs]: https://github.com/hacs/integration
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[license-shield]: https://img.shields.io/github/license/tombanbury-cyber/hass_flashforge.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/tombanbury-cyber/hass_flashforge.svg?style=for-the-badge
[releases]: https://github.com/tombanbury-cyber/hass_flashforge/releases
