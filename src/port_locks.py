"""Per-COM-port reentrant lock registry to prevent scanner/flasher port contention on Windows."""

from __future__ import annotations

import subprocess
import threading

_REGISTRY_LOCK = threading.Lock()
_PORT_LOCKS: dict[str, threading.RLock] = {}
_ACTIVE_FLASH_PORTS: set[str] = set()


def get_port_lock(com_port: str) -> threading.RLock:
    key = com_port.strip().upper()
    with _REGISTRY_LOCK:
        lock = _PORT_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PORT_LOCKS[key] = lock
        return lock


def mark_port_flashing(com_port: str, active: bool) -> None:
    key = com_port.strip().upper()
    with _REGISTRY_LOCK:
        if active:
            _ACTIVE_FLASH_PORTS.add(key)
        else:
            _ACTIVE_FLASH_PORTS.discard(key)


def is_port_flashing(com_port: str) -> bool:
    key = com_port.strip().upper()
    with _REGISTRY_LOCK:
        return key in _ACTIVE_FLASH_PORTS


def detect_conflicting_flasher_apps() -> list[str]:
    """Detect running external Samsung flash tools (like Odin3) that may lock COM ports."""
    try:
        proc = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        found: set[str] = set()
        for line in proc.stdout.splitlines():
            low = line.lower()
            if "odin3" in low or "samfw" in low or "kies" in low or "smartswitch" in low:
                name = line.split(",")[0].strip('"')
                if name:
                    found.add(name)
        return sorted(found)
    except Exception:  # noqa: BLE001
        return []
