"""Download and share one optional OCPI tariff cache across all search hubs."""

import asyncio
from datetime import datetime, timezone
import gzip
import io
import json
import logging
from time import monotonic

import aiohttp
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN, USER_AGENT
from .tariff_model import TariffIndex, tariff_index

URL = "https://opendata.ndw.nu/charging_point_tariffs_ocpi.json.gz"
LOGGER = logging.getLogger(__name__)
REFRESH_INTERVAL = 6 * 60 * 60
RETRY_INTERVAL = 15 * 60
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024
MAX_DECODED_BYTES = 128 * 1024 * 1024


def decode(payload: bytes) -> TariffIndex:
    """Decode the gzip/JSON feed with a bounded decompressed size."""
    if payload[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(payload)) as source:
            payload = source.read(MAX_DECODED_BYTES + 1)
    if len(payload) > MAX_DECODED_BYTES:
        raise ValueError("Tariff file exceeds size limit")
    return tariff_index(json.loads(payload))


class TariffCache:
    """Keep the last valid tariff index in memory without blocking polling."""

    def __init__(self, hass) -> None:
        self.hass = hass
        self.index: TariffIndex = {}
        self.updated: str | None = None
        self.error: str | None = None
        self.next_attempt = 0.0
        self.task: asyncio.Task | None = None

    def schedule(self) -> None:
        """Start at most one tariff refresh when the shared cache is due."""
        if monotonic() < self.next_attempt:
            return
        if self.task is not None and not self.task.done():
            return
        self.next_attempt = monotonic() + RETRY_INTERVAL
        self.task = self.hass.async_create_task(self.refresh())

    async def refresh(self) -> None:
        """Fetch and decode the tariff dataset; retain a valid cache on failure."""
        try:
            session = async_get_clientsession(self.hass)
            async with session.get(
                URL,
                headers={"User-Agent": USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=90),
            ) as response:
                response.raise_for_status()
                buffer = bytearray()
                async for chunk in response.content.iter_chunked(65_536):
                    buffer.extend(chunk)
                    if len(buffer) > MAX_DOWNLOAD_BYTES:
                        raise ValueError("Tariff download exceeds size limit")
            index = await self.hass.async_add_executor_job(decode, bytes(buffer))
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError, EOFError) as err:
            self.error = type(err).__name__
            LOGGER.warning(
                "NDW tariff refresh failed (%s); availability polling is unaffected", self.error
            )
            return
        self.index = index
        self.updated = datetime.now(timezone.utc).isoformat()
        self.error = None
        self.next_attempt = monotonic() + REFRESH_INTERVAL


def get_cache(hass) -> TariffCache:
    """Return the single process-wide tariff cache."""
    key = f"{DOMAIN}_tariff_cache"
    if key not in hass.data:
        hass.data[key] = TariffCache(hass)
    return hass.data[key]
