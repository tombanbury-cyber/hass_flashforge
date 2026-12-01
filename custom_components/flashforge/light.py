"""Platform for light integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data_update_coordinator import (
        FlashForgeConfigEntry,
        FlashForgeDataUpdateCoordinator,
    )

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: FlashForgeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Flashforge Light platform."""
    coordinator = entry.runtime_data

    async_add_entities([FlashForgeLightEntity(coordinator)])


class FlashForgeLightEntity(CoordinatorEntity, LightEntity):
    """The printer's LED light."""

    _attr_has_entity_name = True
    _attr_name = "Light"
    _attr_color_mode = ColorMode.ONOFF

    def __init__(self, coordinator: FlashForgeDataUpdateCoordinator) -> None:
        """Pass coordinator to CoordinatorEntity."""
        super().__init__(coordinator)
        self._attr_supported_color_modes = {ColorMode.ONOFF}
        self._attr_device_info = coordinator.device_info
        self._attr_unique_id = f"{coordinator.base_unique_id}_light"
        self._attr_is_on = coordinator.data.light_on

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._attr_is_on = self.coordinator.data.light_on
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:  # noqa: ARG002
        """Turn the light on."""
        await self.coordinator.backend.async_set_light(on=True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:  # noqa: ARG002
        """Turn the light off."""
        await self.coordinator.backend.async_set_light(on=False)
        await self.coordinator.async_request_refresh()
