# FlashForge 3D Printer

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

[![hacs][hacsbadge]][hacs]

_Integration to integrate with [FlashForge 3D printers][flashforge]._

Requires Home Assistant 2024.11 or newer.

This is a fork of [joseffallman/hass_flashforge](https://github.com/joseffallman/hass_flashforge), the original integration by Josef Fällman.

**This integration will set up the following platforms.**

Platform | Description
-- | --
`sensor` | Show info from your 3d printer. <ul><li>temp sensors (bed and extruder)</li><li>Print progress</li><li>Printer status</li></ul>
`camera` | Printer camera if exists.

# Installation
## Manual installation process.
1. Using the tool of choice open the directory (folder) for your HA configuration (where you find `configuration.yaml`).
1. If you do not have a `custom_components` directory (folder) there, you need to create it.
1. In the `custom_components` directory (folder) create a new folder called `flashforge`.
1. Download _all_ the files from the `custom_components/flashforge/` directory (folder) in this repository.
1. Place the files you downloaded in the new directory (folder) you created.
## Install through HACS
1. Add this repo as a custom repo in HACS by clicking on the three dots in the right corner in HACS
1. Select "custom repositories" and add "tombanbury-cyber/hass_flashforge" as a integration category.
1. Restart Home Assistant

## Configuration is done in the UI
1. In the HA UI go to "Configuration" -> "Integrations" click "+" and search for "FlashForge"
1. Enter the printer's IP address, or leave it empty to search the network. If more than one printer is found you can choose which one to add. Repeat to add more printers.

## Adventurer 5M, 5M Pro and AD5X
These printers have a newer HTTP API (port 8898) next to the older protocol on port 8899. When the integration recognises one of them it asks for the printer's **check code**, which you find on the printer's screen under Settings (Network or About). With the check code the integration uses the HTTP API, which adds:

- time remaining, print duration, door state and error code sensors
- chamber temperature on printers that have one
- one sensor per material station slot on the AD5X (material, with the colour and whether it is in use as attributes)
- active slot and active material sensors, showing which slot is printing and its material and colour
- colour sensors for each material station slot and for the active filament, so the hex colour (for example `#F98D33`) shows on the device page
- filament used so far and the job's filament weight
- lifetime filament used and lifetime print time
- print speed, speed factor and infill
- diagnostic sensors for nozzle size, Z offset, free storage and auto shutdown
- fan speeds, the print head position and the air quality (TVOC) reading, created but disabled until you enable them
- the print's thumbnail URL as an attribute of the File sensor

To see everything the printer reports, including fields without a sensor, open the printer's device page and choose **Download diagnostics**. Private fields such as the serial number, check code, IP and MAC address are removed.
- a "Clear platform" button, which tells the printer the build plate is empty after a print

Leave the check code empty to keep using the older protocol. To switch a printer that is already set up, open the integration, choose **Reconfigure** on the printer and enter the check code. Its entities are kept. If the check code changes later, Home Assistant asks for the new one.

Only the files most recently used on the printer are listed by the HTTP API.

## Several printers
Each printer is added as its own device. The actions (`flashforge.pause`, `flashforge.continue_print`, `flashforge.abort`, `flashforge.print_file` and `flashforge.get_file_names`) take a target, so pick the printer's device (or one of its entities):

```yaml
action: flashforge.print_file
target:
  device_id: <your printer's device id>
data:
  file_name: benchy.gcode
```

With only one printer set up the target can be left out, so existing automations keep working.
<!---->


# Contributions are welcome!

If you want to contribute to this please read the [Contribution guidelines](CONTRIBUTING.md)

***

[flashforge]: https://github.com/tombanbury-cyber/hass_flashforge
[commits-shield]: https://img.shields.io/github/commit-activity/y/tombanbury-cyber/hass_flashforge.svg?style=for-the-badge
[commits]: https://github.com/tombanbury-cyber/hass_flashforge/commits/main
[hacs]: https://github.com/hacs/integration
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[exampleimg]: example.png
[license-shield]: https://img.shields.io/github/license/tombanbury-cyber/hass_flashforge.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/tombanbury-cyber/hass_flashforge.svg?style=for-the-badge
[releases]: https://github.com/tombanbury-cyber/hass_flashforge/releases
