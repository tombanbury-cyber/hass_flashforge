"""Tests for the Flashforge camera."""

import asyncio
from collections.abc import Generator
from datetime import timedelta
from unittest.mock import MagicMock, patch

import aiohttp
import pytest
from homeassistant.components.camera import async_get_image
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.flashforge.camera import RETRY_DELAY

from . import init_integration

STREAM_URL = "http://127.0.0.1:8080/?action=stream"
CAMERA = "camera.adventurer4_camera"
JPEG = b"\xff\xd8jpegdata\xff\xd9"


class FakeStream:
    """A camera connection that stays open after its first frame."""

    def __init__(self) -> None:
        """Initialize."""
        self.requests = 0
        self.connected = 0
        self.disconnected = asyncio.Event()

    def get(self, *args, **kwargs) -> "FakeStream":
        """Return the response, like aiohttp's session does."""
        self.requests += 1
        return self

    async def __aenter__(self) -> "FakeStream":
        """Connect."""
        self.connected += 1
        return self

    async def __aexit__(self, *args) -> None:
        """Disconnect."""
        self.connected -= 1
        self.disconnected.set()

    @property
    def content(self) -> "FakeStream":
        """Return the body."""
        return self

    def raise_for_status(self) -> None:
        """Accept the response."""

    async def iter_any(self):
        """Send one frame, then keep the connection open."""
        yield b"--boundary\r\n\r\n" + JPEG + b"\r\n"
        await asyncio.Event().wait()


@pytest.fixture
def fake_stream() -> Generator[FakeStream]:
    """Connect the camera to a fake stream."""
    stream = FakeStream()
    with patch(
        "custom_components.flashforge.camera.async_get_clientsession",
        return_value=stream,
    ):
        yield stream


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

    image = await async_get_image(hass, CAMERA)
    assert image.content == JPEG


@pytest.mark.asyncio
async def test_busy_camera_is_unavailable_then_retried(
    enable_custom_integrations,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    aioclient_mock: AiohttpClientMocker,
):
    """Only the camera becomes unavailable, and a request after the delay retries."""
    mock_printer_network.getCameraStream.return_value = STREAM_URL
    aioclient_mock.get(STREAM_URL, exc=aiohttp.ServerDisconnectedError())
    await init_integration(hass)
    others = [
        state.entity_id
        for state in hass.states.async_all()
        if state.entity_id != CAMERA and state.state != STATE_UNAVAILABLE
    ]
    assert others

    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, CAMERA)
    assert hass.states.get(CAMERA).state == STATE_UNAVAILABLE
    assert all(hass.states.get(other).state != STATE_UNAVAILABLE for other in others)
    assert aioclient_mock.call_count == 1

    # Requests during the delay don't contact the camera.
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, CAMERA)
    assert aioclient_mock.call_count == 1

    aioclient_mock.clear_requests()
    aioclient_mock.get(STREAM_URL, content=JPEG)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=RETRY_DELAY + 1))
    await hass.async_block_till_done()
    assert hass.states.get(CAMERA).state != STATE_UNAVAILABLE
    # The end of the delay doesn't contact the camera either.
    assert aioclient_mock.call_count == 0

    image = await async_get_image(hass, CAMERA)
    assert image.content == JPEG
    assert aioclient_mock.call_count == 1


@pytest.mark.asyncio
async def test_live_viewers_and_still_image_share_connection(
    enable_custom_integrations,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    fake_stream: FakeStream,
    hass_client: ClientSessionGenerator,
):
    """Live video and still images share a connection that closes after use."""
    mock_printer_network.getCameraStream.return_value = STREAM_URL
    await init_integration(hass)
    client = await hass_client()
    url = f"/api/camera_proxy_stream/{CAMERA}"

    async with asyncio.timeout(5):
        first = await client.get(url)
        second = await client.get(url)
        for response in (first, second):
            assert response.status == 200
            assert response.content_type == "multipart/x-mixed-replace"
            assert JPEG in await response.content.readuntil(b"\xff\xd9")

        image = await async_get_image(hass, CAMERA)
        assert image.content == JPEG
        assert fake_stream.requests == 1
        assert fake_stream.connected == 1

        entry = hass.config_entries.async_entries("flashforge")[0]
        await hass.config_entries.async_unload(entry.entry_id)
        await fake_stream.disconnected.wait()
        # Both viewers are told that the stream ended.
        await first.read()
        await second.read()
    assert fake_stream.requests == 1
