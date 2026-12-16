"""Thor CLI backend wrapper (for Linux / Windows builds of Samsung-Loki Thor)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ..models import DeviceInfo, FirmwareSet
from .base import FlashBackend, FlashError, ProgressCallback


class ThorCliBackend(FlashBackend):
    name = "thor_cli"

    def flash(
        self,
        device: DeviceInfo,
        firmware: FirmwareSet,
        on_progress: ProgressCallback,
    ) -> None:
        thor_bin = self.config.resolve_binary("thor")
        if not thor_bin:
            raise FlashError(
                "Thor binary not found. Place thor.exe in tools/ or switch backend to 'loke_serial' in config.yaml."
            )

        # Safety: verify folder contains no wipe CSC_ files before passing directory to Thor
        wipe_files = [
            p.name for p in Path(firmware.folder).iterdir()
            if p.is_file() and p.name.upper().startswith("CSC_")
        ]
        if wipe_files and firmware.active_csc_slot == "HOME_CSC" and self.config.flashing.require_home_csc:
            raise FlashError(
                f"Thor flashTar scans entire directory; remove wipe CSC file(s) first: {', '.join(wipe_files)}"
            )

        script = "\n".join(
            [
                "connect",
                "begin odin",
                f"flashTar {firmware.folder}",
                "end",
                "disconnect",
                "exit",
            ]
        ) + "\n"

        on_progress(10.0, f"Launching Thor CLI for {device.display_port}")
        proc = subprocess.Popen(
            [thor_bin],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        assert proc.stdin is not None and proc.stdout is not None
        out, _ = proc.communicate(script, timeout=600)
        if proc.returncode != 0 or "error" in out.lower():
            raise FlashError(f"Thor CLI failed (rc={proc.returncode}): {out[-400:]}")
        on_progress(100.0, "Thor flash completed")
