"""Tests for the Flashforge select entities."""

from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from . import init_integration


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
