"""Loads a Lambda of backend/ for tests: its handler and the modules beside it, read and patched as one object."""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"


class Lambda:
    """`lambda_.name` finds the name in the handler or in any module beside it. Setting a name (monkeypatch.setattr)
    sets it in every one of those modules that has it, so a patched helper is patched wherever it is used."""

    __slots__ = ("_modules",)  # no __dict__, so monkeypatch restores the value it read through __getattr__

    def __init__(self, folder: str):
        parts = sorted(path.stem for path in (BACKEND / folder).glob("*.py") if path.stem != "handler")
        for path in (BACKEND, BACKEND / folder):
            if str(path) not in sys.path:
                sys.path.insert(0, str(path))
        for part in parts:  # the settings are read from the environment at import: each load reads them again
            sys.modules.pop(part, None)
        spec = importlib.util.spec_from_file_location(f"{folder}_handler", BACKEND / folder / "handler.py")
        handler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(handler)
        object.__setattr__(self, "_modules", [handler, *(importlib.import_module(part) for part in parts)])

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        for module in self._modules:
            if hasattr(module, name):
                return getattr(module, name)
        raise AttributeError(name)

    def __setattr__(self, name: str, value) -> None:
        having = [module for module in self._modules if hasattr(module, name)]
        if not having:
            raise AttributeError(name)
        for module in having:
            setattr(module, name, value)


def load_api() -> Lambda:
    return Lambda("api")


def load_ingest() -> Lambda:
    return Lambda("ingest")
