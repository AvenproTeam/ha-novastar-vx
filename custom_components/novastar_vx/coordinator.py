"""Polling coordinator for the NovaStar VX integration."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ALLOW_CONTROL,
    CONF_BIT_ERRORS,
    CONF_LAYOUT,
    CONF_SCAN_INTERVAL,
    DEFAULT_ALLOW_CONTROL,
    DEFAULT_BIT_ERRORS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .incidents import IncidentLog
from .protocol import ControllerStatus, ControlState, NovaClient, NovaError, ScreenGeometry

_LOGGER = logging.getLogger(__name__)

HOLD_FAILED_READS = 3  # reads in a row that may give no value before it shows as unknown
GEOMETRY_REFRESH = 600  # seconds; the layout only changes when someone edits it in NovaLCT

type NovaConfigEntry = ConfigEntry[NovaCoordinator]


class NovaCoordinator(DataUpdateCoordinator[ControllerStatus]):
    """Polls the controller and every receiving card."""

    config_entry: NovaConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NovaConfigEntry, client: NovaClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = client
        self.controller_device_id: str | None = None
        # Expected cards per output port (0-based). JSON keys are strings.
        self.layout: dict[int, int] = {int(k): v for k, v in entry.data[CONF_LAYOUT].items()}
        self.geometry: ScreenGeometry | None = None
        self._geometry_read: float | None = None  # when the layout was last requested
        self._fast_lock = asyncio.Lock()
        self._geometry_task: asyncio.Task[None] | None = None
        # While paused the integration sends nothing to the controller, so NovaLCT (for example
        # while calibrating) has it to itself. Not saved: it is off again after a restart.
        self.paused = False
        self.cards_beyond_layout: dict[int, int] = {}  # output -> cards the layout misses
        self._beyond_before: dict[int, int] = {}  # what the previous check found
        self._last_control = 0.0  # when the last control command finished
        self._missed: dict[str, int] = {}  # reads in a row that gave no value, by value
        # Bit errors of each card since the previous reading (None: the card gave no count).
        # Empty until the first reading after the counters were cleared at start.
        self.bit_errors: dict[tuple[int, int], int | None] = {}
        self.bit_errors_since: datetime | None = None  # start of the period they cover
        self.bit_errors_read: datetime | None = None  # end of it
        self._bit_errors_lock = asyncio.Lock()
        # Every period in which a cabinet had trouble, for the history view of the map.
        self.incidents = IncidentLog(hass, entry.entry_id)

    @property
    def allow_control(self) -> bool:
        """Whether the user turned on control (writing to the controller)."""
        return self.config_entry.options.get(CONF_ALLOW_CONTROL, DEFAULT_ALLOW_CONTROL)

    @property
    def bit_errors_enabled(self) -> bool:
        """Whether the user turned on bit error detection."""
        return self.config_entry.options.get(CONF_BIT_ERRORS, DEFAULT_BIT_ERRORS)

    async def async_read_bit_errors(self, _now: datetime | None = None) -> None:
        """Read and clear the bit error counter of every card that answers.

        The first run only clears every counter: what they held before covers an unknown
        time (often years, so most are full). Each later run gives the errors since the
        previous one. Cards that did not answer the last poll are skipped, as a card
        that does not answer takes half a second.
        """
        if (
            not self.bit_errors_enabled
            or self.paused
            or self.data is None
            or self._bit_errors_lock.locked()
        ):
            return
        async with self._bit_errors_lock:
            try:
                if self.bit_errors_since is None:
                    await self.client.clear_bit_errors()
                    self.bit_errors_since = dt_util.utcnow()
                    return
                counts: dict[tuple[int, int], int | None] = {}
                for (port, index), card in sorted(self.data.cards.items()):
                    if self.paused:
                        return  # NovaLCT gets the controller to itself
                    counts[(port, index)] = (
                        await self.client.read_bit_errors(
                            self.client.answering_output(port, index), index
                        )
                        if card.online
                        else None
                    )
            except NovaError as err:
                _LOGGER.debug("Bit error reading stopped: %s", err)
                return  # the next run covers this period too
            now = dt_util.utcnow()
            if self.bit_errors_read is not None:
                self.bit_errors_since = self.bit_errors_read
            self.bit_errors, self.bit_errors_read = counts, now
            self.async_update_listeners()

    async def async_clear_bit_errors(self) -> None:
        """Clear the bit error counter of every card (also what NovaLCT shows)."""
        if self.paused:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="paused")
        try:
            await self.client.clear_bit_errors()
        except NovaError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="control_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        now = dt_util.utcnow()
        self.bit_errors = {key: 0 if n is not None else None for key, n in self.bit_errors.items()}
        self.bit_errors_since = self.bit_errors_read = now
        self.async_update_listeners()

    async def async_control(self, call: Callable[[], Awaitable[None]], **changes: int) -> None:
        """Send one control command and show its result at once.

        The next regular poll reads the real values back and corrects the state
        if the controller did not apply the change.
        """
        if not self.allow_control:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="control_disabled")
        try:
            await call()
        except NovaError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="control_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self._last_control = time.monotonic()
        self.data.control = replace(self.data.control or ControlState(), **changes)
        self.async_update_listeners()

    def _hold(self, key: str, new: Any, old: Any) -> Any:
        """Keep the last value for a few reads that give none.

        A reply lost now and then must not turn the input selection into "unknown" until
        the next read. After HOLD_FAILED_READS misses in a row the value is let go, so a
        controller that really stopped answering shows it.
        """
        if new is None or new == []:
            if old is not None and old != [] and self._missed.get(key, 0) < HOLD_FAILED_READS:
                self._missed[key] = self._missed.get(key, 0) + 1
                return old
            return new
        self._missed.pop(key, None)
        return new

    def _hold_control(
        self, new: ControlState | None, old: ControlState | None
    ) -> ControlState | None:
        if new is None or old is None:
            return new
        return replace(
            new,
            display_mode=self._hold("display_mode", new.display_mode, old.display_mode),
            brightness=self._hold("brightness", new.brightness, old.brightness),
            ftb_time=self._hold("ftb_time", new.ftb_time, old.ftb_time),
            inputs=self._hold("control_inputs", new.inputs, old.inputs),
            layers=self._hold("layers", new.layers, old.layers),
        )

    def _hold_status(self, status: ControllerStatus) -> ControllerStatus:
        """Apply the last-value rule to what a full update read."""
        old = self.data
        if old is None:
            return status
        return replace(
            status,
            input_signals=self._hold("input_signals", status.input_signals, old.input_signals),
            output_resolution=self._hold(
                "output_resolution", status.output_resolution, old.output_resolution
            ),
            monitor_resolution=self._hold(
                "monitor_resolution", status.monitor_resolution, old.monitor_resolution
            ),
            illuminance=self._hold("illuminance", status.illuminance, old.illuminance),
            control=self._hold_control(status.control, old.control),
        )

    async def async_fast_refresh(self, _now: datetime | None = None) -> None:
        """Read only the quickly changing values: control state and resolutions.

        The full poll reads every card and takes seconds, so it runs every
        minute or so. This light read (about ten small requests) lets changes made
        elsewhere, in V-Can or on the front panel, show up within seconds.
        """
        data = self.data
        if data is None or self.paused or self._fast_lock.locked():
            return
        if not (
            data.control
            or data.input_signals
            or data.output_resolution
            or data.monitor_resolution
            or data.illuminance
        ):
            return  # a controller without these registers has nothing to refresh
        async with self._fast_lock:
            started = time.monotonic()
            try:
                inputs = await self.client.read_input_signals()
                output = await self.client.read_output_resolution()
                monitor = await self.client.read_monitor_resolution()
                illuminance = await self.client.read_illuminance()
                control = (
                    await self.client.read_control(self.layout, inputs)
                    if self.allow_control
                    else None
                )
            except NovaError:
                return  # the regular poll reports an unreachable controller
            if self._last_control > started or self.data is None:
                return  # a command finished while reading: these values may be stale
            current = self.data
            control = control if control is not None else current.control
            inputs = self._hold("input_signals", inputs, current.input_signals)
            output = self._hold("output_resolution", output, current.output_resolution)
            monitor = self._hold("monitor_resolution", monitor, current.monitor_resolution)
            illuminance = self._hold("illuminance", illuminance, current.illuminance)
            control = self._hold_control(control, current.control)
            if (
                current.input_signals == inputs
                and current.output_resolution == output
                and current.monitor_resolution == monitor
                and current.illuminance == illuminance
                and current.control == control
            ):
                return  # nothing changed: don't make every entity write its state again
            # Not async_set_updated_data: that would restart the regular poll timer.
            self.data = replace(
                current,
                input_signals=inputs,
                output_resolution=output,
                monitor_resolution=monitor,
                illuminance=illuminance,
                control=control,
            )
            self.async_update_listeners()

    def _async_start_geometry_read(self) -> None:
        """Read the screen layout in the background.

        It is one request per card, which takes many seconds on a big screen. Reading it
        inside the update would keep Home Assistant waiting when it starts, and make an
        update in every ten minutes much longer than the rest.
        """
        if self.paused or (self._geometry_task is not None and not self._geometry_task.done()):
            return
        self._geometry_read = time.monotonic()
        self._geometry_task = self.config_entry.async_create_background_task(
            self.hass, self._async_read_geometry(), name=f"{DOMAIN} screen layout"
        )

    async def _async_read_geometry(self) -> None:
        if self.paused:
            return  # paused after this was scheduled: send nothing
        try:
            self.geometry = await self.client.read_geometry(self.layout)
            self.cards_beyond_layout = await self.client.read_cards_beyond_layout(self.layout)
        except NovaError:
            return  # the next update reports an unreachable controller
        except Exception:  # an odd layout must never break monitoring
            _LOGGER.exception("Could not read the screen layout")
            self.geometry = None
        if self._async_extend_layout():
            return  # the entry reloads with the longer layout
        self._async_update_layout_issue()
        self.async_update_listeners()

    def _async_extend_layout(self) -> bool:
        """Add cards that answered at two checks in a row to the expected layout.

        The layout only ever grows here: a card that stops answering stays expected, so it
        is still reported as a problem. Waiting for a second check avoids adding cards that
        were answering only while someone was changing the cabling.
        """
        confirmed = {
            port: min(count, self._beyond_before[port])
            for port, count in self.cards_beyond_layout.items()
            if port in self._beyond_before
        }
        self._beyond_before = dict(self.cards_beyond_layout)
        if not confirmed:
            return False
        layout = {str(port): count + confirmed.get(port, 0) for port, count in self.layout.items()}
        _LOGGER.info(
            "Adding cards to the expected layout of %s (output: extra cards): %s",
            self.config_entry.title,
            {port + 1: n for port, n in confirmed.items()},
        )
        ir.async_delete_issue(self.hass, DOMAIN, f"layout_short_{self.config_entry.entry_id}")
        self.hass.config_entries.async_update_entry(
            self.config_entry, data={**self.config_entry.data, CONF_LAYOUT: layout}
        )
        return True

    def _async_update_layout_issue(self) -> None:
        """Tell the user when cards answer that the expected layout doesn't include."""
        issue_id = f"layout_short_{self.config_entry.entry_id}"
        if not self.cards_beyond_layout:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="layout_short",
            translation_placeholders={
                "name": self.config_entry.title,
                "outputs": ", ".join(
                    f"{port + 1} (+{n})" for port, n in sorted(self.cards_beyond_layout.items())
                ),
            },
        )

    async def async_set_paused(self, paused: bool) -> None:
        """Stop or resume every request to the controller."""
        self.paused = paused
        if not paused:
            await self.async_request_refresh()
        self.async_update_listeners()

    async def _async_update_data(self) -> ControllerStatus:
        if self.paused and self.data is not None:
            return self.data
        try:
            status = await self.client.poll(self.layout, control=self.allow_control)
            # None means never: time.monotonic() can be small on a host that just started.
            if (
                self._geometry_read is None
                or time.monotonic() - self._geometry_read > GEOMETRY_REFRESH
            ):
                self._async_start_geometry_read()
            return self._hold_status(status)
        except NovaError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
