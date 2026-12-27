"""Ask the calendars one after the other, none of them for ever (P57).

**One at a time is the point, not a leftover.** Measured on ha-test1 on
2026-12-27, two calendars of one CalDAV account, three rounds: 3 s for both in
sequence, 30 to 33 s when asked at the same time. The network there has an IPv6
address and no working IPv6 route out, so every **new** connection to the server
hangs before it falls back to IPv4 — and asking two at once opens a second one.
In sequence one connection serves them all, and the stall is paid once.

No Home Assistant in here, therefore testable (``tests/test_calendar_fetch.py``):
the coordinator passes in *how* one source is asked.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Any


async def ask_each(
    entity_ids: Iterable[str],
    ask: Callable[[str], Awaitable[Any]],
    *,
    timeout_s: float,
    budget_s: float,
) -> tuple[dict[str, Any], dict[str, str]]:
    """``({entity_id: answer}, {entity_id: "why it failed"})``.

    ``timeout_s`` is what one calendar may take, ``budget_s`` what all of them
    may take together. Every failure is caught on its own: a calendar that is
    dead, or that never answers, becomes a named line on the wall and not a
    missing page.
    """
    answers: dict[str, Any] = {}
    failed: dict[str, str] = {}
    end = time.monotonic() + budget_s
    # A source listed twice is asked once; the answer is keyed by entity anyway.
    for entity_id in dict.fromkeys(entity_ids):
        limit = min(timeout_s, end - time.monotonic())
        if limit <= 0:
            failed[entity_id] = "not asked, the calendars before it took too long"
            continue
        deadline = asyncio.timeout(limit)
        try:
            async with deadline:
                answers[entity_id] = await ask(entity_id)
        except Exception as err:  # noqa: BLE001 - one dead source must not stop the wall
            failed[entity_id] = (
                f"no answer within {limit:.0f} s"
                if deadline.expired()
                else f"{type(err).__name__}: {err}"
            )
    return answers, failed
