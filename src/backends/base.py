"""Abstract base class for Samsung flashing backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable

from ..config import AppConfig
from ..models import DeviceInfo, FirmwareSet

ProgressCallback = Callable[[float, str], None]


class FlashError(Exception):
    """Raised when flashing fails for a device."""


class FlashBackend(ABC):
    """Common interface for all Odin/Samsung flashing backends."""

    name: str = "base"

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    @abstractmethod
    def flash(
        self,
        device: DeviceInfo,
        firmware: FirmwareSet,
        on_progress: ProgressCallback,
    ) -> None:
        """Flash firmware (BL + AP + CP + HOME_CSC) onto a device in Download Mode."""
