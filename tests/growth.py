"""Checks that work on long text is fast, also on a slow or busy computer."""

from __future__ import annotations

import time
import unittest
from collections.abc import Callable


def assert_fast(test: unittest.TestCase, work: Callable[[int], object], size: int) -> None:
    """Fail when work(size) is slow because of the code, not because of the computer.

    Four times the text should take about four times as long. If each part were compared with every other, it would be 16.
    """

    def seconds(count: int) -> float:
        started = time.process_time()
        work(count)
        return time.process_time() - started

    many = seconds(size)
    if many < 1.5:
        return
    few = min(seconds(size // 4) for _ in range(3))
    many = min(many, seconds(size))
    test.assertLess(many / max(few, 0.001), 10, f"{many:.2f} s for {size}, {few:.2f} s for a quarter of it")
