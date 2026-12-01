"""Set up Public EV Charging NL and its Home Assistant platforms."""

from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .coordinator import NDWCoordinator
from .device import hub_identifier

PLATFORMS = [Platform.SENSOR, Platform.BUTTON]


async def async_setup(hass, config) -> bool:
    """Serve only bundled, non-personal marker artwork."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(
            f"/api/{DOMAIN}/markers",
            str(Path(__file__).parent / "markers"),
            True,
        )
    ])
    return True


async def async_setup_entry(hass, entry) -> bool:
    """Initialize the coordinator before creating the hub and its entities."""
    coordinator = NDWCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hub = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={hub_identifier(entry.entry_id)},
        name=entry.title,
        model="Public EV charging station search area",
    )
    coordinator.hub_device_id = hub.id
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass, entry) -> None:
    """Apply changed search options."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry) -> bool:
    """Unload platforms when a hub is disabled or removed."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry) -> None:
    """Delete persisted identities when the configuration is explicitly removed."""
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
