import logging
from datetime import timedelta
from copy import deepcopy
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from .api import fetch
from .matching import reconcile
from .const import DOMAIN

class NDWCoordinator(DataUpdateCoordinator):
    def __init__(self,hass,entry):
        super().__init__(hass,logging.getLogger(__name__),name=DOMAIN,config_entry=entry,update_interval=timedelta(seconds=entry.options.get('interval',entry.data['interval'])))
        self.entry=entry
        self.store=Store(hass,1,f'{DOMAIN}.{entry.entry_id}')
        self.records={}
        self.last_refresh=None
    async def _async_setup(self):
        saved=await self.store.async_load()
        self.records=saved['records'] if saved else deepcopy(self.entry.data['records'])
        selection=self.entry.options.get('selected')
        revision=self.entry.options.get('revision')
        if selection is not None and (not saved or saved.get('revision')!=revision):
            for uid,r in self.records.items():
                r['selected']=uid in selection; r['excluded']=uid not in selection
        self.revision=revision
    async def _async_update_data(self):
        try:
            features=await fetch(self.hass,{**self.entry.data,**self.entry.options})
            before=deepcopy(self.records)
            live=reconcile(self.records,features,self.entry.options.get('automatic',self.entry.data['automatic']))
            if before!=self.records or self.last_refresh is None:
                await self.store.async_save({'records':self.records,'revision':self.revision})
            self.last_refresh=dt_util.utcnow()
            return {'features':features,'live':live}
        except Exception as err:
            raise UpdateFailed(str(err)) from err
