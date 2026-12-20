"""Button that clears the bit error counters of every receiving card."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NovaConfigEntry, NovaCoordinator
from .entity import BIT_ERRORS_KEY, NovaEntity, bit_errors_allowed, controller_device


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NovaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the clear button when bit error detection is on."""
    if bit_errors_allowed(hass, entry, Platform.BUTTON):
        async_add_entities([ClearBitErrors(entry.runtime_data)])


class ClearBitErrors(NovaEntity, ButtonEntity):
    """Clear every card's bit error counter, as NovaLCT's Clear button does."""

    _attr_translation_key = f"clear_{BIT_ERRORS_KEY}"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:eraser"

    def __init__(self, coord: NovaCoordinator) -> None:
        super().__init__(coord)
        self._attr_unique_id = f"{coord.config_entry.entry_id}_clear_{BIT_ERRORS_KEY}"
        self._attr_device_info = controller_device(coord)

    async def async_press(self) -> None:
        await self.coordinator.async_clear_bit_errors()
