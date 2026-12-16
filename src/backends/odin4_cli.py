"""Official Samsung Odin4 CLI backend (Linux native or WSL2 with usbipd-win)."""

from __future__ import annotations

import re
import subprocess

from ..models import DeviceInfo, FirmwareSet
from .base import FlashBackend, FlashError, ProgressCallback

_PCT_RE = re.compile(r"(\d{1,3})%")


class Odin4CliBackend(FlashBackend):
    name = "odin4_cli"

    def flash(
        self,
        device: DeviceInfo,
        firmware: FirmwareSet,
        on_progress: ProgressCallback,
    ) -> None:
        odin4_bin = self.config.resolve_binary("odin4")
        if not odin4_bin:
            raise FlashError("odin4 binary not found in tools/ or PATH (requires Linux/WSL2).")

        cmd: list[str] = [odin4_bin]
        if firmware.bl_path:
            cmd += ["-b", str(firmware.bl_path)]
        if firmware.ap_path:
            cmd += ["-a", str(firmware.ap_path)]
        if firmware.cp_path:
            cmd += ["-c", str(firmware.cp_path)]
        csc_path = firmware.selected_csc_path
        if csc_path:
            cmd += ["-s", str(csc_path)]
        if device.com_port and device.com_port.startswith("/dev/"):
            cmd += ["-d", device.com_port]

        on_progress(5.0, f"Starting odin4 ({firmware.model} BIT_{firmware.bit_char})")
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        assert proc.stdout is not None
        tail: list[str] = []
        for line in proc.stdout:
            text = line.strip()
            if not text:
                continue
            tail.append(text)
            if len(tail) > 20:
                tail.pop(0)
            m = _PCT_RE.search(text)
            if m:
                pct = min(float(m.group(1)), 99.0)
                on_progress(pct, text[:60])

        rc = proc.wait(timeout=900)
        if rc != 0:
            raise FlashError(f"odin4 failed (rc={rc}): {' | '.join(tail[-5:])}")
        on_progress(100.0, "odin4 flash completed")
