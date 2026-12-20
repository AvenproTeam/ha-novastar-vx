"""Sensors for the NovaStar VX integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import (
    LIGHT_LUX,
    EntityCategory,
    Platform,
    UnitOfElectricPotential,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_CARD_ENTITIES, DEFAULT_CARD_ENTITIES
from .coordinator import NovaConfigEntry, NovaCoordinator
from .entity import (
    BIT_ERRORS_KEY,
    NovaEntity,
    bit_errors_allowed,
    card_label,
    controller_device,
    is_unusual_module_flag,
    port_device,
)
from .protocol import BIT_ERRORS_FULL, CardStatus, input_label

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
        if data.illuminance is not None:
            entities.append(AmbientLight(coord))
    entities.extend(RequestStat(coord, kind) for kind in REQUEST_STATS)
    if bit_errors_allowed(hass, entry, Platform.SENSOR):
        entities.append(BitErrors(coord, None))
        for port, count in coord.layout.items():
            entities.append(BitErrors(coord, port))
            if card_entities:
                entities.extend(BitErrors(coord, port, index) for index in range(count))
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


REQUEST_STATS = ("requests_per_minute", "response_time", "refused_requests")


class BitErrors(NovaEntity, SensorEntity):
    """Bit errors since the previous reading: of one card, one output or the whole screen.

    A card counts the corrupt packets that come in on its input cable, so the first card
    with errors along an output points at the cable (or connector) just before it. A
    count of 65535 means the counter was full: at least that many.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:transit-connection-variant"

    def __init__(self, coord: NovaCoordinator, port: int | None, index: int | None = None) -> None:
        super().__init__(coord)
        self.port, self.index = port, index
        entry_id = coord.config_entry.entry_id
        if index is not None:
            self._attr_translation_key = "card_bit_errors"
            self._attr_translation_placeholders = {"card": str(index + 1)}
            self._attr_unique_id = f"{entry_id}_p{port}_c{index}_{BIT_ERRORS_KEY}"
        else:
            self._attr_translation_key = BIT_ERRORS_KEY
            scope = "all" if port is None else f"port{port}"
            self._attr_unique_id = f"{entry_id}_{scope}_{BIT_ERRORS_KEY}"
        self._attr_device_info = (
            controller_device(coord) if port is None else port_device(coord, port)
        )

    def _counts(self) -> dict[tuple[int, int], int]:
        return {
            key: n
            for key, n in self.coordinator.bit_errors.items()
            if n is not None
            and (self.port is None or key[0] == self.port)
            and (self.index is None or key[1] == self.index)
        }

    @property
    def native_value(self) -> int | None:
        counts = self._counts()
        return sum(counts.values()) if counts else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coord = self.coordinator
        counts = self._counts()
        attrs: dict[str, Any] = {
            "since": coord.bit_errors_since.isoformat() if coord.bit_errors_since else None,
            "read_at": coord.bit_errors_read.isoformat() if coord.bit_errors_read else None,
            "full": any(n >= BIT_ERRORS_FULL for n in counts.values()),
        }
        if self.index is None:
            attrs["cards"] = {
                card_label(port, index): n for (port, index), n in sorted(counts.items()) if n
            }
        return attrs


class RequestStat(NovaEntity, SensorEntity):
    """How much the integration is asking the controller, to compare with its problems."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coord: NovaCoordinator, kind: str) -> None:
        super().__init__(coord)
        self.kind = kind
        self._attr_translation_key = kind
        self._attr_unique_id = f"{coord.config_entry.entry_id}_{kind}"
        self._attr_device_info = controller_device(coord)
        if kind == "response_time":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
            self._attr_suggested_display_precision = 0

    @property
    def native_value(self) -> float | int | None:
        stats = self.coordinator.client.stats
        return {
            "requests_per_minute": stats.per_minute,
            "response_time": stats.average_ms,
            "refused_requests": stats.refused_last_hour,
        }[self.kind]


class AmbientLight(NovaEntity, SensorEntity):
    """The light sensor connected to the controller, in lux."""

    _attr_translation_key = "ambient_light"
    _attr_device_class = SensorDeviceClass.ILLUMINANCE
    _attr_native_unit_of_measurement = LIGHT_LUX
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coord: NovaCoordinator) -> None:
        super().__init__(coord)
        self._attr_unique_id = f"{coord.config_entry.entry_id}_ambient_light"
        self._attr_device_info = controller_device(coord)

    @property
    def native_value(self) -> int | None:
        reading = self.coordinator.data.illuminance
        return reading.lux if reading and reading.valid else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        reading = self.coordinator.data.illuminance
        return {"valid": bool(reading and reading.valid)}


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
