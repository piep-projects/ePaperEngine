"""``display.image_mode`` has to exist at every link of the chain.

Same idea as ``test_push_switch.py``: the key travels from the settings page
through the store and the render document into the add-on, and a name changed
in one place fails silently — the add-on would read its default and keep
dithering. Source-level, because ``server.py`` needs aiohttp and Pillow.
"""

from __future__ import annotations

import json
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "custom_components" / "epaperengine"
ADDON = REPO_ROOT / "addon-epaperengine"


class TestImageModeChain(unittest.TestCase):
    def test_the_constants_agree_between_integration_and_addon(self) -> None:
        const = (COMPONENT / "const.py").read_text("utf-8")
        imaging = (ADDON / "imaging.py").read_text("utf-8")
        for name in ("IMAGE_MODE_DITHER", "IMAGE_MODE_NATIVE"):
            theirs = re.search(rf'{name}: Final = "([^"]+)"', const)
            ours = re.search(rf'{name} = "([^"]+)"', imaging)
            assert theirs and ours, name
            self.assertEqual(theirs.group(1), ours.group(1), name)

    def test_a_fresh_installation_dithers(self) -> None:
        store = (COMPONENT / "store.py").read_text("utf-8")
        self.assertIn('"image_mode": DEFAULT_IMAGE_MODE', store)
        self.assertIn("IMAGE_MODE_DITHER as DEFAULT_IMAGE_MODE", store)

    def test_the_render_document_carries_it(self) -> None:
        coordinator = (COMPONENT / "coordinator.py").read_text("utf-8")
        self.assertIn('"image_mode"', coordinator)
        self.assertIn("IMAGE_MODES", coordinator)

    def test_the_addon_reads_it_and_finishes_every_view_the_same_way(self) -> None:
        server = (ADDON / "server.py").read_text("utf-8")
        self.assertIn('.get("image_mode")', server)
        self.assertNotIn(
            "dither_spectra", server, "views must return the screenshot; finish() converts it"
        )
        # The normal path and the error page both go through finish().
        self.assertEqual(server.count("imaging.finish("), 2)

    def test_the_selector_is_on_the_settings_page(self) -> None:
        panel = (COMPONENT / "panel" / "epaperengine-panel.js").read_text("utf-8")
        self.assertIn('id="display-image-mode"', panel)
        self.assertIn("this._draft.display.image_mode", panel)

    def test_both_front_end_catalogs_name_it(self) -> None:
        keys = (
            "panel.display.image",
            "panel.display.image_mode",
            "panel.display.image_mode.dither",
            "panel.display.image_mode.native",
            "panel.display.image_mode.hint",
        )
        for language in ("en", "de"):
            catalog = json.loads(
                (COMPONENT / "frontend_i18n" / f"{language}.json").read_text("utf-8")
            )
            for key in keys:
                self.assertIn(key, catalog, f"{language}: {key}")


if __name__ == "__main__":
    unittest.main()
