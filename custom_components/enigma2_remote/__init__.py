"""The Enigma2 Remote Control integration."""
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    Platform,
)

from .const import CONF_SSL, DEFAULT_PORT, DEFAULT_SSL, DOMAIN
from .device import Enigma2Device
from .frontend import Enigma2CardRegistration

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.REMOTE, Platform.BUTTON]

type Enigma2RemoteConfigEntry = ConfigEntry[Enigma2Device]


async def async_setup_entry(hass: HomeAssistant, entry: Enigma2RemoteConfigEntry) -> bool:
    """Set up Enigma2 Remote Control from a config entry."""
    entry.runtime_data = Enigma2Device(
        hass,
        entry.data[CONF_HOST],
        entry.data.get(CONF_PORT, DEFAULT_PORT),
        entry.data.get(CONF_SSL, DEFAULT_SSL),
        entry.data.get(CONF_USERNAME, ""),
        entry.data.get(CONF_PASSWORD, ""),
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    cards = Enigma2CardRegistration(hass)
    await cards.async_register()

    return True


async def async_unload_entry(hass: HomeAssistant, entry: Enigma2RemoteConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    cards = Enigma2CardRegistration(hass)
    await cards.async_unregister()

    return unload_ok
