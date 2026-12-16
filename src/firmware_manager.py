"""Firmware repository scanner, BIT matcher, and HOME_CSC safety validator."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .bit_parser import check_anti_rollback, normalize_model, parse_bit_from_folder_name
from .config import AppConfig
from .models import FirmwareSet


class FirmwareValidationError(Exception):
    """Raised when a firmware folder fails safety validation."""


class FirmwareManager:
    """Indexes firmware/<MODEL>/BIT_<X>/ folders and matches safe FirmwareSet per device."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._index: dict[str, dict[int, FirmwareSet]] = {}
        self.warnings: list[str] = []
        self.reload()

    def reload(self) -> None:
        """Scan firmware_dir and rebuild the (model -> bit_num -> FirmwareSet) index."""
        self._index.clear()
        self.warnings.clear()

        root = self.config.firmware_dir
        if not root.exists():
            self.warnings.append(f"Firmware directory not found: {root}")
            return

        for model_dir in sorted(root.iterdir()):
            if not model_dir.is_dir():
                continue
            model = normalize_model(model_dir.name)
            for bit_dir in sorted(model_dir.iterdir()):
                if not bit_dir.is_dir():
                    continue
                try:
                    bit_char, bit_num = parse_bit_from_folder_name(bit_dir.name)
                except ValueError:
                    self.warnings.append(f"Skipping unrecognized BIT folder: {bit_dir}")
                    continue

                fw_set, warn = self._scan_bit_folder(model, bit_char, bit_num, bit_dir)
                if warn:
                    self.warnings.append(warn)
                if fw_set is not None:
                    self._index.setdefault(model, {})[bit_num] = fw_set

    def _scan_bit_folder(
        self,
        model: str,
        bit_char: str,
        bit_num: int,
        folder: Path,
    ) -> tuple[Optional[FirmwareSet], Optional[str]]:
        archives = sorted(
            p for p in folder.iterdir()
            if p.is_file() and (p.name.lower().endswith(".tar") or p.name.lower().endswith(".tar.md5"))
        )
        if not archives:
            return None, None  # Empty placeholder folder

        bl_path: Optional[Path] = None
        ap_path: Optional[Path] = None
        cp_path: Optional[Path] = None
        home_csc_path: Optional[Path] = None
        wipe_csc_found: list[str] = []

        for file_path in archives:
            upper = file_path.name.upper()
            if upper.startswith("HOME_CSC_"):
                home_csc_path = file_path
            elif upper.startswith("CSC_"):
                # NEVER load CSC_ (contains PIT + wipes userdata)
                wipe_csc_found.append(file_path.name)
            elif upper.startswith("BL_"):
                bl_path = file_path
            elif upper.startswith("CP_"):
                cp_path = file_path
            elif upper.startswith("AP_") or "MAGISK" in upper or "PATCHED" in upper:
                # Prefer Magisk-patched AP if multiple AP files exist
                if ap_path is None or "MAGISK" in upper or "PATCHED" in upper:
                    ap_path = file_path

        warn_parts: list[str] = []
        if wipe_csc_found:
            warn_parts.append(
                f"[{model} BIT_{bit_char}] Ignored wipe-data CSC file(s): {', '.join(wipe_csc_found)}"
            )

        if ap_path is None:
            return None, f"[{model} BIT_{bit_char}] Missing AP (patched) archive in {folder}"

        if self.config.flashing.require_home_csc and home_csc_path is None:
            return None, f"[{model} BIT_{bit_char}] Missing HOME_CSC archive (required to keep data) in {folder}"

        fw = FirmwareSet(
            model=model,
            bit_char=bit_char,
            bit_num=bit_num,
            folder=folder,
            bl_path=bl_path,
            ap_path=ap_path,
            cp_path=cp_path,
            home_csc_path=home_csc_path,
        )
        return fw, ("; ".join(warn_parts) if warn_parts else None)

    def list_available(self) -> list[FirmwareSet]:
        """Return all valid indexed FirmwareSets."""
        items: list[FirmwareSet] = []
        for model in sorted(self._index):
            for bit_num in sorted(self._index[model]):
                items.append(self._index[model][bit_num])
        return items

    def match_firmware(self, model: str, device_bit: int) -> tuple[Optional[FirmwareSet], str]:
        """Find a safe matching FirmwareSet for (model, device_bit) enforcing anti-rollback."""
        norm_model = normalize_model(model)
        if self.config.allowed_models and norm_model not in self.config.allowed_models:
            return None, f"Model {norm_model!r} not in allowed_models ({', '.join(self.config.allowed_models)})"

        if device_bit < 0:
            return None, "Unknown device BIT — refusing to flash"

        model_map = self._index.get(norm_model, {})
        if not model_map:
            return None, f"No firmware indexed for model {norm_model}"

        # 1. Exact BIT match first
        if device_bit in model_map:
            fw = model_map[device_bit]
            ok, reason = check_anti_rollback(
                device_bit,
                fw.bit_num,
                strict_exact=self.config.flashing.strict_bit_match,
                allow_higher=self.config.flashing.allow_higher_bit,
            )
            return (fw if ok else None), reason

        # 2. Optional higher BIT upgrade if explicitly enabled in config
        if self.config.flashing.allow_higher_bit and not self.config.flashing.strict_bit_match:
            higher_bits = sorted(b for b in model_map if b > device_bit)
            if higher_bits:
                fw = model_map[higher_bits[0]]
                ok, reason = check_anti_rollback(
                    device_bit,
                    fw.bit_num,
                    strict_exact=False,
                    allow_higher=True,
                )
                return (fw if ok else None), reason

        avail = ", ".join(f"BIT_{model_map[b].bit_char}" for b in sorted(model_map))
        return None, f"MISSING_FIRMWARE: need BIT_{device_bit} for {norm_model} (available: {avail})"
