"""Selects that control the NovaStar VX controller: display mode and the input of each layer."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NovaConfigEntry, NovaCoordinator
from .entity import NovaControlEntity, control_allowed
from .protocol import DISPLAY_MODES, input_name


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NovaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the control selects (only when control is allowed)."""
    if not control_allowed(hass, entry, Platform.SELECT):
        return
    coord = entry.runtime_data
    control = coord.data.control if coord.data else None
    layers = len(control.layers) if control else 0
    async_add_entities([DisplayMode(coord), *(LayerInput(coord, n) for n in range(layers))])


def _name_of(table: dict[str, int], raw: int | None) -> str | None:
    return next((name for name, value in table.items() if value == raw), None)


class DisplayMode(NovaControlEntity, SelectEntity):
    """Normal picture, frozen picture, or black."""

    _attr_options = list(DISPLAY_MODES)

    def __init__(self, coord: NovaCoordinator) -> None:
        super().__init__(coord, "display_mode")

    @property
    def current_option(self) -> str | None:
        control = self._control
        return _name_of(DISPLAY_MODES, control.display_mode) if control else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        control = self._control
        raw = control.display_mode if control else None
        return {"raw": f"0x{raw:02X}" if raw is not None else None}

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_control(
            lambda: self.coordinator.client.set_display_mode(option),
            display_mode=DISPLAY_MODES[option],
        )


class LayerInput(NovaControlEntity, SelectEntity):
    """The input shown in one layer (window) of the current picture."""

    def __init__(self, coord: NovaCoordinator, layer: int) -> None:
        super().__init__(coord, "layer_input")
        self.layer = layer
        self._attr_unique_id = f"{coord.config_entry.entry_id}_layer_{layer + 1}_input"
        self._attr_translation_placeholders = {"layer": str(layer + 1)}

    @property
    def options(self) -> list[str]:
        control = self._control
        return [input_name(signal) for signal in control.inputs] if control else []

    @property
    def current_option(self) -> str | None:
        control = self._control
        if control is None or self.layer >= len(control.layers):
            return None
        name = input_name(control.layers[self.layer].source)
        return name if name in self.options else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        control = self._control
        if control is None or self.layer >= len(control.layers):
            return {}
        layer = control.layers[self.layer]
        return {"enabled": layer.enabled, "raw": f"0x{layer.source:02X}"}

    async def async_select_option(self, option: str) -> None:
        control = self._control
        if control is None or self.layer >= len(control.layers):
            return
        signal = next((s for s in control.inputs if input_name(s) == option), None)
        if signal is None:
            return
        index = control.inputs.index(signal)
        layers = list(control.layers)
        layers[self.layer] = replace(layers[self.layer], source=signal, index=index)
        await self.coordinator.async_control(
            lambda: self.coordinator.client.set_layer_source(self.layer, signal, index),
            layers=layers,
        )
