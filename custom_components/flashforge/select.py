"""Support for flashforge selects."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data_update_coordinator import (
        FlashForgeConfigEntry,
        FlashForgeDataUpdateCoordinator,
    )


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: FlashForgeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up FlashForge select based on a config entry."""
    coordinator = entry.runtime_data

    async_add_entities(
        [FlashForgeSelect(coordinator, coordinator.data.get("files", []))]
    )


class FlashForgeSelect(CoordinatorEntity, SelectEntity):
    """Representation of a demo select entity."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, coordinator: FlashForgeDataUpdateCoordinator, options: list[str]
    ) -> None:
        """Initialize the file list select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_select"
        self._attr_current_option = options[0] if options else None
        self._attr_icon = "mdi:file-cad"
        self._attr_name = "File list"
        self._attr_options = options
        self._attr_device_info = coordinator.device_info

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._attr_options = list(self.coordinator.data.get("files") or [])
        if self._attr_current_option not in self._attr_options:
            self._attr_current_option = (
                self._attr_options[0] if self._attr_options else None
            )
        self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        """Update the current selected option."""
        self._attr_current_option = option
        self.async_write_ha_state()
