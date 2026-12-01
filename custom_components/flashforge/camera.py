"""FlashForge camera integration."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components.camera import Camera
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .mjpeg import SharedMjpegStream

if TYPE_CHECKING:
    from collections.abc import Coroutine
    from datetime import datetime

    from homeassistant.core import CALLBACK_TYPE, HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data_update_coordinator import (
        FlashForgeConfigEntry,
        FlashForgeDataUpdateCoordinator,
    )

_LOGGER = logging.getLogger(__name__)

# How long the camera is unavailable after a failed connection, in seconds.
RETRY_DELAY = 30
# Drop a viewer that stops receiving, so it can't keep the camera connected.
WRITE_TIMEOUT = 10
BOUNDARY = "flashforgeframe"


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: FlashForgeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the available FlashForge camera platform."""
    coordinator = config_entry.runtime_data
    mjpeg_url = await coordinator.backend.async_get_camera_url()
    async_add_entities([FlashForgeCamera(hass, coordinator, mjpeg_url)])


class FlashForgeCamera(CoordinatorEntity, Camera):
    """FlashForge camera object."""

    _attr_has_entity_name = True
    _attr_name = "Camera"
    _attr_is_streaming = True

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: FlashForgeDataUpdateCoordinator,
        mjpeg_url: str,
    ) -> None:
        """Initialize."""
        CoordinatorEntity.__init__(self, coordinator)
        Camera.__init__(self)

        def create_task(coro: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
            return hass.async_create_background_task(coro, "flashforge camera stream")

        self._mjpeg_stream = SharedMjpegStream(
            async_get_clientsession(hass),
            mjpeg_url,
            create_task,
            self._handle_stream_failure,
        )
        self._cancel_retry_delay: CALLBACK_TYPE | None = None
        self._attr_device_info = coordinator.device_info
        self._attr_unique_id = f"{coordinator.base_unique_id}_camera"

    @property
    def available(self) -> bool:
        """Return False if the printer is offline or the camera just failed."""
        return super().available and self._cancel_retry_delay is None

    @callback
    def _handle_stream_failure(self) -> None:
        """
        Make the camera unavailable for a while.

        The camera isn't checked in the background, because each check could take
        its only connection. The next request after the delay tries again.
        """
        if self._cancel_retry_delay is not None:
            return
        self._cancel_retry_delay = async_call_later(
            self.hass, RETRY_DELAY, self._handle_retry_delay_over
        )
        self.async_write_ha_state()

    @callback
    def _handle_retry_delay_over(self, _now: datetime) -> None:
        """Let the next request try to connect."""
        self._cancel_retry_delay = None
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        """Disconnect from the camera."""
        self._mjpeg_stream.close()
        if self._cancel_retry_delay is not None:
            self._cancel_retry_delay()
            self._cancel_retry_delay = None
        await super().async_will_remove_from_hass()

    async def async_camera_image(
        self,
        width: int | None = None,  # noqa: ARG002
        height: int | None = None,  # noqa: ARG002
    ) -> bytes | None:
        """Return the latest frame, from the open stream if there is one."""
        if not self.available:
            _LOGGER.debug("Unable to get still image when %s is offline", self.name)
            return None

        with self._mjpeg_stream.view() as viewer:
            return await viewer.next_frame()

    async def handle_async_mjpeg_stream(
        self, request: web.Request
    ) -> web.StreamResponse | None:
        """Send the shared camera stream to one viewer."""
        if not self.available:
            _LOGGER.debug("Attempt to stream when %s is offline", self.name)
            return None

        with self._mjpeg_stream.view() as viewer:
            if (frame := await viewer.next_frame()) is None:
                return None

            response = web.StreamResponse(
                headers={
                    "Content-Type": f"multipart/x-mixed-replace; boundary={BOUNDARY}"
                }
            )
            await response.prepare(request)
            # The next boundary follows each frame, so that browsers can show the
            # frame right away instead of waiting for the next one.
            part = f"--{BOUNDARY}\r\n".encode()
            while frame is not None:
                part += (
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(frame)}\r\n\r\n".encode()
                    + frame
                    + f"\r\n--{BOUNDARY}\r\n".encode()
                )
                try:
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await response.write(part)
                except TimeoutError:
                    _LOGGER.debug("A viewer of %s stopped receiving", self.name)
                    break
                part = b""
                frame = await viewer.next_frame()
            return response
