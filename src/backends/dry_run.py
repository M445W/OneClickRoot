"""Dry-run simulator backend for safe testing without real devices."""

from __future__ import annotations

import time

from ..models import DeviceInfo, FirmwareSet
from .base import FlashBackend, ProgressCallback


class DryRunBackend(FlashBackend):
    name = "dry_run"

    def flash(
        self,
        device: DeviceInfo,
        firmware: FirmwareSet,
        on_progress: ProgressCallback,
    ) -> None:
        files = firmware.active_files()
        total = max(len(files), 1)
        on_progress(5.0, f"[DRY-RUN] Handshake {device.display_port}")
        time.sleep(0.25)

        for idx, (slot, path) in enumerate(files, start=1):
            pct = 10.0 + (idx / total) * 80.0
            on_progress(pct, f"[DRY-RUN] Flashing {slot}: {path.name}")
            time.sleep(0.3)

        on_progress(100.0, "[DRY-RUN] Completed (auto-reboot simulated)")
