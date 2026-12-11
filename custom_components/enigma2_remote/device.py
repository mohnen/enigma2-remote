"""Shared OpenWebif client for the Enigma2 Remote Control integration."""
import logging
import re

import aiohttp
import async_timeout

from homeassistant.core import HomeAssistant
from homeassistant.helpers import aiohttp_client

from .const import KEY_CODES

_LOGGER = logging.getLogger(__name__)


def _normalize(name: str) -> str:
    """Normalize a command name for alias lookup (case/separator-insensitive)."""
    return re.sub(r"[^A-Z0-9]", "", name.upper())


# Friendly names matching Harmony/Melodious command naming so that remotes
# which map commands from entity names can auto-assign their hard keys.
FRIENDLY_NAMES = {
    # Number keys
    "KEY_0": "0", "KEY_1": "1", "KEY_2": "2", "KEY_3": "3", "KEY_4": "4",
    "KEY_5": "5", "KEY_6": "6", "KEY_7": "7", "KEY_8": "8", "KEY_9": "9",

    # Power & volume
    "KEY_POWER": "Power Toggle",
    "KEY_MUTE": "Mute",
    "KEY_VOLUMEUP": "Volume Up",
    "KEY_VOLUMEDOWN": "Volume Down",

    # Navigation
    "KEY_UP": "Direction Up",
    "KEY_DOWN": "Direction Down",
    "KEY_LEFT": "Direction Left",
    "KEY_RIGHT": "Direction Right",
    "KEY_OK": "OK",
    "KEY_MENU": "Menu",
    "KEY_EXIT": "Exit",
    "KEY_BACK": "Back",
    "KEY_HOME": "Home",

    # Color keys
    "KEY_RED": "Red",
    "KEY_GREEN": "Green",
    "KEY_YELLOW": "Yellow",
    "KEY_BLUE": "Blue",

    # Channel
    "KEY_CHANNELUP": "Channel Up",
    "KEY_CHANNELDOWN": "Channel Down",

    # Media playback
    "KEY_PLAY": "Play",
    "KEY_PAUSE": "Pause",
    "KEY_STOP": "Stop",
    "KEY_RECORD": "Record",
    "KEY_REWIND": "Rewind",
    "KEY_FASTFORWARD": "Fast Forward",
    "KEY_PREVIOUS": "Skip Back",
    "KEY_NEXT": "Skip Forward",
    "KEY_SKIPBACK": "Replay",
    "KEY_SKIPFORWARD": "Advance",

    # Info & guide
    "KEY_INFO": "Info",
    "KEY_EPG": "Guide",
    "KEY_PVR": "PVR",
    "KEY_TIMER": "Timer",

    # AV & subtitle
    "KEY_SUBTITLE": "Subtitle",
    "KEY_AUDIO": "Audio",
    "KEY_TEXT": "Teletext",
    "KEY_ASPECT": "Aspect",

    # Modes
    "KEY_TV": "TV",
    "KEY_RADIO": "Radio",
    "KEY_LIST": "List",
    "KEY_FAVORITES": "Favorites",
    "KEY_PIP": "PiP",

    # System / function
    "KEY_HELP": "Help",
    "KEY_SETUP": "Settings",
    "KEY_PORTAL": "Portal",
    "KEY_SLEEP": "Sleep",
    "KEY_OPTIONS": "Options",
    "KEY_CONTEXT": "Context Menu",
    "KEY_F1": "F1",
    "KEY_F2": "F2",
    "KEY_VOD": "VOD",

    # Letter keys (keyboard panel)
    "KEY_A": "A", "KEY_B": "B", "KEY_C": "C", "KEY_D": "D", "KEY_E": "E",
    "KEY_F": "F", "KEY_G": "G", "KEY_H": "H", "KEY_I": "I", "KEY_J": "J",
    "KEY_K": "K", "KEY_L": "L", "KEY_M": "M", "KEY_N": "N", "KEY_O": "O",
    "KEY_P": "P", "KEY_Q": "Q", "KEY_R": "R", "KEY_S": "S", "KEY_T": "T",
    "KEY_U": "U", "KEY_V": "V", "KEY_W": "W", "KEY_X": "X", "KEY_Y": "Y",
    "KEY_Z": "Z",
    "KEY_SPACE": "Space",
    "KEY_BACKSPACE": "Backspace",
    "KEY_ENTER": "Enter",
    "KEY_LEFTSHIFT": "Shift",
    "KEY_DOT": ".",
    "KEY_COMMA": ",",
    "KEY_MINUS": "-",
}

# Extra button-only commands with no KEY_CODES entry (discrete power for
# activity-style control; KEY_POWER only toggles).
EXTRA_COMMANDS = {
    "POWER_ON": ("POWER_STATE_4", "Power On"),
    "POWER_OFF": ("POWER_STATE_5", "Power Off"),
}

# Keys that get a button entity: the hard keys a physical remote needs.
# Everything else in KEY_CODES (digits, letters, typing panel, F-keys and
# rarely used functions) stays usable via remote.send_command. The set is
# capped so remote + buttons fit Melodious's 32-entity-per-device limit,
# and every friendly name starts with a letter (the hub refuses names that
# don't match ^[%w][%w _%.%+%-]*$ — "." or "-" get the whole set 422'd).
BUTTON_KEYS = (
    "KEY_POWER", "KEY_MUTE", "KEY_VOLUMEUP", "KEY_VOLUMEDOWN",
    "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT", "KEY_OK",
    "KEY_BACK", "KEY_EXIT", "KEY_MENU", "KEY_HOME", "KEY_SETUP",
    "KEY_RED", "KEY_GREEN", "KEY_YELLOW", "KEY_BLUE",
    "KEY_CHANNELUP", "KEY_CHANNELDOWN",
    "KEY_INFO", "KEY_EPG",
    "KEY_PLAY", "KEY_PAUSE", "KEY_STOP", "KEY_RECORD",
    "KEY_REWIND", "KEY_FASTFORWARD",
    "KEY_PREVIOUS", "KEY_NEXT",
    "KEY_PVR",
)

# Normalized alias lookup: "direction up" / "DirectionUp" / "DIRECTION_UP"
# all resolve to KEY_UP, etc.
_ALIASES = {}
for _key in KEY_CODES:
    if _norm := _normalize(_key):
        _ALIASES[_norm] = _key
    if _key in FRIENDLY_NAMES and (_norm := _normalize(FRIENDLY_NAMES[_key])):
        _ALIASES[_norm] = _key
for _alias, (_cmd, _friendly) in EXTRA_COMMANDS.items():
    if _norm := _normalize(_alias):
        _ALIASES[_norm] = _cmd
    if _norm := _normalize(_friendly):
        _ALIASES[_norm] = _cmd


def resolve_command(name: str) -> str | None:
    """Resolve a command name or friendly alias to a KEY_*/POWER_STATE_* command."""
    if name.upper() in KEY_CODES or name.upper().startswith("POWER_STATE_"):
        return name.upper()
    return _ALIASES.get(_normalize(name))


class Enigma2Device:
    """Minimal async OpenWebif client shared by the remote and button entities."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        port: int,
        ssl: bool,
        username: str,
        password: str,
    ) -> None:
        """Initialize the client."""
        self.host = host
        self.port = port
        scheme = "https" if ssl else "http"
        self._base_url = f"{scheme}://{host}:{port}"
        self._auth = aiohttp.BasicAuth(username, password) if username else None
        # Accept self-signed certificates when SSL is active
        self._ssl_param = False if ssl else None
        self._session = aiohttp_client.async_get_clientsession(hass)

    async def async_send_command(
        self, command: str, num_repeats: int = 1, hold_secs: float = 0
    ) -> bool:
        """Send a single command (KEY_* name, friendly alias, or POWER_STATE_n)."""
        cmd = resolve_command(command)
        if cmd is None:
            _LOGGER.error(
                "Unknown command '%s' — not found in KEY_CODES or aliases. "
                "Check const.py for available key names.",
                command,
            )
            return False

        if cmd.startswith("POWER_STATE_"):
            try:
                state = int(cmd.replace("POWER_STATE_", ""))
                if not 0 <= state <= 5:
                    raise ValueError(f"state {state} out of range 0–5")
            except ValueError as err:
                _LOGGER.error(
                    "Invalid power state command '%s': %s — "
                    "valid commands are POWER_STATE_0 … POWER_STATE_5",
                    command, err,
                )
                return False
            return await self._send_power_state(state)

        # Mute has a dedicated API endpoint; the keycode does not work
        if cmd == "KEY_MUTE":
            for _ in range(num_repeats):
                await self._send_mute()
            return True

        for _ in range(num_repeats):
            await self._send_key(KEY_CODES[cmd], long_press=(hold_secs > 0))
        return True

    async def async_power_state(self) -> bool | None:
        """True when on, False in standby, None when unreachable."""
        url = f"{self._base_url}/api/powerstate"
        try:
            async with async_timeout.timeout(10):
                async with self._session.get(
                    url, auth=self._auth, ssl=self._ssl_param
                ) as response:
                    if response.status != 200:
                        _LOGGER.debug(
                            "power state poll: HTTP %s", response.status
                        )
                        return None
                    data = await response.json(content_type=None)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("power state poll on %s failed: %s", self.host, err)
            return None
        instandby = data.get("instandby")
        return None if instandby is None else not instandby

    # ── Internal helpers ──────────────────────────────────────────────────────

    async def _send_mute(self) -> None:
        """Toggle mute via the volume API (web/vol?set=mute)."""
        url = f"{self._base_url}/web/vol?set=mute"
        await self._get(url, context="mute toggle")

    async def _send_power_state(self, state: int) -> bool:
        """Send a power-state request to /api/powerstate."""
        url = f"{self._base_url}/api/powerstate?newstate={state}"
        return await self._get(url, context=f"power state {state}")

    async def _send_key(self, key_code: int, long_press: bool = False) -> bool:
        """Send a key-press request to /api/remotecontrol."""
        if long_press:
            url = f"{self._base_url}/api/remotecontrol?type=long&command={key_code}"
        else:
            url = f"{self._base_url}/api/remotecontrol?command={key_code}"
        return await self._get(url, context=f"key {key_code} (long={long_press})")

    async def _get(self, url: str, context: str) -> bool:
        """
        Perform a GET request and log detailed diagnostics on any failure.

        Returns True on success, False on any error.
        """
        try:
            async with async_timeout.timeout(10):
                async with self._session.get(
                    url, auth=self._auth, ssl=self._ssl_param
                ) as response:
                    if response.status == 200:
                        _LOGGER.debug("OK [%s] → %s", context, url)
                        return True

                    body = await response.text()

                    if response.status == 401:
                        _LOGGER.error(
                            "Authentication failed [%s] → %s — "
                            "HTTP 401 Unauthorized. "
                            "Check the username and password in the integration settings. "
                            "Response body: %s",
                            context, url, body[:300],
                        )
                    elif response.status == 403:
                        _LOGGER.error(
                            "Access denied [%s] → %s — "
                            "HTTP 403 Forbidden. "
                            "The OpenWebif user may lack permission for this endpoint.",
                            context, url,
                        )
                    elif response.status == 404:
                        _LOGGER.error(
                            "Endpoint not found [%s] → %s — "
                            "HTTP 404. "
                            "Check that OpenWebif is running and the port is correct.",
                            context, url,
                        )
                    else:
                        _LOGGER.error(
                            "Unexpected HTTP %s [%s] → %s. Body: %s",
                            response.status, context, url, body[:300],
                        )
                    return False

        except aiohttp.ClientConnectorError as err:
            _LOGGER.error(
                "Cannot connect [%s] → %s — "
                "The device may be offline, the hostname/IP may have changed, "
                "or the port (%s) is blocked. Detail: %s",
                context, url, self.port, err,
            )
        except aiohttp.ClientSSLError as err:
            _LOGGER.error(
                "SSL/TLS error [%s] → %s — "
                "If the receiver uses a self-signed certificate this should "
                "normally be handled automatically. Detail: %s",
                context, url, err,
            )
        except aiohttp.ServerTimeoutError:
            _LOGGER.error(
                "Timeout [%s] → %s — "
                "No response within 10 s. "
                "Check that the device is powered on and reachable on the network.",
                context, url,
            )
        except aiohttp.ClientError as err:
            _LOGGER.error(
                "HTTP client error [%s] → %s: %s",
                context, url, err,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception(
                "Unexpected error [%s] → %s: %s",
                context, url, err,
            )

        return False
