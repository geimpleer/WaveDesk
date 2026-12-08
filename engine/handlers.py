from __future__ import annotations

import inspect
from logging import getLogger
from typing import Callable

from playerokapi.listener.events import EventTypes

logger = getLogger("wavedesk.handlers")

_bot_event_handlers: dict[str, list[Callable]] = {
    "ON_MODULE_CONNECTED": [],
    "ON_MODULE_ENABLED": [],
    "ON_MODULE_DISABLED": [],
    "ON_INIT": [],
    "ON_PLAYEROK_BOT_INIT": [],
}

_playerok_event_handlers: dict[EventTypes, list[Callable]] = {
    ev: [] for ev in EventTypes
}


def get_bot_event_handlers() -> dict[str, list[Callable]]:
    return _bot_event_handlers


def add_bot_event_handler(event: str, handler: Callable, index: int | None = None) -> None:
    handlers = _bot_event_handlers.setdefault(event, [])
    if handler in handlers:
        return
    if index is None:
        handlers.append(handler)
    else:
        handlers.insert(index, handler)


def register_bot_event_handlers(handlers: dict[str, list[Callable]]) -> None:
    for ev, funcs in (handlers or {}).items():
        lst = _bot_event_handlers.setdefault(ev, [])
        for fn in funcs:
            if fn not in lst:
                lst.append(fn)


def remove_bot_event_handlers(handlers: dict[str, list[Callable]]) -> None:
    for ev, funcs in (handlers or {}).items():
        lst = _bot_event_handlers.get(ev, [])
        for fn in funcs:
            if fn in lst:
                lst.remove(fn)


def get_playerok_event_handlers() -> dict[EventTypes, list[Callable]]:
    return _playerok_event_handlers


def add_playerok_event_handler(event: EventTypes, handler: Callable, index: int | None = None) -> None:
    handlers = _playerok_event_handlers.setdefault(event, [])
    if handler in handlers:
        return
    if index is None:
        handlers.append(handler)
    else:
        handlers.insert(index, handler)


def register_playerok_event_handlers(handlers: dict[EventTypes, list[Callable]]) -> None:
    for ev, funcs in (handlers or {}).items():
        lst = _playerok_event_handlers.setdefault(ev, [])
        for fn in funcs:
            if fn not in lst:
                lst.append(fn)


def remove_playerok_event_handlers(handlers: dict[EventTypes, list[Callable]]) -> None:
    for ev, funcs in (handlers or {}).items():
        lst = _playerok_event_handlers.get(ev, [])
        for fn in funcs:
            if fn in lst:
                lst.remove(fn)


async def _invoke(handler: Callable, args: list) -> None:
    if inspect.iscoroutinefunction(handler):
        await handler(*args)
    else:
        res = handler(*args)
        if inspect.isawaitable(res):
            await res


async def call_bot_event(event: str, args: list | None = None, func: Callable | None = None) -> None:
    args = args or []
    targets = [func] if func else list(_bot_event_handlers.get(event, []))
    for handler in targets:
        try:
            await _invoke(handler, args)
        except Exception as e:
            logger.error(f"Ошибка обработчика события '{event}': {e}")


async def call_playerok_event(event: EventTypes, args: list | None = None) -> None:
    args = args or []
    for handler in list(_playerok_event_handlers.get(event, [])):
        try:
            await _invoke(handler, args)
        except Exception as e:
            logger.error(f"Ошибка обработчика Playerok '{event.name}': {e}")
