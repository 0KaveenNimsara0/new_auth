"""Psycopg async connections need a selector loop on Windows."""

import asyncio
from collections.abc import Callable


def loop_factory() -> asyncio.AbstractEventLoop:
    return asyncio.SelectorEventLoop()


def uvicorn_loop_factory(use_subprocess: bool = False) -> Callable[[], asyncio.AbstractEventLoop]:
    return loop_factory
