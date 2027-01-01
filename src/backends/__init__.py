"""Backend factory for OneClickRoot."""

from __future__ import annotations

from ..config import AppConfig
from .base import FlashBackend
from .dry_run import DryRunBackend
from .loke_serial import LokeSerialBackend
from .mtk_earth_cli import MtkEarthBackend
from .odin4_cli import Odin4CliBackend
from .thor_cli import ThorCliBackend

BACKENDS: dict[str, type[FlashBackend]] = {
    "loke_serial": LokeSerialBackend,
    "mtk_earth_cli": MtkEarthBackend,
    "thor_cli": ThorCliBackend,
    "odin4_cli": Odin4CliBackend,
    "dry_run": DryRunBackend,
}


def create_backend(config: AppConfig, override: str | None = None) -> FlashBackend:
    name = (override or config.backend).strip().lower()
    cls = BACKENDS.get(name)
    if cls is None:
        raise ValueError(f"Unknown backend {name!r}. Valid: {', '.join(sorted(BACKENDS))}")
    return cls(config)
