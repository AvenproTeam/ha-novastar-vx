"""A lasting record of what went wrong with each cabinet, for the history view of the map.

The map shows the state of the last poll. A cabinet that loses its data for a minute,
or has bit errors in one reading, is yellow or red until the next one and then looks
fine again, so nobody sees it unless they were watching. This log keeps every such
period (an incident) with its cabinet, kind, start and end, so the map can show where
things went wrong over the last hours or days. It is saved in Home Assistant's storage
and survives restarts.

It is small: an incident is about 200 bytes in memory and 50 in the file, and only
changes are written (plus, while an incident lasts, its "last seen" time every 15 min).
The first time it runs it fills itself from the recorder, so problems from before the
log existed show up too, as far back as the recorder keeps them.
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Iterable
from dataclasses import astuple, dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import NovaCoordinator

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
SAVE_DELAY = 60  # seconds after a change; a restart loses at most this much of the log
TOUCH_INTERVAL = 900  # seconds; how often the "last seen" of open incidents is saved
RETENTION_DAYS = 30
MAX_INCIDENTS = 5000  # the oldest are dropped first; a big wall with a bad day fits easily
JOIN_GAP = 600  # seconds; an imported incident that runs into a live one is the same one

# Kinds that last as long as a poll sees them. Bit errors are read on their own schedule.
STATE_KINDS = ("offline", "over_temperature", "high_temperature", "module_flag", "backup")
BIT_ERRORS = "bit_errors"
FIELDS = ["id", "card", "kind", "start", "last", "end", "errors"]  # order of a stored row


@dataclass(slots=True)
class Incident:
    """One period in which a cabinet had one kind of trouble."""

    id: int
    card: str  # e.g. P1-008
    kind: str  # one of STATE_KINDS or BIT_ERRORS
    start: int  # Unix time, whole seconds
    last: int  # when it was last seen
    end: int | None = None  # when it was seen gone; None while it lasts
    errors: int = 0  # bit errors counted during it


def _new(incident_id: int, card: str, kind: str, start: int, last: int) -> Incident:
    """An incident sharing its card and kind strings with the others (144 labels, not 5000)."""
    return Incident(incident_id, sys.intern(card), sys.intern(kind), start, last)


def _ts(value: float | datetime) -> int:
    return round(value.timestamp() if isinstance(value, datetime) else value)


class IncidentLog:
    """Incidents of one controller, kept in Home Assistant's storage."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._hass = hass
        self._entry_id = entry_id
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.incidents.{entry_id}"
        )
        self.incidents: list[Incident] = []
        self.recording_since: int = _ts(dt_util.utcnow())
        self.imported = False  # whether the recorder's history was read in already
        self._open: dict[tuple[str, str], Incident] = {}
        self._next_id = 1
        self._bit_errors_read: Any = None  # the reading last taken into account
        self._saved_at = time.monotonic()

    # --- storage -------------------------------------------------------------------

    async def async_load(self) -> None:
        """Read the saved log. Incidents still open when it was saved end where last seen."""
        stored = await self._store.async_load()
        if not stored:
            return
        self.recording_since = stored.get("recording_since", self.recording_since)
        self.imported = stored.get("imported", False)
        fields = stored.get("fields", FIELDS)
        rows: Iterable[dict[str, Any]] = (
            dict(zip(fields, row, strict=False)) for row in stored.get("rows", [])
        )
        if "incidents" in stored:  # the 1.8.0 format: one object per incident
            rows = stored["incidents"]
        for raw in rows:
            try:
                incident = Incident(**{k: raw[k] for k in FIELDS if k in raw})
            except TypeError:
                continue  # damaged or from an unknown version
            for name in ("start", "last", "end"):
                value = getattr(incident, name)
                if value is not None:
                    setattr(incident, name, round(value))
            incident.card, incident.kind = sys.intern(incident.card), sys.intern(incident.kind)
            if incident.end is None:
                incident.end = incident.last  # what happened while stopped is unknown
            self.incidents.append(incident)
        self._next_id = max((i.id for i in self.incidents), default=0) + 1

    def _to_store(self) -> dict[str, Any]:
        self._saved_at = time.monotonic()
        return {
            "recording_since": self.recording_since,
            "imported": self.imported,
            "fields": FIELDS,
            "rows": [list(astuple(i)) for i in self.incidents],
        }

    def _save_soon(self, delay: float = SAVE_DELAY) -> None:
        self._store.async_delay_save(self._to_store, delay)

    async def async_save(self) -> None:
        """Save now (when the entry unloads)."""
        await self._store.async_save(self._to_store())

    async def async_remove(self) -> None:
        """Delete the saved log (when the entry is removed)."""
        await self._store.async_remove()

    @callback
    def async_clear(self) -> None:
        """Forget every incident; what is still wrong is recorded again at the next poll."""
        self.incidents.clear()
        self._open.clear()
        self.recording_since = _ts(dt_util.utcnow())
        self.imported = True  # don't read the recorder back in after a clear
        self._save_soon(0)

    # --- live recording ------------------------------------------------------------

    def _start(self, card: str, kind: str, start: int, last: int) -> Incident:
        incident = _new(self._next_id, card, kind, start, last)
        self._next_id += 1
        self.incidents.append(incident)
        self._open[(card, kind)] = incident
        return incident

    def _prune(self, now: int) -> None:
        oldest = now - RETENTION_DAYS * 86400
        keep = [i for i in self.incidents if i.end is None or i.end >= oldest]
        excess = len(keep) - MAX_INCIDENTS
        if excess > 0:  # drop the oldest that have ended; open ones always stay
            ended = sorted((i.start, i.id) for i in keep if i.end is not None)
            dropped = {incident_id for _start, incident_id in ended[:excess]}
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
        now = _ts(dt_util.utcnow())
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
            start = _ts(coord.bit_errors_since) if coord.bit_errors_since else now
            end = _ts(read)
            with_errors = {
                card_label(port, index): n for (port, index), n in coord.bit_errors.items() if n
            }
            for label, n in with_errors.items():
                incident = self._open.get((label, BIT_ERRORS))
                if incident is None:
                    incident = self._start(label, BIT_ERRORS, start, end)
                    changed = True
                incident.last = end
                incident.errors += n
            for key, incident in list(self._open.items()):
                if incident.kind == BIT_ERRORS and key[0] not in with_errors:
                    incident.end = incident.last  # errors stopped after the last bad reading
                    del self._open[key]
                    changed = True
            changed = changed or bool(with_errors)

        if changed:
            self._prune(now)
            self._save_soon()
        elif self._open and time.monotonic() - self._saved_at > TOUCH_INTERVAL:
            self._save_soon()  # keep "last seen" of what is still going on fairly recent

    def between(self, start: float, end: float) -> list[list[Any]]:
        """Incidents that overlap [start, end] as rows (see FIELDS), oldest first."""
        return [
            list(astuple(i))
            for i in self.incidents
            if i.start <= end and (i.end is None or i.end >= start)
        ]

    # --- filling in from the recorder ----------------------------------------------

    async def async_import_history(self, coord: NovaCoordinator) -> None:
        """Read the incidents from before the log existed out of the recorder, once.

        It reads only a few screen-wide entities, whose attributes name the cabinets:
        "Screen problem" (cards offline or too hot), "Bit errors" (cards with errors in
        each reading) and each output's "Running on backup" (cards on backup). That is a
        few thousand rows for a month, rather than a row per card and reading, and it
        works with per-card entities turned off. It finds nothing for those entities if
        they were disabled or excluded from the recorder.
        """
        if self.imported:
            return
        hass = self._hass
        if "recorder" not in hass.config.components:
            return  # tried again at the next start, in case the recorder comes back
        from homeassistant.components.recorder import get_instance, history

        registry = er.async_get(hass)
        entry_id = self._entry_id
        sources: dict[str, str] = {}  # entity id -> what it tells
        for entity in er.async_entries_for_config_entry(registry, entry_id):
            uid = entity.unique_id.removeprefix(f"{entry_id}_")
            if uid == "screen_problem":
                sources[entity.entity_id] = "problems"
            elif uid == f"all_{BIT_ERRORS}":
                sources[entity.entity_id] = BIT_ERRORS
            elif uid.startswith("port") and uid.endswith("_on_backup"):
                sources[entity.entity_id] = "backup"
        if not sources:
            self.imported = True
            return

        end = dt_util.utc_from_timestamp(self.recording_since)
        start = end - timedelta(days=RETENTION_DAYS)
        try:
            # Every change of the attributes too (significant_changes_only=False): they
            # carry the cabinets, and a bit error reading changes only them.
            states: dict[str, list[Any]] = await get_instance(hass).async_add_executor_job(
                history.get_significant_states, hass, start, end, list(sources), None, True, False
            )
        except Exception:  # never let the import break the integration
            _LOGGER.exception("Could not read the NovaStar history from the recorder")
            return
        if self.imported:
            return  # cleared while reading

        stop = self.recording_since
        found: list[Incident] = []
        earliest = stop
        for entity_id, raw_rows in states.items():
            rows = [r for r in raw_rows if isinstance(r, State)]
            if rows:
                earliest = min(earliest, _ts(rows[0].last_updated))
            source = sources.get(entity_id)
            if source == "problems":
                found += _set_incidents(rows, stop, _problem_cards)
            elif source == "backup":
                found += _set_incidents(rows, stop, _backup_cards)
            elif source == BIT_ERRORS:
                found += _bit_error_incidents(rows, stop)

        self._merge_imported(found)
        self.recording_since = min(self.recording_since, earliest)
        self.imported = True
        self._prune(_ts(dt_util.utcnow()))
        self._save_soon(0)
        _LOGGER.info(
            "Imported %s incidents of %s from the recorder", len(found), coord.config_entry.title
        )

    def _merge_imported(self, found: list[Incident]) -> None:
        """Add incidents read from the recorder, joining those that ran on into the log."""
        for incident in sorted(found, key=lambda i: i.start):
            live = next(
                (
                    i
                    for i in self.incidents
                    if i.card == incident.card
                    and i.kind == incident.kind
                    and incident.end is not None
                    and 0 <= i.start - incident.end <= JOIN_GAP
                ),
                None,
            )
            if live is not None:  # the same incident, still going on when the log began
                live.start = incident.start
                live.errors += incident.errors
                continue
            incident.id = self._next_id
            self._next_id += 1
            self.incidents.append(incident)
        self.incidents.sort(key=lambda i: (i.start, i.id))


def _problem_cards(row: State) -> set[tuple[str, str]]:
    """(card, kind) the "Screen problem" sensor listed: offline or too hot."""
    cards = (row.attributes.get("cards") or {}) if row.state == "on" else {}
    out = set()
    for card, problems in cards.items():
        kind = problems[0] if problems and problems[0] in STATE_KINDS else "offline"
        out.add((card, kind))
    return out


def _backup_cards(row: State) -> set[tuple[str, str]]:
    """(card, "backup") for each card an output's "Running on backup" sensor listed."""
    if row.state != "on":
        return set()
    return {(card, "backup") for card in row.attributes.get("cards_on_backup") or []}


def _set_incidents(rows: list[State], stop: int, listed: Any) -> list[Incident]:
    """Periods in which each (card, kind) was listed by a sensor's attributes.

    A row that is unavailable or unknown lists nothing: what happened then isn't known,
    so what was going on ends there.
    """
    out: list[Incident] = []
    current: dict[tuple[str, str], Incident] = {}
    for row in rows:
        at = _ts(row.last_updated)
        now_listed = listed(row)
        for key in list(current):
            if key not in now_listed:
                incident = current.pop(key)
                incident.end = incident.last = at
        for key in now_listed:
            if key not in current:
                current[key] = _new(0, key[0], key[1], at, at)
                out.append(current[key])
            current[key].last = at
    for incident in current.values():
        incident.end = incident.last = stop
    return out


def _bit_error_incidents(rows: list[State], stop: int) -> list[Incident]:
    """Runs of readings in which a card had bit errors; a reading covers [since, read_at]."""
    out: list[Incident] = []
    current: dict[str, Incident] = {}
    seen: set[Any] = set()
    for row in rows:
        read_at = row.attributes.get("read_at")
        if read_at is None or read_at in seen:
            continue  # not a reading, or the same one written again
        seen.add(read_at)
        end = _reading_time(read_at)
        if end is None:
            end = _ts(row.last_updated)
        counts = (row.attributes.get("cards") or {}) if row.state != "unavailable" else {}
        for card in list(current):
            if not counts.get(card):
                incident = current.pop(card)
                incident.end = incident.last
        for card, n in counts.items():
            if not n:
                continue
            if card not in current:
                since = _reading_time(row.attributes.get("since"))
                if since is None:
                    since = end
                current[card] = _new(0, card, BIT_ERRORS, since, end)
                out.append(current[card])
            current[card].last = end
            current[card].errors += int(n)
    for incident in current.values():
        incident.end = min(incident.last, stop)
    return out


def _reading_time(value: Any) -> int | None:
    if not value:
        return None
    parsed = dt_util.parse_datetime(str(value))
    return _ts(parsed) if parsed else None
