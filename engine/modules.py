from __future__ import annotations

import importlib
import os
import sys
import traceback
import uuid
from dataclasses import dataclass
from logging import getLogger
from uuid import UUID

from engine.config import resolve_path
from engine.handlers import (
    call_bot_event,
    register_bot_event_handlers,
    register_playerok_event_handlers,
    remove_bot_event_handlers,
    remove_playerok_event_handlers,
)

logger = getLogger("wavedesk.modules")


@dataclass
class ModuleMeta:
    prefix: str
    version: str
    name: str
    description: str
    authors: str
    links: str


@dataclass
class Module:
    uuid: UUID
    enabled: bool
    meta: ModuleMeta
    bot_event_handlers: dict
    playerok_event_handlers: dict
    _dir_name: str


loaded_modules: list[Module] = []


def get_modules() -> list[Module]:
    return loaded_modules


def set_modules(modules: list[Module]) -> None:
    global loaded_modules
    loaded_modules = modules


def get_module_by_uuid(module_uuid: UUID) -> Module | None:
    return next((m for m in loaded_modules if m.uuid == module_uuid), None)


async def _enable_module(module: Module) -> None:
    register_bot_event_handlers(module.bot_event_handlers)
    register_playerok_event_handlers(module.playerok_event_handlers)
    module.enabled = True
    for handler in module.bot_event_handlers.get("ON_MODULE_ENABLED", []):
        await call_bot_event("ON_MODULE_ENABLED", [module], handler)


async def _disable_module(module: Module) -> None:
    remove_bot_event_handlers(module.bot_event_handlers)
    remove_playerok_event_handlers(module.playerok_event_handlers)
    module.enabled = False
    for handler in module.bot_event_handlers.get("ON_MODULE_DISABLED", []):
        await call_bot_event("ON_MODULE_DISABLED", [module], handler)


async def enable_module(module_uuid: UUID) -> bool:
    module = get_module_by_uuid(module_uuid)
    if not module:
        return False
    try:
        await _enable_module(module)
        logger.info(f"Модуль {module.meta.name} включён")
        return True
    except Exception as e:
        logger.error(f"Ошибка включения модуля {module.meta.name}: {e}")
        return False


async def disable_module(module_uuid: UUID) -> bool:
    module = get_module_by_uuid(module_uuid)
    if not module:
        return False
    try:
        await _disable_module(module)
        logger.info(f"Модуль {module.meta.name} выключен")
        return True
    except Exception as e:
        logger.error(f"Ошибка выключения модуля {module.meta.name}: {e}")
        return False


async def reload_module(module_uuid: UUID) -> bool:
    module = get_module_by_uuid(module_uuid)
    if not module:
        return False
    try:
        await _disable_module(module)
        mod_full = f"modules.{module._dir_name}"
        for k in list(sys.modules.keys()):
            if k == mod_full or k.startswith(mod_full + "."):
                del sys.modules[k]
        imported = importlib.import_module(mod_full)
        module.bot_event_handlers = getattr(imported, "BOT_EVENT_HANDLERS", {})
        module.playerok_event_handlers = getattr(imported, "PLAYEROK_EVENT_HANDLERS", {})
        await _enable_module(module)
        logger.info(f"Модуль {module.meta.name} перезагружен")
        return True
    except Exception as e:
        logger.error(f"Ошибка перезагрузки модуля {module.meta.name}: {e}")
        return False


def load_modules() -> list[Module]:
    modules_dir = resolve_path("modules")
    os.makedirs(modules_dir, exist_ok=True)
    parent = os.path.dirname(modules_dir)
    if parent not in sys.path:
        sys.path.insert(0, parent)

    modules: list[Module] = []
    for name in sorted(os.listdir(modules_dir)):
        mod_path = os.path.join(modules_dir, name)
        if not os.path.isdir(mod_path) or "__init__.py" not in os.listdir(mod_path):
            continue
        try:
            mod = importlib.import_module(f"modules.{name}")
            meta = ModuleMeta(
                prefix=str(getattr(mod, "PREFIX", f"[{name}]")),
                version=str(getattr(mod, "VERSION", "1.0")),
                name=str(getattr(mod, "NAME", name)),
                description=str(getattr(mod, "DESCRIPTION", "")),
                authors=str(getattr(mod, "AUTHORS", "")),
                links=str(getattr(mod, "LINKS", "")),
            )
            modules.append(
                Module(
                    uuid=uuid.uuid4(),
                    enabled=False,
                    meta=meta,
                    bot_event_handlers=dict(getattr(mod, "BOT_EVENT_HANDLERS", {})),
                    playerok_event_handlers=dict(getattr(mod, "PLAYEROK_EVENT_HANDLERS", {})),
                    _dir_name=name,
                )
            )
        except Exception:
            logger.error(f"Ошибка загрузки модуля {name}:\n{traceback.format_exc()}")
    return modules


async def connect_modules(modules: list[Module]) -> None:
    for m in modules:
        try:
            await _enable_module(m)
        except Exception as e:
            logger.error(f"Ошибка подключения модуля {m.meta.name}: {e}")
