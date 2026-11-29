"""Sensors for the NovaStar VX integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_CARD_ENTITIES, DEFAULT_CARD_ENTITIES
from .coordinator import NovaConfigEntry, NovaCoordinator
from .entity import (
    NovaEntity,
    card_label,
    controller_device,
    is_unusual_module_flag,
    port_device,
)
from .protocol import CardStatus, input_label

ONLINE = "cards_online"
MAX_TEMP = "max_temperature"
MIN_VOLT = "min_voltage"
FLAGGED = "module_flag"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NovaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coord = entry.runtime_data
    entities: list[SensorEntity] = [
        Summary(coord, None, kind) for kind in (ONLINE, MAX_TEMP, MIN_VOLT, FLAGGED)
    ]
    card_entities = entry.options.get(CONF_CARD_ENTITIES, DEFAULT_CARD_ENTITIES)
    for port, count in coord.layout.items():
        entities.extend(Summary(coord, port, kind) for kind in (ONLINE, MAX_TEMP, MIN_VOLT))
        if card_entities:
            for index in range(count):
                entities.append(CardValue(coord, port, index, "temperature"))
                entities.append(CardValue(coord, port, index, "voltage"))
    data = coord.data
    if data is not None:
        # Resolutions exist on controllers that have an input table (the VX1000 does).
        if data.output_resolution is not None:
            entities.append(OutputResolution(coord, "output_resolution"))
        if data.monitor_resolution is not None:
            entities.append(OutputResolution(coord, "monitor_resolution"))
        entities.extend(InputResolution(coord, item.signal) for item in data.input_signals)
    async_add_entities(entities)


def _set_unit(entity: SensorEntity, kind: str) -> None:
    if kind in (MAX_TEMP, "temperature"):
        entity._attr_device_class = SensorDeviceClass.TEMPERATURE
        entity._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    elif kind in (MIN_VOLT, "voltage"):
        entity._attr_device_class = SensorDeviceClass.VOLTAGE
        entity._attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
        entity._attr_suggested_display_precision = 1


class Summary(NovaEntity, SensorEntity):
    """A value summarised over all cards, or over the cards of one output."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coord: NovaCoordinator, port: int | None, kind: str) -> None:
        super().__init__(coord)
        self.port, self.kind = port, kind
        self._attr_translation_key = kind
        scope = "all" if port is None else f"port{port}"
        self._attr_unique_id = f"{coord.config_entry.entry_id}_{scope}_{kind}"
        self._attr_device_info = (
            controller_device(coord) if port is None else port_device(coord, port)
        )
        _set_unit(self, kind)

    def _cards(self) -> list[CardStatus]:
        return [
            c
            for (p, _), c in self.coordinator.data.cards.items()
            if self.port is None or p == self.port
        ]

    def _pick(self) -> CardStatus | None:
        online = [c for c in self._cards() if c.online]
        if self.kind == MAX_TEMP:
            vals = [c for c in online if c.temperature is not None]
            return max(vals, key=lambda c: c.temperature) if vals else None
        vals = [c for c in online if c.voltage is not None]
        return min(vals, key=lambda c: c.voltage) if vals else None

    @property
    def native_value(self) -> Any:
        cards = self._cards()
        if self.kind == ONLINE:
            return sum(c.online for c in cards)
        if self.kind == FLAGGED:
            data = self.coordinator.data
            return sum(1 for c in cards if c.online and is_unusual_module_flag(data, c))
        card = self._pick()
        if card is None:
            return None
        return card.temperature if self.kind == MAX_TEMP else card.voltage

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        cards = self._cards()
        if self.kind == ONLINE:
            layout = self.coordinator.layout
            expected = sum(layout.values()) if self.port is None else layout[self.port]
            return {
                "expected": expected,
                "offline_cards": [card_label(c.port, c.index) for c in cards if not c.online],
            }
        if self.kind == FLAGGED:
            data = self.coordinator.data
            usual = data.module_flag_baseline
            return {
                # Most cards report this value; the cards listed differ from it.
                "usual_flag": f"0x{usual:02X}" if usual is not None else None,
                "cards": {
                    card_label(c.port, c.index): f"0x{c.module_flag:02X}"
                    for c in cards
                    if c.online and is_unusual_module_flag(data, c)
                },
            }
        card = self._pick()
        return {"card": card_label(card.port, card.index)} if card else None


class CardValue(NovaEntity, SensorEntity):
    """Temperature or voltage of one receiving card."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coord: NovaCoordinator, port: int, index: int, kind: str) -> None:
        super().__init__(coord)
        self.port, self.index, self.kind = port, index, kind
        self._attr_translation_key = f"card_{kind}"
        self._attr_translation_placeholders = {"card": str(index + 1)}
        self._attr_unique_id = f"{coord.config_entry.entry_id}_p{port}_c{index}_{kind}"
        self._attr_device_info = port_device(coord, port)
        _set_unit(self, kind)

    @property
    def native_value(self) -> float | None:
        card = self.coordinator.data.cards.get((self.port, self.index))
        if card is None or not card.online:
            return None
        return card.temperature if self.kind == "temperature" else card.voltage


def _format(width: int, height: int) -> str:
    return f"{width}x{height}"


class OutputResolution(NovaEntity, SensorEntity):
    """A resolution the controller outputs: the LED screen, or the monitor output."""

    def __init__(self, coord: NovaCoordinator, kind: str) -> None:
        super().__init__(coord)
        self.kind = kind
        self._attr_translation_key = kind
        self._attr_unique_id = f"{coord.config_entry.entry_id}_{kind}"
        self._attr_device_info = controller_device(coord)

    def _resolution(self):
        data = self.coordinator.data
        return (
            data.output_resolution if self.kind == "output_resolution" else data.monitor_resolution
        )

    @property
    def native_value(self) -> str | None:
        res = self._resolution()
        return _format(res.width, res.height) if res else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        res = self._resolution()
        if res is None:
            return {}
        return {"width": res.width, "height": res.height, "refresh_rate": res.refresh}


class InputResolution(NovaEntity, SensorEntity):
    """The resolution of the signal on one input (unknown while there is no signal)."""

    _attr_translation_key = "input_resolution"

    def __init__(self, coord: NovaCoordinator, signal: int) -> None:
        super().__init__(coord)
        self.signal = signal
        self._attr_unique_id = f"{coord.config_entry.entry_id}_input_{signal:02x}_resolution"
        self._attr_translation_placeholders = {"input": input_label(signal)}
        self._attr_device_info = controller_device(coord)

    def _input(self):
        return next(
            (i for i in self.coordinator.data.input_signals if i.signal == self.signal), None
        )

    @property
    def native_value(self) -> str | None:
        item = self._input()
        return _format(item.width, item.height) if item and item.locked else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        item = self._input()
        if item is None:
            return {}
        attrs: dict[str, Any] = {"signal": item.locked}
        if item.locked:
            attrs |= {"width": item.width, "height": item.height, "refresh_rate": item.refresh}
        return attrs
