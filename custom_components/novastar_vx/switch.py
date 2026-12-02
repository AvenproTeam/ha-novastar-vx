"""Switches that control the NovaStar VX controller: freeze and black."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NovaConfigEntry, NovaCoordinator
from .entity import NovaControlEntity, NovaEntity, control_allowed, controller_device
from .protocol import DISPLAY_MODES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NovaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the pause switch, and the control switches when control is allowed."""
    coord = entry.runtime_data
    entities: list[SwitchEntity] = [PauseMonitoring(coord)]
    if control_allowed(hass, entry, Platform.SWITCH):
        entities += [DisplayModeSwitch(coord, "freeze"), DisplayModeSwitch(coord, "black")]
    async_add_entities(entities)


class DisplayModeSwitch(NovaControlEntity, SwitchEntity):
    """On while the screen is in one display mode (frozen, or black).

    Turning it off returns to the normal picture, but only if the screen is
    still in this mode, so "freeze off" can't undo a blackout set by someone else.
    """

    def __init__(self, coord: NovaCoordinator, mode: str) -> None:
        super().__init__(coord, mode)
        self.mode = mode

    @property
    def is_on(self) -> bool | None:
        control = self._control
        if control is None or control.display_mode is None:
            return None
        return control.display_mode == DISPLAY_MODES[self.mode]

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(self.mode)

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self.is_on is False:
            return
        await self._set("normal")

    async def _set(self, mode: str) -> None:
        await self.coordinator.async_control(
            lambda: self.coordinator.client.set_display_mode(mode),
            display_mode=DISPLAY_MODES[mode],
        )


class PauseMonitoring(NovaEntity, SwitchEntity):
    """While on, the integration sends no request to the controller.

    Turn it on before working with NovaLCT (calibration, for example), so the controller
    only talks to NovaLCT. It is off again after a restart.
    """

    _attr_translation_key = "pause_monitoring"
    _attr_icon = "mdi:pause-circle-outline"

    def __init__(self, coord: NovaCoordinator) -> None:
        super().__init__(coord)
        self._attr_unique_id = f"{coord.config_entry.entry_id}_pause_monitoring"
        self._attr_device_info = controller_device(coord)

    @property
    def is_on(self) -> bool:
        return self.coordinator.paused

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_paused(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_paused(False)
