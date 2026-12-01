"""
One interface to FlashForge printers, whichever protocol they speak.

Older printers (Adventurer 3, 4 and similar) only speak the legacy TCP
G-code protocol on port 8899, which the ffpp library handles. Newer printers
(Adventurer 5M, 5M Pro and AD5X) also have an HTTP API on port 8898 that needs
the serial number and check code. Both backends below fill the same
PrinterState, so the entities do not need to know which one is in use.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ffpp.Printer import ConnectionStatus, Printer

from .api import FlashForgeApiError, FlashForgeHttpClient
from .const import PROTOCOL_HTTP, PROTOCOL_LEGACY

if TYPE_CHECKING:
    from aiohttp import ClientSession

_LOGGER = logging.getLogger(__name__)

# Status the printer must be in before a new print is started.
STATUS_READY = "READY"

DEFAULT_CAMERA_PORT = 8080


@dataclass
class Temperature:
    """Current and target temperature of one heater."""

    current: float | None
    target: float | None


@dataclass
class MaterialSlot:
    """One slot of the AD5X material station."""

    slot_id: int
    has_filament: bool
    material: str | None
    color: str | None
    active: bool = False


@dataclass
class PrinterState:
    """A snapshot of the printer, filled in by either backend."""

    status: str | None = None
    progress: int | None = None
    job_file: str | None = None
    layer: int | None = None
    total_layers: int | None = None
    light_on: bool | None = None
    # Keyed by the name used in entity ids, e.g. "extruder", "bed", "chamber".
    temperatures: dict[str, Temperature] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)
    # Only the legacy protocol reports these.
    print_status: str | None = None
    move_mode: str | None = None
    # Only the HTTP API reports these.
    time_remaining: int | None = None
    print_duration: int | None = None
    door: str | None = None
    error_code: str | None = None
    material_slots: list[MaterialSlot] = field(default_factory=list)


@dataclass
class PrinterInfo:
    """Fixed facts about the printer, for the device registry."""

    name: str | None = None
    model: str | None = None
    firmware: str | None = None
    serial: str | None = None
    mac_address: str | None = None


class FlashForgeBackend(ABC):
    """What the integration needs from a printer connection."""

    protocol: str
    info: PrinterInfo

    @abstractmethod
    async def async_connect(self) -> None:
        """Open the connection and read the printer's info."""

    @abstractmethod
    async def async_get_state(self) -> PrinterState:
        """Read the printer's current state, without the file list."""

    @abstractmethod
    async def async_get_files(self) -> list[str]:
        """Return the files stored on the printer."""

    @abstractmethod
    async def async_pause(self) -> None:
        """Pause the current print."""

    @abstractmethod
    async def async_resume(self) -> None:
        """Continue a paused print."""

    @abstractmethod
    async def async_cancel(self) -> None:
        """Cancel the current print."""

    @abstractmethod
    async def async_print_file(self, file_name: str) -> None:
        """Start printing a file stored on the printer."""

    @abstractmethod
    async def async_set_light(self, *, on: bool) -> None:
        """Turn the light on or off."""

    @abstractmethod
    async def async_get_camera_url(self) -> str:
        """Return the URL of the MJPEG camera stream."""

    @property
    def supports_clear_platform(self) -> bool:
        """Return True when the printer can be told the plate is cleared."""
        return False

    async def async_clear_platform(self) -> None:
        """Tell the printer the build plate has been cleared."""
        raise NotImplementedError


class LegacyBackend(FlashForgeBackend):
    """Printers on the TCP G-code protocol, port 8899, through ffpp."""

    protocol = PROTOCOL_LEGACY

    def __init__(self, host: str, port: int) -> None:
        """Initialize."""
        self.printer = Printer(host, port=port)
        self.info = PrinterInfo()

    async def async_connect(self) -> None:
        """Open the connection and read the printer's info."""
        self.printer.connected = ConnectionStatus.DISCONNECTED
        await self.printer.connect()
        self._read_info()

    def _read_info(self) -> None:
        printer = self.printer
        self.info = PrinterInfo(
            name=printer.machine_name,
            model=printer.machine_type,
            firmware=printer.firmware,
            serial=printer.serial,
            mac_address=printer.mac_address,
        )

    async def async_get_state(self) -> PrinterState:
        """Read the printer's current state."""
        printer = self.printer
        await printer.update()

        temperatures: dict[str, Temperature] = {}
        for prefix, tools in (
            ("extruder", printer.extruder_tools),
            ("bed", printer.bed_tools),
        ):
            tool_list = list(tools)
            for i, tool in enumerate(tool_list):
                name = f"{prefix}{i}" if len(tool_list) > 1 else prefix
                temperatures[name] = Temperature(tool.now, tool.target)

        return PrinterState(
            status=printer.machine_status,
            progress=printer.print_percent,
            job_file=printer.job_file,
            layer=printer.print_layer,
            total_layers=printer.job_layers,
            light_on=printer.led,
            temperatures=temperatures,
            print_status=printer.status,
            move_mode=printer.move_mode,
        )

    async def async_get_files(self) -> list[str]:
        """Return the files stored on the printer."""
        files = await self.printer.network.sendGetFileNames()
        return [f.removeprefix("/data/") for f in files or []]

    async def async_pause(self) -> None:
        """Pause the current print."""
        await self.printer.connect()
        result = await self.printer.network.sendPauseRequest()
        _LOGGER.debug("pauseRequest: %s", result)

    async def async_resume(self) -> None:
        """Continue a paused print."""
        await self.printer.connect()
        result = await self.printer.network.sendContinueRequest()
        _LOGGER.debug("continueRequest: %s", result)

    async def async_cancel(self) -> None:
        """Cancel the current print."""
        await self.printer.connect()
        result = await self.printer.network.sendAbortRequest()
        _LOGGER.debug("abortRequest: %s", result)

    async def async_print_file(self, file_name: str) -> None:
        """Start printing a file stored on the printer."""
        await self.printer.connect()
        result = await self.printer.network.sendPrintRequest(file=file_name)
        _LOGGER.debug("printRequest: %s", result)

    async def async_set_light(self, *, on: bool) -> None:
        """Turn the light on or off."""
        await self.printer.setLed(on)

    async def async_get_camera_url(self) -> str:
        """Return the URL of the MJPEG camera stream."""
        return await self.printer.network.getCameraStream()


def _float(value: Any) -> float | None:
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _open_closed(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return "open" if str(value).lower() == "open" else "closed"


def parse_material_slots(detail: dict[str, Any]) -> list[MaterialSlot]:
    """Read the AD5X material station slots from a /detail reply."""
    station = detail.get("matlStationInfo")
    if not isinstance(station, dict):
        return []
    current = _int(station.get("currentSlot"))
    slots = []
    for slot in station.get("slotInfos") or []:
        if not isinstance(slot, dict):
            continue
        slot_id = _int(slot.get("slotId"))
        if slot_id is None:
            continue
        slots.append(
            MaterialSlot(
                slot_id=slot_id,
                has_filament=bool(slot.get("hasFilament")),
                material=slot.get("materialName") or None,
                color=slot.get("materialColor") or None,
                active=slot_id == current,
            )
        )
    return sorted(slots, key=lambda s: s.slot_id)


def parse_detail(detail: dict[str, Any], *, has_chamber: bool = False) -> PrinterState:
    """
    Turn a /detail reply into a PrinterState.

    The reply lists a chamber temperature even on printers without one (the
    AD5X reports 0), so it is only used when /product says it exists.
    """
    temperatures: dict[str, Temperature] = {}

    # Single nozzle printers report their nozzle as the right one. Keep the
    # left one too when the printer reports a temperature for it.
    right = Temperature(
        _float(detail.get("rightTemp")), _float(detail.get("rightTargetTemp"))
    )
    left = Temperature(
        _float(detail.get("leftTemp")), _float(detail.get("leftTargetTemp"))
    )
    if left.current and right.current is not None:
        temperatures["extruder0"] = right
        temperatures["extruder1"] = left
    elif right.current is not None:
        temperatures["extruder"] = right
    elif left.current is not None:
        temperatures["extruder"] = left

    if "platTemp" in detail:
        temperatures["bed"] = Temperature(
            _float(detail.get("platTemp")), _float(detail.get("platTargetTemp"))
        )
    if has_chamber and "chamberTemp" in detail:
        temperatures["chamber"] = Temperature(
            _float(detail.get("chamberTemp")),
            _float(detail.get("chamberTargetTemp")),
        )

    # The printer reports progress as a ratio from 0 to 1.
    try:
        progress: float | None = float(detail.get("printProgress"))
    except (TypeError, ValueError):
        progress = None
    status = detail.get("status")
    light = detail.get("lightStatus")

    return PrinterState(
        status=str(status).upper() if status else None,
        progress=round(progress * 100) if progress is not None else None,
        job_file=detail.get("printFileName") or None,
        layer=_int(detail.get("printLayer")),
        total_layers=_int(detail.get("targetPrintLayer")),
        light_on=None if light is None else str(light).lower() == "open",
        temperatures=temperatures,
        time_remaining=_int(detail.get("estimatedTime")),
        print_duration=_int(detail.get("printDuration")),
        door=_open_closed(detail.get("doorStatus")),
        error_code=detail.get("errorCode") or None,
        material_slots=parse_material_slots(detail),
    )


class HttpBackend(FlashForgeBackend):
    """Adventurer 5M, 5M Pro and AD5X printers, through the HTTP API."""

    protocol = PROTOCOL_HTTP

    def __init__(
        self,
        session: ClientSession,
        host: str,
        serial_number: str,
        check_code: str,
        model: str | None = None,
    ) -> None:
        """Initialize."""
        self.client = FlashForgeHttpClient(session, host, serial_number, check_code)
        self.host = host
        self.info = PrinterInfo(serial=serial_number, model=model)
        self._camera_url: str | None = None
        self.has_chamber = False

    async def async_connect(self) -> None:
        """Check the credentials and read the printer's info."""
        detail = await self.client.detail()
        self._read_info(detail)
        try:
            product = await self.client.product()
        except FlashForgeApiError as err:
            _LOGGER.debug("Could not read the printer's features: %s", err)
            product = {}
        self.has_chamber = product.get("chamberTempCtrlState") == 1

    def _read_info(self, detail: dict[str, Any]) -> None:
        self.info = PrinterInfo(
            name=detail.get("name") or self.info.name,
            model=detail.get("model") or self.info.model,
            firmware=detail.get("firmwareVersion") or self.info.firmware,
            serial=self.info.serial,
            mac_address=detail.get("macAddr") or self.info.mac_address,
        )
        self._camera_url = detail.get("cameraStreamUrl") or self._camera_url

    async def async_get_state(self) -> PrinterState:
        """Read the printer's current state."""
        detail = await self.client.detail()
        self._read_info(detail)
        return parse_detail(detail, has_chamber=self.has_chamber)

    async def async_get_files(self) -> list[str]:
        """Return the files most recently used on the printer."""
        return await self.client.gcode_list()

    async def async_pause(self) -> None:
        """Pause the current print."""
        await self.client.job_control("pause")

    async def async_resume(self) -> None:
        """Continue a paused print."""
        await self.client.job_control("continue")

    async def async_cancel(self) -> None:
        """Cancel the current print."""
        await self.client.job_control("cancel")

    async def async_print_file(self, file_name: str) -> None:
        """Start printing a file stored on the printer."""
        await self.client.print_gcode(file_name)

    async def async_set_light(self, *, on: bool) -> None:
        """Turn the light on or off."""
        await self.client.set_light(on=on)

    async def async_get_camera_url(self) -> str:
        """Return the URL of the MJPEG camera stream."""
        return (
            self._camera_url
            or f"http://{self.host}:{DEFAULT_CAMERA_PORT}/?action=stream"
        )

    @property
    def supports_clear_platform(self) -> bool:
        """Return True, the HTTP API can clear the platform."""
        return True

    async def async_clear_platform(self) -> None:
        """Tell the printer the build plate has been cleared."""
        await self.client.clear_platform()
