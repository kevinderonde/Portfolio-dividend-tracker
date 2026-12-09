
"""Serve and register the bundled PDT Lovelace card."""

import logging
from pathlib import Path

from homeassistant.components.http import StaticPathConfig

_LOGGER = logging.getLogger(__name__)

URL = "/portfolio_dividend_tracker/pdt-dashboard-card.js"
RESOURCE_URL = f"{URL}?v=059"
CARD_PATH = Path(__file__).parent / "pdt-dashboard-card.js"


async def async_setup_dashboard(hass):
    """Register the bundled dashboard card and its Lovelace resource."""

    if not CARD_PATH.is_file():
        _LOGGER.error(
            "PDT dashboard card not found: %s",
            CARD_PATH,
        )
        return

    if not hass.data.get("pdt_dashboard_static_registered"):
        try:
            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig(
                        URL,
                        str(CARD_PATH),
                        False,
                    )
                ]
            )
            hass.data["pdt_dashboard_static_registered"] = True

        except Exception:
            _LOGGER.exception(
                "Could not register PDT dashboard card static path"
            )
            return

    try:
        lovelace = hass.data.get("lovelace")
        resources = getattr(lovelace, "resources", None)

        if resources is None:
            _LOGGER.warning(
                "Lovelace resources unavailable. Add %s manually "
                "as a JavaScript module.",
                RESOURCE_URL,
            )
            return

        if not getattr(resources, "loaded", True):
            await resources.async_load()

        for item in resources.async_items():
            existing_url = item.get("url", "")

            if existing_url.split("?", 1)[0] == URL:
                if existing_url != RESOURCE_URL:
                    await resources.async_update_item(
                        item["id"],
                        {
                            "url": RESOURCE_URL,
                            "res_type": "module",
                        },
                    )
                return

        await resources.async_create_item(
            {
                "url": RESOURCE_URL,
                "res_type": "module",
            }
        )

    except Exception:
        _LOGGER.exception(
            "Could not automatically register PDT dashboard card. "
            "Add %s manually as a JavaScript module.",
            RESOURCE_URL,
        )
