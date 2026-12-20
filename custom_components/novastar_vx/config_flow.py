"""Config flow for the NovaStar VX integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_ALLOW_CONTROL,
    CONF_BIT_ERROR_INTERVAL,
    CONF_BIT_ERRORS,
    CONF_CARD_ENTITIES,
    CONF_CONTROL_INTERVAL,
    CONF_LAYOUT,
    CONF_REQUEST_GAP,
    CONF_RESCAN,
    CONF_SCAN_INTERVAL,
    CONF_TEMP_LIMIT,
    DEFAULT_ALLOW_CONTROL,
    DEFAULT_BIT_ERROR_INTERVAL,
    DEFAULT_BIT_ERRORS,
    DEFAULT_CARD_ENTITIES,
    DEFAULT_CONTROL_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_REQUEST_GAP,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TEMP_LIMIT,
    DOMAIN,
    MAX_BIT_ERROR_INTERVAL,
    MAX_CONTROL_INTERVAL,
    MAX_REQUEST_GAP,
    MIN_BIT_ERROR_INTERVAL,
    MIN_CONTROL_INTERVAL,
    MIN_REQUEST_GAP,
)
from .coordinator import NovaConfigEntry
from .discovery import DiscoveredController, async_scan
from .protocol import NovaClient, NovaError, model_name


async def async_probe(host: str, port: int) -> tuple[int, dict[str, int]]:
    """Read the model id and scan the outputs for receiving cards."""
    client = NovaClient(host, port)
    try:
        model = await client.read_model_id()
        layout = await client.discover()
    finally:
        await client.close()
    return model, {str(k): v for k, v in layout.items()}


def _schema(
    host: str | None = None,
    port: int = DEFAULT_PORT,
    found: list[DiscoveredController] | None = None,
) -> vol.Schema:
    host_field: Any = str
    if found:
        # The controllers found on the network, and still any address can be typed.
        host_field = SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=item.host, label=item.label) for item in found],
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=host or vol.UNDEFINED): host_field,
            vol.Required(CONF_PORT, default=port): vol.All(int, vol.Range(min=1, max=65535)),
        }
    )


class NovaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle adding a controller."""

    VERSION = 1
    MINOR_VERSION = 2

    def __init__(self) -> None:
        self._found: list[DiscoveredController] | None = None
        self._discovered: DiscoveredController | None = None

    async def _async_check(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> tuple[int, dict[str, int]] | None:
        try:
            model, layout = await async_probe(user_input[CONF_HOST], user_input[CONF_PORT])
        except NovaError:
            errors["base"] = "cannot_connect"
            return None
        if not layout:
            errors["base"] = "no_cards"
            return None
        return model, layout

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the controller's address, offering the ones found on the network."""
        errors: dict[str, str] = {}
        if self._found is None:
            configured = self._async_current_ids()
            hosts = {unique_id.split(":")[0] for unique_id in configured if unique_id}
            self._found = [
                item
                for item in await async_scan(self.hass, skip=hosts)
                if f"{item.host}:{DEFAULT_PORT}" not in configured
            ]
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
            self._abort_if_unique_id_configured()
            if result := await self._async_check(user_input, errors):
                model, layout = result
                return self.async_create_entry(
                    title=f"NovaStar {model_name(model)}",
                    data={**user_input, CONF_LAYOUT: layout},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_schema(found=self._found), user_input),
            description_placeholders={"found": str(len(self._found))},
            errors=errors,
        )

    async def async_step_integration_discovery(
        self, discovery_info: dict[str, Any]
    ) -> ConfigFlowResult:
        """A scan found a controller that isn't added yet."""
        host = discovery_info[CONF_HOST]
        await self.async_set_unique_id(f"{host}:{DEFAULT_PORT}")
        self._abort_if_unique_id_configured()
        self._discovered = DiscoveredController(
            host, discovery_info.get("model_id"), discovery_info.get("mode")
        )
        self.context["title_placeholders"] = {"name": self._discovered.label}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask before adding a discovered controller."""
        assert self._discovered is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_HOST: self._discovered.host, CONF_PORT: DEFAULT_PORT}
            if result := await self._async_check(data, errors):
                model, layout = result
                return self.async_create_entry(
                    title=f"NovaStar {model_name(model)}",
                    data={**data, CONF_LAYOUT: layout},
                )
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={
                "model": self._discovered.model,
                "host": self._discovered.host,
            },
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the controller's address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
            if self.unique_id != entry.unique_id:
                self._abort_if_unique_id_configured()
            if result := await self._async_check(user_input, errors):
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=self.unique_id,
                    data={**entry.data, **user_input, CONF_LAYOUT: result[1]},
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(entry.data[CONF_HOST], entry.data[CONF_PORT]),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: NovaConfigEntry) -> NovaOptionsFlow:
        return NovaOptionsFlow()


class NovaOptionsFlow(OptionsFlow):
    """Polling, alert and entity options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self.config_entry
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.pop(CONF_RESCAN, False):
                try:
                    _model, layout = await async_probe(entry.data[CONF_HOST], entry.data[CONF_PORT])
                except NovaError:
                    errors["base"] = "cannot_connect"
                else:
                    if layout:
                        self.hass.config_entries.async_update_entry(
                            entry, data={**entry.data, CONF_LAYOUT: layout}
                        )
                    else:
                        errors["base"] = "no_cards"
            if not errors:
                return self.async_create_entry(data=user_input)
        opts = entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(int, vol.Range(min=10, max=3600)),
                vol.Required(
                    CONF_CONTROL_INTERVAL,
                    default=opts.get(CONF_CONTROL_INTERVAL, DEFAULT_CONTROL_INTERVAL),
                ): vol.All(int, vol.Range(min=MIN_CONTROL_INTERVAL, max=MAX_CONTROL_INTERVAL)),
                vol.Required(
                    CONF_REQUEST_GAP, default=opts.get(CONF_REQUEST_GAP, DEFAULT_REQUEST_GAP)
                ): vol.All(int, vol.Range(min=MIN_REQUEST_GAP, max=MAX_REQUEST_GAP)),
                vol.Required(
                    CONF_TEMP_LIMIT, default=opts.get(CONF_TEMP_LIMIT, DEFAULT_TEMP_LIMIT)
                ): vol.All(int, vol.Range(min=20, max=100)),
                vol.Required(
                    CONF_CARD_ENTITIES,
                    default=opts.get(CONF_CARD_ENTITIES, DEFAULT_CARD_ENTITIES),
                ): bool,
                vol.Required(
                    CONF_ALLOW_CONTROL,
                    default=opts.get(CONF_ALLOW_CONTROL, DEFAULT_ALLOW_CONTROL),
                ): bool,
                vol.Required(
                    CONF_BIT_ERRORS, default=opts.get(CONF_BIT_ERRORS, DEFAULT_BIT_ERRORS)
                ): bool,
                vol.Required(
                    CONF_BIT_ERROR_INTERVAL,
                    default=opts.get(CONF_BIT_ERROR_INTERVAL, DEFAULT_BIT_ERROR_INTERVAL),
                ): vol.All(
                    NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_BIT_ERROR_INTERVAL,
                            max=MAX_BIT_ERROR_INTERVAL,
                            step=1,
                            mode=NumberSelectorMode.SLIDER,
                            unit_of_measurement="min",
                        )
                    ),
                    vol.Coerce(int),
                ),
                vol.Required(CONF_RESCAN, default=False): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
