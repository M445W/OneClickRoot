"""Configuration loader for OneClickRoot."""

from __future__ import annotations

import os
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
    magisk_apk_choice: str = "auto"  # "auto" | filename in tools/
    max_workers: int = 4
    auto_reboot: bool = True
    reboot_download_timeout: int = 45
    serial_timeout: int = 15


@dataclass
class DetectionConfig:
    enable_adb: bool = True
    enable_modem_at: bool = True
    enable_download_dvif: bool = True
    enable_fastboot: bool = True
    enable_mtk_brom: bool = True
    poll_interval_sec: float = 2.0


@dataclass
class BinariesConfig:
    adb: str = ""
    fastboot: str = ""
    thor: str = ""
    odin4: str = ""
    lz4: str = ""
    mtk_python: str = ""
    mtk_script: str = ""
    redmi_magisk_apk: str = ""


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
        # Never pick Windows .exe tools on POSIX systems (avoids tools/adb.exe on Linux/macOS)
        candidates = (f"{name}.exe", name) if sys.platform == "win32" else (name,)
        for folder in search_dirs:
            for candidate in candidates:
                local = folder / candidate
                if local.is_file() and (sys.platform == "win32" or os.access(local, os.X_OK)):
                    return str(local)
        return shutil.which(name)

    def list_available_apks(self) -> list[Path]:
        """List unique *.apk files found in tools/ (deduplicated by lowercase filename)."""
        app_dir = get_app_dir()
        search_dirs = [self.tools_dir, app_dir / "tools"]
        seen: set[str] = set()
        found: list[Path] = []
        for folder in search_dirs:
            if not folder.exists() or not folder.is_dir():
                continue
            for p in sorted(folder.iterdir(), key=lambda x: x.name.lower()):
                if not (p.is_file() and p.suffix.lower() == ".apk"):
                    continue
                key = p.name.lower()
                if key not in seen:
                    seen.add(key)
                    found.append(p)
        return sorted(found, key=lambda x: x.name.lower())

    def resolve_apk(self, filename: str = "", *, brand: str = "SAMSUNG") -> str | None:
        """Find Magisk/Kitsune APK respecting explicit choice and brand-aware defaults."""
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
        if sys.platform != "win32":
            search_dirs.extend(
                [
                    Path(sys.prefix) / "share" / "oneclickroot" / "tools",
                    Path("/usr/share/oneclickroot/tools"),
                ]
            )

        def _find_exact(target_name: str) -> str | None:
            for folder in search_dirs:
                candidate = folder / target_name
                if candidate.exists() and candidate.is_file():
                    return str(candidate)
            return None

        # 1. Explicit filename argument or user dropdown override
        chosen = filename.strip()
        if chosen and chosen.lower() != "auto":
            hit = _find_exact(chosen)
            if hit:
                return hit
        elif (self.flashing.magisk_apk_choice or "").strip().lower() not in ("", "auto"):
            hit = _find_exact(self.flashing.magisk_apk_choice.strip())
            if hit:
                return hit

        # 2. Brand-aware automatic selection
        brand_u = (brand or "SAMSUNG").strip().upper()
        if brand_u == "XIAOMI_MTK":
            if self.binaries.redmi_magisk_apk:
                hit = _find_exact(self.binaries.redmi_magisk_apk)
                if hit:
                    return hit
            for folder in search_dirs:
                if not folder.exists() or not folder.is_dir():
                    continue
                apks = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".apk")
                if not apks:
                    continue
                for p in apks:
                    low = p.name.lower()
                    if "magisk" in low and "kitsune" not in low:
                        return str(p)
                for p in apks:
                    if "magisk" in p.name.lower():
                        return str(p)
                return str(apks[0])
            return None

        # Samsung default: preserve exact existing priority (*kitsune* -> *magisk* -> first *.apk)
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

    def resolve_mtkclient(self) -> tuple[str | None, str | None]:
        """Locate mtkclient (python_executable, mtk_py_script) from config, tools/, or sibling repo."""
        if self.binaries.mtk_python and self.binaries.mtk_script:
            py_p = Path(self.binaries.mtk_python)
            sc_p = Path(self.binaries.mtk_script)
            if not py_p.is_absolute():
                py_p = (self.root_dir / py_p).resolve()
            if not sc_p.is_absolute():
                sc_p = (self.root_dir / sc_p).resolve()
            if py_p.is_file() and sc_p.is_file():
                return str(py_p), str(sc_p)

        app_dir = get_app_dir()
        candidates = [
            self.tools_dir / "mtkclient",
            app_dir / "tools" / "mtkclient",
            self.root_dir.parent / "Xiaomi-Root" / "mtkclient",
        ]
        venv_rel = Path(".venv/Scripts/python.exe") if sys.platform == "win32" else Path(".venv/bin/python")
        for base in candidates:
            script = base / "mtk.py"
            if not script.is_file():
                continue
            venv_py = base / venv_rel
            py_exe = str(venv_py) if venv_py.is_file() else sys.executable
            return py_exe, str(script)
        return None, None

    def resolve_driver_installers(self) -> dict[str, Path | None]:
        """Find UsbDk MSI, MTK USB EXE, and Samsung USB EXE installers inside tools/."""
        app_dir = get_app_dir()
        usbdk_msi: Path | None = None
        mtk_usb_exe: Path | None = None
        samsung_usb_exe: Path | None = None
        for folder in (self.tools_dir, app_dir / "tools"):
            if not folder.exists() or not folder.is_dir():
                continue
            for p in sorted(folder.iterdir(), key=lambda x: x.name.lower()):
                if not p.is_file():
                    continue
                low = p.name.lower()
                if usbdk_msi is None and "usbdk" in low and low.endswith(".msi"):
                    usbdk_msi = p
                if mtk_usb_exe is None and "mtk" in low and "usb" in low and low.endswith(".exe"):
                    mtk_usb_exe = p
                if samsung_usb_exe is None and "samsung" in low and ("usb" in low or "driver" in low) and low.endswith(".exe"):
                    samsung_usb_exe = p
        return {
            "usbdk_msi": usbdk_msi,
            "mtk_usb_exe": mtk_usb_exe,
            "samsung_usb_exe": samsung_usb_exe,
        }


def _xdg_config_dir() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return (base / "oneclickroot").resolve()


def _resolve_config_path(config_path: str | Path) -> Path:
    req = Path(config_path)
    if req.is_absolute():
        return req.resolve()
    if getattr(sys, "frozen", False) and str(config_path) == "config.yaml":
        return (get_app_dir() / req).resolve()
    if req.exists():
        return req.resolve()
    candidate = (get_app_dir() / req).resolve()
    if candidate.exists():
        return candidate
    if sys.platform != "win32" and str(config_path) == "config.yaml":
        for sys_cfg in (
            _xdg_config_dir() / "config.yaml",
            Path("/etc/oneclickroot/config.yaml"),
            Path("/usr/share/oneclickroot/config.yaml"),
        ):
            if sys_cfg.exists():
                return sys_cfg.resolve()
    return req.resolve()


def _user_data_dir() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    return (base / "oneclickroot").resolve()


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    path = _resolve_config_path(config_path)
    root_dir = path.parent
    raw: dict[str, Any] = {}
    if path.exists():
        with path.open("r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}

    flashing_raw = raw.get("flashing", {})
    detection_raw = raw.get("detection", {})
    binaries_raw = raw.get("binaries", {})

    # Keep writable data under ~/.local/share/oneclickroot for system/XDG/pip installs on Linux
    data_base = root_dir
    if sys.platform != "win32":
        sys_roots = (Path("/etc").resolve(), Path("/usr").resolve(), _xdg_config_dir())
        is_sys_or_xdg = any(root_dir == r or r in root_dir.parents for r in sys_roots)
        if not path.exists() or is_sys_or_xdg or not os.access(root_dir, os.W_OK):
            data_base = _user_data_dir()
            data_base.mkdir(parents=True, exist_ok=True)

    cfg = AppConfig(
        root_dir=root_dir,
        backend=str(raw.get("backend", "loke_serial")),
        allowed_models=[m.upper() for m in raw.get("allowed_models", ["SM-A045F", "SM-A045M"])],
        firmware_dir=(data_base / raw.get("firmware_dir", "firmware")).resolve(),
        tools_dir=(data_base / raw.get("tools_dir", "tools")).resolve(),
        logs_dir=(data_base / raw.get("logs_dir", "logs")).resolve(),
        flashing=FlashingConfig(
            require_home_csc=bool(flashing_raw.get("require_home_csc", True)),
            strict_bit_match=bool(flashing_raw.get("strict_bit_match", True)),
            allow_higher_bit=bool(flashing_raw.get("allow_higher_bit", False)),
            quick_root_only=bool(flashing_raw.get("quick_root_only", False)),
            ap_mode=str(flashing_raw.get("ap_mode", "root")).strip().lower(),
            csc_mode=str(flashing_raw.get("csc_mode", "home_csc")).strip().lower(),
            custom_ap_path=str(flashing_raw.get("custom_ap_path", "")),
            custom_csc_path=str(flashing_raw.get("custom_csc_path", "")),
            magisk_apk_choice=str(flashing_raw.get("magisk_apk_choice", "auto")).strip() or "auto",
            max_workers=int(flashing_raw.get("max_workers", 4)),
            auto_reboot=bool(flashing_raw.get("auto_reboot", True)),
            reboot_download_timeout=int(flashing_raw.get("reboot_download_timeout", 45)),
            serial_timeout=int(flashing_raw.get("serial_timeout", 10)),
        ),
        detection=DetectionConfig(
            enable_adb=bool(detection_raw.get("enable_adb", True)),
            enable_modem_at=bool(detection_raw.get("enable_modem_at", True)),
            enable_download_dvif=bool(detection_raw.get("enable_download_dvif", True)),
            enable_fastboot=bool(detection_raw.get("enable_fastboot", True)),
            enable_mtk_brom=bool(detection_raw.get("enable_mtk_brom", True)),
            poll_interval_sec=float(detection_raw.get("poll_interval_sec", 2.0)),
        ),
        binaries=BinariesConfig(
            adb=str(binaries_raw.get("adb", "")),
            fastboot=str(binaries_raw.get("fastboot", "")),
            thor=str(binaries_raw.get("thor", "")),
            odin4=str(binaries_raw.get("odin4", "")),
            lz4=str(binaries_raw.get("lz4", "")),
            mtk_python=str(binaries_raw.get("mtk_python", "")),
            mtk_script=str(binaries_raw.get("mtk_script", "")),
            redmi_magisk_apk=str(binaries_raw.get("redmi_magisk_apk", "")),
        ),
    )
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    cfg.tools_dir.mkdir(parents=True, exist_ok=True)
    return cfg
