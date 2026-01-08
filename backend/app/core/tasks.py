"""Strong references for fire-and-forget asyncio tasks.

asyncio only keeps a weak reference to tasks, so an un-referenced background
task can be garbage-collected mid-flight. This module holds a reference until
the task completes (interim mitigation until the Phase 4 job system).
"""

import asyncio
from typing import Coroutine

_background_tasks: set[asyncio.Task] = set()


def spawn(coro: Coroutine) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task
