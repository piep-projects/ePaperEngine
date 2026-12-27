"""Slow and dead calendars must not take the calendar page down (P57).

Measured 2026-12-27: two CalDAV calendars on ha-test1 took 30 s and more, the
add-on gave up after 30 s, and the whole page was missing.
"""

from __future__ import annotations

import asyncio
import importlib.util
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "custom_components" / "epaperengine"

_spec = importlib.util.spec_from_file_location("calendar_fetch", COMPONENT / "calendar_fetch.py")
calendar_fetch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(calendar_fetch)


def _number(path: pathlib.Path, name: str) -> float:
    match = re.search(rf"^{name}(?:: Final)? = (\d+)", path.read_text(encoding="utf-8"), re.M)
    assert match, f"{name} not found in {path.name}"
    return float(match[1])


class TestAskEach(unittest.TestCase):
    def _run(self, ids, ask, timeout_s: float = 5, budget_s: float = 5):
        return asyncio.run(
            calendar_fetch.ask_each(ids, ask, timeout_s=timeout_s, budget_s=budget_s)
        )

    def test_a_hanging_source_is_named_and_the_others_arrive(self) -> None:
        async def ask(entity_id: str):
            if entity_id == "hangs":
                await asyncio.Event().wait()
            return [entity_id]

        answers, failed = self._run(["a", "hangs", "b"], ask, timeout_s=0.05)
        self.assertEqual(answers, {"a": ["a"], "b": ["b"]})
        self.assertEqual(list(failed), ["hangs"])
        self.assertIn("no answer within", failed["hangs"])

    def test_an_error_keeps_its_own_text(self) -> None:
        async def ask(entity_id: str):
            raise (TimeoutError if entity_id == "t" else ValueError)("from the server")

        answers, failed = self._run(["t", "v"], ask)
        self.assertEqual(answers, {})
        self.assertEqual(
            failed, {"t": "TimeoutError: from the server", "v": "ValueError: from the server"}
        )

    def test_an_empty_calendar_is_not_a_failure(self) -> None:
        async def ask(_entity_id: str):
            return []

        self.assertEqual(self._run(["a"], ask), ({"a": []}, {}))

    def test_never_two_at_the_same_time(self) -> None:
        """The measurement behind this module: 3 s in sequence, 30 s together."""
        running = 0

        async def ask(_entity_id: str) -> int:
            nonlocal running
            running += 1
            seen = running
            await asyncio.sleep(0.001)
            running -= 1
            return seen

        self.assertEqual(self._run(["a", "b", "a"], ask)[0], {"a": 1, "b": 1})

    def test_the_budget_ends_the_round(self) -> None:
        asked: list[str] = []

        async def ask(entity_id: str):
            asked.append(entity_id)
            await asyncio.Event().wait()

        _answers, failed = self._run(["a", "b", "c"], ask, timeout_s=5, budget_s=0.05)
        self.assertEqual(asked, ["a"])
        self.assertEqual(list(failed), ["a", "b", "c"])
        self.assertIn("not asked", failed["c"])


class TestDeadlines(unittest.TestCase):
    def test_the_add_on_waits_longer_than_the_integration_can_take(self) -> None:
        """If this tips over, one hanging calendar costs the whole page again
        instead of one line on it."""
        const = COMPONENT / "const.py"
        longest = _number(const, "CALENDAR_REFRESH_BUDGET_S") + _number(
            const, "CALENDAR_QUERY_BUDGET_S"
        )
        add_on = _number(REPO_ROOT / "addon-epaperengine" / "server.py", "RENDER_DATA_TIMEOUT_S")
        self.assertGreaterEqual(add_on, longest + 15)

    def test_the_refresh_goes_one_by_one_too(self) -> None:
        """One ``update_entity`` call for all makes Home Assistant refresh them
        at the same time, whatever this integration does afterwards."""
        source = (COMPONENT / "coordinator.py").read_text(encoding="utf-8")
        self.assertIn('"update_entity", {"entity_id": entity_id}', source)
        self.assertNotIn('{"entity_id": entity_ids}', source)


if __name__ == "__main__":
    unittest.main()
