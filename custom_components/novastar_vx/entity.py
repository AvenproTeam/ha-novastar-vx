"""Shared entity helpers for the NovaStar VX integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_TEMP_LIMIT, DEFAULT_TEMP_LIMIT, DOMAIN
from .coordinator import NovaConfigEntry, NovaCoordinator
from .protocol import CardStatus, ControllerStatus, model_name


def controller_device(coord: NovaCoordinator) -> DeviceInfo:
    """Device info for the controller itself."""
    model_id = coord.data.model_id if coord.data else None
    return DeviceInfo(
        identifiers={(DOMAIN, coord.config_entry.entry_id)},
        name=coord.config_entry.title,
        manufacturer="NovaStar",
        model=model_name(model_id),
        model_id=f"0x{model_id:04X}" if model_id is not None else None,
    )


def port_device(coord: NovaCoordinator, port: int) -> DeviceInfo:
    """Device info for one Ethernet output and the cards behind it."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{coord.config_entry.entry_id}_port{port}")},
        translation_key="output",
        translation_placeholders={
            "controller": coord.config_entry.title,
            "output": str(port + 1),
        },
        manufacturer="NovaStar",
        model="Ethernet output",
        via_device_id=coord.controller_device_id,
    )


def card_label(port: int, index: int) -> str:
    """Short card name used in attributes, e.g. P1-008."""
    return f"P{port + 1}-{index + 1:03d}"


WARNING_MARGIN = 10  # °C below the alarm limit at which a card turns yellow


def card_problems(coord: NovaCoordinator, card: CardStatus | None) -> list[str]:
    """List why a card needs attention (empty when it's fine)."""
    if card is None or not card.online:
        return ["offline"]
    limit = coord.config_entry.options.get(CONF_TEMP_LIMIT, DEFAULT_TEMP_LIMIT)
    if card.temperature is not None and card.temperature >= limit:
        return ["over_temperature"]
    return []


def is_unusual_module_flag(data: ControllerStatus | None, card: CardStatus) -> bool:
    """Whether the card's module flag differs from what most cards of the screen report."""
    baseline = data.module_flag_baseline if data else None
    return baseline is not None and card.module_flag not in (None, baseline)


def card_warnings(coord: NovaCoordinator, card: CardStatus | None) -> list[str]:
    """Things worth a look that aren't failures (yellow on the screen map)."""
    if card is None or not card.online:
        return []
    warnings = []
    limit = coord.config_entry.options.get(CONF_TEMP_LIMIT, DEFAULT_TEMP_LIMIT)
    if card.temperature is not None and limit - WARNING_MARGIN <= card.temperature < limit:
        warnings.append("high_temperature")
    if is_unusual_module_flag(coord.data, card):
        warnings.append("module_flag")
    if coord.bit_errors.get((card.port, card.index)):
        warnings.append("bit_errors")
    return warnings


def card_issues(coord: NovaCoordinator, port: int | None = None) -> dict[str, list[str]]:
    """Problems of every expected card, optionally for one output only."""
    issues = {}
    for p, count in coord.layout.items():
        if port is not None and p != port:
            continue
        for index in range(count):
            if problems := card_problems(coord, coord.data.cards.get((p, index))):
                issues[card_label(p, index)] = problems
    return issues


def backup_runs(data: ControllerStatus | None, port: int) -> list[tuple[int, int]]:
    """Return the runs of consecutive cards of an output that answer on the backup output.

    Each run is (first, last), 0-based. With a broken cable there is normally one: the
    cable is cut between the card before ``first`` and ``first``, and the backup signal
    comes in at ``last``, the end of the chain.
    """
    if data is None:
        return []
    indexes = sorted(i for (p, i), card in data.cards.items() if p == port and card.via_backup)
    runs: list[tuple[int, int]] = []
    for index in indexes:
        if runs and runs[-1][1] == index - 1:
            runs[-1] = (runs[-1][0], index)
        else:
            runs.append((index, index))
    return runs


def is_on_backup(coord: NovaCoordinator, main: int) -> bool | None:
    """Whether a main output is being fed through its backup output."""
    data = coord.data
    if data is None:
        return None
    if data.backup_port_responding.get(main):
        return True
    state = data.redundant_state.get(main)
    if state is None or not state & 0x80:  # bit 7 = state valid
        return None
    return (state & 0x7F) != 0


# Control entities of 1.1.x that were based on registers a VX1000 doesn't have.
RETIRED_CONTROL_KEYS = ("input_source", "pip", "panel_lock")


def control_allowed(hass: HomeAssistant, entry: NovaConfigEntry, platform: Platform) -> bool:
    """Whether a control platform should create its entities.

    When control is off, entities left over from when it was on are removed,
    and so are retired entities that no longer exist in this version.
    """
    allowed = entry.runtime_data.allow_control
    registry = er.async_get(hass)
    retired = {f"{entry.entry_id}_{key}" for key in RETIRED_CONTROL_KEYS}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id == f"{entry.entry_id}_pause_monitoring":
            continue  # pausing the integration doesn't write to the controller
        if entity.domain == platform and (not allowed or entity.unique_id in retired):
            registry.async_remove(entity.entity_id)
    return allowed


BIT_ERRORS_KEY = "bit_errors"  # unique ids of the bit error entities end with this


def bit_errors_allowed(hass: HomeAssistant, entry: NovaConfigEntry, platform: Platform) -> bool:
    """Whether bit error entities should be created; removes them when it is off."""
    enabled = entry.runtime_data.bit_errors_enabled
    if not enabled:
        registry = er.async_get(hass)
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if entity.domain == platform and entity.unique_id.endswith(BIT_ERRORS_KEY):
                registry.async_remove(entity.entity_id)
    return enabled


class NovaEntity(CoordinatorEntity[NovaCoordinator]):
    """Base entity."""

    _attr_has_entity_name = True


class NovaControlEntity(NovaEntity):
    """Base for entities that write to the controller.

    They show the last value read from the controller; it can't be known
    (and the entity shows as unknown) while the controller doesn't answer.
    """

    def __init__(self, coord: NovaCoordinator, key: str) -> None:
        super().__init__(coord)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coord.config_entry.entry_id}_{key}"
        self._attr_device_info = controller_device(coord)

    @property
    def _control(self):
        """The control registers last read, or None."""
        return self.coordinator.data.control
