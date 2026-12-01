"""Manual refresh button for each search area."""

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .device import hub_info


class Refresh(CoordinatorEntity, ButtonEntity):
    """Request a new availability update from the shared coordinator."""

    _attr_has_entity_name = True
    _attr_name = "Refresh"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = entry.entry_id + "_refresh"
        self._attr_device_info = hub_info(entry)

    @property
    def available(self) -> bool:
        """Allow a manual retry after an unsuccessful poll."""
        return True

    async def async_press(self) -> None:
        """Request a refresh without bypassing coordinator debouncing."""
        await self.coordinator.async_request_refresh()


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Add the hub refresh button."""
    async_add_entities([Refresh(entry.runtime_data, entry)])
