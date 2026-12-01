"""Config flow for Flashforge."""

import re
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from ffpp import Discovery
from ffpp.Printer import Printer
from homeassistant import config_entries
from homeassistant.components.network import async_get_source_ip
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FlashForgeApiError, FlashForgeAuthError
from .const import (
    CONF_CHECK_CODE,
    CONF_MODEL,
    CONF_PRINTER,
    CONF_PROTOCOL,
    CONF_SERIAL_NUMBER,
    DEFAULT_PORT,
    DOMAIN,
    PROTOCOL_HTTP,
    PROTOCOL_LEGACY,
)
from .printer import HttpBackend

# Printers that also have the HTTP API on port 8898, matched on the
# "Machine Type" the printer reports, e.g. "Flashforge AD5X".
HTTP_MODEL_PATTERN = re.compile(r"\b(5M|AD5X)\b", re.IGNORECASE)


def supports_http_api(machine_type: str | None) -> bool:
    """Return True when the model is known to have the HTTP API."""
    return bool(machine_type and HTTP_MODEL_PATTERN.search(machine_type))


class FlashForgeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow."""

    VERSION = 1

    ip_addr: str | None
    port: int
    serial: str
    machine_type: str
    printer: Printer
    discovered: dict[str, str]
    check_code: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Run when user trying to add component."""
        errors = {}
        self.port = DEFAULT_PORT
        self.ip_addr = None

        if user_input is not None:
            if CONF_IP_ADDRESS not in user_input:
                # Try to discover printers on network and
                # then show the confirm form.
                return await self.async_step_auto()

            self.ip_addr = user_input[CONF_IP_ADDRESS]
            self.port = user_input[CONF_PORT]

            try:
                await self._get_printer_info(self.hass, user_input)

                return await self._async_finish()
            except (TimeoutError, ConnectionError):
                errors[CONF_IP_ADDRESS] = "cannot_connect"

        return self._async_show_form(errors=errors)

    async def async_step_auto(self) -> ConfigFlowResult:
        """Discover printers on the network and let the user add one."""
        local_ip = await async_get_source_ip(self.hass)
        discovered_printers = await Discovery.getPrinters(
            self.hass.loop,
            host_ip=local_ip,
        )

        configured_ips = {
            entry.data.get(CONF_IP_ADDRESS)
            for entry in self._async_current_entries(include_ignore=False)
        }
        # Printers may answer more than once, so keep one entry per ip.
        self.discovered = {}
        for name, ip_addr in discovered_printers:
            if ip_addr not in configured_ips and ip_addr not in self.discovered:
                self.discovered[ip_addr] = name or ip_addr

        if not self.discovered:
            if discovered_printers:
                return self.async_abort(reason="already_configured")
            return self.async_abort(reason="no_devices_found")

        if len(self.discovered) > 1:
            return await self.async_step_pick_printer()

        ip = next(iter(self.discovered))
        try:
            await self._get_printer_info(
                self.hass, {CONF_IP_ADDRESS: ip, CONF_PORT: DEFAULT_PORT}
            )
        except (TimeoutError, ConnectionError):
            return self.async_abort(reason="no_devices_found")

        self._set_confirm_only()
        title = self.printer.machine_name or self.printer.serial or ""
        return self.async_show_form(
            step_id="auto_confirm",
            description_placeholders={
                "machine_name": title,
                "ip_addr": ip,
            },
        )

    async def async_step_pick_printer(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose one of several discovered printers."""
        errors = {}
        if user_input is not None:
            ip = user_input[CONF_PRINTER]
            try:
                await self._get_printer_info(
                    self.hass, {CONF_IP_ADDRESS: ip, CONF_PORT: DEFAULT_PORT}
                )
                return await self._async_finish()
            except (TimeoutError, ConnectionError):
                errors[CONF_PRINTER] = "cannot_connect"

        options = {ip: f"{name} ({ip})" for ip, name in self.discovered.items()}
        return self.async_show_form(
            step_id="pick_printer",
            data_schema=vol.Schema({vol.Required(CONF_PRINTER): vol.In(options)}),
            description_placeholders={"count": str(len(options))},
            errors=errors,
        )

    async def async_step_auto_confirm(
        self, _: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """User confirmed to add device to Home Assistant."""
        return await self._async_finish()

    @callback
    def _async_show_form(
        self,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        """Create and show the form for user."""
        data_schema = vol.Schema(
            {
                vol.Optional(
                    CONF_IP_ADDRESS,
                    description={"suggested_value": self.ip_addr},
                ): str,
                vol.Optional(CONF_PORT, default=self.port): cv.port,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors or {},
        )

    async def _get_printer_info(self, hass: HomeAssistant, user_input: dict) -> None:  # noqa: ARG002
        """Try to get info from given ip."""
        self.ip_addr = user_input[CONF_IP_ADDRESS]
        self.port = user_input[CONF_PORT]
        self.printer = Printer(self.ip_addr, self.port)

        await self.printer.connect()

        if self.printer.serial is not None:
            await self.async_set_unique_id(self.printer.serial)

        self._abort_if_unique_id_configured(
            updates={CONF_IP_ADDRESS: self.ip_addr, CONF_PORT: self.port}
        )

    async def _async_finish(self) -> ConfigFlowResult:
        """Ask for the check code on newer printers, otherwise add the printer."""
        if supports_http_api(self.printer.machine_type) and self.printer.serial:
            return await self.async_step_http()
        return self._async_create_entry()

    async def async_step_http(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """
        Offer the HTTP API for printers that have it.

        The check code is optional. Without it the printer is added with the
        older protocol on port 8899.
        """
        errors: dict[str, str] = {}
        if user_input is not None:
            check_code = (user_input.get(CONF_CHECK_CODE) or "").strip()
            if not check_code:
                return self._async_create_entry()
            errors = await self._async_validate_http(
                self.ip_addr or "", self.printer.serial or "", check_code
            )
            if not errors:
                self.check_code = check_code
                return self._async_create_entry()

        return self.async_show_form(
            step_id="http",
            data_schema=vol.Schema({vol.Optional(CONF_CHECK_CODE): str}),
            description_placeholders={
                "machine_name": self.printer.machine_name or "",
                "model": self.printer.machine_type or "",
            },
            errors=errors,
        )

    async def _async_validate_http(
        self, host: str, serial: str, check_code: str
    ) -> dict[str, str]:
        """Check that the printer accepts the check code, return form errors."""
        backend = HttpBackend(
            async_get_clientsession(self.hass), host, serial, check_code
        )
        try:
            await backend.async_connect()
        except FlashForgeAuthError:
            return {CONF_CHECK_CODE: "invalid_auth"}
        except (TimeoutError, ConnectionError, FlashForgeApiError):
            return {"base": "cannot_connect"}
        return {}

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Ask for a new check code when the printer rejects the old one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user enter the printer's check code again."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            check_code = user_input[CONF_CHECK_CODE].strip()
            errors = await self._async_validate_http(
                entry.data[CONF_IP_ADDRESS],
                entry.data[CONF_SERIAL_NUMBER],
                check_code,
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_CHECK_CODE: check_code}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_CHECK_CODE): str}),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """
        Change the printer's IP address or check code.

        Entering a check code switches the printer to the HTTP API, leaving it
        empty switches it to the older protocol on port 8899.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_IP_ADDRESS]
            check_code = (user_input.get(CONF_CHECK_CODE) or "").strip()
            serial = entry.data.get(CONF_SERIAL_NUMBER)
            if check_code and not serial:
                errors["base"] = "no_serial"
            elif check_code:
                errors = await self._async_validate_http(host, serial, check_code)
                data = {
                    CONF_IP_ADDRESS: host,
                    CONF_PROTOCOL: PROTOCOL_HTTP,
                    CONF_CHECK_CODE: check_code,
                }
            else:
                data = {
                    CONF_IP_ADDRESS: host,
                    CONF_PORT: entry.data.get(CONF_PORT, DEFAULT_PORT),
                    CONF_PROTOCOL: PROTOCOL_LEGACY,
                    CONF_CHECK_CODE: None,
                }
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates=data)

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_IP_ADDRESS, default=entry.data[CONF_IP_ADDRESS]
                    ): str,
                    vol.Optional(
                        CONF_CHECK_CODE,
                        description={
                            "suggested_value": entry.data.get(CONF_CHECK_CODE)
                        },
                    ): str,
                }
            ),
            errors=errors,
        )

    @callback
    def _async_create_entry(self) -> ConfigFlowResult:
        """Create config entry."""
        title = self.printer.machine_name or self.printer.serial or ""
        data: dict[str, Any] = {
            CONF_IP_ADDRESS: self.ip_addr,
            CONF_PORT: self.port,
            CONF_SERIAL_NUMBER: self.printer.serial,
            CONF_PROTOCOL: PROTOCOL_LEGACY,
            # The HTTP API does not report the model, so keep the one read here.
            CONF_MODEL: self.printer.machine_type,
        }
        if self.check_code:
            data[CONF_PROTOCOL] = PROTOCOL_HTTP
            data[CONF_CHECK_CODE] = self.check_code
        return self.async_create_entry(title=title, data=data)
