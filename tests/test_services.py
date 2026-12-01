"""Tests for the Flashforge services with one or more printers."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

from custom_components.flashforge.const import DOMAIN

from . import init_integration

SERIAL_1 = "SNADVA1234567"
SERIAL_2 = "SNADVA7654321"


def _own_network(entry) -> MagicMock:
    """Give the printer of an entry its own network mock."""
    network = MagicMock()
    for name in (
        "sendPauseRequest",
        "sendContinueRequest",
        "sendAbortRequest",
        "sendPrintRequest",
        "sendGetFileNames",
    ):
        setattr(network, name, AsyncMock(return_value=True))
    entry.runtime_data.printer.network = network
    entry.runtime_data.printer.connect = AsyncMock()
    entry.runtime_data.async_request_refresh = AsyncMock()
    return network


def _device_id(hass: HomeAssistant, serial: str) -> str:
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, serial)})
    assert device is not None
    return device.id


async def _two_printers(hass: HomeAssistant):
    entry1 = await init_integration(hass, serial=SERIAL_1, ip_addr="10.0.0.1")
    entry2 = await init_integration(hass, serial=SERIAL_2, ip_addr="10.0.0.2")
    return entry1, entry2


@pytest.mark.asyncio
async def test_two_printers_get_separate_devices_and_entities(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """Each printer gets its own device and its own camera entity."""
    await _two_printers(hass)

    registry = dr.async_get(hass)
    assert registry.async_get_device(identifiers={(DOMAIN, SERIAL_1)})
    assert registry.async_get_device(identifiers={(DOMAIN, SERIAL_2)})
    cameras = hass.states.async_entity_ids("camera")
    assert len(cameras) == 2
    assert "camera.adventurer4_camera" in cameras


@pytest.mark.asyncio
async def test_service_without_target_uses_only_printer(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """With a single printer the target can be left out, as before."""
    entry = await init_integration(hass)
    network = _own_network(entry)

    await hass.services.async_call(DOMAIN, "pause", {}, blocking=True)

    network.sendPauseRequest.assert_awaited_once()


@pytest.mark.asyncio
async def test_service_without_target_with_two_printers_fails(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """With two printers a target is required."""
    entry1, entry2 = await _two_printers(hass)
    network1 = _own_network(entry1)
    network2 = _own_network(entry2)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "abort", {}, blocking=True)

    network1.sendAbortRequest.assert_not_awaited()
    network2.sendAbortRequest.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("service", "method"),
    [
        ("pause", "sendPauseRequest"),
        ("continue_print", "sendContinueRequest"),
        ("abort", "sendAbortRequest"),
    ],
)
async def test_service_targets_one_printer(
    enable_custom_integrations,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    service: str,
    method: str,
):
    """A service call with a device target only reaches that printer."""
    entry1, entry2 = await _two_printers(hass)
    network1 = _own_network(entry1)
    network2 = _own_network(entry2)

    await hass.services.async_call(
        DOMAIN,
        service,
        {"device_id": _device_id(hass, SERIAL_2)},
        blocking=True,
    )

    getattr(network1, method).assert_not_awaited()
    getattr(network2, method).assert_awaited_once()


@pytest.mark.asyncio
async def test_service_targets_printer_by_entity(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """An entity of a printer can be used as the target too."""
    entry1, entry2 = await _two_printers(hass)
    network1 = _own_network(entry1)
    network2 = _own_network(entry2)

    await hass.services.async_call(
        DOMAIN,
        "pause",
        {"entity_id": "sensor.adventurer4_status"},
        blocking=True,
    )

    network1.sendPauseRequest.assert_awaited_once()
    network2.sendPauseRequest.assert_not_awaited()


@pytest.mark.asyncio
async def test_print_file_and_get_file_names_target_one_printer(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """print_file and get_file_names use the targeted printer."""
    entry1, entry2 = await _two_printers(hass)
    network1 = _own_network(entry1)
    network2 = _own_network(entry2)
    network2.sendGetFileNames.return_value = ["/data/benchy.gcode"]
    entry2.runtime_data.printer._machine_status.value = "READY"  # noqa: SLF001
    device_2 = _device_id(hass, SERIAL_2)

    response = await hass.services.async_call(
        DOMAIN,
        "get_file_names",
        {"device_id": device_2},
        blocking=True,
        return_response=True,
    )
    assert response == {"files": ["benchy.gcode"]}
    network1.sendGetFileNames.assert_not_awaited()

    await hass.services.async_call(
        DOMAIN,
        "print_file",
        {"device_id": device_2, "file_name": "benchy.gcode"},
        blocking=True,
    )
    network2.sendPrintRequest.assert_awaited_once_with(file="benchy.gcode")
    network1.sendPrintRequest.assert_not_awaited()


@pytest.mark.asyncio
async def test_print_file_rejects_two_printers(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """print_file refuses to start the same file on several printers at once."""
    await _two_printers(hass)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "print_file",
            {
                "device_id": [
                    _device_id(hass, SERIAL_1),
                    _device_id(hass, SERIAL_2),
                ],
                "file_name": "benchy.gcode",
            },
            blocking=True,
        )


@pytest.mark.asyncio
async def test_services_follow_unload(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """An unloaded printer is no longer reachable through the services."""
    entry1, entry2 = await _two_printers(hass)
    network1 = _own_network(entry1)
    network2 = _own_network(entry2)

    await hass.config_entries.async_unload(entry2.entry_id)
    await hass.async_block_till_done()

    # Only one printer is loaded now, so no target is needed.
    await hass.services.async_call(DOMAIN, "pause", {}, blocking=True)
    network1.sendPauseRequest.assert_awaited_once()
    network2.sendPauseRequest.assert_not_awaited()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "pause",
            {"device_id": _device_id(hass, SERIAL_2)},
            blocking=True,
        )

    await hass.config_entries.async_unload(entry1.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "pause", {}, blocking=True)


@pytest.mark.asyncio
async def test_light_color_modes(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """The light reports its color modes as a set (on/off only)."""
    await init_integration(hass)
    state = hass.states.get("light.adventurer4_light")
    assert state is not None
    assert state.attributes["supported_color_modes"] == ["onoff"]
