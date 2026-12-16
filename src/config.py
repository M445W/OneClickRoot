"""Configuration loader for OneClickRoot."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


def get_app_dir() -> Path:
    """Return directory containing the .exe (when frozen) or project root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


@dataclass
class FlashingConfig:
    require_home_csc: bool = True
    strict_bit_match: bool = True
    allow_higher_bit: bool = False
    quick_root_only: bool = False
    ap_mode: str = "root"  # "root" | "stock" | "custom"
    csc_mode: str = "home_csc"  # "home_csc" | "csc" | "custom"
    custom_ap_path: str = ""
    custom_csc_path: str = ""
    max_workers: int = 4
    auto_reboot: bool = True
    reboot_download_timeout: int = 45
    serial_timeout: int = 15


@dataclass
class DetectionConfig:
    enable_adb: bool = True
    enable_modem_at: bool = True
    enable_download_dvif: bool = True
    poll_interval_sec: float = 2.0


@dataclass
class BinariesConfig:
    adb: str = ""
    thor: str = ""
    odin4: str = ""
    lz4: str = ""


@dataclass
class AppConfig:
    root_dir: Path
    backend: str = "loke_serial"
    allowed_models: list[str] = field(default_factory=lambda: ["SM-A045F", "SM-A045M"])
    firmware_dir: Path = field(default_factory=lambda: Path("firmware"))
    tools_dir: Path = field(default_factory=lambda: Path("tools"))
    logs_dir: Path = field(default_factory=lambda: Path("logs"))
    flashing: FlashingConfig = field(default_factory=FlashingConfig)
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    binaries: BinariesConfig = field(default_factory=BinariesConfig)

    def resolve_binary(self, name: str) -> str | None:
        """Find a binary from explicit config, tools_dir, nearby platform-tools, or system PATH."""
        explicit = getattr(self.binaries, name, "")
        if explicit:
            p = Path(explicit)
            if p.exists():
                return str(p)
        search_dirs = [
            self.tools_dir,
            self.root_dir / "platform-tools",
            self.root_dir.parent / "platform-tools",
        ]
        for folder in search_dirs:
            for candidate in (f"{name}.exe", name):
                local = folder / candidate
                if local.exists():
                    return str(local)
        return shutil.which(name)

    def resolve_apk(self, filename: str = "") -> str | None:
        """Find Magisk/Kitsune APK universally from tools/ first, then nearby folders."""
        app_dir = get_app_dir()
        search_dirs = [
            self.tools_dir,
            app_dir / "tools",
            self.root_dir,
            app_dir,
            self.root_dir.parent,
            app_dir.parent,
            self.root_dir / "platform-tools",
            self.root_dir.parent / "platform-tools",
        ]
        # 1. Exact filename if specified
        if filename:
            for folder in search_dirs:
                candidate = folder / filename
                if candidate.exists() and candidate.is_file():
                    return str(candidate)

        # 2. Universal match: any *kitsune*.apk, *magisk*.apk, or *.apk in tools/
        for folder in search_dirs:
            if not folder.exists() or not folder.is_dir():
                continue
            apks = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".apk")
            if not apks:
                continue
            for p in apks:
                if "kitsune" in p.name.lower():
                    return str(p)
            for p in apks:
                if "magisk" in p.name.lower():
                    return str(p)
            return str(apks[0])
        return None


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    req = Path(config_path)
    if req.is_absolute():
        path = req.resolve()
    elif getattr(sys, "frozen", False) and str(config_path) == "config.yaml":
        path = (get_app_dir() / req).resolve()
    elif req.exists():
        path = req.resolve()
    else:
        candidate = (get_app_dir() / req).resolve()
        path = candidate if candidate.exists() else req.resolve()
    root_dir = path.parent
    raw: dict[str, Any] = {}
    if path.exists():
        with path.open("r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}

    flashing_raw = raw.get("flashing", {})
    detection_raw = raw.get("detection", {})
    binaries_raw = raw.get("binaries", {})

    cfg = AppConfig(
        root_dir=root_dir,
        backend=str(raw.get("backend", "loke_serial")),
        allowed_models=[m.upper() for m in raw.get("allowed_models", ["SM-A045F", "SM-A045M"])],
        firmware_dir=(root_dir / raw.get("firmware_dir", "firmware")).resolve(),
        tools_dir=(root_dir / raw.get("tools_dir", "tools")).resolve(),
        logs_dir=(root_dir / raw.get("logs_dir", "logs")).resolve(),
        flashing=FlashingConfig(
            require_home_csc=bool(flashing_raw.get("require_home_csc", True)),
            strict_bit_match=bool(flashing_raw.get("strict_bit_match", True)),
            allow_higher_bit=bool(flashing_raw.get("allow_higher_bit", False)),
            quick_root_only=bool(flashing_raw.get("quick_root_only", False)),
            ap_mode=str(flashing_raw.get("ap_mode", "root")).strip().lower(),
            csc_mode=str(flashing_raw.get("csc_mode", "home_csc")).strip().lower(),
            custom_ap_path=str(flashing_raw.get("custom_ap_path", "")),
            custom_csc_path=str(flashing_raw.get("custom_csc_path", "")),
            max_workers=int(flashing_raw.get("max_workers", 4)),
            auto_reboot=bool(flashing_raw.get("auto_reboot", True)),
            reboot_download_timeout=int(flashing_raw.get("reboot_download_timeout", 45)),
            serial_timeout=int(flashing_raw.get("serial_timeout", 10)),
        ),
        detection=DetectionConfig(
            enable_adb=bool(detection_raw.get("enable_adb", True)),
            enable_modem_at=bool(detection_raw.get("enable_modem_at", True)),
            enable_download_dvif=bool(detection_raw.get("enable_download_dvif", True)),
            poll_interval_sec=float(detection_raw.get("poll_interval_sec", 2.0)),
        ),
        binaries=BinariesConfig(
            adb=str(binaries_raw.get("adb", "")),
            thor=str(binaries_raw.get("thor", "")),
            odin4=str(binaries_raw.get("odin4", "")),
            lz4=str(binaries_raw.get("lz4", "")),
        ),
    )
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    cfg.tools_dir.mkdir(parents=True, exist_ok=True)
    return cfg
