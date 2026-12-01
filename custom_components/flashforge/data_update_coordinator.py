"""DataUpdateCoordinator for flashforge integration."""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import TYPE_CHECKING

from ffpp.Printer import ConnectionStatus, Printer
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DEFAULT_NAME,
    DOMAIN,
    FILE_LIST_INTERVAL,
    MAX_FAILED_UPDATES,
    SCAN_INTERVAL,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

type FlashForgeConfigEntry = ConfigEntry[FlashForgeDataUpdateCoordinator]


class FlashForgeDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching FlashForgeprinter data."""

    config_entry: FlashForgeConfigEntry

    def __init__(
        self, hass: HomeAssistant, printer: Printer, config_entry: ConfigEntry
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
        self.printer = printer
        self.data = {
            "status": None,
            "files": [],
        }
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

    async def async_update_data(self) -> dict[str, list[str] | str | None]:
        """Update data via API."""
        try:
            await self.printer.update()
            status = self.printer.machine_status
            if self._file_list_is_stale(status):
                files = await self.printer.network.sendGetFileNames()
                self._files = [f.removeprefix("/data/") for f in files or []]
                self._files_fetched_at = time.monotonic()
        except (TimeoutError, ConnectionError) as err:
            self.failedupdates += 1
            if self.failedupdates >= MAX_FAILED_UPDATES:
                self.failedupdates = 0
                raise UpdateFailed(err) from err
            return await self.async_update_data()

        self.failedupdates = 0
        self._last_status = status

        return {"status": status, "files": self._files}

    async def async_config_entry_first_refresh(self) -> None:
        """Connect to printer and update with machine info."""
        self.printer.connected = ConnectionStatus.DISCONNECTED
        await self.printer.connect()

        return await super().async_config_entry_first_refresh()

    @property
    def device_info(self) -> DeviceInfo:
        """Device info."""
        model = self.printer.machine_type
        name = self.printer.machine_name or self.config_entry.title
        firmware = self.printer.firmware
        sn = self.printer.serial
        mac = self.printer.mac_address

        return DeviceInfo(
            identifiers={(DOMAIN, self.base_unique_id)},
            manufacturer="FlashForge",
            model=model,
            name=name,
            sw_version=firmware,
            serial_number=sn,
            hw_version=mac,
        )
