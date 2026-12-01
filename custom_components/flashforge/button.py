"""Button platform that offers a PrinterButton entity."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry

from . import async_print_file
from .const import DOMAIN
from .data_update_coordinator import UPDATE_ERRORS

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data_update_coordinator import (
        FlashForgeConfigEntry,
        FlashForgeDataUpdateCoordinator,
    )

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: FlashForgeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Printer Button platform."""
    coordinator = config_entry.runtime_data

    backend = coordinator.backend
    buttons: list[PrinterButton] = [
        PrinterButton(
            name="abort",
            icon="mdi:stop",
            coordinator=coordinator,
            action=backend.async_cancel,
        ),
        PrinterButton(
            name="continue",
            icon="mdi:play",
            coordinator=coordinator,
            action=backend.async_resume,
        ),
        PrinterButton(
            name="pause",
            icon="mdi:pause",
            coordinator=coordinator,
            action=backend.async_pause,
        ),
        FilePrinterButton(
            name="print_file",
            icon="mdi:printer-3d-nozzle",
            coordinator=coordinator,
            action=backend.async_print_file,
        ),
    ]
    if backend.supports_clear_platform:
        buttons.append(
            PrinterButton(
                name="clear_platform",
                icon="mdi:broom",
                coordinator=coordinator,
                action=backend.async_clear_platform,
            )
        )
    async_add_entities(buttons)


class PrinterButton(ButtonEntity):
    """Representation of a demo button entity."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False

    def __init__(
        self,
        name: str,
        icon: str,
        coordinator: FlashForgeDataUpdateCoordinator,
        action: Callable,
    ) -> None:
        """Initialize the Demo button entity."""
        self._attr_unique_id = f"{coordinator.base_unique_id}_{name}"
        self._attr_icon = icon
        self._attr_name = f"{name.replace('_', ' ').title()}"
        self._action = action
        self._attr_device_info = coordinator.device_info
        self.coordinator = coordinator

    async def async_press(self) -> None:
        """Send the command to the printer."""
        try:
            await self._action()
        except UPDATE_ERRORS as err:
            msg = f"The printer did not accept the command: {err}"
            raise HomeAssistantError(msg) from err
        await self.coordinator.async_request_refresh()

    @property
    def available(self) -> bool:
        """Return True if entity is available."""
        return self.coordinator.last_update_success


class FilePrinterButton(PrinterButton):
    """Representation of a file print button entity."""

    async def async_press(self) -> None:
        """Print the file chosen in the file list."""
        entityregistry = entity_registry.async_get(self.coordinator.hass)
        select_entity = entityregistry.async_get_entity_id(
            Platform.SELECT,
            DOMAIN,
            f"{self.coordinator.base_unique_id}_select",
        )
        if select_entity is None:
            return
        select_state = self.coordinator.hass.states.get(select_entity)
        state = select_state.state if select_state else None
        if state in (None, STATE_UNKNOWN, STATE_UNAVAILABLE):
            msg = "Choose a file in the file list before printing"
            raise HomeAssistantError(msg)
        await async_print_file(self.coordinator, state)
