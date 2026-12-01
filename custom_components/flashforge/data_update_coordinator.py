"""DataUpdateCoordinator for flashforge integration."""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FlashForgeApiError, FlashForgeAuthError
from .const import (
    DEFAULT_NAME,
    DOMAIN,
    FILE_LIST_INTERVAL,
    MAX_FAILED_UPDATES,
    SCAN_INTERVAL,
)
from .printer import FlashForgeBackend, PrinterState

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

type FlashForgeConfigEntry = ConfigEntry[FlashForgeDataUpdateCoordinator]

# Errors that mean the printer could not be reached or did not cooperate.
UPDATE_ERRORS = (TimeoutError, ConnectionError, FlashForgeApiError)


class FlashForgeDataUpdateCoordinator(DataUpdateCoordinator[PrinterState]):
    """Class to manage fetching FlashForge printer data."""

    config_entry: FlashForgeConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        backend: FlashForgeBackend,
        config_entry: ConfigEntry,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DEFAULT_NAME}-{config_entry.entry_id}",
            update_interval=timedelta(seconds=SCAN_INTERVAL),
            update_method=self.async_update_data,
        )
        self.backend = backend
        self.data = PrinterState()
        self.failedupdates = 0
        self._files: list[str] = []
        self._files_fetched_at: float | None = None
        self._last_status: str | None = None

    @property
    def base_unique_id(self) -> str:
        """Return the prefix used for entity unique ids of this printer."""
        return self.config_entry.unique_id or self.config_entry.entry_id

    def invalidate_file_list(self) -> None:
        """Make the next update fetch the file list from the printer."""
        self._files_fetched_at = None

    def _file_list_is_stale(self, status: str | None) -> bool:
        """Return True when the file list should be fetched again."""
        if self._files_fetched_at is None or status != self._last_status:
            return True
        return time.monotonic() - self._files_fetched_at >= FILE_LIST_INTERVAL

    async def async_update_data(self) -> PrinterState:
        """Update data via API."""
        try:
            state = await self.backend.async_get_state()
            if self._file_list_is_stale(state.status):
                self._files = await self.backend.async_get_files()
                self._files_fetched_at = time.monotonic()
        except FlashForgeAuthError as err:
            raise ConfigEntryAuthFailed(err) from err
        except UPDATE_ERRORS as err:
            self.failedupdates += 1
            if self.failedupdates >= MAX_FAILED_UPDATES:
                self.failedupdates = 0
                raise UpdateFailed(err) from err
            return await self.async_update_data()

        self.failedupdates = 0
        self._last_status = state.status
        state.files = self._files
        return state

    async def async_config_entry_first_refresh(self) -> None:
        """Connect to printer and update with machine info."""
        await self.backend.async_connect()
        return await super().async_config_entry_first_refresh()

    @property
    def device_info(self) -> DeviceInfo:
        """Device info."""
        info = self.backend.info
        return DeviceInfo(
            identifiers={(DOMAIN, self.base_unique_id)},
            manufacturer="FlashForge",
            model=info.model,
            name=info.name or self.config_entry.title,
            sw_version=info.firmware,
            serial_number=info.serial,
            hw_version=info.mac_address,
        )
