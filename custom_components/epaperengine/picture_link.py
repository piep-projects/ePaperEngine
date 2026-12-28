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
import json
import logging
import secrets
from base64 import b64encode
from email.utils import formatdate
from pathlib import Path

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .addon import AddonError
from .const import (
    CALVIEW_CUSTOM_NAME,
    CALVIEW_FILENAME,
    DOMAIN,
    I18N_BASE_LANG,
    I18N_DIRNAME,
    PANEL_TITLE,
    PICTURE_LINK_URL,
)

_LOGGER = logging.getLogger(__name__)

# What the address may end in. Both are written by the add-on next to each other;
# the turned one fills a phone that is held upright.
UPRIGHT = "calendar.png"
TURNED = "calendar-turned.png"
# The picture in a small page with a turn button [P65], for the web view of a
# phone shortcut. That one closes with an X of its own but never rotates.
PAGE = "calendar.html"

# Nothing here may end up in a cache, a search engine or a referrer: the address
# is the secret.
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex",
}


def page(language: str, picture: bytes, drawn: float) -> str:
    """The page around the picture, with **everything it needs inside** [P65].

    A phone shortcut may hand the web view only the text of this page, without
    its address. Then no script, catalog or picture could be loaded from beside
    it, and the first build stayed blank without a word. The picture is a plain
    ``<img>`` so that it shows even where scripts do not run. Blocking: reads files.
    """
    here = Path(__file__).parent
    texts: dict[str, str] = {}
    for lang in (I18N_BASE_LANG, language.split("-")[0]):
        try:
            catalog = json.loads(
                (here / I18N_DIRNAME / f"{lang}.json").read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            continue
        texts.update({k: v for k, v in catalog.items() if k.startswith("calview.")})
    options = json.dumps(
        {"language": language, "texts": texts, "at": int(drawn * 1000)}
    ).replace("<", "\\u003c")
    script = (here / "panel" / CALVIEW_FILENAME).read_text(encoding="utf-8")
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover">
<title>{PANEL_TITLE}</title>
<style>html, body {{ margin: 0; height: 100%; background: #1c1c1c; }} #plain {{ width: 100%; }}</style>
</head>
<body>
<img id="plain" alt="" src="data:image/png;base64,{b64encode(picture).decode()}">
<script type="module">
{script}
const view = document.createElement("{CALVIEW_CUSTOM_NAME}");
document.body.append(view);
view.alone = {{ ...{options}, picture: document.querySelector("#plain").src }};
</script>
</body>
</html>
"""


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

    @staticmethod
    def _read(path: Path) -> tuple[bytes, float]:
        return path.read_bytes(), path.stat().st_mtime

    async def get(self, request: web.Request, token: str, name: str) -> web.Response:
        coordinator = next(iter((self._hass.data.get(DOMAIN) or {}).values()), None)
        if coordinator is None or not matches(token, coordinator.picture_token):
            raise web.HTTPNotFound
        if name not in (PAGE, UPRIGHT, TURNED):
            raise web.HTTPNotFound
        path: Path = coordinator.picture_file.with_name(UPRIGHT if name == PAGE else name)
        try:
            body, drawn = await self._hass.async_add_executor_job(self._read, path)
        except OSError:
            # Nothing drawn yet: the one time the caller has to wait.
            try:
                await coordinator.async_calendar_picture(draw=True)
                body, drawn = await self._hass.async_add_executor_job(self._read, path)
            except (AddonError, OSError) as err:
                _LOGGER.warning("No calendar picture to hand out: %s", err)
                raise web.HTTPServiceUnavailable from err
        if name == PAGE:
            text = await self._hass.async_add_executor_job(
                page, self._hass.config.language, body, drawn
            )
            return web.Response(text=text, content_type="text/html", headers=HEADERS)
        return web.Response(
            body=body,
            content_type="image/png",
            headers={**HEADERS, "Last-Modified": formatdate(drawn, usegmt=True)},
        )
