
"""PDT OAuth2 (PKCE) and legacy API-token configuration."""

import logging

import voluptuous as vol
from aiohttp import ClientError, ClientTimeout

from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    DOMAIN,
    API_URL,
    CLIENT_ID,
    AUTHORIZE_URL,
    TOKEN_URL,
)

_LOGGER = logging.getLogger(__name__)


class PDTConfigFlow(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler,
    domain=DOMAIN,
):
    """Handle PDT OAuth2 and legacy API-token configuration."""

    DOMAIN = DOMAIN
    VERSION = 1

    @property
    def logger(self):
        """Return the logger."""
        return _LOGGER

    async def async_step_user(self, user_input=None):
        """Show the configuration method menu."""
        return self.async_show_menu(
            step_id="user",
            menu_options=[
                "pdt_oauth",
                "api_token",
            ],
        )

    async def async_step_pdt_oauth(self, user_input=None):
        """Start the bundled PDT OAuth2 PKCE flow."""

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
            self.hass,
            DOMAIN,
            implementation,
        )

        self.flow_impl = implementation

        return await self.async_step_auth()

    async def async_step_pick_implementation(self, user_input=None):
        """Use the bundled public OAuth implementation."""
        return await self.async_step_pdt_oauth()

    async def async_step_reauth(self, entry_data):
        """Start reauthentication for an existing config entry."""

        _LOGGER.info("Starting PDT reauthentication")

        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        """Confirm reauthentication and retain the original login method."""

        if user_input is None:
            return self.async_show_form(
                step_id="reauth_confirm",
                data_schema=vol.Schema({}),
            )

        entry = self._get_reauth_entry()

        # Legacy API-token configuration:
        # Ask the user to enter a replacement token.
        if (
            isinstance(entry.data.get("token"), str)
        ):
            return await self.async_step_api_token()

        # OAuth2 configuration:
        # Start a new authorization flow.
        return await self.async_step_pdt_oauth()

    async def async_step_api_token(self, user_input=None):
        """Configure or replace a legacy PDT API token."""

        errors = {}

        if user_input is not None:
            token = user_input["token"].strip()

            if not token:
                errors["base"] = "invalid_auth"

            else:
                try:
                    session = async_get_clientsession(self.hass)

                    async with session.get(
                        API_URL,
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Accept": "application/json",
                        },
                        timeout=ClientTimeout(total=20),
                    ) as response:

                        if response.status in (401, 403):
                            errors["base"] = "invalid_auth"

                        elif response.status != 200:
                            errors["base"] = "cannot_connect"

                        else:
                            payload = await response.json(
                                content_type=None
                            )

                            data = (
                                payload.get("data")
                                if isinstance(payload, dict)
                                else None
                            )

                            summary = (
                                data.get("summary")
                                if isinstance(data, dict)
                                else None
                            )

                            if not isinstance(summary, dict):
                                errors["base"] = "invalid_response"

                            else:
                                # Reauthentication:
                                # Update the existing config entry.
                                if self.source == SOURCE_REAUTH:
                                    return self.async_update_reload_and_abort(
                                        self._get_reauth_entry(),
                                        data_updates={
                                            "token": token,
                                        },
                                    )

                                # Initial configuration:
                                # Create a new config entry.
                                await self.async_set_unique_id(
                                    "pdt_portfolio"
                                )

                                self._abort_if_unique_id_configured()

                                return self.async_create_entry(
                                    title="Portfolio Dividend Tracker",
                                    data={
                                        "token": token,
                                    },
                                )

                except (ClientError, TimeoutError, ValueError, TypeError):
                    _LOGGER.exception(
                        "Could not validate PDT API token"
                    )
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="api_token",
            data_schema=vol.Schema(
                {
                    vol.Required("token"): str,
                }
            ),
            errors=errors,
        )

    async def async_oauth_create_entry(self, data):
        """Create or update the OAuth2 config entry."""

        # OAuth reauthentication:
        # Update the existing entry with the new token data.
        if self.source == SOURCE_REAUTH:
            _LOGGER.info(
                "PDT OAuth2 reauthentication successful"
            )

            return self.async_update_reload_and_abort(
                self._get_reauth_entry(),
                data_updates=data,
            )

        # Initial OAuth configuration:
        # Prevent duplicate integrations.
        await self.async_set_unique_id("pdt_portfolio")

        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title="Portfolio Dividend Tracker",
            data=data,
        )
