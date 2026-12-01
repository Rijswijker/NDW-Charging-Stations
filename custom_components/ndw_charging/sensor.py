from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers import entity_registry as er
from .device import hub_info, station_info

async def async_setup_entry(hass,entry,async_add_entities):
    c=entry.runtime_data
    added=set()
    registry=er.async_get(hass)
    # Explicit deselection removes the corresponding registry entry on reload.
    for entity in er.async_entries_for_config_entry(registry,entry.entry_id):
        if entity.domain=='sensor' and entity.unique_id in c.records and not c.records[entity.unique_id]['selected']:
            registry.async_remove(entity.entity_id)
    def discover():
        new=[uid for uid,r in c.records.items() if r['selected'] and uid not in added]
        added.update(new)
        if new: async_add_entities([Station(c,uid) for uid in new])
    async_add_entities([Catalog(c,entry),LastRefresh(c,entry)])
    discover()
    entry.async_on_unload(c.async_add_listener(discover))

class Station(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name = True
    _attr_name = 'Availability'
    _attr_icon='mdi:ev-plug-type2'
    def __init__(self,c,uid):
        super().__init__(c); self.uid=uid; self._attr_unique_id=uid
        self._attr_device_info=station_info(c.entry,c.records[uid],c.hub_device_id)
    @property
    def feature(self): return self.coordinator.data['live'].get(self.uid)
    @property
    def available(self): return super().available and self.feature is not None
    @property
    def native_value(self):
        f=self.feature
        if not f or f['available'] is None: return None
        return 'Available' if f['available']>0 else 'Occupied'
    @property
    def extra_state_attributes(self):
        r=self.coordinator.records[self.uid]; f=self.feature or {}
        return {**f,'address':f.get('address',r['address']),'ndw_id':r['ndw_id'],'previous_ndw_ids':r['previous_ndw_ids'],'longitude':r['coordinates'][0],'latitude':r['coordinates'][1]}

class Catalog(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name = True
    _attr_name = 'Stations'
    _attr_icon='mdi:ev-station'
    def __init__(self,c,entry):
        super().__init__(c); self._attr_unique_id=entry.entry_id+'_catalog'
        self._attr_device_info=hub_info(entry)
    @property
    def native_value(self): return len(self.coordinator.data['features'])
    @property
    def extra_state_attributes(self): return {'features':list(self.coordinator.data['features'].values())}

class LastRefresh(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name = True
    _attr_name = 'Last successful refresh'
    _attr_device_class=SensorDeviceClass.TIMESTAMP
    def __init__(self,c,entry):
        super().__init__(c); self._attr_unique_id=entry.entry_id+'_refresh_time'
        self._attr_device_info=hub_info(entry)
    @property
    def native_value(self): return self.coordinator.last_refresh
