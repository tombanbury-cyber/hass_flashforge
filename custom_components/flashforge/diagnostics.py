"""Diagnostics for the FlashForge integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data

from .const import CONF_CHECK_CODE, CONF_SERIAL_NUMBER
from .printer import HttpBackend

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data_update_coordinator import FlashForgeConfigEntry

# Fields that identify the printer or its owner.
TO_REDACT = {
    CONF_CHECK_CODE,
    CONF_SERIAL_NUMBER,
    "checkCode",
    "serialNumber",
    "serial",
    "macAddr",
    "mac_address",
    "ipAddr",
    "ip_addr",
    "cameraStreamUrl",
    "flashRegisterCode",
    "polarRegisterCode",
    "location",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001
    entry: FlashForgeConfigEntry,
) -> dict[str, Any]:
    """
    Return everything the printer reports, with private fields removed.

    For printers on the HTTP API this includes the raw /detail and /product
    replies, so fields the integration does not show yet can be inspected.
    """
    coordinator = entry.runtime_data
    backend = coordinator.backend
    data: dict[str, Any] = {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "protocol": backend.protocol,
        "info": async_redact_data(asdict(backend.info), TO_REDACT),
        "state": asdict(coordinator.data),
    }
    if isinstance(backend, HttpBackend):
        data["detail"] = async_redact_data(backend.last_detail, TO_REDACT)
        data["product"] = async_redact_data(backend.product, TO_REDACT)
    return data
