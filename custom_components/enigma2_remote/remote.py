"""Support for Enigma2 Remote Control."""
import logging

from homeassistant.components.remote import RemoteEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import Enigma2RemoteConfigEntry
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: Enigma2RemoteConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Enigma2 Remote Control from a config entry."""
    async_add_entities([Enigma2Remote(config_entry)], True)


class Enigma2Remote(RemoteEntity):
    """Representation of an Enigma2 Remote Control."""

    def __init__(self, entry: Enigma2RemoteConfigEntry) -> None:
        """Initialize the remote."""
        self._device = entry.runtime_data
        self._entry_id = entry.entry_id

        self._attr_name      = f"Enigma2 Remote ({self._device.host})"
        self._attr_unique_id = f"enigma2_remote_{self._device.host}_{self._device.port}"

    async def async_update(self) -> None:
        """Poll /api/powerstate so is_on reflects the real standby state."""
        self._attr_is_on = await self._device.async_power_state()
        self._attr_available = self._attr_is_on is not None

    @property
    def device_info(self):
        """Return device information."""
        return {
            "identifiers": {(DOMAIN, self._entry_id)},
            "name":         f"Enigma2 ({self._device.host})",
            "manufacturer": "Enigma2",
            "model":        "Set-Top Box",
        }

    # ── HA service hooks ──────────────────────────────────────────────────────

    async def async_turn_on(self, **kwargs):
        """Wake up the device (power state 4)."""
        _LOGGER.debug("turn_on → power state 4 (Wake Up)")
        await self._device.async_send_command("POWER_STATE_4")

    async def async_turn_off(self, **kwargs):
        """Put the device into standby (power state 5)."""
        _LOGGER.debug("turn_off → power state 5 (Standby)")
        await self._device.async_send_command("POWER_STATE_5")

    async def async_send_command(self, command, **kwargs):
        """Send one or more commands to the Enigma2 device."""
        num_repeats = kwargs.get("num_repeats", 1)
        hold        = kwargs.get("hold_secs", 0)

        for cmd in command:
            await self._device.async_send_command(
                cmd, num_repeats=num_repeats, hold_secs=hold
            )
