"""
Client for the FlashForge HTTP API on port 8898.

Adventurer 5M, 5M Pro and AD5X printers answer this API. Every request is a
POST with the printer's serial number and check code in the JSON body. The
printer always answers HTTP 200, and reports errors in the "code" field of
the JSON reply.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

import aiohttp

from .const import HTTP_PORT

if TYPE_CHECKING:
    from aiohttp import ClientSession

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = 10

# Reply codes of the printer. Code -1 ("Parameters is error") is what the
# printer answers when the serial number or check code is missing.
CODE_OK = 0
CODE_UNAUTHORIZED = 3
CODE_BAD_PARAMETERS = -1


class FlashForgeApiError(Exception):
    """The printer answered, but reported an error."""


class FlashForgeAuthError(FlashForgeApiError):
    """The printer rejected the serial number or check code."""


class FlashForgeHttpClient:
    """Talk to a FlashForge printer over its HTTP API."""

    def __init__(
        self,
        session: ClientSession,
        host: str,
        serial_number: str,
        check_code: str,
        port: int = HTTP_PORT,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._base_url = f"http://{host}:{port}"
        self._auth = {"serialNumber": serial_number, "checkCode": check_code}
        self.host = host

    async def _post(self, path: str, body: dict[str, Any] | None = None) -> dict:
        """POST to the printer and return the reply when it reports success."""
        payload = {**self._auth, **(body or {})}
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.post(
                    f"{self._base_url}{path}", json=payload
                )
                response.raise_for_status()
                # The printer does not always send a JSON content type.
                data = await response.json(content_type=None)
        except aiohttp.ClientError as err:
            msg = f"Error talking to {self._base_url}{path}: {err}"
            raise ConnectionError(msg) from err
        except ValueError as err:
            msg = f"Invalid reply from {self._base_url}{path}: {err}"
            raise ConnectionError(msg) from err

        if not isinstance(data, dict):
            msg = f"Unexpected reply from {path}: {data!r}"
            raise FlashForgeApiError(msg)

        code = data.get("code")
        if code == CODE_OK:
            return data
        message = data.get("message") or "unknown error"
        if code in (CODE_UNAUTHORIZED, CODE_BAD_PARAMETERS):
            msg = f"Printer rejected the serial number or check code: {message}"
            raise FlashForgeAuthError(msg)
        msg = f"Printer answered {path} with code {code}: {message}"
        raise FlashForgeApiError(msg)

    async def detail(self) -> dict[str, Any]:
        """Return the printer's status, temperatures and current job."""
        data = await self._post("/detail")
        return data.get("detail") or {}

    async def product(self) -> dict[str, Any]:
        """Return which controls the printer has."""
        data = await self._post("/product")
        return data.get("product") or {}

    async def gcode_list(self) -> list[str]:
        """
        Return the names of the files most recently used on the printer.

        The 5M and 5M Pro answer with a list of names in "gcodeList". The AD5X
        answers with "gcodeListDetail", a list of objects with more details.
        """
        data = await self._post("/gcodeList")
        files: list[str] = []
        for item in data.get("gcodeListDetail") or data.get("gcodeList") or []:
            name = item.get("gcodeFileName") if isinstance(item, dict) else item
            if isinstance(name, str) and name:
                files.append(name)
        return files

    async def print_gcode(self, file_name: str, *, leveling: bool = False) -> None:
        """Start printing a file that is stored on the printer."""
        await self._post(
            "/printGcode",
            {"fileName": file_name, "levelingBeforePrint": leveling},
        )

    async def control(self, cmd: str, args: dict[str, Any]) -> None:
        """Send a control command, such as the light or job control."""
        await self._post("/control", {"payload": {"cmd": cmd, "args": args}})

    async def set_light(self, *, on: bool) -> None:
        """Turn the printer's light on or off."""
        await self.control("lightControl_cmd", {"status": "open" if on else "close"})

    async def job_control(self, action: str) -> None:
        """Pause, continue or cancel the current print."""
        await self.control("jobCtl_cmd", {"jobID": "", "action": action})

    async def clear_platform(self) -> None:
        """Tell the printer the build plate has been cleared after a print."""
        await self.control("stateCtrl_cmd", {"action": "setClearPlatform"})
