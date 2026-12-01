"""Config flow for Flashforge."""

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

from .const import CONF_PRINTER, CONF_SERIAL_NUMBER, DEFAULT_PORT, DOMAIN


class FlashForgeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow."""

    VERSION = 1

    ip_addr: str | None
    port: int
    serial: str
    machine_type: str
    printer: Printer
    discovered: dict[str, str]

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

                return self._async_create_entry()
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
                return self._async_create_entry()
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
        return self._async_create_entry()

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

    @callback
    def _async_create_entry(self) -> ConfigFlowResult:
        """Create config entry."""
        title = self.printer.machine_name or self.printer.serial or ""
        return self.async_create_entry(
            title=title,
            data={
                CONF_IP_ADDRESS: self.ip_addr,
                CONF_PORT: self.port,
                CONF_SERIAL_NUMBER: self.printer.serial,
            },
        )
