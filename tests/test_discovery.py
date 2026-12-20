"""Network discovery tests."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.novastar_vx import _async_find_new_controllers
from custom_components.novastar_vx.const import CONF_LAYOUT, DOMAIN
from custom_components.novastar_vx.discovery import DiscoveredController
from custom_components.novastar_vx.protocol import (
    DISCOVERY_REPLY,
    DISCOVERY_REQUEST,
    NovaError,
    decode_discovery_reply,
    discover_controllers,
)

from .fake_device import FakeController
from .test_init import _setup


def test_decode_discovery_reply() -> None:
    found = decode_discovery_reply(b"rpProMI:App,0161", "10.19.5.10")
    assert (found.host, found.mode, found.version) == ("10.19.5.10", "App", "0161")
    assert decode_discovery_reply(b"hello", "10.19.5.10") is None
    assert decode_discovery_reply(b"rpProMI:", "10.19.5.10").mode is None


async def test_discover_controllers(socket_enabled) -> None:
    """A fake controller answers the broadcast request, as the VX1000 does."""
    requests: list[bytes] = []

    class Responder(asyncio.DatagramProtocol):
        def connection_made(self, transport) -> None:
            self.transport = transport

        def datagram_received(self, data: bytes, addr) -> None:
            requests.append(data)
            if data == DISCOVERY_REQUEST:
                self.transport.sendto(DISCOVERY_REPLY + b"App,0161", addr)

    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(Responder, local_addr=("127.0.0.1", 0))
    port = transport.get_extra_info("sockname")[1]
    try:
        found = await discover_controllers(["127.0.0.1"], timeout=0.3, port=port)
    finally:
        transport.close()
    assert requests == [b"rqProMI:"]
    assert [(c.host, c.mode, c.version) for c in found] == [("127.0.0.1", "App", "0161")]


async def test_user_flow_offers_found_controllers(
    hass: HomeAssistant, fake_controller: FakeController, network_scan: AsyncMock
) -> None:
    network_scan.return_value = [
        DiscoveredController("10.19.5.10", 0x620C, "App", "0161"),
        DiscoveredController("127.0.0.1", 0x620C, "App", "0161"),
    ]
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"] == {"found": "2"}
    selector = result["data_schema"].schema[CONF_HOST]
    assert [o["label"] for o in selector.config["options"]] == [
        "VX1000 (10.19.5.10)",
        "VX1000 (127.0.0.1)",
    ]
    assert selector.config["custom_value"] is True

    # A found controller (or any typed address) is added like before.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: fake_controller.port}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_LAYOUT] == {"0": 3, "1": 3}


async def test_user_flow_skips_controllers_already_added(
    hass: HomeAssistant, fake_controller: FakeController, network_scan: AsyncMock
) -> None:
    entry = await _setup(hass, fake_controller)
    host = entry.data[CONF_HOST]
    network_scan.return_value = [DiscoveredController(host, 0x620C)]
    # The unique id is host:port, and discovery assumes the default port.
    assert entry.unique_id == f"{host}:{fake_controller.port}"
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["description_placeholders"] == {"found": "1"}


async def test_integration_discovery_flow(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_INTEGRATION_DISCOVERY},
        data={CONF_HOST: "127.0.0.1", "model_id": 0x620C, "mode": "App"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"] == {"model": "VX1000", "host": "127.0.0.1"}

    # Confirming scans the controller; here it can't be reached (whatever listens on port 5200
    # of the computer running the tests must not matter).
    with patch(
        "custom_components.novastar_vx.config_flow.async_probe",
        AsyncMock(side_effect=NovaError("unreachable")),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_background_scan_creates_a_flow_for_new_controllers(
    hass: HomeAssistant, fake_controller: FakeController, network_scan: AsyncMock
) -> None:
    network_scan.return_value = [DiscoveredController("10.19.5.10", 0x620C, "App")]
    await _async_find_new_controllers(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["unique_id"] for f in flows] == ["10.19.5.10:5200"]
    assert flows[0]["step_id"] == "discovery_confirm"

    # Asking again doesn't create a second flow for the same controller.
    await _async_find_new_controllers(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(hass.config_entries.flow.async_progress_by_handler(DOMAIN)) == 1
