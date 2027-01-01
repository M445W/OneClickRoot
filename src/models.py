"""Core data models for OneClickRoot."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class DeviceBrand(str, Enum):
    SAMSUNG = "SAMSUNG"
    XIAOMI_MTK = "XIAOMI_MTK"


class DeviceMode(str, Enum):
    ADB_NORMAL = "ADB_NORMAL"
    ADB_UNAUTHORIZED = "ADB_UNAUTHORIZED"
    MODEM_NORMAL = "MODEM_NORMAL"
    DOWNLOAD_MODE = "DOWNLOAD_MODE"
    FASTBOOT_MODE = "FASTBOOT_MODE"
    MTK_BROM_PRELOADER = "MTK_BROM_PRELOADER"
    UNKNOWN = "UNKNOWN"


class BootloaderStatus(str, Enum):
    UNLOCKED = "UNLOCKED"
    LOCKED = "LOCKED"
    UNKNOWN = "UNKNOWN"


class RootStatus(str, Enum):
    ROOTED = "ROOTED"
    NOT_ROOTED = "NOT_ROOTED"
    UNKNOWN = "UNKNOWN"


class MagiskAppStatus(str, Enum):
    INSTALLED = "INSTALLED"
    NOT_INSTALLED = "NOT_INSTALLED"
    UNKNOWN = "UNKNOWN"


class JobStatus(str, Enum):
    DETECTED = "DETECTED"
    REBOOTING_DL = "REBOOTING_DL"
    MATCHING_FW = "MATCHING_FW"
    FLASHING = "FLASHING"
    DONE = "DONE"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_JOB_STATUSES = (
    JobStatus.DONE,
    JobStatus.FAILED,
    JobStatus.SKIPPED,
    JobStatus.CANCELLED,
)


@dataclass
class DeviceInfo:
    """Represents a detected Samsung device across ADB, Modem AT, or Download Mode."""

    device_id: str  # Unique key: ADB serial or COM port (e.g. "COM5")
    mode: DeviceMode
    model: str = ""
    bootloader: str = ""
    bit_char: str = ""
    bit_num: int = -1
    csc: str = ""
    com_port: Optional[str] = None
    adb_serial: Optional[str] = None
    serial_number: str = ""
    bootloader_status: BootloaderStatus = BootloaderStatus.UNKNOWN
    bootloader_detail: str = ""
    root_status: RootStatus = RootStatus.UNKNOWN
    root_detail: str = ""
    magisk_app_status: MagiskAppStatus = MagiskAppStatus.UNKNOWN
    magisk_app_detail: str = ""
    raw_info: str = ""
    brand: DeviceBrand = DeviceBrand.SAMSUNG
    codename: str = ""
    os_incremental: str = ""
    active_slot: str = "a"

    @property
    def display_port(self) -> str:
        return self.com_port or self.adb_serial or self.device_id

    @property
    def display_serial(self) -> str:
        return self.serial_number or self.adb_serial or "-"


@dataclass
class FirmwareSet:
    """Validated set of Odin firmware archives for a specific model and BIT."""

    model: str
    bit_char: str
    bit_num: int
    folder: Path
    bl_path: Optional[Path] = None
    ap_path: Optional[Path] = None
    cp_path: Optional[Path] = None
    home_csc_path: Optional[Path] = None
    ap_patched_path: Optional[Path] = None
    ap_stock_path: Optional[Path] = None
    csc_wipe_path: Optional[Path] = None
    active_csc_slot: str = "HOME_CSC"
    active_csc_path: Optional[Path] = None
    is_stock_ap: bool = False

    @property
    def selected_csc_path(self) -> Optional[Path]:
        if self.active_csc_path is not None:
            return self.active_csc_path
        if self.active_csc_slot == "CSC":
            return self.csc_wipe_path
        return self.home_csc_path

    def active_files(self) -> list[tuple[str, Path]]:
        """Return ordered list of (slot, path) to flash."""
        files: list[tuple[str, Path]] = []
        if self.bl_path:
            files.append(("BL", self.bl_path))
        if self.ap_path:
            files.append(("AP", self.ap_path))
        if self.cp_path:
            files.append(("CP", self.cp_path))
        csc = self.selected_csc_path
        if csc:
            files.append((self.active_csc_slot, csc))
        return files


@dataclass
class EarthFirmwareSet:
    """Cached firmware artifacts for Redmi 12C / POCO C55 (earth, MT6768)."""

    model: str
    os_incremental: str
    folder: Path
    preloader_path: Optional[Path] = None
    lk_patched_path: Optional[Path] = None
    boot_magisk_path: Optional[Path] = None
    vbmeta_disabled_path: Optional[Path] = None
    stock_lk_path: Optional[Path] = None
    stock_boot_path: Optional[Path] = None
    stock_vbmeta_path: Optional[Path] = None

    @property
    def has_fast_root_set(self) -> bool:
        return bool(
            self.boot_magisk_path
            and self.boot_magisk_path.is_file()
            and self.vbmeta_disabled_path
            and self.vbmeta_disabled_path.is_file()
        )

    @property
    def has_stock_set(self) -> bool:
        return bool(
            self.stock_boot_path
            and self.stock_boot_path.is_file()
            and self.stock_vbmeta_path
            and self.stock_vbmeta_path.is_file()
        )


@dataclass
class FlashJob:
    """Live state of a device being processed by the orchestrator."""

    device: DeviceInfo
    status: JobStatus = JobStatus.DETECTED
    progress: float = 0.0
    message: str = "Detected"
    firmware: Optional[FirmwareSet] = None
    started_at: float = 0.0
    finished_at: float = 0.0
    error: str = ""
    extra: dict[str, str] = field(default_factory=dict)
