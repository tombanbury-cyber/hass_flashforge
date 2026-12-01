"""Share one MJPEG connection between everything that shows the camera."""

from __future__ import annotations

import asyncio
import logging
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

import aiohttp

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Generator

_LOGGER = logging.getLogger(__name__)

# Home Assistant gives up on a still image after 10 seconds. Stay below that, so
# that a camera that doesn't answer is noticed before the request is cancelled.
FIRST_FRAME_TIMEOUT = 8
# End the stream if the printer sends nothing for this long.
READ_TIMEOUT = 10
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


class _Connection:
    """The latest frame of one connection, and how many are watching it."""

    def __init__(self) -> None:
        self.viewers = 0
        self.frame: bytes | None = None
        self.frame_number = 0
        self.ended = False
        self.changed = asyncio.Event()

    def _wake_viewers(self) -> None:
        self.changed.set()
        self.changed = asyncio.Event()

    def add_frame(self, frame: bytes) -> None:
        self.frame = frame
        self.frame_number += 1
        self._wake_viewers()

    def end(self) -> None:
        self.ended = True
        self._wake_viewers()


class MjpegViewer:
    """One viewer of the shared stream."""

    def __init__(self, connection: _Connection) -> None:
        """Initialize."""
        self._connection = connection
        self._seen = 0

    async def next_frame(self) -> bytes | None:
        """
        Return the newest frame not seen yet, or None when the stream ends.

        A viewer that is slower than the camera skips frames.
        """
        connection = self._connection
        while connection.frame_number == self._seen:
            if connection.ended:
                return None
            await connection.changed.wait()
        self._seen = connection.frame_number
        return connection.frame


class SharedMjpegStream:
    """
    Read an MJPEG stream over one connection, only while it has viewers.

    The AD5X camera only accepts one connection at a time.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        url: str,
        create_task: Callable[[Coroutine[Any, Any, None]], asyncio.Task[None]],
        on_failure: Callable[[], None],
    ) -> None:
        """Initialize. on_failure is called when no frame could be read."""
        self._session = session
        self._url = url
        self._create_task = create_task
        self._on_failure = on_failure
        self._connection: _Connection | None = None
        self._task: asyncio.Task[None] | None = None
        # Held while connected, so the old connection closes before a new one opens.
        self._lock = asyncio.Lock()

    @contextmanager
    def view(self) -> Generator[MjpegViewer]:
        """Watch the stream, and disconnect when the last viewer leaves."""
        if (connection := self._connection) is None:
            connection = self._connection = _Connection()
            self._task = self._create_task(self._read(connection))
        connection.viewers += 1
        try:
            yield MjpegViewer(connection)
        finally:
            connection.viewers -= 1
            if not connection.viewers and connection is self._connection:
                self.close()

    def close(self) -> None:
        """Disconnect from the camera and end the stream for all viewers."""
        if self._connection is None:
            return
        self._connection.end()
        self._connection = None
        if self._task is not None:
            self._task.cancel()

    async def _read(self, connection: _Connection) -> None:
        """Read frames from the camera until the stream ends."""
        timeout = aiohttp.ClientTimeout(total=None, sock_read=READ_TIMEOUT)
        closed = False
        try:
            async with (
                asyncio.timeout(FIRST_FRAME_TIMEOUT) as deadline,
                self._lock,
                self._session.get(self._url, timeout=timeout) as response,
            ):
                response.raise_for_status()
                data = b""
                async for chunk in response.content.iter_any():
                    data += chunk
                    while (image := extract_image_from_mjpeg(data)) is not None:
                        data = data.partition(image)[2]
                        if connection.frame is None:
                            deadline.reschedule(None)
                        connection.add_frame(image)
                    if len(data) > MAX_FRAME_BYTES:
                        break
        except (TimeoutError, aiohttp.ClientError) as err:
            # Only log the type, as the message can include the camera's URL.
            _LOGGER.debug("Camera stream stopped: %s", type(err).__name__)
        finally:
            closed = connection.ended
            connection.end()
            if connection is self._connection:
                self._connection = None

        if connection.frame is None and not closed:
            self._on_failure()
