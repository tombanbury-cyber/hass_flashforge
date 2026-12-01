"""The Flashforge integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import voluptuous as vol
from ffpp.Printer import Printer
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import (
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_extract_config_entry_ids

from .const import (
    ATTR_FILE_NAME,
    DOMAIN,
    SERVICE_ABORT,
    SERVICE_CONTINUE_PRINT,
    SERVICE_GET_FILE_NAMES,
    SERVICE_PAUSE,
    SERVICE_PRINT_FILE,
)
from .data_update_coordinator import (
    FlashForgeConfigEntry,
    FlashForgeDataUpdateCoordinator,
)

if TYPE_CHECKING:
    from homeassistant.helpers.typing import ConfigType

PLATFORMS = [
    Platform.SENSOR,
    Platform.CAMERA,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.LIGHT,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_LOGGER = logging.getLogger(__name__)

# Services accept the standard target (device, entity or area) so that a
# specific printer can be chosen when more than one is set up.
BASE_SERVICE_SCHEMA = vol.Schema(
    {
        **cv.ENTITY_SERVICE_FIELDS,
    }
)
PRINT_FILE_SCHEMA = BASE_SERVICE_SCHEMA.extend(
    {vol.Required(ATTR_FILE_NAME): cv.string}
)


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Register the Flashforge services once for all printers."""

    async def pause(call: ServiceCall) -> None:
        for coordinator in await _async_get_coordinators(hass, call):
            printer = coordinator.printer
            await printer.connect()
            pr = await printer.network.sendPauseRequest()
            _LOGGER.debug("%s pauseRequest: %s", coordinator.name, pr)
            await coordinator.async_request_refresh()

    async def continue_print(call: ServiceCall) -> None:
        for coordinator in await _async_get_coordinators(hass, call):
            printer = coordinator.printer
            await printer.connect()
            pr = await printer.network.sendContinueRequest()
            _LOGGER.debug("%s ContinueRequest: %s", coordinator.name, pr)
            await coordinator.async_request_refresh()

    async def abort(call: ServiceCall) -> None:
        for coordinator in await _async_get_coordinators(hass, call):
            printer = coordinator.printer
            await printer.connect()
            pr = await printer.network.sendAbortRequest()
            _LOGGER.debug("%s AbortRequest: %s", coordinator.name, pr)
            await coordinator.async_request_refresh()

    async def print_file(call: ServiceCall) -> None:
        coordinator = await _async_get_single_coordinator(hass, call)
        printer = coordinator.printer
        filename = call.data[ATTR_FILE_NAME]
        await printer.connect()
        if printer.machine_status != "READY":
            msg = f"{coordinator.config_entry.title} is not ready to print"
            raise HomeAssistantError(msg)
        pr = await printer.network.sendPrintRequest(file=filename)
        _LOGGER.debug("%s print_file: %s", coordinator.name, pr)
        await coordinator.async_request_refresh()

    async def get_file_names(call: ServiceCall) -> ServiceResponse:
        coordinator = await _async_get_single_coordinator(hass, call)
        printer = coordinator.printer
        await printer.connect()
        files_list = await printer.network.sendGetFileNames()
        _LOGGER.debug("%s FileNames: %s", coordinator.name, files_list)
        files = [f.removeprefix("/data/") for f in files_list or []]
        return {"files": files}

    hass.services.async_register(DOMAIN, SERVICE_PAUSE, pause, BASE_SERVICE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_CONTINUE_PRINT, continue_print, BASE_SERVICE_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_ABORT, abort, BASE_SERVICE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_PRINT_FILE, print_file, PRINT_FILE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_FILE_NAMES,
        get_file_names,
        BASE_SERVICE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def _async_get_coordinators(
    hass: HomeAssistant, call: ServiceCall
) -> list[FlashForgeDataUpdateCoordinator]:
    """
    Return the coordinators of the printers a service call targets.

    Without a target the call goes to the only loaded printer, which keeps
    existing single printer automations working.
    """
    loaded: list[FlashForgeConfigEntry] = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if not loaded:
        msg = "No Flashforge printer is loaded"
        raise ServiceValidationError(msg)

    has_target = any(
        call.data.get(key) for key in ("device_id", "entity_id", "area_id")
    )
    if not has_target:
        if len(loaded) > 1:
            msg = (
                "More than one Flashforge printer is set up, "
                "choose which printer to use as the target"
            )
            raise ServiceValidationError(msg)
        return [loaded[0].runtime_data]

    entry_ids = await async_extract_config_entry_ids(hass, call)
    coordinators = [
        entry.runtime_data for entry in loaded if entry.entry_id in entry_ids
    ]
    if not coordinators:
        msg = "The target is not a loaded Flashforge printer"
        raise ServiceValidationError(msg)
    return coordinators


async def _async_get_single_coordinator(
    hass: HomeAssistant, call: ServiceCall
) -> FlashForgeDataUpdateCoordinator:
    """Return the coordinator for a service that works on one printer only."""
    coordinators = await _async_get_coordinators(hass, call)
    if len(coordinators) > 1:
        msg = "Choose a single Flashforge printer as target"
        raise ServiceValidationError(msg)
    return coordinators[0]


async def async_setup_entry(hass: HomeAssistant, entry: FlashForgeConfigEntry) -> bool:
    """Set up Flashforge from a config entry."""
    printer = Printer(entry.data[CONF_IP_ADDRESS], port=entry.data[CONF_PORT])
    _LOGGER.debug("FlashForge printer setup")
    coordinator = FlashForgeDataUpdateCoordinator(hass, printer, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except (TimeoutError, ConnectionError) as err:
        _LOGGER.debug("Printer not responding: %s", err)
        raise ConfigEntryNotReady(err) from err

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    await coordinator.async_request_refresh()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FlashForgeConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
