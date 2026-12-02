"""Fixtures for the NovaStar VX tests."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, patch

import pytest

from .fake_device import FakeController


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def network_scan() -> AsyncMock:
    """Never broadcast on the real network; tests set ``return_value`` to simulate a find."""
    scan = AsyncMock(return_value=[])
    with (
        patch("custom_components.novastar_vx.config_flow.async_scan", scan),
        patch("custom_components.novastar_vx.async_scan", scan),
    ):
        yield scan


@pytest.fixture(autouse=True)
def no_request_pause():
    """The pause between requests makes tests slow; its own tests set it explicitly."""
    with patch("custom_components.novastar_vx.DEFAULT_REQUEST_GAP", 0):
        yield


@pytest.fixture
async def fake_controller(socket_enabled) -> AsyncGenerator[FakeController]:
    """A fake controller listening on localhost."""
    device = FakeController()
    await device.start()
    yield device
    await device.stop()
