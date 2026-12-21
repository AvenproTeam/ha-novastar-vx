"""The NovaStar VX LED controller integration."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import discovery_flow
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import websocket
from .const import (
    CONF_BIT_ERROR_INTERVAL,
    CONF_CONTROL_INTERVAL,
    CONF_REQUEST_GAP,
    CONF_SCAN_INTERVAL,
    DEFAULT_BIT_ERROR_INTERVAL,
    DEFAULT_CONTROL_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_REQUEST_GAP,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_BIT_ERROR_INTERVAL,
    MAX_CONTROL_INTERVAL,
    MIN_BIT_ERROR_INTERVAL,
    MIN_CONTROL_INTERVAL,
    OLD_DEFAULT_CONTROL_INTERVAL,
    OLD_DEFAULT_SCAN_INTERVAL,
)
from .coordinator import NovaConfigEntry, NovaCoordinator
from .discovery import async_scan
from .entity import controller_device
from .incidents import IncidentLog
from .protocol import NovaClient

# The control platforms are always forwarded; they add nothing unless control is allowed.
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD_URL = f"/{DOMAIN}/novastar-screen-card.js"
DISCOVERY_INTERVAL = timedelta(minutes=15)
_SCANNER = f"{DOMAIN}_scanner"  # entry id of the entry that looks for new controllers


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the screen map card and register its websocket API."""
    websocket.async_register(hass)
    if hass.http is not None and "frontend" in hass.config.components:
        card = Path(__file__).parent / "frontend" / "novastar-screen-card.js"
        await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), False)])
        version = (await async_get_integration(hass, DOMAIN)).version
        add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    return True


async def _async_find_new_controllers(hass: HomeAssistant) -> None:
    """Offer every controller on the network that isn't added yet."""
    configured = {entry.unique_id for entry in hass.config_entries.async_entries(DOMAIN)}
    hosts = {unique_id.split(":")[0] for unique_id in configured if unique_id}
    for item in await async_scan(hass, skip=hosts):
        if f"{item.host}:{DEFAULT_PORT}" in configured:
            continue
        discovery_flow.async_create_flow(
            hass,
            DOMAIN,
            {"source": SOURCE_INTEGRATION_DISCOVERY},
            {CONF_HOST: item.host, "model_id": item.model_id, "mode": item.mode},
        )


async def async_setup_entry(hass: HomeAssistant, entry: NovaConfigEntry) -> bool:
    """Set up a controller from a config entry."""
    gap = entry.options.get(CONF_REQUEST_GAP, DEFAULT_REQUEST_GAP) / 1000
    client = NovaClient(entry.data[CONF_HOST], entry.data[CONF_PORT], min_gap=gap)
    coordinator = NovaCoordinator(hass, entry, client)
    await coordinator.incidents.async_load()
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.close()
        raise
    # Register the controller first so the output devices can link to it.
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **controller_device(coordinator)
    )
    coordinator.controller_device_id = device.id
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def _record_incidents() -> None:
        coordinator.incidents.async_check(coordinator)

    _record_incidents()
    entry.async_on_unload(coordinator.async_add_listener(_record_incidents))
    # Once: fill the history in from the recorder, for what happened before it existed.
    entry.async_create_background_task(
        hass,
        coordinator.incidents.async_import_history(coordinator),
        f"{DOMAIN} import incident history",
    )
    interval = entry.options.get(CONF_CONTROL_INTERVAL, DEFAULT_CONTROL_INTERVAL)
    interval = min(max(interval, MIN_CONTROL_INTERVAL), MAX_CONTROL_INTERVAL)
    entry.async_on_unload(
        async_track_time_interval(hass, coordinator.async_fast_refresh, timedelta(seconds=interval))
    )
    if coordinator.bit_errors_enabled:
        minutes = entry.options.get(CONF_BIT_ERROR_INTERVAL, DEFAULT_BIT_ERROR_INTERVAL)
        minutes = min(max(minutes, MIN_BIT_ERROR_INTERVAL), MAX_BIT_ERROR_INTERVAL)
        entry.async_on_unload(
            async_track_time_interval(
                hass, coordinator.async_read_bit_errors, timedelta(minutes=minutes)
            )
        )
        # Clear the counters now, so the first reading covers one interval.
        entry.async_create_background_task(
            hass, coordinator.async_read_bit_errors(), "novastar_vx clear bit errors"
        )
    if hass.data.setdefault(_SCANNER, entry.entry_id) == entry.entry_id:
        # One entry looks for other controllers now and then; Home Assistant lists any
        # it finds under "Discovered" so they can be added with one click.
        async def _scan(_now: object = None) -> None:
            await _async_find_new_controllers(hass)

        entry.async_on_unload(async_at_started(hass, _scan))
        entry.async_on_unload(async_track_time_interval(hass, _scan, DISCOVERY_INTERVAL))

        @callback
        def _release() -> None:
            hass.data.pop(_SCANNER, None)

        entry.async_on_unload(_release)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: NovaConfigEntry) -> bool:
    """Move entries that still use the old, busier default intervals to the new ones."""
    if entry.minor_version < 2:
        options = dict(entry.options)
        if options.get(CONF_SCAN_INTERVAL) == OLD_DEFAULT_SCAN_INTERVAL:
            options[CONF_SCAN_INTERVAL] = DEFAULT_SCAN_INTERVAL
        if options.get(CONF_CONTROL_INTERVAL) == OLD_DEFAULT_CONTROL_INTERVAL:
            options[CONF_CONTROL_INTERVAL] = DEFAULT_CONTROL_INTERVAL
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    return True


async def _async_reload(hass: HomeAssistant, entry: NovaConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: NovaConfigEntry) -> bool:
    """Unload a config entry."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.incidents.async_save()
        await entry.runtime_data.client.close()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: NovaConfigEntry) -> None:
    """Delete the incident history of a removed controller."""
    await IncidentLog(hass, entry.entry_id).async_remove()
