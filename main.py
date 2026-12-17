"""OneClickRoot CLI - Mass-Root Automation for Samsung Galaxy A04 (Auto-BIT + HOME_CSC)."""

from __future__ import annotations

import sys

from src.cli import (
    _build_simulated_devices,
    build_parser,
    cmd_check_firmware,
    cmd_flash,
    cmd_interactive,
    cmd_scan,
    cmd_watch,
    console,
    main,
)

__all__ = [
    "_build_simulated_devices",
    "build_parser",
    "cmd_check_firmware",
    "cmd_flash",
    "cmd_interactive",
    "cmd_scan",
    "cmd_watch",
    "console",
    "main",
]

if __name__ == "__main__":
    sys.exit(main())
