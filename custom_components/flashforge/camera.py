"""FlashForge camera integration."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import aiohttp
from homeassistant.components.camera import Camera
from homeassistant.helpers.aiohttp_client import (
    async_aiohttp_proxy_web,
    async_get_clientsession,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

if TYPE_CHECKING:
    from aiohttp import web
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data_update_coordinator import (
        FlashForgeConfigEntry,
        FlashForgeDataUpdateCoordinator,
    )

_LOGGER = logging.getLogger(__name__)

STILL_IMAGE_TIMEOUT = 10
# Stop reading the stream if no complete frame turns up within this many bytes.
MAX_FRAME_BYTES = 5 * 1024 * 1024


def extract_image_from_mjpeg(data: bytes) -> bytes | None:
    """Return the first complete jpg found in MJPEG data, if any."""
    jpg_start = data.find(b"\xff\xd8")
    if jpg_start == -1:
        return None
    jpg_end = data.find(b"\xff\xd9", jpg_start)
    if jpg_end == -1:
        return None
    return data[jpg_start : jpg_end + 2]


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: FlashForgeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the available FlashForge camera platform."""
    coordinator = config_entry.runtime_data
    mjpeg_url = await coordinator.printer.network.getCameraStream()
    async_add_entities([FlashForgeCamera(coordinator, mjpeg_url)])


class FlashForgeCamera(CoordinatorEntity, Camera):
    """FlashForge camera object."""

    _attr_has_entity_name = True
    _attr_name = "Camera"
    _attr_is_streaming = True

    def __init__(
        self, coordinator: FlashForgeDataUpdateCoordinator, mjpeg_url: str
    ) -> None:
        """Initialize."""
        CoordinatorEntity.__init__(self, coordinator)
        Camera.__init__(self)
        self._mjpeg_url = mjpeg_url
        self._attr_device_info = coordinator.device_info
        self._attr_unique_id = f"{coordinator.base_unique_id}_camera"

    async def async_camera_image(
        self,
        width: int | None = None,  # noqa: ARG002
        height: int | None = None,  # noqa: ARG002
    ) -> bytes | None:
        """Return a still image grabbed from the MJPEG stream."""
        if not self.available:
            _LOGGER.debug("Unable to get still image when %s is offline", self.name)
            return None

        websession = async_get_clientsession(self.hass)
        data = b""
        try:
            async with asyncio.timeout(STILL_IMAGE_TIMEOUT):
                async with websession.get(self._mjpeg_url) as response:
                    async for chunk in response.content.iter_any():
                        data += chunk
                        if (image := extract_image_from_mjpeg(data)) is not None:
                            return image
                        if len(data) > MAX_FRAME_BYTES:
                            break
        except (TimeoutError, aiohttp.ClientError) as err:
            _LOGGER.debug("Could not get still image from %s: %s", self.name, err)
        return None

    async def handle_async_mjpeg_stream(
        self, request: web.Request
    ) -> web.StreamResponse | None:
        """Generate an HTTP MJPEG stream from the camera."""
        if not self.available:
            _LOGGER.debug("Attempt to stream when %s is offline", self.name)
            return None

        websession = async_get_clientsession(self.hass)
        stream_coro = websession.get(self._mjpeg_url)

        return await async_aiohttp_proxy_web(self.hass, request, stream_coro)
