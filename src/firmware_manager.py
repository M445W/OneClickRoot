"""Firmware repository scanner, BIT matcher, and HOME_CSC safety validator."""

from __future__ import annotations

from dataclasses import replace
import re
from pathlib import Path
from typing import Optional

from .bit_parser import (
    check_anti_rollback,
    int_to_bit_char,
    normalize_model,
    parse_bit_from_folder_name,
    parse_bit_from_version,
)
from .config import AppConfig
from .models import EarthFirmwareSet, FirmwareSet

_PATCHED_KEYWORDS = ("MAGISK", "PATCHED", "KITSUNE", "ROOT")
_FILENAME_VER_RE = re.compile(r"([A-Z0-9]{4,9}[A-Z]{2}[USEB][0-9A-Z][A-Z0-9]{4})")


class FirmwareValidationError(Exception):
    """Raised when a firmware folder fails safety validation."""


class FirmwareManager:
    """Indexes firmware/<MODEL>/BIT_<X>/ folders and matches safe FirmwareSet per device."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._index: dict[str, dict[int, FirmwareSet]] = {}
        self._earth_index: dict[str, EarthFirmwareSet] = {}
        self.warnings: list[str] = []
        self.reload()

    def reload(self) -> None:
        """Scan firmware_dir and rebuild the (model -> bit_num -> FirmwareSet) index."""
        self._index.clear()
        self._earth_index.clear()
        self.warnings.clear()

        root = self.config.firmware_dir
        if not root.exists():
            self.warnings.append(f"Firmware directory not found: {root}")
            return

        for model_dir in sorted(root.iterdir()):
            if not model_dir.is_dir():
                continue
            model = normalize_model(model_dir.name)
            if model == "REDMI-12C-EARTH":
                for inc_dir in sorted(model_dir.iterdir()):
                    if not inc_dir.is_dir():
                        continue
                    earth_fw = self._scan_earth_folder(model, inc_dir)
                    if earth_fw is not None:
                        self._earth_index[inc_dir.name.strip()] = earth_fw
                continue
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
        ap_patched_path: Optional[Path] = None
        ap_stock_path: Optional[Path] = None
        cp_path: Optional[Path] = None
        home_csc_path: Optional[Path] = None
        csc_wipe_path: Optional[Path] = None
        wipe_csc_found: list[str] = []

        for file_path in archives:
            upper = file_path.name.upper()
            if upper.startswith("HOME_CSC_"):
                home_csc_path = file_path
            elif upper.startswith("CSC_"):
                csc_wipe_path = file_path
                wipe_csc_found.append(file_path.name)
            elif upper.startswith("BL_"):
                bl_path = file_path
            elif upper.startswith("CP_"):
                cp_path = file_path
            elif any(k in upper for k in _PATCHED_KEYWORDS):
                ap_patched_path = file_path
            elif upper.startswith("AP_"):
                ap_stock_path = file_path

        ap_path = ap_patched_path or ap_stock_path
        warn_parts: list[str] = []
        if wipe_csc_found:
            warn_parts.append(
                f"[{model} BIT_{bit_char}] CSC wipe tersedia ({', '.join(wipe_csc_found)}) — default tetap HOME_CSC"
            )

        if ap_path is None:
            return None, f"[{model} BIT_{bit_char}] Missing AP archive in {folder}"

        if self.config.flashing.require_home_csc and home_csc_path is None:
            warn_parts.append(
                f"[{model} BIT_{bit_char}] Missing HOME_CSC archive in {folder} (wajib untuk mode HOME_CSC Keep Data)"
            )

        fw = FirmwareSet(
            model=model,
            bit_char=bit_char,
            bit_num=bit_num,
            folder=folder,
            bl_path=bl_path,
            ap_path=ap_path,
            cp_path=cp_path,
            home_csc_path=home_csc_path,
            ap_patched_path=ap_patched_path,
            ap_stock_path=ap_stock_path,
            csc_wipe_path=csc_wipe_path,
            active_csc_slot="HOME_CSC",
            active_csc_path=home_csc_path,
            is_stock_ap=(ap_patched_path is None and ap_stock_path is not None),
        )
        return fw, ("; ".join(warn_parts) if warn_parts else None)

    @staticmethod
    def _scan_earth_folder(model: str, folder: Path) -> Optional[EarthFirmwareSet]:
        def _opt(p: Path) -> Optional[Path]:
            return p if p.is_file() else None

        stock_dir = folder / "stock"
        fw = EarthFirmwareSet(
            model=model,
            os_incremental=folder.name.strip(),
            folder=folder,
            preloader_path=_opt(folder / "preloader_earth.bin"),
            lk_patched_path=_opt(folder / "lk_patched.img"),
            boot_magisk_path=_opt(folder / "boot_magisk.img"),
            vbmeta_disabled_path=_opt(folder / "vbmeta_disabled.img"),
            stock_lk_path=_opt(stock_dir / "stock_lk.img"),
            stock_boot_path=_opt(stock_dir / "boot.img"),
            stock_vbmeta_path=_opt(stock_dir / "vbmeta.img"),
        )
        if not any(
            (
                fw.preloader_path,
                fw.lk_patched_path,
                fw.boot_magisk_path,
                fw.vbmeta_disabled_path,
                fw.stock_lk_path,
                fw.stock_boot_path,
                fw.stock_vbmeta_path,
            )
        ):
            return None
        return fw

    def match_earth_firmware(self, os_incremental: str) -> Optional[EarthFirmwareSet]:
        key = (os_incremental or "").strip()
        if not key:
            return None
        return self._earth_index.get(key)

    def list_earth_firmware(self) -> list[EarthFirmwareSet]:
        return [self._earth_index[k] for k in sorted(self._earth_index)]

    def list_available(self) -> list[FirmwareSet]:
        """Return all valid indexed FirmwareSets."""
        items: list[FirmwareSet] = []
        for model in sorted(self._index):
            for bit_num in sorted(self._index[model]):
                items.append(self._index[model][bit_num])
        return items

    @staticmethod
    def _extract_bit_from_filename(filename: str) -> Optional[tuple[str, int]]:
        m = _FILENAME_VER_RE.search(filename.upper())
        if not m:
            return None
        try:
            return parse_bit_from_version(m.group(1))
        except ValueError:
            return None

    def match_firmware(
        self,
        model: str,
        device_bit: int,
        *,
        ap_mode: Optional[str] = None,
        csc_mode: Optional[str] = None,
        custom_ap: Optional[str] = None,
        custom_csc: Optional[str] = None,
    ) -> tuple[Optional[FirmwareSet], str]:
        """Find a safe matching FirmwareSet for (model, device_bit) enforcing anti-rollback and AP/CSC mode."""
        eff_ap_mode = (ap_mode or self.config.flashing.ap_mode or "root").strip().lower()
        eff_csc_mode = (csc_mode or self.config.flashing.csc_mode or "home_csc").strip().lower()
        eff_custom_ap = (custom_ap if custom_ap is not None else self.config.flashing.custom_ap_path).strip()
        eff_custom_csc = (custom_csc if custom_csc is not None else self.config.flashing.custom_csc_path).strip()

        norm_model = normalize_model(model)
        if self.config.allowed_models and norm_model not in self.config.allowed_models:
            return None, f"Model {norm_model!r} not in allowed_models ({', '.join(self.config.allowed_models)})"

        if device_bit < 0:
            return None, "Unknown device BIT — refusing to flash"

        model_map = self._index.get(norm_model, {})
        base_fw: Optional[FirmwareSet] = None
        reason = ""

        # 1. Exact BIT match first
        if device_bit in model_map:
            cand = model_map[device_bit]
            ok, reason = check_anti_rollback(
                device_bit,
                cand.bit_num,
                strict_exact=self.config.flashing.strict_bit_match,
                allow_higher=self.config.flashing.allow_higher_bit,
            )
            if not ok:
                return None, reason
            base_fw = cand
        # 2. Optional higher BIT upgrade if explicitly enabled in config
        elif self.config.flashing.allow_higher_bit and not self.config.flashing.strict_bit_match and model_map:
            higher_bits = sorted(b for b in model_map if b > device_bit)
            if higher_bits:
                cand = model_map[higher_bits[0]]
                ok, reason = check_anti_rollback(
                    device_bit,
                    cand.bit_num,
                    strict_exact=False,
                    allow_higher=True,
                )
                if not ok:
                    return None, reason
                base_fw = cand

        # 3. Direct custom AP fallback even when firmware/<MODEL>/BIT_<X> folder is empty
        if base_fw is None:
            if eff_ap_mode == "custom" and eff_custom_ap:
                ap_file = Path(eff_custom_ap)
                if not ap_file.is_file():
                    return None, f"Custom AP tidak ditemukan: {eff_custom_ap}"
                parsed = self._extract_bit_from_filename(ap_file.name)
                fw_bit_char, fw_bit_num = parsed if parsed else (int_to_bit_char(device_bit), device_bit)
                # BIT check for the custom AP happens once in _resolve_ap_and_csc
                base_fw = FirmwareSet(
                    model=norm_model,
                    bit_char=fw_bit_char,
                    bit_num=fw_bit_num,
                    folder=ap_file.parent,
                    ap_path=ap_file,
                )
            elif not model_map:
                return None, f"No firmware indexed for model {norm_model}"
            else:
                avail = ", ".join(f"BIT_{model_map[b].bit_char}" for b in sorted(model_map))
                return None, f"MISSING_FIRMWARE: need BIT_{device_bit} for {norm_model} (available: {avail})"

        return self._resolve_ap_and_csc(
            base_fw,
            device_bit=device_bit,
            base_reason=reason,
            ap_mode=eff_ap_mode,
            csc_mode=eff_csc_mode,
            custom_ap=eff_custom_ap,
            custom_csc=eff_custom_csc,
        )

    def _resolve_ap_and_csc(
        self,
        base_fw: FirmwareSet,
        *,
        device_bit: int,
        base_reason: str,
        ap_mode: str,
        csc_mode: str,
        custom_ap: str,
        custom_csc: str,
    ) -> tuple[Optional[FirmwareSet], str]:
        # Resolve AP
        if ap_mode == "custom":
            if not custom_ap:
                return None, "Pilih file Custom AP (.tar / .tar.md5) terlebih dahulu"
            chosen_ap = Path(custom_ap)
            if not chosen_ap.is_file():
                return None, f"File Custom AP tidak ditemukan: {custom_ap}"
            parsed = self._extract_bit_from_filename(chosen_ap.name)
            if parsed is not None:
                ok, bit_reason = check_anti_rollback(
                    device_bit,
                    parsed[1],
                    strict_exact=self.config.flashing.strict_bit_match,
                    allow_higher=self.config.flashing.allow_higher_bit,
                )
                if not ok:
                    return None, f"Custom AP ditolak: {bit_reason}"
            is_stock = not any(k in chosen_ap.name.upper() for k in _PATCHED_KEYWORDS)
        elif ap_mode == "stock":
            if base_fw.ap_stock_path is None:
                return None, f"MISSING_STOCK_AP: taruh AP_*.tar.md5 bawaan di {base_fw.folder.name} atau pilih Custom AP"
            chosen_ap = base_fw.ap_stock_path
            is_stock = True
        else:
            chosen_ap_opt = base_fw.ap_patched_path or base_fw.ap_stock_path
            if chosen_ap_opt is None:
                return None, f"MISSING_ROOT_AP: taruh AP Patched/Magisk di {base_fw.folder.name}"
            chosen_ap = chosen_ap_opt
            is_stock = base_fw.ap_patched_path is None and base_fw.ap_stock_path is not None

        # Resolve CSC
        chosen_csc: Optional[Path] = None
        csc_slot = "HOME_CSC"
        if csc_mode == "custom":
            if not custom_csc:
                return None, "Pilih file Custom CSC (.tar / .tar.md5) terlebih dahulu"
            chosen_csc = Path(custom_csc)
            if not chosen_csc.is_file():
                return None, f"File Custom CSC tidak ditemukan: {custom_csc}"
            parsed_csc = self._extract_bit_from_filename(chosen_csc.name)
            if parsed_csc is not None:
                ok, bit_reason = check_anti_rollback(
                    device_bit,
                    parsed_csc[1],
                    strict_exact=self.config.flashing.strict_bit_match,
                    allow_higher=self.config.flashing.allow_higher_bit,
                )
                if not ok:
                    return None, f"Custom CSC ditolak: {bit_reason}"
            csc_slot = "HOME_CSC" if chosen_csc.name.upper().startswith("HOME_CSC") else "CSC"
        elif csc_mode == "csc":
            if base_fw.csc_wipe_path is None:
                return None, f"MISSING_CSC: taruh CSC_*.tar.md5 di {base_fw.folder.name} atau pilih Custom CSC"
            chosen_csc = base_fw.csc_wipe_path
            csc_slot = "CSC"
        else:
            chosen_csc = base_fw.home_csc_path
            csc_slot = "HOME_CSC"
            if chosen_csc is None and self.config.flashing.require_home_csc and not self.config.flashing.quick_root_only:
                if ap_mode == "custom":
                    return (
                        None,
                        "Custom AP dipilih tanpa HOME_CSC: pilih 'Custom File...' di dropdown CSC, "
                        "atau aktifkan Quick Root (boot+vbmeta)",
                    )
                return (
                    None,
                    f"MISSING_HOME_CSC: butuh HOME_CSC_* di {base_fw.folder.name} (atau ubah CSC ke CSC Wipe / Custom)",
                )

        resolved = replace(
            base_fw,
            ap_path=chosen_ap,
            active_csc_path=chosen_csc,
            active_csc_slot=csc_slot,
            is_stock_ap=is_stock,
        )
        return resolved, base_reason
