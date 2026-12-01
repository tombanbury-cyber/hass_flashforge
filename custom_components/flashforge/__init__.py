"""The Flashforge integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_extract_config_entry_ids

from .api import FlashForgeAuthError
from .const import (
    ATTR_FILE_NAME,
    CONF_CHECK_CODE,
    CONF_MODEL,
    CONF_PROTOCOL,
    CONF_SERIAL_NUMBER,
    DOMAIN,
    PROTOCOL_HTTP,
    SERVICE_ABORT,
    SERVICE_CONTINUE_PRINT,
    SERVICE_GET_FILE_NAMES,
    SERVICE_PAUSE,
    SERVICE_PRINT_FILE,
)
from .data_update_coordinator import (
    UPDATE_ERRORS,
    FlashForgeConfigEntry,
    FlashForgeDataUpdateCoordinator,
)
from .printer import STATUS_READY, FlashForgeBackend, HttpBackend, LegacyBackend

if TYPE_CHECKING:
    from collections.abc import Coroutine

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
            await _async_run(coordinator, coordinator.backend.async_pause())

    async def continue_print(call: ServiceCall) -> None:
        for coordinator in await _async_get_coordinators(hass, call):
            await _async_run(coordinator, coordinator.backend.async_resume())

    async def abort(call: ServiceCall) -> None:
        for coordinator in await _async_get_coordinators(hass, call):
            await _async_run(coordinator, coordinator.backend.async_cancel())

    async def print_file(call: ServiceCall) -> None:
        coordinator = await _async_get_single_coordinator(hass, call)
        await async_print_file(coordinator, call.data[ATTR_FILE_NAME])

    async def get_file_names(call: ServiceCall) -> ServiceResponse:
        coordinator = await _async_get_single_coordinator(hass, call)
        try:
            files = await coordinator.backend.async_get_files()
        except UPDATE_ERRORS as err:
            msg = f"Could not read the files on {coordinator.config_entry.title}: {err}"
            raise HomeAssistantError(msg) from err
        _LOGGER.debug("%s FileNames: %s", coordinator.name, files)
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


async def _async_run(
    coordinator: FlashForgeDataUpdateCoordinator, command: Coroutine[Any, Any, None]
) -> None:
    """Send a command to a printer and refresh its state afterwards."""
    try:
        await command
    except UPDATE_ERRORS as err:
        msg = f"{coordinator.config_entry.title} did not accept the command: {err}"
        raise HomeAssistantError(msg) from err
    await coordinator.async_request_refresh()


async def async_print_file(
    coordinator: FlashForgeDataUpdateCoordinator, file_name: str
) -> None:
    """Start a print, after checking the printer is ready for one."""
    status = coordinator.data.status
    if status != STATUS_READY:
        msg = f"{coordinator.config_entry.title} is not ready to print ({status})"
        if coordinator.backend.supports_clear_platform:
            msg += ", clear the build plate first if a print has just finished"
        raise HomeAssistantError(msg)
    await _async_run(coordinator, coordinator.backend.async_print_file(file_name))
    coordinator.invalidate_file_list()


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
    backend = _create_backend(hass, entry)
    coordinator = FlashForgeDataUpdateCoordinator(hass, backend, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except FlashForgeAuthError as err:
        raise ConfigEntryAuthFailed(err) from err
    except UPDATE_ERRORS as err:
        _LOGGER.debug("Printer not responding: %s", err)
        raise ConfigEntryNotReady(err) from err

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    await coordinator.async_request_refresh()
    return True


def _create_backend(
    hass: HomeAssistant, entry: FlashForgeConfigEntry
) -> FlashForgeBackend:
    """Create the backend for the protocol this printer was set up with."""
    if entry.data.get(CONF_PROTOCOL) == PROTOCOL_HTTP:
        return HttpBackend(
            async_get_clientsession(hass),
            entry.data[CONF_IP_ADDRESS],
            entry.data[CONF_SERIAL_NUMBER],
            entry.data[CONF_CHECK_CODE],
            model=entry.data.get(CONF_MODEL),
        )
    return LegacyBackend(entry.data[CONF_IP_ADDRESS], entry.data[CONF_PORT])


async def async_unload_entry(hass: HomeAssistant, entry: FlashForgeConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
