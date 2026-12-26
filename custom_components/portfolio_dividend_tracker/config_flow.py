"""PDT OAuth2 (PKCE) and legacy API-token configuration."""

import logging

import voluptuous as vol
from aiohttp import ClientError, ClientTimeout
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import API_URL, AUTHORIZE_URL, CLIENT_ID, DOMAIN, TOKEN_URL

_LOGGER = logging.getLogger(__name__)


class PDTConfigFlow(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler,
    domain=DOMAIN,
):
    """Handle OAuth2 and legacy API-token setup for PDT."""

    DOMAIN = DOMAIN
    VERSION = 1

    @property
    def logger(self):
        """Return the logger used by the OAuth2 flow."""
        return _LOGGER

    async def async_step_user(self, user_input=None):
        """Show the available authentication methods."""
        return self.async_show_menu(
            step_id="user",
            menu_options=["pdt_oauth", "api_token"],
        )

    async def async_step_pdt_oauth(self, user_input=None):
        """Start the bundled public PDT OAuth2 PKCE flow."""
        implementation = (
            config_entry_oauth2_flow.LocalOAuth2ImplementationWithPkce(
                self.hass,
                DOMAIN,
                CLIENT_ID,
                authorize_url=AUTHORIZE_URL,
                token_url=TOKEN_URL,
            )
        )
        config_entry_oauth2_flow.async_register_implementation(
            self.hass, DOMAIN, implementation
        )
        self.flow_impl = implementation
        return await self.async_step_auth()

    async def async_step_pick_implementation(self, user_input=None):
        """Use the bundled public OAuth client."""
        return await self.async_step_pdt_oauth()

    async def async_step_reauth(self, entry_data):
        """Start reauthentication for an existing config entry."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        """Confirm which authentication method must be renewed."""
        if user_input is None:
            return self.async_show_form(
                step_id="reauth_confirm",
                data_schema=vol.Schema({}),
            )

        entry = self._get_reauth_entry()
        if isinstance(entry.data.get("token"), str):
            return await self.async_step_api_token()

        return await self.async_step_pdt_oauth()

    async def async_step_api_token(self, user_input=None):
        """Validate a personal API token and create or update the entry."""
        errors = {}

        if user_input is not None:
            token = user_input["token"].strip()

            if not token:
                errors["base"] = "invalid_auth"
            else:
                try:
                    async with async_get_clientsession(self.hass).get(
                        API_URL,
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Accept": "application/json",
                        },
                        timeout=ClientTimeout(total=20),
                        allow_redirects=False,
                    ) as response:
                        if response.status in (401, 403):
                            errors["base"] = "invalid_auth"
                        elif response.status != 200:
                            errors["base"] = "cannot_connect"
                        else:
                            payload = await response.json(content_type=None)
                            payload_data = (
                                payload.get("data")
                                if isinstance(payload, dict)
                                else None
                            )
                            summary = (
                                payload_data.get("summary")
                                if isinstance(payload_data, dict)
                                else None
                            )

                            if not isinstance(summary, dict):
                                errors["base"] = "invalid_response"
                            elif self.source == SOURCE_REAUTH:
                                return self.async_update_reload_and_abort(
                                    self._get_reauth_entry(),
                                    data_updates={"token": token},
                                )
                            else:
                                await self.async_set_unique_id("pdt_portfolio")
                                self._abort_if_unique_id_configured()
                                return self.async_create_entry(
                                    title="Portfolio Dividend Tracker",
                                    data={"token": token},
                                )

                except (ClientError, TimeoutError, ValueError, TypeError, KeyError):
                    _LOGGER.exception("Could not validate PDT API token")
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="api_token",
            data_schema=vol.Schema({
                vol.Required("token"): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }),
            errors=errors,
        )

    async def async_oauth_create_entry(self, data):
        """Create a new OAuth entry or update an entry during reauth."""
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(),
                data_updates=data,
            )

        await self.async_set_unique_id("pdt_portfolio")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title="Portfolio Dividend Tracker",
            data=data,
        )
