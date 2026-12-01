"""Stable device registry identities for the hub and charging stations."""
from homeassistant.helpers.device_registry import DeviceInfo
from .const import DOMAIN


def hub_identifier(entry_id):
    return (DOMAIN, f"hub_{entry_id}")


def hub_info(entry):
    return DeviceInfo(
        identifiers={hub_identifier(entry.entry_id)},
        name=entry.title,
        model="NDW charging station search area",
    )


def station_info(entry, record, hub_device_id):
    """Use the persisted UUID, never the changing operator ID."""
    kwargs = {
        "identifiers": {(DOMAIN, record["uid"])},
        "name": record["name"],
        "model": "Public charging station",
    }
    if "via_device_id" in getattr(DeviceInfo, "__annotations__", {}):
        kwargs["via_device_id"] = hub_device_id
    else:
        kwargs["via_device"] = hub_identifier(entry.entry_id)
    return DeviceInfo(**kwargs)
