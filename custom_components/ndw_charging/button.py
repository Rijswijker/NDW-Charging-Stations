from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .device import hub_info
class Refresh(CoordinatorEntity,ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = 'Refresh'
    _attr_icon='mdi:refresh'
    @property
    def available(self): return True
    def __init__(self,c,entry):
        super().__init__(c); self._attr_unique_id=entry.entry_id+'_refresh'
        self._attr_device_info=hub_info(entry)
    async def async_press(self): await self.coordinator.async_request_refresh()
async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Refresh(entry.runtime_data,entry)])
