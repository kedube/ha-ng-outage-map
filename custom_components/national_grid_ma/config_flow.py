"""Select a Massachusetts neighborhood to monitor."""

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    LocationSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_LOCATION,
    CONF_MOBILE,
    CONF_PERSISTENT,
    CONF_RADIUS,
    DOMAIN,
    NAME,
)


def _schema(hass: HomeAssistant, defaults: dict[str, Any]) -> vol.Schema:
    saved = defaults.get(CONF_MOBILE, [])
    targets = sorted(
        set(saved)
        | {
            service
            for service in hass.services.async_services_for_domain("notify")
            if service.startswith("mobile_app_")
        }
    )
    return vol.Schema(
        {
            vol.Required(
                CONF_LOCATION, default=defaults[CONF_LOCATION]
            ): LocationSelector(),
            vol.Required(CONF_RADIUS, default=defaults[CONF_RADIUS]): NumberSelector(
                NumberSelectorConfig(
                    min=0.25,
                    max=5,
                    step=0.25,
                    unit_of_measurement="mi",
                    mode=NumberSelectorMode.SLIDER,
                )
            ),
            vol.Optional(
                CONF_PERSISTENT, default=defaults.get(CONF_PERSISTENT, True)
            ): BooleanSelector(),
            vol.Optional(CONF_MOBILE, default=saved): SelectSelector(
                SelectSelectorConfig(
                    options=targets, multiple=True, mode=SelectSelectorMode.DROPDOWN
                )
            ),
        }
    )


def _errors(data: dict[str, Any] | None) -> dict[str, str]:
    if data is None:
        return {}
    location = data[CONF_LOCATION]
    # Broad bounding box, not a claim of utility coverage.
    if not (
        41.15 <= location["latitude"] <= 42.90
        and -73.55 <= location["longitude"] <= -69.85
    ):
        return {CONF_LOCATION: "outside_ma"}
    if not 0.25 <= data[CONF_RADIUS] <= 5:
        return {CONF_RADIUS: "invalid_radius"}
    return {}


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure a single neighborhood."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors = _errors(user_input)
        if user_input is not None and not errors:
            return self.async_create_entry(title=NAME, data=user_input)
        config = self.hass.config
        defaults = user_input or {
            CONF_LOCATION: {"latitude": config.latitude, "longitude": config.longitude},
            CONF_RADIUS: 0.5,
        }
        return self.async_show_form(
            step_id="user", data_schema=_schema(self.hass, defaults), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlow()


class OptionsFlow(config_entries.OptionsFlowWithReload):
    """Reload the monitor after changing the center or radius."""

    async def async_step_init(self, user_input=None):
        errors = _errors(user_input)
        if user_input is not None and not errors:
            return self.async_create_entry(data=user_input)
        defaults = user_input or self.config_entry.options or self.config_entry.data
        return self.async_show_form(
            step_id="init", data_schema=_schema(self.hass, defaults), errors=errors
        )
