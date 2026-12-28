"""The calendar picture at a fixed address, without a login [P64].

For a phone shortcut that fetches the picture and shows nothing else. Such a
caller has no Home Assistant session, so the address itself is the key: it
carries a random token, and whoever knows it sees the household's calendar.

Hence three rules: there is **no address until an administrator creates one**,
creating a new one makes the old one useless, and a wrong token answers exactly
like an address that does not exist.
"""

from __future__ import annotations

import hmac
import logging
import secrets
from pathlib import Path

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .addon import AddonError
from .const import DOMAIN, PICTURE_LINK_URL

_LOGGER = logging.getLogger(__name__)

# What the address may end in. Both are written by the add-on next to each other;
# the turned one fills a phone that is held upright.
UPRIGHT = "calendar.png"
TURNED = "calendar-turned.png"


def new_token() -> str:
    """256 random bits, safe in an address."""
    return secrets.token_urlsafe(32)


def matches(given: str, expected: str | None) -> bool:
    """Compare in constant time; without a stored token nothing matches."""
    if not expected:
        return False
    return hmac.compare_digest(given.encode(), str(expected).encode())


def addresses(hass: HomeAssistant, token: str | None) -> dict[str, str | None]:
    """The full address from outside and from inside, as far as HA knows them."""
    if not token:
        return {"path": None, "external": None, "internal": None}
    # Without the file name: the panel appends the one that is wanted.
    path = PICTURE_LINK_URL.format(token=token, name="")
    found: dict[str, str | None] = {"path": path}
    for key, only in (
        ("external", {"allow_internal": False}),
        ("internal", {"allow_external": False, "allow_cloud": False}),
    ):
        try:
            found[key] = get_url(hass, **only) + path
        except NoURLAvailableError:
            found[key] = None
    return found


class CalendarPictureView(HomeAssistantView):
    """Serves the picture to whoever knows the token."""

    url = PICTURE_LINK_URL
    name = f"api:{DOMAIN}:calendar_picture"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    async def get(self, request: web.Request, token: str, name: str) -> web.Response:
        coordinator = next(iter((self._hass.data.get(DOMAIN) or {}).values()), None)
        if coordinator is None or not matches(token, coordinator.picture_token):
            raise web.HTTPNotFound
        if name not in (UPRIGHT, TURNED):
            raise web.HTTPNotFound
        path: Path = coordinator.picture_file.with_name(name)
        try:
            body = await self._hass.async_add_executor_job(path.read_bytes)
        except OSError:
            # Nothing drawn yet: the one time the caller has to wait.
            try:
                await coordinator.async_calendar_picture(draw=True)
                body = await self._hass.async_add_executor_job(path.read_bytes)
            except (AddonError, OSError) as err:
                _LOGGER.warning("No calendar picture to hand out: %s", err)
                raise web.HTTPServiceUnavailable from err
        return web.Response(
            body=body, content_type="image/png", headers={"Cache-Control": "no-store"}
        )
