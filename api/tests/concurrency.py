"""Making two requests meet in the middle — for a test that shows a check and its write are
not split by another request."""

import asyncio
from contextlib import suppress


class Meeting:
    """``await arrive()`` returns once ``count`` callers have arrived — or after
    ``patience`` seconds, so a request the code under test makes wait (a row lock) does not
    hang the test: the one waiting goes on alone."""

    def __init__(self, count: int, patience: float = 1.0) -> None:
        self.count, self.patience = count, patience
        self.arrived = 0
        self.everyone = asyncio.Event()

    async def arrive(self) -> None:
        self.arrived += 1
        if self.arrived >= self.count:
            self.everyone.set()
        with suppress(TimeoutError):
            await asyncio.wait_for(self.everyone.wait(), self.patience)
