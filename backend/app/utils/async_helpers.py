"""
Utility for running Playwright (or any subprocess-launching async code)
safely on Windows, regardless of what event loop policy the main
application (uvicorn) happens to be using.

Why this exists:
Playwright's chromium.launch() needs to spawn a subprocess. On Windows,
only the ProactorEventLoop supports launching subprocesses; the
SelectorEventLoop raises NotImplementedError. Which loop uvicorn's main
thread ends up using can depend on import order, --reload, or other
libraries calling asyncio.get_event_loop() early -- a fragile race that
is easy to accidentally reintroduce.

Running the coroutine in a dedicated worker thread with its own,
explicitly-created Proactor loop sidesteps that race permanently: it no
longer matters what loop policy the main app is using.
"""

import asyncio
import sys
import concurrent.futures
from typing import Coroutine, TypeVar

T = TypeVar("T")


def _run_in_new_proactor_loop(coro_factory):
    """Runs inside a fresh thread. Creates its own Proactor loop and runs the coroutine to completion."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        # coro_factory is a zero-arg callable that returns a fresh coroutine.
        # Coroutines can only be awaited once, and must be created on the
        # thread that will run them, so we pass a factory rather than an
        # already-created coroutine object.
        return loop.run_until_complete(coro_factory())
    finally:
        loop.close()


async def run_playwright_safely(coro_factory) -> T:
    """
    Await this from an async FastAPI route/background task.

    Usage:
        result = await run_playwright_safely(
            lambda: scraper.scrape(routes=routes, airlines=airlines, dates=dates)
        )

    `coro_factory` must be a zero-argument callable returning a coroutine
    (e.g. a lambda), NOT the coroutine object itself -- the coroutine has
    to be created inside the worker thread.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_run_in_new_proactor_loop, coro_factory)
        return await asyncio.wrap_future(future)