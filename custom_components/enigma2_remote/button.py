"""Button platform: one entity per remote key.

Entity names use Harmony/Melodious-style command names so that remotes
which derive commands from entity friendly names can auto-map their keys.
"""
import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import Enigma2RemoteConfigEntry
from .const import DOMAIN, KEY_CODES
from .device import EXTRA_COMMANDS, FRIENDLY_NAMES, Enigma2Device

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Enigma2RemoteConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one button entity per key command."""
    device = entry.runtime_data
    entities = [
        Enigma2KeyButton(entry, device, key, key, FRIENDLY_NAMES.get(key))
        for key in KEY_CODES
    ]
    entities += [
        Enigma2KeyButton(entry, device, name, command, friendly)
        for name, (command, friendly) in EXTRA_COMMANDS.items()
    ]
    async_add_entities(entities)


class Enigma2KeyButton(ButtonEntity):
    """A button that sends one key command to the Enigma2 device."""

    _attr_has_entity_name = False
    _attr_should_poll = False

    def __init__(
        self,
        entry: Enigma2RemoteConfigEntry,
        device: Enigma2Device,
        name: str,
        command: str,
        friendly: str | None,
    ) -> None:
        """Initialise the button."""
        self._device = device
        self._command = command
        self._attr_unique_id = f"{entry.entry_id}_{name.lower()}"
        self._attr_name = friendly or name.removeprefix("KEY_").replace("_", " ").title()
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
        }

    async def async_press(self) -> None:
        """Send the key."""
        await self._device.async_send_command(self._command)
