from homeassistant.const import Platform
from homeassistant.helpers.storage import Store
from homeassistant.helpers import device_registry as dr
from .device import hub_identifier
from .const import DOMAIN
from .coordinator import NDWCoordinator
PLATFORMS=[Platform.SENSOR,Platform.BUTTON]

async def async_setup_entry(hass,entry):
    coordinator=NDWCoordinator(hass,entry)
    await coordinator.async_config_entry_first_refresh()
    hub = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={hub_identifier(entry.entry_id)},
        name=entry.title,
        model="NDW charging station search area",
    )
    coordinator.hub_device_id = hub.id
    entry.runtime_data=coordinator
    await hass.config_entries.async_forward_entry_setups(entry,PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True

async def _reload(hass,entry):
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass,entry):
    return await hass.config_entries.async_unload_platforms(entry,PLATFORMS)

async def async_remove_entry(hass,entry):
    await Store(hass,1,f'{DOMAIN}.{entry.entry_id}').async_remove()
