"""
Tests for sharing one camera connection, using a real local server.

Like the AD5X camera, the server drops a request while it has another connection.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from unittest.mock import MagicMock, patch

import aiohttp
import pytest

from custom_components.flashforge import mjpeg
from custom_components.flashforge.mjpeg import (
    SharedMjpegStream,
    extract_image_from_mjpeg,
)

JPEG = b"\xff\xd8jpegdata\xff\xd9"


class FakeCamera:
    """A camera that only accepts one connection at a time."""

    def __init__(self) -> None:
        """Initialize."""
        self.busy = False
        self.silent = False
        self.status = b"200 OK"
        self.connected = 0
        self.requests = 0

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Answer one request, and drop it if the camera is in use."""
        try:
            await reader.readuntil(b"\r\n\r\n")
            self.requests += 1
            if self.busy or self.connected:
                return
            self.connected += 1
            try:
                await self.send_frames(reader, writer)
            finally:
                self.connected -= 1
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    async def send_frames(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Send numbered frames until the client disconnects."""
        if self.silent:
            await reader.read()
            return
        writer.write(
            b"HTTP/1.1 " + self.status + b"\r\nContent-Type: "
            b"multipart/x-mixed-replace;boundary=b\r\n\r\n"
        )
        disconnected = asyncio.ensure_future(reader.read())
        number = 0
        while not disconnected.done():
            number += 1
            # Send each frame in two pieces, so that it has to be put together.
            writer.write(b"--b\r\n\r\n\xff\xd8")
            await writer.drain()
            await asyncio.sleep(0.005)
            writer.write(b"%d\xff\xd9\r\n" % number)
            await writer.drain()
            await asyncio.sleep(0.005)
        await disconnected


async def wait_for_connections(camera: FakeCamera, count: int) -> None:
    """Wait until the camera has this many connections."""
    async with asyncio.timeout(2):
        while camera.connected != count:  # noqa: ASYNC110
            await asyncio.sleep(0.005)


@asynccontextmanager
async def running_camera() -> AsyncGenerator[
    tuple[FakeCamera, SharedMjpegStream, MagicMock]
]:
    """Run a fake camera, and a shared stream that reads from it."""
    camera = FakeCamera()
    server = await asyncio.start_server(camera.handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    on_failure = MagicMock()
    async with aiohttp.ClientSession() as session:
        stream = SharedMjpegStream(
            session,
            f"http://127.0.0.1:{port}/?action=stream",
            asyncio.ensure_future,
            on_failure,
        )
        try:
            yield camera, stream, on_failure
        finally:
            stream.close()
            await wait_for_connections(camera, 0)
            server.close()


def test_extract_image_from_mjpeg():
    """A frame is cut out of MJPEG data, and partial data gives nothing."""
    data = b"--boundary\r\nContent-Type: image/jpeg\r\n\r\n" + JPEG + b"\r\n--b"
    assert extract_image_from_mjpeg(data) == JPEG
    assert extract_image_from_mjpeg(b"\xff\xd8partial") is None
    assert extract_image_from_mjpeg(b"no image") is None


@pytest.mark.asyncio
async def test_viewers_share_one_connection(socket_enabled):
    """Viewers share a connection, which closes when the last one leaves."""
    async with running_camera() as (camera, stream, on_failure):
        with stream.view() as first:
            assert await first.next_frame()
            with stream.view() as second:
                assert await second.next_frame()
            # The first viewer still gets new frames after the second one left.
            frame = await first.next_frame()
            assert frame
            assert await first.next_frame() not in (None, frame)
            assert camera.connected == 1

        await wait_for_connections(camera, 0)
        assert camera.requests == 1
        on_failure.assert_not_called()


@pytest.mark.asyncio
async def test_reconnects_after_last_viewer_left(socket_enabled):
    """A new viewer gets a new connection once the old one is closed."""
    async with running_camera() as (camera, stream, on_failure):
        for expected_requests in (1, 2):
            with stream.view() as viewer:
                assert await viewer.next_frame()
            await wait_for_connections(camera, 0)
            assert camera.requests == expected_requests
        on_failure.assert_not_called()


@pytest.mark.asyncio
async def test_busy_camera_then_retry(socket_enabled):
    """A busy camera is reported once, and a later viewer can connect."""
    async with running_camera() as (camera, stream, on_failure):
        camera.busy = True
        with stream.view() as first, stream.view() as second:
            assert await first.next_frame() is None
            assert await second.next_frame() is None
        on_failure.assert_called_once()

        camera.busy = False
        with stream.view() as viewer:
            assert await viewer.next_frame()
        on_failure.assert_called_once()


@pytest.mark.asyncio
async def test_error_status_is_a_failure(socket_enabled):
    """An HTTP error is a failure, whatever the body holds."""
    async with running_camera() as (camera, stream, on_failure):
        camera.status = b"503 Service Unavailable"
        with stream.view() as viewer:
            assert await viewer.next_frame() is None
        on_failure.assert_called_once()


@pytest.mark.asyncio
async def test_silent_camera_is_a_failure(socket_enabled):
    """A camera that accepts the connection but sends nothing is a failure."""
    async with running_camera() as (camera, stream, on_failure):
        camera.silent = True
        with (
            patch.object(mjpeg, "FIRST_FRAME_TIMEOUT", 0.1),
            stream.view() as viewer,
        ):
            assert await viewer.next_frame() is None
        on_failure.assert_called_once()


@pytest.mark.asyncio
async def test_first_frame_timeout_does_not_end_stream(socket_enabled):
    """A working stream goes on after the time allowed for the first frame."""
    async with running_camera() as (camera, stream, on_failure):
        with (
            patch.object(mjpeg, "FIRST_FRAME_TIMEOUT", 0.5),
            stream.view() as viewer,
        ):
            assert await viewer.next_frame()
            await asyncio.sleep(0.7)
            # The first of these can be an old frame, the second one can't.
            assert await viewer.next_frame()
            assert await viewer.next_frame()
        assert camera.requests == 1
        on_failure.assert_not_called()


@pytest.mark.asyncio
async def test_close_is_not_a_failure(socket_enabled):
    """Closing the stream ends it for viewers and disconnects."""
    async with running_camera() as (camera, stream, on_failure):
        with stream.view() as viewer:
            assert await viewer.next_frame()
            stream.close()
            while await viewer.next_frame() is not None:
                pass
        await wait_for_connections(camera, 0)
        on_failure.assert_not_called()


@pytest.mark.asyncio
async def test_leaving_before_first_frame_is_not_a_failure(socket_enabled):
    """A viewer that leaves early doesn't make the camera unavailable."""
    async with running_camera() as (camera, stream, on_failure):
        camera.silent = True
        with stream.view():
            await wait_for_connections(camera, 1)
        await wait_for_connections(camera, 0)
        on_failure.assert_not_called()
