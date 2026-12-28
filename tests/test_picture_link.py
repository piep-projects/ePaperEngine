"""The calendar picture without a login [P64]: the token is all that protects it."""

from __future__ import annotations

import ast
import hmac
import pathlib
import secrets
import unittest

COMPONENT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "epaperengine"
SOURCE = (COMPONENT / "picture_link.py").read_text(encoding="utf-8")


def _functions(*names: str) -> dict:
    """The pure functions, lifted out so that Home Assistant is not needed."""
    tree = ast.parse(SOURCE)
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    scope = {"hmac": hmac, "secrets": secrets}
    exec(compile(ast.fix_missing_locations(_future(tree)), "picture_link", "exec"), scope)
    return scope


def _future(tree: ast.Module) -> ast.Module:
    tree.body.insert(0, ast.parse("from __future__ import annotations").body[0])
    return tree


class TestToken(unittest.TestCase):
    def setUp(self) -> None:
        scope = _functions("new_token", "matches")
        self.new_token, self.matches = scope["new_token"], scope["matches"]

    def test_only_the_right_token_opens(self) -> None:
        token = self.new_token()
        self.assertTrue(self.matches(token, token))
        self.assertFalse(self.matches(token[:-1], token))
        self.assertFalse(self.matches("ü", token))

    def test_nothing_opens_while_there_is_no_address(self) -> None:
        for given in ("", "None", self.new_token()):
            self.assertFalse(self.matches(given, None))
            self.assertFalse(self.matches(given, ""))

    def test_tokens_are_long_and_differ(self) -> None:
        self.assertGreaterEqual(len(self.new_token()), 43)
        self.assertNotEqual(self.new_token(), self.new_token())


class TestTheDoor(unittest.TestCase):
    def test_the_page_is_behind_the_token_too(self) -> None:
        body = SOURCE[SOURCE.index("async def get(") :]
        self.assertLess(body.index("matches(token"), body.index("PAGE"))
        panel = (COMPONENT / "panel" / "epaperengine-panel.js").read_text(encoding="utf-8")
        for source in (SOURCE, panel):
            self.assertIn('"calendar.html"', source)

    def test_the_page_needs_nothing_from_beside_it(self) -> None:
        """A shortcut may pass on the text without the address [P65]: a blank
        page, and no message. So script and picture have to be inside."""
        body = SOURCE[SOURCE.index("def page(") : SOURCE.index("def new_token")]
        self.assertNotIn("STATIC_URL", body)
        self.assertNotIn("import \"", body)
        self.assertIn("data:image/png;base64,", body)
        script = (COMPONENT / "panel" / "epaperengine-calendar.js").read_text(encoding="utf-8")
        for closing in ("</script", "<!--", "\nimport ", "\nexport "):
            self.assertNotIn(closing, script, "would break the page it is pasted into")

    def test_nothing_is_cached_or_passed_on(self) -> None:
        for header in ('"no-store"', '"no-referrer"', '"noindex"'):
            self.assertIn(header, SOURCE)

    def test_all_three_places_name_the_same_two_files(self) -> None:
        panel = (COMPONENT / "panel" / "epaperengine-panel.js").read_text(encoding="utf-8")
        server = (COMPONENT.parents[1] / "addon-epaperengine" / "server.py").read_text(
            encoding="utf-8"
        )
        for name in ('"calendar.png"', '"calendar-turned.png"'):
            for source in (SOURCE, panel, server):
                self.assertIn(name, source)

    def test_the_token_is_checked_before_anything_is_read(self) -> None:
        body = SOURCE[SOURCE.index("async def get(") :]
        self.assertLess(body.index("matches(token"), body.index("self._read"))
        self.assertIn("HTTPNotFound", body[: body.index("self._read")])

    def test_the_token_is_not_part_of_what_the_household_reads(self) -> None:
        """``status`` and ``config/get`` are open; the token must be in neither."""
        coordinator = (COMPONENT / "coordinator.py").read_text(encoding="utf-8")
        self.assertNotIn("picture_token", coordinator[coordinator.index("def status_document") :])
        store = (COMPONENT / "store.py").read_text(encoding="utf-8")
        self.assertNotIn("picture_token", store[: store.index("def default_state")])


if __name__ == "__main__":
    unittest.main()
