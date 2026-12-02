"""Find NovaStar controllers on the network."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from homeassistant.components import network
from homeassistant.core import HomeAssistant

from .const import DEFAULT_PORT
from .protocol import FoundController, NovaClient, NovaError, discover_controllers, model_name

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DiscoveredController:
    """A controller found on the network, with its model when it could be read."""

    host: str
    model_id: int | None = None
    mode: str | None = None
    version: str | None = None

    @property
    def model(self) -> str:
        return model_name(self.model_id)

    @property
    def label(self) -> str:
        return f"{self.model} ({self.host})"


async def _read_model(found: FoundController) -> DiscoveredController:
    client = NovaClient(found.host, DEFAULT_PORT, timeout=1.5)
    try:
        model_id = await client.read_model_id()
    except NovaError:
        model_id = None
    finally:
        await client.close()
    return DiscoveredController(found.host, model_id, found.mode, found.version)


async def async_scan(
    hass: HomeAssistant, timeout: float = 2.0, skip: set[str] | None = None
) -> list[DiscoveredController]:
    """Broadcast on every network Home Assistant uses and return what answers.

    Controllers in ``skip`` (the ones already added) are left out before anything is asked of
    them, so a scan does not open a second connection to a controller that is being monitored.
    """
    try:
        addresses = {str(a) for a in await network.async_get_ipv4_broadcast_addresses(hass)}
        found = await discover_controllers(addresses, timeout)
    except Exception as err:  # noqa: BLE001  # a failed scan must never break setup
        _LOGGER.debug("Network scan failed: %s", err)
        return []
    found = [item for item in found if item.host not in (skip or set())]
    controllers = await asyncio.gather(*(_read_model(item) for item in found))
    return sorted(controllers, key=lambda item: tuple(int(x) for x in item.host.split(".")))
