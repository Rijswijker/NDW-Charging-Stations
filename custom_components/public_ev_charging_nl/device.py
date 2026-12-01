"""Stable device registry identities for search hubs and fixed stations."""

from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN


def hub_identifier(entry_id: str) -> tuple[str, str]:
    """Return the hub's persistent registry identifier."""
    return DOMAIN, f"hub_{entry_id}"


def hub_info(entry) -> DeviceInfo:
    """Describe a search hub shared by its sensors and refresh button."""
    return DeviceInfo(
        identifiers={hub_identifier(entry.entry_id)},
        name=entry.title,
        model="Public EV charging station search area",
    )


def station_info(entry, record: dict, hub_device_id: str) -> DeviceInfo:
    """Use a persisted UUID rather than the changing provider ID."""
    kwargs = {
        "identifiers": {(DOMAIN, record["uid"])},
        "name": record["name"],
        "model": "Public charging station",
    }
    # Support the old via_device and the newer registry-ID relationship.
    if "via_device_id" in getattr(DeviceInfo, "__annotations__", {}):
        kwargs["via_device_id"] = hub_device_id
    else:
        kwargs["via_device"] = hub_identifier(entry.entry_id)
    return DeviceInfo(**kwargs)
