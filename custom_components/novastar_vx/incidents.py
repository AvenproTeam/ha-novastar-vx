"""A lasting record of what went wrong with each cabinet, for the history view of the map.

The map shows the state of the last poll. A cabinet that loses its data for a minute,
or has bit errors in one reading, is yellow or red until the next one and then looks
fine again, so nobody sees it unless they were watching. This log keeps every such
period (an incident) with its cabinet, kind, start and end, so the map can show where
things went wrong over the last hours or days. It is saved in Home Assistant's storage
and survives restarts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import NovaCoordinator

STORAGE_VERSION = 1
SAVE_DELAY = 60  # seconds; a restart loses at most this much of the log
RETENTION_DAYS = 30
MAX_INCIDENTS = 5000  # the oldest are dropped first; a big wall with a bad day fits easily

# Kinds that last as long as a poll sees them. Bit errors are read on their own schedule.
STATE_KINDS = ("offline", "over_temperature", "high_temperature", "module_flag", "backup")
BIT_ERRORS = "bit_errors"


@dataclass
class Incident:
    """One period in which a cabinet had one kind of trouble."""

    id: int
    card: str  # e.g. P1-008
    kind: str  # one of STATE_KINDS or BIT_ERRORS
    start: float  # Unix time
    last: float  # when it was last seen (Unix time)
    end: float | None = None  # when it was seen gone; None while it lasts
    errors: int = 0  # bit errors counted during it


class IncidentLog:
    """Incidents of one controller, kept in Home Assistant's storage."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.incidents.{entry_id}"
        )
        self.incidents: list[Incident] = []
        self.recording_since: float = dt_util.utcnow().timestamp()
        self._open: dict[tuple[str, str], Incident] = {}
        self._next_id = 1
        self._bit_errors_read: Any = None  # the reading last taken into account

    async def async_load(self) -> None:
        """Read the saved log. Incidents still open when it was saved end where last seen."""
        stored = await self._store.async_load()
        if not stored:
            return
        self.recording_since = stored.get("recording_since", self.recording_since)
        for raw in stored.get("incidents", []):
            try:
                incident = Incident(**raw)
            except TypeError:
                continue  # a field this version doesn't know
            if incident.end is None:
                incident.end = incident.last  # what happened while stopped is unknown
            self.incidents.append(incident)
        self._next_id = max((i.id for i in self.incidents), default=0) + 1

    async def async_save(self) -> None:
        """Save now (when the entry unloads)."""
        await self._store.async_save(self._to_store())

    async def async_remove(self) -> None:
        """Delete the saved log (when the entry is removed)."""
        await self._store.async_remove()

    def _to_store(self) -> dict[str, Any]:
        return {
            "recording_since": self.recording_since,
            "incidents": [asdict(i) for i in self.incidents],
        }

    @callback
    def async_clear(self) -> None:
        """Forget every incident; what is still wrong is recorded again at the next poll."""
        self.incidents.clear()
        self._open.clear()
        self.recording_since = dt_util.utcnow().timestamp()
        self._store.async_delay_save(self._to_store, 0)

    def _start(self, card: str, kind: str, start: float, last: float) -> Incident:
        incident = Incident(self._next_id, card, kind, start, last)
        self._next_id += 1
        self.incidents.append(incident)
        self._open[(card, kind)] = incident
        return incident

    def _prune(self, now: float) -> None:
        oldest = now - RETENTION_DAYS * 86400
        keep = [i for i in self.incidents if i.end is None or i.end >= oldest]
        excess = len(keep) - MAX_INCIDENTS
        if excess > 0:  # drop the oldest that have ended; open ones always stay
            ended = {i.id for i in keep if i.end is not None}
            dropped = set(sorted(ended)[:excess])
            keep = [i for i in keep if i.id not in dropped]
        self.incidents = keep

    @callback
    def async_check(self, coord: NovaCoordinator) -> None:
        """Compare what the coordinator now knows with the open incidents."""
        # Imported here: entity imports the coordinator, which imports this module.
        from .entity import card_label, card_problems, card_warnings

        data = coord.data
        if data is None or coord.paused or not coord.last_update_success:
            return  # stale data: an unreachable controller says nothing about its cabinets
        now = dt_util.utcnow().timestamp()
        changed = False

        seen: set[tuple[str, str]] = set()
        for port, count in coord.layout.items():
            for index in range(count):
                card = data.cards.get((port, index))
                label = card_label(port, index)
                kinds = card_problems(coord, card) + card_warnings(coord, card)
                if card is not None and card.via_backup:
                    kinds.append("backup")
                for kind in kinds:
                    if kind in STATE_KINDS:
                        seen.add((label, kind))
        for key in seen:
            if (incident := self._open.get(key)) is not None:
                incident.last = now
            else:
                self._start(*key, now, now)
                changed = True
        for key, incident in list(self._open.items()):
            if incident.kind in STATE_KINDS and key not in seen:
                incident.end = now
                del self._open[key]
                changed = True

        read = coord.bit_errors_read
        if read is not None and read != self._bit_errors_read:
            self._bit_errors_read = read
            start = coord.bit_errors_since.timestamp() if coord.bit_errors_since else now
            end = read.timestamp()
            with_errors = {
                card_label(port, index): n for (port, index), n in coord.bit_errors.items() if n
            }
            for label, n in with_errors.items():
                incident = self._open.get((label, BIT_ERRORS))
                if incident is None:
                    incident = self._start(label, BIT_ERRORS, start, end)
                incident.last = end
                incident.errors += n
            for key, incident in list(self._open.items()):
                if incident.kind == BIT_ERRORS and key[0] not in with_errors:
                    incident.end = incident.last  # errors stopped after the last bad reading
                    del self._open[key]
            changed = True

        if changed:
            self._prune(now)
        # Saved now and then even without changes, so open incidents keep a recent "last".
        self._store.async_delay_save(self._to_store, SAVE_DELAY)

    def between(self, start: float, end: float) -> list[dict[str, Any]]:
        """Incidents that overlap [start, end], oldest first."""
        return [
            asdict(i)
            for i in self.incidents
            if i.start <= end and (i.end is None or i.end >= start)
        ]
