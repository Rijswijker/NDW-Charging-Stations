from math import cos, radians
import aiohttp
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .const import URL
from .matching import parse, distance

async def fetch(hass, config):
    lat, lon, radius = config['latitude'], config['longitude'], config['radius']
    dy = radius / 111000; dx = dy / max(.01, cos(radians(lat)))
    bbox = f'{lon-dx},{lat-dy},{lon+dx},{lat+dy}'
    session = async_get_clientsession(hass)
    async with session.get(URL, params={'bbox':bbox}, headers={'Accept':'application/json'}, timeout=aiohttp.ClientTimeout(total=30)) as response:
        response.raise_for_status()
        payload = await response.json()
        objects = parse(payload)
        total = response.headers.get('x-total-count')
        if total and int(total)>len(payload['features']):
            raise ValueError('Incomplete NDW response (pagination); reduce search radius')
    return {i:f for i,f in objects.items() if distance([lon,lat],f['coordinates']) <= radius}
