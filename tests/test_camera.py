"""Tests for the Flashforge camera."""

from unittest.mock import MagicMock

import pytest
from homeassistant.components.camera import async_get_image
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.flashforge.camera import extract_image_from_mjpeg

from . import init_integration

STREAM_URL = "http://127.0.0.1:8080/?action=stream"
JPEG = b"\xff\xd8jpegdata\xff\xd9"


def test_extract_image_from_mjpeg():
    """A frame is cut out of MJPEG data, and partial data gives nothing."""
    data = b"--boundary\r\nContent-Type: image/jpeg\r\n\r\n" + JPEG + b"\r\n--b"
    assert extract_image_from_mjpeg(data) == JPEG
    assert extract_image_from_mjpeg(b"\xff\xd8partial") is None
    assert extract_image_from_mjpeg(b"no image") is None


@pytest.mark.asyncio
async def test_camera_still_image(
    enable_custom_integrations,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    aioclient_mock: AiohttpClientMocker,
):
    """The still image is read from the MJPEG stream without blocking."""
    mock_printer_network.getCameraStream.return_value = STREAM_URL
    aioclient_mock.get(STREAM_URL, content=b"--boundary\r\n\r\n" + JPEG + b"\r\n")
    await init_integration(hass)

    image = await async_get_image(hass, "camera.adventurer4_camera")
    assert image.content == JPEG
