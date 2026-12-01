import voluptuous as vol
from uuid import uuid4
from homeassistant import config_entries
from homeassistant.helpers import selector
from .const import DOMAIN
from .api import fetch
from .matching import reconcile

def choices(records):
    return [selector.SelectOptionDict(value=uid,label=f"{r['name']} — {r['coordinates'][1]:.5f}, {r['coordinates'][0]:.5f}") for uid,r in sorted(records.items(),key=lambda item:item[1]['name'])]

def select_schema(records, selected):
    return vol.Schema({vol.Required('selected',default=selected):selector.SelectSelector(selector.SelectSelectorConfig(options=choices(records),multiple=True,mode=selector.SelectSelectorMode.LIST))})

class NDWConfigFlow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1
    async def async_step_user(self,user_input=None):
        errors={}
        if user_input is not None:
            try:
                features=await fetch(self.hass,user_input)
                self.settings=user_input; self.records={}; reconcile(self.records,features,user_input['automatic'])
                return await self.async_step_stations()
            except Exception: errors['base']='cannot_connect'
        defaults=user_input or {'name':'NDW Charging','latitude':self.hass.config.latitude,'longitude':self.hass.config.longitude,'radius':500,'interval':300,'automatic':False}
        return self.async_show_form(step_id='user',errors=errors,data_schema=vol.Schema({
            vol.Required('name',default=defaults['name']):str,
            vol.Required('latitude',default=defaults['latitude']):vol.All(vol.Coerce(float),vol.Range(min=-89,max=89)),
            vol.Required('longitude',default=defaults['longitude']):vol.All(vol.Coerce(float),vol.Range(min=-180,max=180)),
            vol.Required('radius',default=defaults['radius']):vol.All(vol.Coerce(int),vol.Range(min=50,max=5000)),
            vol.Required('interval',default=defaults['interval']):vol.All(vol.Coerce(int),vol.Range(min=60,max=86400)),
            vol.Required('automatic',default=defaults['automatic']):bool}))
    async def async_step_stations(self,user_input=None):
        if user_input is not None:
            for uid,r in self.records.items():
                r['selected']=uid in user_input['selected']; r['excluded']=not r['selected']
            return self.async_create_entry(title=self.settings['name'],data={**self.settings,'records':self.records})
        return self.async_show_form(step_id='stations',data_schema=select_schema(self.records,[uid for uid,r in self.records.items() if r['selected']]))
    @staticmethod
    def async_get_options_flow(config_entry): return NDWOptionsFlow()

class NDWOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self,user_input=None):
        entry=self.config_entry; records=entry.runtime_data.records
        if user_input is not None: return self.async_create_entry(title='',data={**user_input,'revision':uuid4().hex})
        return self.async_show_form(step_id='init',data_schema=vol.Schema({
            vol.Required('radius',default=entry.options.get('radius',entry.data['radius'])):vol.All(vol.Coerce(int),vol.Range(min=50,max=5000)),
            vol.Required('interval',default=entry.options.get('interval',entry.data['interval'])):vol.All(vol.Coerce(int),vol.Range(min=60,max=86400)),
            vol.Required('automatic',default=entry.options.get('automatic',entry.data['automatic'])):bool,
            vol.Required('selected',default=[uid for uid,r in records.items() if r['selected']]):selector.SelectSelector(selector.SelectSelectorConfig(options=choices(records),multiple=True,mode=selector.SelectSelectorMode.LIST))}))
