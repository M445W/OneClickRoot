"""Redmi 12C / POCO C55 (earth, MT6768) flashing backend using mtkclient + fastboot + adb."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

from ..config import AppConfig
from ..earth_lk_tool import (
    build_disabled_vbmeta,
    build_unlocked_lk,
    verify_android_boot_img,
    verify_unlocked_lk,
)
from ..models import BootloaderStatus, DeviceInfo, DeviceMode, EarthFirmwareSet, FirmwareSet
from .base import FlashBackend, FlashError, ProgressCallback

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_BROM_LOCK = threading.Lock()
_CHECKPOINT_ORDER = {
    "INIT": 0,
    "DUMPED": 1,
    "LK_FLASHED": 2,
    "UNLOCKED": 3,
    "BOOT_PATCHED": 4,
    "DONE": 5,
}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_id(raw: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", (raw or "earth_device").strip())
    return cleaned.strip("_") or "earth_device"


def _parse_fastboot_var(combined: str, var_name: str) -> str:
    pat = re.compile(rf"^{re.escape(var_name)}:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
    m = pat.search(combined)
    return m.group(1).strip() if m else ""


class MtkEarthBackend(FlashBackend):
    """Flashes Redmi 12C (earth) with earth-sbc-bypass LK unlock, Fastboot root, and auto-caching."""

    name: str = "mtk_earth_cli"

    def __init__(self, config: AppConfig) -> None:
        super().__init__(config)

    def flash(
        self,
        device: DeviceInfo,
        firmware: FirmwareSet,
        on_progress: ProgressCallback,
    ) -> None:
        """Generic FlashBackend entrypoint (not used directly for Samsung FirmwareSet)."""
        raise FlashError("Gunakan flash_earth() untuk perangkat REDMI-12C-EARTH.")

    # ------------------------------------------------------------------
    # Subprocess Helpers
    # ------------------------------------------------------------------
    def _run_cmd(
        self,
        args: list[str],
        *,
        timeout: int = 120,
        cwd: Optional[Path] = None,
    ) -> tuple[int, str, str]:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(cwd) if cwd else None,
            check=False,
            creationflags=_NO_WINDOW,
        )
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()

    def _check_cancel(self, cancel_event: Optional[threading.Event]) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise FlashError("Dibatalkan oleh pengguna (Stop Queue).")

    def _load_state(self, state_path: Path) -> dict[str, str]:
        if state_path.is_file():
            try:
                data = json.loads(state_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {str(k): str(v) for k, v in data.items()}
            except (OSError, ValueError):
                pass
        return {"stage": "INIT"}

    def _save_state(self, state_path: Path, state: dict[str, str], stage: str) -> None:
        state["stage"] = stage
        state["updated_at"] = str(int(time.time()))
        state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

    @staticmethod
    def _stage_reached(state: dict[str, str], target: str) -> bool:
        return _CHECKPOINT_ORDER.get(state.get("stage", "INIT"), 0) >= _CHECKPOINT_ORDER.get(target, 99)

    def _wait_fastboot_serial(
        self,
        fastboot_bin: str,
        preferred_serial: str,
        timeout_sec: int,
        cancel_event: Optional[threading.Event],
    ) -> str:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            self._check_cancel(cancel_event)
            rc, out, _ = self._run_cmd([fastboot_bin, "devices"], timeout=8)
            if rc == 0 and out:
                serials = [
                    line.split()[0]
                    for line in out.splitlines()
                    if len(line.split()) >= 2 and line.split()[1].lower() == "fastboot"
                ]
                if preferred_serial and preferred_serial in serials:
                    return preferred_serial
                if serials:
                    return serials[0]
            time.sleep(1.5)
        raise FlashError("Timeout menunggu perangkat Redmi 12C di mode Fastboot (tahan Vol- + Power).")

    def _wait_adb_serial(
        self,
        adb_bin: str,
        preferred_serial: str,
        timeout_sec: int,
        cancel_event: Optional[threading.Event],
    ) -> str:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            self._check_cancel(cancel_event)
            rc, out, _ = self._run_cmd([adb_bin, "devices"], timeout=8)
            if rc == 0 and out:
                serials = [
                    line.split()[0]
                    for line in out.splitlines()[1:]
                    if len(line.split()) >= 2 and line.split()[1].lower() == "device"
                ]
                if preferred_serial and preferred_serial in serials:
                    return preferred_serial
                if serials:
                    return serials[0]
            time.sleep(2.0)
        raise FlashError("Timeout menunggu perangkat Redmi 12C kembali ke ADB Android.")

    def _verify_fastboot_unlocked(self, fastboot_bin: str, serial: str) -> None:
        _rc, out, err = self._run_cmd([fastboot_bin, "-s", serial, "getvar", "unlocked"], timeout=10)
        unlocked = _parse_fastboot_var(f"{out}\n{err}", "unlocked").lower()
        if unlocked != "yes":
            raise FlashError(
                f"Verifikasi gagal: fastboot getvar unlocked = '{unlocked or '?'}' (wajib 'yes'). "
                "Restore stock_lk.img dari folder logs/backups/ sebelum flash boot."
            )

    def _run_mtk(
        self,
        mtk_py: str,
        mtk_script: str,
        args: list[str],
        *,
        cwd: Path,
        timeout: int = 300,
    ) -> None:
        rc, out, err = self._run_cmd([mtk_py, mtk_script, *args], timeout=timeout, cwd=cwd)
        if rc != 0:
            detail = (err or out or f"exit code {rc}").splitlines()[-1]
            raise FlashError(f"mtkclient gagal ({' '.join(args[:3])}): {detail}")

    def _detect_fastboot_slot(self, fastboot_bin: str, serial: str, fallback: str) -> str:
        _rc, out, err = self._run_cmd([fastboot_bin, "-s", serial, "getvar", "current-slot"], timeout=8)
        slot = _parse_fastboot_var(f"{out}\n{err}", "current-slot").lower().lstrip("_")
        return slot if slot in ("a", "b") else fallback

    def _ensure_nonempty_file(self, path: Path, label: str) -> None:
        if not path.is_file() or path.stat().st_size == 0:
            raise FlashError(f"File {label} kosong atau tidak ditemukan: {path}")

    def _cache_earth_artifacts(
        self,
        os_incremental: str,
        *,
        preloader: Path,
        lk_patched: Path,
        boot_magisk: Path,
        vbmeta_disabled: Path,
        stock_lk: Path,
        stock_boot: Path,
        stock_vbmeta: Path,
    ) -> None:
        if not os_incremental:
            return
        cache_dir = self.config.firmware_dir / "REDMI-12C-EARTH" / os_incremental
        stock_dir = cache_dir / "stock"
        stock_dir.mkdir(parents=True, exist_ok=True)
        for src, dst in (
            (preloader, cache_dir / "preloader_earth.bin"),
            (lk_patched, cache_dir / "lk_patched.img"),
            (boot_magisk, cache_dir / "boot_magisk.img"),
            (vbmeta_disabled, cache_dir / "vbmeta_disabled.img"),
            (stock_lk, stock_dir / "stock_lk.img"),
            (stock_boot, stock_dir / "boot.img"),
            (stock_vbmeta, stock_dir / "vbmeta.img"),
        ):
            if src.is_file() and src.resolve() != dst.resolve():
                shutil.copy2(src, dst)

    def _install_chosen_magisk(self, adb_bin: str, serial: str, on_progress: ProgressCallback) -> str:
        apk_path = self.config.resolve_apk(brand="XIAOMI_MTK")
        if not apk_path:
            raise FlashError("Tidak ada APK Magisk/Kitsune di folder tools/.")
        apk_name = Path(apk_path).name
        on_progress(56.0, f"Install {apk_name} via ADB...")
        rc, out, err = self._run_cmd([adb_bin, "-s", serial, "install", "-r", apk_path], timeout=120)
        if rc != 0:
            raise FlashError(f"Gagal install {apk_name}: {err or out}")
        return apk_name

    # ------------------------------------------------------------------
    # Main Entrypoint
    # ------------------------------------------------------------------
    def flash_earth(
        self,
        device: DeviceInfo,
        earth_fw: Optional[EarthFirmwareSet],
        on_progress: ProgressCallback,
        *,
        cancel_event: Optional[threading.Event] = None,
    ) -> str:
        adb_bin = self.config.resolve_binary("adb")
        fastboot_bin = self.config.resolve_binary("fastboot")
        if not fastboot_bin:
            raise FlashError("fastboot.exe tidak ditemukan di tools/ atau PATH.")

        slot = (device.active_slot or "a").strip().lower().lstrip("_")
        if slot not in ("a", "b"):
            raise FlashError(
                f"Slot aktif '{device.active_slot}' tidak valid. "
                "Sambungkan HP sebentar di ADB atau Fastboot agar slot terdeteksi otomatis."
            )

        serial_key = _safe_id(device.serial_number or device.adb_serial or device.com_port or device.device_id)
        work_dir = self.config.logs_dir / "backups" / serial_key
        backup_dir = work_dir / "backup"
        backup_dir.mkdir(parents=True, exist_ok=True)
        state_path = work_dir / "state.json"
        state = self._load_state(state_path)
        preferred_serial = device.adb_serial or ""

        # --------------------------------------------------------------
        # Mode Stock / Rescue (restore stock boot, vbmeta, and optional lk)
        # --------------------------------------------------------------
        if self.config.flashing.ap_mode == "stock":
            return self._flash_stock_rescue(
                device=device,
                earth_fw=earth_fw,
                adb_bin=adb_bin,
                fastboot_bin=fastboot_bin,
                backup_dir=backup_dir,
                work_dir=work_dir,
                slot=slot,
                preferred_serial=preferred_serial,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )

        # --------------------------------------------------------------
        # Mode Cepat (Cached firmware match)
        # --------------------------------------------------------------
        if earth_fw is not None and earth_fw.has_fast_root_set:
            return self._flash_fast_cached(
                device=device,
                earth_fw=earth_fw,
                adb_bin=adb_bin,
                fastboot_bin=fastboot_bin,
                backup_dir=backup_dir,
                work_dir=work_dir,
                slot=slot,
                preferred_serial=preferred_serial,
                state=state,
                state_path=state_path,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )

        # --------------------------------------------------------------
        # Mode Universal Auto-Dump + earth-sbc-bypass + Auto Magisk Patch
        # --------------------------------------------------------------
        return self._flash_universal_auto(
            device=device,
            adb_bin=adb_bin,
            fastboot_bin=fastboot_bin,
            backup_dir=backup_dir,
            work_dir=work_dir,
            slot=slot,
            preferred_serial=preferred_serial,
            state=state,
            state_path=state_path,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )

    def _flash_stock_rescue(
        self,
        *,
        device: DeviceInfo,
        earth_fw: Optional[EarthFirmwareSet],
        adb_bin: Optional[str],
        fastboot_bin: str,
        backup_dir: Path,
        work_dir: Path,
        slot: str,
        preferred_serial: str,
        on_progress: ProgressCallback,
        cancel_event: Optional[threading.Event],
    ) -> str:
        stock_boot = backup_dir / f"boot_{slot}.img"
        if not stock_boot.is_file() and earth_fw and earth_fw.stock_boot_path:
            stock_boot = earth_fw.stock_boot_path
        stock_vbmeta = backup_dir / f"vbmeta_{slot}.img"
        if not stock_vbmeta.is_file() and earth_fw and earth_fw.stock_vbmeta_path:
            stock_vbmeta = earth_fw.stock_vbmeta_path
        stock_lk = backup_dir / "stock_lk.img"
        if not stock_lk.is_file() and earth_fw and earth_fw.stock_lk_path:
            stock_lk = earth_fw.stock_lk_path
        preloader = backup_dir / "preloader_earth.bin"
        if not preloader.is_file() and earth_fw and earth_fw.preloader_path:
            preloader = earth_fw.preloader_path

        self._ensure_nonempty_file(stock_boot, f"stock boot_{slot}.img")
        self._ensure_nonempty_file(stock_vbmeta, f"stock vbmeta_{slot}.img")

        if device.mode == DeviceMode.ADB_NORMAL and adb_bin and device.adb_serial:
            on_progress(15.0, "Reboot ADB -> Fastboot untuk restore stock...")
            self._run_cmd([adb_bin, "-s", device.adb_serial, "reboot", "bootloader"], timeout=15)

        fb_serial = self._wait_fastboot_serial(fastboot_bin, preferred_serial, 60, cancel_event)
        slot = self._detect_fastboot_slot(fastboot_bin, fb_serial, slot)

        on_progress(45.0, f"Restore stock vbmeta_{slot}...")
        rc, out, err = self._run_cmd([fastboot_bin, "-s", fb_serial, "flash", f"vbmeta_{slot}", str(stock_vbmeta)], timeout=90)
        if rc != 0:
            raise FlashError(f"Restore vbmeta_{slot} gagal: {err or out}")

        on_progress(65.0, f"Restore stock boot_{slot}...")
        rc, out, err = self._run_cmd([fastboot_bin, "-s", fb_serial, "flash", f"boot_{slot}", str(stock_boot)], timeout=120)
        if rc != 0:
            raise FlashError(f"Restore boot_{slot} gagal: {err or out}")

        mtk_py, mtk_script = self.config.resolve_mtkclient()
        if stock_lk.is_file() and mtk_py and mtk_script and preloader.is_file():
            on_progress(80.0, f"Menunggu BROM untuk restore stock lk_{slot} (tahan Vol+ & Vol-)...")
            with _BROM_LOCK:
                self._check_cancel(cancel_event)
                self._run_mtk(
                    mtk_py,
                    mtk_script,
                    ["w", f"lk_{slot}", str(stock_lk), "--preloader", str(preloader)],
                    cwd=work_dir,
                )
        else:
            on_progress(90.0, "Fastboot reboot ke Android stock...")
            self._run_cmd([fastboot_bin, "-s", fb_serial, "reboot"], timeout=15)

        return "Redmi 12C Stock Restored"

    def _flash_fast_cached(
        self,
        *,
        device: DeviceInfo,
        earth_fw: EarthFirmwareSet,
        adb_bin: Optional[str],
        fastboot_bin: str,
        backup_dir: Path,
        work_dir: Path,
        slot: str,
        preferred_serial: str,
        state: dict[str, str],
        state_path: Path,
        on_progress: ProgressCallback,
        cancel_event: Optional[threading.Event],
    ) -> str:
        assert earth_fw.boot_magisk_path is not None
        assert earth_fw.vbmeta_disabled_path is not None

        ok_boot, boot_msg = verify_android_boot_img(earth_fw.boot_magisk_path.read_bytes())
        if not ok_boot:
            raise FlashError(f"Cache boot_magisk.img tidak valid: {boot_msg}")

        # Unlock LK via BROM only if device bootloader is not yet unlocked
        if device.bootloader_status != BootloaderStatus.UNLOCKED:
            mtk_py, mtk_script = self.config.resolve_mtkclient()
            if not mtk_py or not mtk_script:
                raise FlashError("mtkclient tidak ditemukan. Dibutuhkan untuk bypass unlock bootloader LK.")
            if not earth_fw.lk_patched_path or not earth_fw.lk_patched_path.is_file():
                raise FlashError(f"lk_patched.img tidak ditemukan di cache {earth_fw.folder}.")

            lk_bytes = earth_fw.lk_patched_path.read_bytes()
            ok_lk, lk_msg = verify_unlocked_lk(lk_bytes)
            if not ok_lk:
                raise FlashError(f"Validasi lk_patched.img gagal: {lk_msg}")

            on_progress(15.0, "BL LOCKED -> Tahan Vol+ & Vol- lalu colok USB (BROM) untuk backup & flash LK...")
            preloader = earth_fw.preloader_path
            with _BROM_LOCK:
                self._check_cancel(cancel_event)
                stock_lk_bak = backup_dir / "stock_lk.img"
                if not stock_lk_bak.is_file():
                    rd_args = ["r", f"lk_{slot}", str(stock_lk_bak)]
                    if preloader and preloader.is_file():
                        rd_args += ["--preloader", str(preloader)]
                    self._run_mtk(mtk_py, mtk_script, rd_args, cwd=work_dir)
                self._ensure_nonempty_file(stock_lk_bak, "backup stock_lk.img")

                ok_sz, sz_msg = verify_unlocked_lk(lk_bytes, max_size=stock_lk_bak.stat().st_size)
                if not ok_sz:
                    raise FlashError(sz_msg)

                wr_args = ["w", f"lk_{slot}", str(earth_fw.lk_patched_path)]
                if preloader and preloader.is_file():
                    wr_args += ["--preloader", str(preloader)]
                on_progress(35.0, f"Menulis lk_{slot} unlock patch ({lk_msg})...")
                self._run_mtk(mtk_py, mtk_script, wr_args, cwd=work_dir)
                self._save_state(state_path, state, "LK_FLASHED")

            on_progress(50.0, "Cabut USB, tahan Vol- + Power untuk masuk Fastboot...")
            fb_serial = self._wait_fastboot_serial(fastboot_bin, preferred_serial, 180, cancel_event)
            self._verify_fastboot_unlocked(fastboot_bin, fb_serial)
            self._save_state(state_path, state, "UNLOCKED")
        else:
            if device.mode == DeviceMode.ADB_NORMAL and adb_bin and device.adb_serial:
                on_progress(25.0, "BL UNLOCKED -> Reboot ADB ke Fastboot...")
                self._run_cmd([adb_bin, "-s", device.adb_serial, "reboot", "bootloader"], timeout=15)
            fb_serial = self._wait_fastboot_serial(fastboot_bin, preferred_serial, 45, cancel_event)

        slot = self._detect_fastboot_slot(fastboot_bin, fb_serial, slot)
        on_progress(65.0, f"Fastboot flash vbmeta_{slot} (disable verity)...")
        rc, out, err = self._run_cmd(
            [
                fastboot_bin,
                "-s",
                fb_serial,
                "--disable-verity",
                "--disable-verification",
                "flash",
                f"vbmeta_{slot}",
                str(earth_fw.vbmeta_disabled_path),
            ],
            timeout=90,
        )
        if rc != 0:
            raise FlashError(f"Fastboot flash vbmeta_{slot} gagal: {err or out}")

        on_progress(82.0, f"Fastboot flash boot_{slot} (Magisk cached)...")
        rc, out, err = self._run_cmd(
            [fastboot_bin, "-s", fb_serial, "flash", f"boot_{slot}", str(earth_fw.boot_magisk_path)],
            timeout=120,
        )
        if rc != 0:
            raise FlashError(f"Fastboot flash boot_{slot} gagal: {err or out}")

        on_progress(95.0, "Fastboot reboot ke Android...")
        self._run_cmd([fastboot_bin, "-s", fb_serial, "reboot"], timeout=15)
        self._save_state(state_path, state, "DONE")
        return "Redmi 12C Fast Root (boot+vbmeta)"

    def _flash_universal_auto(
        self,
        *,
        device: DeviceInfo,
        adb_bin: Optional[str],
        fastboot_bin: str,
        backup_dir: Path,
        work_dir: Path,
        slot: str,
        preferred_serial: str,
        state: dict[str, str],
        state_path: Path,
        on_progress: ProgressCallback,
        cancel_event: Optional[threading.Event],
    ) -> str:
        if not adb_bin:
            raise FlashError("adb.exe tidak ditemukan di tools/ atau PATH.")
        mtk_py, mtk_script = self.config.resolve_mtkclient()
        if not mtk_py or not mtk_script:
            raise FlashError(
                "mtkclient tidak ditemukan (dibutuhkan untuk versi firmware baru yang belum di-cache)."
            )

        preloader = backup_dir / "preloader_earth.bin"
        stock_lk = backup_dir / "stock_lk.img"
        stock_boot = backup_dir / f"boot_{slot}.img"
        stock_vbmeta = backup_dir / f"vbmeta_{slot}.img"
        lk_patched_path = work_dir / "lk_a_flash.img"
        vbmeta_disabled_path = work_dir / "vbmeta_disabled.img"
        boot_patched_path = work_dir / "magisk_patched_boot.img"

        # Step 1: BROM dump + patch + write LK & vbmeta
        if not self._stage_reached(state, "LK_FLASHED"):
            on_progress(12.0, "Matikan HP, tahan Vol+ & Vol- lalu colok USB (BROM dump)...")
            with _BROM_LOCK:
                self._check_cancel(cancel_event)
                if not self._stage_reached(state, "DUMPED"):
                    self._run_mtk(
                        mtk_py,
                        mtk_script,
                        ["r", "preloader", str(preloader), "--parttype", "boot1"],
                        cwd=work_dir,
                    )
                    self._ensure_nonempty_file(preloader, "preloader_earth.bin")
                    on_progress(24.0, f"Dump lk_{slot}, boot_{slot}, vbmeta_{slot}...")
                    self._run_mtk(
                        mtk_py,
                        mtk_script,
                        [
                            "r",
                            f"lk_{slot},boot_{slot},vbmeta_{slot}",
                            f"{stock_lk},{stock_boot},{stock_vbmeta}",
                            "--preloader",
                            str(preloader),
                        ],
                        cwd=work_dir,
                    )
                    for path, lbl in (
                        (stock_lk, "stock_lk.img"),
                        (stock_boot, f"boot_{slot}.img"),
                        (stock_vbmeta, f"vbmeta_{slot}.img"),
                    ):
                        self._ensure_nonempty_file(path, lbl)
                    self._save_state(state_path, state, "DUMPED")

                on_progress(32.0, "Patch LK (earth-sbc-bypass) & verifikasi SHA-256 cert2...")
                raw_lk = stock_lk.read_bytes()
                patched_lk, fn_off = build_unlocked_lk(raw_lk)
                ok_lk, lk_msg = verify_unlocked_lk(patched_lk, max_size=len(raw_lk))
                if not ok_lk:
                    raise FlashError(f"Verifikasi LK gagal sebelum tulis: {lk_msg}")
                lk_patched_path.write_bytes(patched_lk)

                vbmeta_disabled = build_disabled_vbmeta(stock_vbmeta.read_bytes())
                vbmeta_disabled_path.write_bytes(vbmeta_disabled)

                on_progress(40.0, f"Tulis lk_{slot} (fn 0x{fn_off:x}) & vbmeta_{slot} via BROM...")
                self._run_mtk(
                    mtk_py,
                    mtk_script,
                    [
                        "w",
                        f"lk_{slot},vbmeta_{slot}",
                        f"{lk_patched_path},{vbmeta_disabled_path}",
                        "--preloader",
                        str(preloader),
                    ],
                    cwd=work_dir,
                )
                self._save_state(state_path, state, "LK_FLASHED")

        # Step 2: Fastboot unlocked gate
        if not self._stage_reached(state, "UNLOCKED"):
            on_progress(48.0, "Cabut USB, tahan Vol- + Power untuk masuk Fastboot (cek unlocked)...")
            fb_serial = self._wait_fastboot_serial(fastboot_bin, preferred_serial, 180, cancel_event)
            self._verify_fastboot_unlocked(fastboot_bin, fb_serial)
            self._save_state(state_path, state, "UNLOCKED")
            on_progress(52.0, "Bootloader UNLOCKED! Reboot ke Android...")
            self._run_cmd([fastboot_bin, "-s", fb_serial, "reboot"], timeout=15)

        # Step 3: ADB Magisk install, push boot, poll patched image, pull & verify
        if not self._stage_reached(state, "BOOT_PATCHED"):
            adb_serial = self._wait_adb_serial(adb_bin, preferred_serial, 180, cancel_event)
            apk_name = self._install_chosen_magisk(adb_bin, adb_serial, on_progress)
            on_progress(60.0, f"Push boot_{slot}.img ke /sdcard/Download/boot_to_patch.img...")
            rc, out, err = self._run_cmd(
                [adb_bin, "-s", adb_serial, "push", str(stock_boot), "/sdcard/Download/boot_to_patch.img"],
                timeout=120,
            )
            if rc != 0:
                raise FlashError(f"ADB push boot.img gagal: {err or out}")

            on_progress(
                64.0,
                f"Buka {apk_name} di HP -> Install -> Select and Patch 'boot_to_patch.img' (menunggu hasil)...",
            )
            remote_patched = ""
            deadline = time.time() + 300
            while time.time() < deadline:
                self._check_cancel(cancel_event)
                rc, out, _ = self._run_cmd(
                    [adb_bin, "-s", adb_serial, "shell", "ls -t /sdcard/Download/magisk_patched*.img 2>/dev/null"],
                    timeout=10,
                )
                if rc == 0 and out:
                    cand = out.splitlines()[0].strip()
                    if cand.startswith("/sdcard/Download/magisk_patched"):
                        remote_patched = cand
                        break
                time.sleep(2.0)
            if not remote_patched:
                raise FlashError("Timeout 5 menit menunggu file magisk_patched*.img di /sdcard/Download/.")

            on_progress(76.0, f"Pull {Path(remote_patched).name} & validasi header ANDROID!...")
            rc, out, err = self._run_cmd(
                [adb_bin, "-s", adb_serial, "pull", remote_patched, str(boot_patched_path)],
                timeout=120,
            )
            if rc != 0:
                raise FlashError(f"ADB pull magisk_patched gagal: {err or out}")

            ok_boot, boot_msg = verify_android_boot_img(boot_patched_path.read_bytes())
            if not ok_boot:
                raise FlashError(f"File magisk_patched korup/tidak valid: {boot_msg}")
            self._save_state(state_path, state, "BOOT_PATCHED")

            # Auto-seed firmware cache for future fast-root units
            os_inc = device.os_incremental
            if not os_inc:
                _, inc_out, _ = self._run_cmd(
                    [adb_bin, "-s", adb_serial, "shell", "getprop ro.build.version.incremental"],
                    timeout=8,
                )
                os_inc = inc_out.strip()
            self._cache_earth_artifacts(
                os_inc,
                preloader=preloader,
                lk_patched=lk_patched_path,
                boot_magisk=boot_patched_path,
                vbmeta_disabled=vbmeta_disabled_path,
                stock_lk=stock_lk,
                stock_boot=stock_boot,
                stock_vbmeta=stock_vbmeta,
            )

            on_progress(82.0, "Reboot ADB -> Fastboot untuk flash boot patched...")
            self._run_cmd([adb_bin, "-s", adb_serial, "reboot", "bootloader"], timeout=15)

        fb_serial = self._wait_fastboot_serial(fastboot_bin, preferred_serial, 60, cancel_event)
        slot = self._detect_fastboot_slot(fastboot_bin, fb_serial, slot)
        on_progress(88.0, f"Fastboot flash boot_{slot} (Magisk patched)...")
        rc, out, err = self._run_cmd(
            [fastboot_bin, "-s", fb_serial, "flash", f"boot_{slot}", str(boot_patched_path)],
            timeout=120,
        )
        if rc != 0:
            raise FlashError(f"Fastboot flash boot_{slot} gagal: {err or out}")

        on_progress(94.0, "Fastboot reboot & verifikasi root...")
        self._run_cmd([fastboot_bin, "-s", fb_serial, "reboot"], timeout=15)
        su_ver = ""
        try:
            adb_serial = self._wait_adb_serial(adb_bin, preferred_serial, 120, cancel_event)
            _, su_out, _ = self._run_cmd([adb_bin, "-s", adb_serial, "shell", "su -v"], timeout=10)
            su_ver = su_out.strip()
        except FlashError:
            su_ver = "Rebooting"
        self._save_state(state_path, state, "DONE")
        return f"Redmi 12C Rooted ({su_ver or 'OK'})"
