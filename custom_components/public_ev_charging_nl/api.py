"""Retrieve one geographic availability dataset per polling cycle."""

from math import cos, radians

import aiohttp
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import URL, USER_AGENT
from .matching import distance, parse
from .profiles import enrich_location, resolve_location


def bounding_box(latitude: float, longitude: float, radius: int) -> str:
    """Build a bounding box in NDW's longitude-first coordinate order."""
    latitude_delta = radius / 111_000
    longitude_delta = latitude_delta / max(0.01, cos(radians(latitude)))
    west = max(-180, longitude - longitude_delta)
    south = max(-90, latitude - latitude_delta)
    east = min(180, longitude + longitude_delta)
    north = min(90, latitude + latitude_delta)
    if (east - west) * (north - south) > 1:
        raise ValueError("Search area exceeds the NDW bounding box limit")
    return f"{west:.8f},{south:.8f},{east:.8f},{north:.8f}"


async def fetch(
    hass, config: dict, center: tuple[float, float] | None = None
) -> dict[str, dict]:
    """Fetch and validate data, then filter the bounding box to a circle."""
    latitude, longitude = center if center is not None else resolve_location(hass, config)
    radius = config["radius"]
    session = async_get_clientsession(hass)
    async with session.get(
        URL,
        params={"bbox": bounding_box(latitude, longitude, radius)},
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        timeout=aiohttp.ClientTimeout(total=30),
    ) as response:
        response.raise_for_status()
        payload = await response.json()
        objects = parse(payload)
        total = response.headers.get("x-total-count")
        received = len(payload["features"])
        if (total and int(total) > received) or (not total and received >= 1000):
            raise ValueError("Possibly incomplete NDW response; reduce search radius")
    features = {
        station_id: feature
        for station_id, feature in objects.items()
        if distance([longitude, latitude], feature["coordinates"]) <= radius
    }
    return enrich_location(features, latitude, longitude)
