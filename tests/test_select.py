"""Tests for the Flashforge select entities."""

from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from . import init_integration
from .const_response import STATUS_READY


@pytest.mark.asyncio
async def test_file_list_select_options(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """Test that the file list select exposes files fetched during setup."""
    mock_printer_network.sendGetFileNames.return_value = [
        "/data/test-file.gcode",
    ]

    await init_integration(hass)

    state = hass.states.get("select.adventurer4_file_list")
    assert state is not None
    assert state.attributes["options"] == ["test-file.gcode"]


@pytest.mark.asyncio
async def test_file_list_is_not_fetched_on_every_update(
    enable_custom_integrations, hass: HomeAssistant, mock_printer_network: MagicMock
):
    """The file list is cached between updates while the status stays the same."""
    mock_printer_network.sendGetFileNames.return_value = ["/data/a.gcode"]
    mock_printer_network.sendStatusRequest.side_effect = None
    mock_printer_network.sendStatusRequest.return_value = STATUS_READY
    entry = await init_integration(hass)
    coordinator = entry.runtime_data

    calls = mock_printer_network.sendGetFileNames.call_count
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    assert mock_printer_network.sendGetFileNames.call_count == calls

    # Asking for a new list fetches it on the next update.
    mock_printer_network.sendGetFileNames.return_value = ["/data/b.gcode"]
    coordinator.invalidate_file_list()
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert mock_printer_network.sendGetFileNames.call_count == calls + 1
    state = hass.states.get("select.adventurer4_file_list")
    assert state.attributes["options"] == ["b.gcode"]
    assert state.state == "b.gcode"
