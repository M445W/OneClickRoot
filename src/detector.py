"""Hybrid Samsung device detector: ADB + Modem AT (AT+DEVCONINFO) + Download Mode (DVIF)."""

from __future__ import annotations

import re
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

import serial
from serial.tools import list_ports

from .bit_parser import normalize_model, parse_bit_from_version
from .config import AppConfig
from .models import BootloaderStatus, DeviceBrand, DeviceInfo, DeviceMode, MagiskAppStatus, RootStatus
from .port_locks import get_port_lock, is_port_flashing

SAMSUNG_VID = 0x04E8
# Common Samsung USB PIDs:
# 0x685D = Download Mode (Odin/LOKE)
# 0x6860 / 0x6861 / 0x6862 / 0x6863 = Normal Mode (MTP/ADB/Modem)
DOWNLOAD_MODE_PIDS = {0x685D}

MTK_VID = 0x0E8D
MTK_BROM_PID = 0x0003
MTK_PRELOADER_PID = 0x2000


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _has_linux_udev_rules(
    vid: str,
    search_dirs: tuple[Path, ...] = (
        Path("/etc/udev/rules.d"),
        Path("/lib/udev/rules.d"),
        Path("/usr/lib/udev/rules.d"),
    ),
) -> bool:
    """Return True if a udev rules file matching the given USB vendor ID exists on Linux."""
    vid_low = vid.strip().lower()
    for folder in search_dirs:
        try:
            if not folder.is_dir():
                continue
            named = folder / "99-samsung-oneclickroot.rules"
            if named.is_file():
                try:
                    if vid_low in named.read_text(encoding="utf-8", errors="ignore").lower():
                        return True
                except OSError:
                    pass
            for entry in folder.iterdir():
                if not (entry.is_file() and entry.suffix == ".rules" and entry.name != "99-samsung-oneclickroot.rules"):
                    continue
                try:
                    if vid_low in entry.read_text(encoding="utf-8", errors="ignore").lower():
                        return True
                except OSError:
                    continue
        except OSError:
            continue
    return False


class HybridDetector:
    """Detects Samsung devices across ADB, Normal Modem AT, and Download Mode COM ports."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.adb_bin = config.resolve_binary("adb")
        self.fastboot_bin = config.resolve_binary("fastboot")

    def scan_all(self) -> list[DeviceInfo]:
        """Run all enabled detection methods and return deduplicated device list."""
        devices: list[DeviceInfo] = []
        seen_ids: set[str] = set()
        by_serial: dict[str, DeviceInfo] = {}

        if self.config.detection.enable_adb and self.adb_bin:
            for dev in self._scan_adb():
                if dev.device_id not in seen_ids:
                    devices.append(dev)
                    seen_ids.add(dev.device_id)
                    if dev.serial_number:
                        by_serial[dev.serial_number.upper()] = dev

        if self.config.detection.enable_fastboot and self.fastboot_bin:
            for dev in self._scan_fastboot():
                if dev.device_id not in seen_ids:
                    devices.append(dev)
                    seen_ids.add(dev.device_id)
                    if dev.serial_number:
                        by_serial[dev.serial_number.upper()] = dev

        if (
            self.config.detection.enable_download_dvif
            or self.config.detection.enable_modem_at
            or self.config.detection.enable_mtk_brom
        ):
            for dev in self._scan_serial_ports():
                sn_key = dev.serial_number.upper() if dev.serial_number else ""
                # Merge Modem AT COM port into existing ADB entry for the same physical phone
                if (
                    dev.mode == DeviceMode.MODEM_NORMAL
                    and sn_key
                    and sn_key in by_serial
                    and by_serial[sn_key].mode in (DeviceMode.ADB_NORMAL, DeviceMode.ADB_UNAUTHORIZED)
                ):
                    existing = by_serial[sn_key]
                    existing.com_port = existing.com_port or dev.com_port
                    if existing.mode == DeviceMode.ADB_UNAUTHORIZED and dev.model:
                        existing.model = dev.model
                        existing.bootloader = dev.bootloader
                        existing.bit_char = dev.bit_char
                        existing.bit_num = dev.bit_num
                        existing.csc = dev.csc
                    continue

                if dev.device_id not in seen_ids:
                    devices.append(dev)
                    seen_ids.add(dev.device_id)
                    if sn_key:
                        by_serial[sn_key] = dev

        return devices

    # ------------------------------------------------------------------
    # 1. ADB Detection (Normal Mode + USB Debugging ON)
    # ------------------------------------------------------------------
    def _run_adb(self, args: list[str], timeout: int = 8) -> str:
        if not self.adb_bin:
            return ""
        proc = subprocess.run(
            [self.adb_bin, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=_NO_WINDOW,
        )
        return proc.stdout.strip()

    def _scan_adb(self) -> list[DeviceInfo]:
        out = self._run_adb(["devices"])
        if not out:
            return []

        found: list[DeviceInfo] = []
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 2:
                continue
            adb_id, state = parts[0], parts[1]
            if state in ("unauthorized", "offline"):
                found.append(
                    DeviceInfo(
                        device_id=f"adb:{adb_id}",
                        mode=DeviceMode.ADB_UNAUTHORIZED,
                        adb_serial=adb_id,
                        serial_number=adb_id,
                        bootloader_status=BootloaderStatus.UNKNOWN,
                        bootloader_detail="Izinkan popup USB Debugging di HP",
                    )
                )
                continue
            if state != "device":
                continue
            props = self._run_adb(
                [
                    "-s",
                    adb_id,
                    "shell",
                    (
                        "echo MODEL=$(getprop ro.product.model);"
                        "echo DEVICE=$(getprop ro.product.device);"
                        "echo INC=$(getprop ro.build.version.incremental);"
                        "echo SLOT=$(getprop ro.boot.slot_suffix);"
                        "echo BL=$(getprop ro.bootloader);"
                        "echo CSC=$(getprop ro.csc.sales_code);"
                        "echo SN=$(getprop ro.serialno);"
                        "echo FLASH_LOCKED=$(getprop ro.boot.flash.locked);"
                        "echo VBMETA=$(getprop ro.boot.vbmeta.device_state);"
                        "echo VERIFIED=$(getprop ro.boot.verifiedbootstate);"
                        "echo OEM_ALLOW=$(getprop sys.oem_unlock_allowed);"
                        "echo SU_BIN=$(command -v su 2>/dev/null || ls /system/bin/su /system/xbin/su /sbin/su /debug_ramdisk/su 2>/dev/null | head -n 1);"
                        "echo SU_VER=$(su -v 2>/dev/null || magisk -v 2>/dev/null);"
                        "echo SU_ID=$(su -c id 2>/dev/null);"
                        "echo PKG_KITSUNE=$(pm list packages io.github.huskydg.magisk 2>/dev/null);"
                        "echo PKG_MAGISK=$(pm list packages com.topjohnwu.magisk 2>/dev/null)"
                    ),
                ]
            )
            kv: dict[str, str] = {}
            for pline in props.splitlines():
                if "=" in pline:
                    k, v = pline.split("=", 1)
                    kv[k.strip().upper()] = v.strip()

            model = normalize_model(kv.get("MODEL", ""))
            bootloader = kv.get("BL", "").upper()
            csc = kv.get("CSC", "").upper()
            serial_number = kv.get("SN", "") or adb_id
            bl_status, bl_detail = self._parse_adb_bootloader_props(
                flash_locked=kv.get("FLASH_LOCKED", ""),
                vbmeta_state=kv.get("VBMETA", ""),
                verified_state=kv.get("VERIFIED", ""),
                oem_allowed=kv.get("OEM_ALLOW", ""),
            )
            root_status, root_detail, app_status, app_detail = self._parse_adb_root_and_app(
                su_bin=kv.get("SU_BIN", ""),
                su_ver=kv.get("SU_VER", ""),
                su_id=kv.get("SU_ID", ""),
                pkg_kitsune=kv.get("PKG_KITSUNE", ""),
                pkg_magisk=kv.get("PKG_MAGISK", ""),
            )

            dev_codename = kv.get("DEVICE", "").strip().lower()
            os_inc = kv.get("INC", "").strip()
            slot = kv.get("SLOT", "").strip().lstrip("_") or "a"

            if dev_codename == "earth":
                found.append(
                    DeviceInfo(
                        device_id=f"adb:{adb_id}",
                        mode=DeviceMode.ADB_NORMAL,
                        model="REDMI-12C-EARTH",
                        bootloader=os_inc,
                        bit_char=os_inc,
                        bit_num=-1,
                        csc=csc,
                        adb_serial=adb_id,
                        serial_number=serial_number,
                        bootloader_status=bl_status,
                        bootloader_detail=bl_detail,
                        root_status=root_status,
                        root_detail=root_detail,
                        magisk_app_status=app_status,
                        magisk_app_detail=app_detail,
                        raw_info=props,
                        brand=DeviceBrand.XIAOMI_MTK,
                        codename="earth",
                        os_incremental=os_inc,
                        active_slot=slot,
                    )
                )
                continue

            bit_char, bit_num = "", -1
            if bootloader:
                try:
                    bit_char, bit_num = parse_bit_from_version(bootloader)
                except ValueError:
                    pass

            found.append(
                DeviceInfo(
                    device_id=f"adb:{adb_id}",
                    mode=DeviceMode.ADB_NORMAL,
                    model=model,
                    bootloader=bootloader,
                    bit_char=bit_char,
                    bit_num=bit_num,
                    csc=csc,
                    adb_serial=adb_id,
                    serial_number=serial_number,
                    bootloader_status=bl_status,
                    bootloader_detail=bl_detail,
                    root_status=root_status,
                    root_detail=root_detail,
                    magisk_app_status=app_status,
                    magisk_app_detail=app_detail,
                    raw_info=props,
                )
            )
        return found

    @staticmethod
    def _parse_adb_root_and_app(
        su_bin: str = "",
        su_ver: str = "",
        su_id: str = "",
        pkg_kitsune: str = "",
        pkg_magisk: str = "",
    ) -> tuple[RootStatus, str, MagiskAppStatus, str]:
        """Determine root state and Kitsune/Magisk app installation from ADB shell output."""
        su_b = su_bin.strip()
        su_v = su_ver.strip()
        su_i = su_id.strip()
        pk_kit = pkg_kitsune.strip().lower()
        pk_mag = pkg_magisk.strip().lower()

        if "uid=0" in su_i or su_v or su_b:
            detail = su_v or ("uid=0" if "uid=0" in su_i else su_b)
            root_status = RootStatus.ROOTED
            root_detail = detail
        else:
            root_status = RootStatus.NOT_ROOTED
            root_detail = "Belum root"

        if "io.github.huskydg.magisk" in pk_kit:
            app_status = MagiskAppStatus.INSTALLED
            app_detail = "Kitsune Mask"
        elif "com.topjohnwu.magisk" in pk_mag:
            app_status = MagiskAppStatus.INSTALLED
            app_detail = "Magisk"
        else:
            app_status = MagiskAppStatus.NOT_INSTALLED
            app_detail = "Belum terinstall"

        return root_status, root_detail, app_status, app_detail

    def install_apk_adb(self, adb_serial: str, apk_path: str, timeout: int = 120) -> tuple[bool, str]:
        """Install an APK onto a specific ADB-connected device."""
        if not self.adb_bin:
            return False, (
                "adb.exe tidak ditemukan"
                if sys.platform == "win32"
                else "adb tidak ditemukan (install android-tools / platform-tools)"
            )
        proc = subprocess.run(
            [self.adb_bin, "-s", adb_serial, "install", "-r", apk_path],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=_NO_WINDOW,
        )
        out = (proc.stdout + "\n" + proc.stderr).strip()
        if proc.returncode == 0 and "success" in out.lower():
            return True, "Install sukses"
        return False, out or f"adb install failed (rc={proc.returncode})"

    @staticmethod
    def _sh_quote(val: str) -> str:
        """Single-quote a string safely for Android sh (preserves !, @, $, spaces)."""
        return "'" + val.replace("'", "'\"'\"'") + "'"

    @classmethod
    def _build_wifi_connect_cmd(cls, ssid: str, password: str = "", security: str = "wpa2", use_root: bool = False) -> str:
        """Build Android `cmd wifi connect-network` shell command (optionally wrapped in `su -c`)."""
        sec = security.strip().lower()
        q_ssid = cls._sh_quote(ssid)
        if sec == "open" or not password:
            base = f"cmd wifi connect-network {q_ssid} open"
        else:
            q_pass = cls._sh_quote(password)
            base = f"cmd wifi connect-network {q_ssid} {sec} {q_pass}"
        if use_root:
            return f"su -c {cls._sh_quote(base)}"
        return base

    def connect_wifi_adb(
        self,
        adb_serial: str,
        ssid: str,
        password: str = "",
        security: str = "auto",
    ) -> tuple[bool, str]:
        """Enable WiFi and connect to an SSID via ADB (uses `su -c` for UID 0 on Samsung Android 13+)."""
        if not self.adb_bin:
            return False, (
                "adb.exe tidak ditemukan"
                if sys.platform == "win32"
                else "adb tidak ditemukan (install android-tools / platform-tools)"
            )
        if not ssid.strip():
            return False, "SSID kosong"

        # Wake screen + ensure WiFi radio is enabled
        self._run_adb(["-s", adb_serial, "shell", "input", "keyevent", "224"], timeout=6)
        self._run_adb(["-s", adb_serial, "shell", "svc", "wifi", "enable"], timeout=8)
        time.sleep(1.5)

        has_su = bool(self._run_adb(["-s", adb_serial, "shell", "command -v su 2>/dev/null"], timeout=5))
        sec_modes = ["wpa2", "wpa3"] if security.strip().lower() == "auto" else [security.strip().lower()]
        root_attempts = [True, False] if has_su else [False]

        last_err = ""
        for use_root in root_attempts:
            for sec in sec_modes:
                cmd = self._build_wifi_connect_cmd(ssid, password=password, security=sec, use_root=use_root)
                proc = subprocess.run(
                    [self.adb_bin, "-s", adb_serial, "shell", cmd],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                    creationflags=_NO_WINDOW,
                )
                out = (proc.stdout + " " + proc.stderr).strip()
                low = out.lower()
                if proc.returncode == 0 and "fail" not in low and "error" not in low and "exception" not in low:
                    mode_tag = f"{sec}, root" if use_root else sec
                    return True, f"Terhubung ke '{ssid}' ({mode_tag})"
                last_err = out or f"rc={proc.returncode}"

        if "uid 2000" in last_err.lower() or "securityexception" in last_err.lower():
            return (
                False,
                f"Gagal connect '{ssid}': butuh akses Root (UID 0). Pastikan HP sudah di-root & izinkan Shell di Kitsune/Magisk.",
            )
        return False, f"Gagal connect '{ssid}': {last_err}"

    @staticmethod
    def _parse_adb_bootloader_props(
        flash_locked: str = "",
        vbmeta_state: str = "",
        verified_state: str = "",
        oem_allowed: str = "",
    ) -> tuple[BootloaderStatus, str]:
        """Determine bootloader lock status from Android/Samsung ADB getprop values."""
        fl = flash_locked.strip().lower()
        vb = vbmeta_state.strip().lower()
        vs = verified_state.strip().lower()
        oa = oem_allowed.strip().lower()

        if fl == "0" or vb == "unlocked" or vs == "orange":
            detail = "flash.locked=0" if fl == "0" else (f"vbmeta={vb}" if vb == "unlocked" else f"verified={vs}")
            return BootloaderStatus.UNLOCKED, detail
        if fl == "1" or vb == "locked" or vs == "green":
            if oa == "1":
                return BootloaderStatus.LOCKED, "OEM toggle ON (belum unlock)"
            return BootloaderStatus.LOCKED, "flash.locked=1"
        return BootloaderStatus.UNKNOWN, ""

    def reboot_adb_to_download(self, adb_serial: str) -> bool:
        """Reboot an ADB-connected device into Download Mode."""
        if not self.adb_bin:
            return False
        proc = subprocess.run(
            [self.adb_bin, "-s", adb_serial, "reboot", "download"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            creationflags=_NO_WINDOW,
        )
        return proc.returncode == 0

    def reboot_modem_to_download(self, com_port: str) -> bool:
        """Reboot a powered-on Samsung phone via Modem AT (AT+FUS?) directly into Download Mode."""
        try:
            with serial.Serial(com_port, baudrate=115200, timeout=1.5, write_timeout=1.5) as ser:
                ser.reset_input_buffer()
                ser.write(b"AT+FUS?\r\n")
                ser.flush()
                time.sleep(0.2)
            return True
        except (serial.SerialException, OSError):
            return False

    def get_usb_location(self, dev: DeviceInfo) -> str:
        """Resolve physical USB hub port location string from Windows COM port metadata."""
        target_port = (dev.com_port or "").strip().upper()
        target_sn = (dev.serial_number or dev.adb_serial or "").strip().upper()
        for p in list_ports.comports():
            p_dev = (getattr(p, "device", "") or "").strip().upper()
            p_sn = (getattr(p, "serial_number", "") or "").strip().upper()
            p_hwid = (getattr(p, "hwid", "") or "").strip().upper()
            if (target_port and p_dev == target_port) or (
                target_sn and ((p_sn and target_sn in p_sn) or target_sn in p_hwid)
            ):
                loc = (getattr(p, "location", "") or "").strip()
                if loc:
                    return loc
                m = re.search(r"LOCATION=([^\s]+)", p_hwid)
                if m:
                    return m.group(1)
        return ""

    @staticmethod
    def exit_download_mode_loke(com_port: str) -> tuple[bool, str]:
        """Exit Samsung Download Mode back to Normal Android via LOKE EndSession+Reboot."""
        if is_port_flashing(com_port):
            return False, f"Port {com_port} sedang proses flashing"
        lock = get_port_lock(com_port)
        try:
            with lock:
                with serial.Serial(com_port, baudrate=115200, timeout=4.0, write_timeout=4.0) as ser:
                    ser.reset_input_buffer()
                    ser.write(b"ODIN")
                    ser.flush()
                    resp = ser.read(4)
                    if b"LOKE" not in resp:
                        return False, f"Handshake LOKE gagal di {com_port} (got {resp!r})"

                    pkt = bytearray(1024)
                    struct.pack_into("<III", pkt, 0, 0x64, 0x00, 0x7FFFFFFF)
                    ser.write(pkt)
                    ser.flush()
                    ser.read(8)

                    pkt_end = bytearray(1024)
                    struct.pack_into("<II", pkt_end, 0, 0x67, 0x00)
                    ser.write(pkt_end)
                    ser.flush()
                    ser.read(8)

                    pkt_rb = bytearray(1024)
                    struct.pack_into("<II", pkt_rb, 0, 0x67, 0x01)
                    ser.write(pkt_rb)
                    ser.flush()
            return True, f"Exit Download Mode -> Normal ({com_port})"
        except (serial.SerialException, OSError) as exc:
            return False, f"Gagal reboot {com_port}: {exc}"

    def _run_fastboot(self, args: list[str], timeout: int = 8) -> tuple[int, str, str]:
        if not self.fastboot_bin:
            return -1, "", ""
        proc = subprocess.run(
            [self.fastboot_bin, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=_NO_WINDOW,
        )
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()

    @staticmethod
    def _parse_fastboot_var(combined: str, var_name: str) -> str:
        pat = re.compile(rf"^{re.escape(var_name)}:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
        m = pat.search(combined)
        return m.group(1).strip() if m else ""

    def _scan_fastboot(self) -> list[DeviceInfo]:
        rc, out, _err = self._run_fastboot(["devices"])
        if rc != 0 or not out:
            return []
        found: list[DeviceInfo] = []
        for line in out.splitlines():
            parts = line.split()
            if len(parts) < 2 or parts[1].lower() != "fastboot":
                continue
            serial = parts[0]
            _, p_out, p_err = self._run_fastboot(["-s", serial, "getvar", "product"])
            product = self._parse_fastboot_var(f"{p_out}\n{p_err}", "product").lower()
            if product != "earth":
                continue
            _, u_out, u_err = self._run_fastboot(["-s", serial, "getvar", "unlocked"])
            unlocked = self._parse_fastboot_var(f"{u_out}\n{u_err}", "unlocked").lower()
            _, s_out, s_err = self._run_fastboot(["-s", serial, "getvar", "current-slot"])
            slot = self._parse_fastboot_var(f"{s_out}\n{s_err}", "current-slot").lower().lstrip("_") or "a"
            if unlocked == "yes":
                bl_status = BootloaderStatus.UNLOCKED
            elif unlocked == "no":
                bl_status = BootloaderStatus.LOCKED
            else:
                bl_status = BootloaderStatus.UNKNOWN
            found.append(
                DeviceInfo(
                    device_id=f"fastboot:{serial}",
                    mode=DeviceMode.FASTBOOT_MODE,
                    model="REDMI-12C-EARTH",
                    adb_serial=serial,
                    serial_number=serial,
                    bootloader_status=bl_status,
                    bootloader_detail=f"Fastboot unlocked:{unlocked or '?'}",
                    brand=DeviceBrand.XIAOMI_MTK,
                    codename="earth",
                    active_slot=slot,
                )
            )
        return found

    def check_mtk_environment(self) -> dict[str, object]:
        """Check UsbDk, MTK USB driver, fastboot.exe, adb.exe, and mtkclient availability."""
        usbdk_ok = True
        mtk_driver_ok = True
        if sys.platform == "win32":
            try:
                p_usbdk = subprocess.run(
                    ["sc", "query", "UsbDk"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=6,
                    check=False,
                    creationflags=_NO_WINDOW,
                )
                usbdk_ok = p_usbdk.returncode == 0
            except (OSError, subprocess.SubprocessError):
                usbdk_ok = False
            try:
                p_drv = subprocess.run(
                    ["pnputil", "/enum-drivers"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                    creationflags=_NO_WINDOW,
                )
                drv_txt = (p_drv.stdout or "").lower()
                mtk_driver_ok = any(k in drv_txt for k in ("mediatek", "mtk", "vcom", "preloader"))
            except (OSError, subprocess.SubprocessError):
                mtk_driver_ok = False
        else:
            usbdk_ok = True
            mtk_driver_ok = _has_linux_udev_rules("0e8d")

        adb_path = self.config.resolve_binary("adb")
        fastboot_path = self.config.resolve_binary("fastboot")
        mtk_py, mtk_script = self.config.resolve_mtkclient()
        installers = self.config.resolve_driver_installers()
        return {
            "usbdk_ok": usbdk_ok,
            "mtk_driver_ok": mtk_driver_ok,
            "adb_path": adb_path,
            "fastboot_path": fastboot_path,
            "mtk_python": mtk_py,
            "mtk_script": mtk_script,
            "usbdk_msi": installers.get("usbdk_msi"),
            "mtk_usb_exe": installers.get("mtk_usb_exe"),
            "ready_for_fastboot": bool(adb_path and fastboot_path),
            "ready_for_brom": bool(usbdk_ok and mtk_driver_ok and mtk_py and mtk_script),
        }

    def check_samsung_environment(self) -> dict[str, object]:
        """Check Samsung Android USB Driver, adb.exe, lz4.exe, and optional local installer."""
        samsung_driver_ok = True
        if sys.platform == "win32":
            try:
                p_drv = subprocess.run(
                    ["pnputil", "/enum-drivers"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                    creationflags=_NO_WINDOW,
                )
                drv_txt = (p_drv.stdout or "").lower()
                samsung_driver_ok = any(k in drv_txt for k in ("ssud", "samsung electronics", "samsung mobile"))
            except (OSError, subprocess.SubprocessError):
                samsung_driver_ok = False
        else:
            samsung_driver_ok = _has_linux_udev_rules("04e8")

        adb_path = self.config.resolve_binary("adb")
        lz4_path = self.config.resolve_binary("lz4")
        installers = self.config.resolve_driver_installers()
        return {
            "samsung_driver_ok": samsung_driver_ok,
            "adb_path": adb_path,
            "lz4_path": lz4_path,
            "samsung_usb_exe": installers.get("samsung_usb_exe"),
            "ready_for_samsung": bool(samsung_driver_ok and adb_path),
        }

    def reboot_device(self, dev: DeviceInfo, target: str = "normal") -> tuple[bool, str]:
        """Reboot a device into 'normal', 'download', or 'recovery' across ADB, Fastboot, Modem AT, or LOKE."""
        mode_target = target.strip().lower()
        if dev.mode == DeviceMode.FASTBOOT_MODE and dev.adb_serial and self.fastboot_bin:
            fb_args = ["-s", dev.adb_serial, "reboot", "bootloader"] if mode_target == "download" else ["-s", dev.adb_serial, "reboot"]
            rc, _out, _err = self._run_fastboot(fb_args, timeout=10)
            if rc == 0:
                return True, f"Fastboot reboot -> {'bootloader' if mode_target == 'download' else 'normal'}"
            return False, "Gagal reboot dari Fastboot"

        if mode_target == "download":
            if dev.mode == DeviceMode.DOWNLOAD_MODE:
                return True, "Sudah berada di Download Mode"
            if dev.brand == DeviceBrand.XIAOMI_MTK and dev.adb_serial and dev.mode == DeviceMode.ADB_NORMAL and self.adb_bin:
                proc = subprocess.run(
                    [self.adb_bin, "-s", dev.adb_serial, "reboot", "bootloader"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                    creationflags=_NO_WINDOW,
                )
                if proc.returncode == 0:
                    return True, "Reboot -> Fastboot Mode (ADB)"
            if dev.adb_serial and dev.mode == DeviceMode.ADB_NORMAL and self.reboot_adb_to_download(dev.adb_serial):
                return True, "Reboot -> Download Mode (ADB)"
            if dev.com_port and self.reboot_modem_to_download(dev.com_port):
                return True, f"Reboot -> Download Mode (Modem {dev.com_port})"
            return False, "Butuh ADB aktif atau port Modem AT untuk masuk Download Mode"

        if mode_target == "recovery":
            if dev.adb_serial and dev.mode == DeviceMode.ADB_NORMAL and self.adb_bin:
                proc = subprocess.run(
                    [self.adb_bin, "-s", dev.adb_serial, "reboot", "recovery"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                    creationflags=_NO_WINDOW,
                )
                if proc.returncode == 0:
                    return True, "Reboot -> Recovery Mode (ADB)"
            return False, "Reboot Recovery butuh koneksi ADB Normal"

        # Default: normal system reboot
        if dev.adb_serial and dev.mode == DeviceMode.ADB_NORMAL and self.adb_bin:
            proc = subprocess.run(
                [self.adb_bin, "-s", dev.adb_serial, "reboot"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
                creationflags=_NO_WINDOW,
            )
            if proc.returncode == 0:
                return True, "Reboot -> Normal System (ADB)"
        if dev.mode == DeviceMode.DOWNLOAD_MODE and dev.com_port:
            return self.exit_download_mode_loke(dev.com_port)
        return False, "Reboot Normal butuh koneksi ADB atau Download Mode COM port"

    def identify_device(self, dev: DeviceInfo) -> tuple[bool, str]:
        """Highlight physical phone on a multi-port USB hub (wake screen + vibrate + About screen + USB hub path)."""
        usb_loc = self.get_usb_location(dev)
        loc_tag = f" [USB Hub: {usb_loc}]" if usb_loc else ""

        if dev.adb_serial and dev.mode == DeviceMode.ADB_NORMAL and self.adb_bin:
            banner = self._sh_quote(
                f"PORT: {dev.display_port} | SN: {dev.display_serial} | {dev.model or '?'} BIT {dev.bit_char or '?'}"
            )
            shell_cmd = (
                "input keyevent 224 >/dev/null 2>&1; "
                "wm dismiss-keyguard >/dev/null 2>&1; "
                "(cmd vibrator_manager synced oneshot 1400 255 || cmd vibrator vibrate 1400) >/dev/null 2>&1; "
                f"cmd notification post -S bigtext -t 'ONECLICKROOT IDENTIFY' ocr_identify {banner} >/dev/null 2>&1; "
                "am start -a android.settings.DEVICE_INFO_SETTINGS >/dev/null 2>&1"
            )
            subprocess.run(
                [self.adb_bin, "-s", dev.adb_serial, "shell", shell_cmd],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
                creationflags=_NO_WINDOW,
            )
            return True, f"Layar menyala + Getar + Info HP dibuka (SN: {dev.display_serial}){loc_tag}"

        if dev.com_port or usb_loc:
            return (
                True,
                f"Mode {dev.mode.value} — Port {dev.display_port} (SN: {dev.display_serial}){loc_tag or ' [cek nomor COM]'}",
            )
        return False, f"Tidak bisa identify {dev.display_port}: izinkan USB Debugging di layar HP dulu"

    def wait_for_new_download_port(
        self,
        existing_ports: set[str],
        timeout_sec: int = 45,
        expected_serial: str = "",
    ) -> Optional[str]:
        """Wait for a Samsung Download Mode COM port to appear AND become openable by pyserial."""
        exp_sn = expected_serial.strip().upper()
        deadline = time.monotonic() + timeout_sec
        candidate_port: Optional[str] = None

        while time.monotonic() < deadline:
            for p in list_ports.comports():
                if not self._is_samsung_download_port(p):
                    continue
                if is_port_flashing(p.device):
                    continue
                usb_sn = (getattr(p, "serial_number", "") or "").strip().upper()
                if exp_sn and usb_sn and exp_sn in usb_sn:
                    candidate_port = p.device
                    break
                if p.device not in existing_ports:
                    candidate_port = p.device
                    break

            if candidate_port:
                # Wait until Windows TapiSrv / Modem PnP finishes initializing the new COM port
                if self._wait_port_openable(candidate_port, deadline=min(deadline, time.monotonic() + 15.0)):
                    return candidate_port
                return candidate_port
            time.sleep(0.8)
        return None

    @staticmethod
    def _wait_port_openable(com_port: str, deadline: float) -> bool:
        """Poll until COM port can be opened without PermissionError (TapiSrv PnP settle)."""
        lock = get_port_lock(com_port)
        while time.monotonic() < deadline:
            try:
                with lock:
                    with serial.Serial(com_port, baudrate=115200, timeout=1.0, write_timeout=1.0):
                        pass
                time.sleep(0.25)
                return True
            except (serial.SerialException, PermissionError, OSError):
                time.sleep(0.7)
        return False

    def list_download_mode_ports(self) -> set[str]:
        """Return COM port names currently in Samsung Download Mode."""
        ports: set[str] = set()
        for p in list_ports.comports():
            if self._is_samsung_download_port(p):
                ports.add(p.device)
        return ports

    # ------------------------------------------------------------------
    # 2. Serial COM Port Detection (Download Mode DVIF + Modem AT)
    # ------------------------------------------------------------------
    @staticmethod
    def _is_samsung_port(port_info: object) -> bool:
        vid = getattr(port_info, "vid", None)
        desc = (getattr(port_info, "description", "") or "").upper()
        hwid = (getattr(port_info, "hwid", "") or "").upper()
        return vid == SAMSUNG_VID or "SAMSUNG" in desc or "VID_04E8" in hwid

    @staticmethod
    def _is_samsung_download_port(port_info: object) -> bool:
        vid = getattr(port_info, "vid", None)
        pid = getattr(port_info, "pid", None)
        hwid = (getattr(port_info, "hwid", "") or "").upper()
        if vid == SAMSUNG_VID and pid in DOWNLOAD_MODE_PIDS:
            return True
        return "VID_04E8&PID_685D" in hwid

    @staticmethod
    def _is_mtk_port(port_info: object) -> bool:
        vid = getattr(port_info, "vid", None)
        pid = getattr(port_info, "pid", None)
        hwid = (getattr(port_info, "hwid", "") or "").upper()
        if vid == MTK_VID and pid in (MTK_BROM_PID, MTK_PRELOADER_PID):
            return True
        return "VID_0E8D&PID_0003" in hwid or "VID_0E8D&PID_2000" in hwid

    def _scan_serial_ports(self) -> list[DeviceInfo]:
        found: list[DeviceInfo] = []
        for p in list_ports.comports():
            if is_port_flashing(p.device):
                continue
            if not self._is_samsung_port(p):
                if self.config.detection.enable_mtk_brom and self._is_mtk_port(p):
                    pid = getattr(p, "pid", None)
                    kind = "BROM" if pid == MTK_BROM_PID or "PID_0003" in (getattr(p, "hwid", "") or "").upper() else "Preloader"
                    found.append(
                        DeviceInfo(
                            device_id=f"mtk:{p.device}",
                            mode=DeviceMode.MTK_BROM_PRELOADER,
                            model="REDMI-12C-EARTH",
                            com_port=p.device,
                            bootloader_detail=f"MTK {kind} ({p.device})",
                            brand=DeviceBrand.XIAOMI_MTK,
                            codename="earth",
                        )
                    )
                continue

            usb_serial = (getattr(p, "serial_number", "") or "").strip()
            if self._is_samsung_download_port(p):
                if self.config.detection.enable_download_dvif:
                    dev = self._probe_download_dvif(p.device, usb_serial=usb_serial)
                    if dev:
                        found.append(dev)
            elif self.config.detection.enable_modem_at:
                dev = self._probe_modem_at(p.device, usb_serial=usb_serial)
                if dev:
                    found.append(dev)
        return found

    def _probe_download_dvif(self, com_port: str, usb_serial: str = "") -> Optional[DeviceInfo]:
        """Query Samsung Download Mode device via DVIF packet over COM port."""
        if is_port_flashing(com_port):
            return None
        raw = ""
        lock = get_port_lock(com_port)
        for attempt in range(4):
            try:
                with lock:
                    with serial.Serial(com_port, baudrate=115200, timeout=1.5, write_timeout=1.5) as ser:
                        ser.reset_input_buffer()
                        ser.write(b"DVIF")
                        ser.flush()
                        time.sleep(0.18)
                        raw = ser.read(1024).decode("ascii", errors="ignore").strip()
                break
            except (serial.SerialException, PermissionError, OSError):
                if attempt == 3:
                    return None
                time.sleep(0.6)

        details = self._parse_dvif_details(raw)
        model = details["model"]
        bootloader = details["bootloader"]
        csc = details["csc"]
        serial_number = details["serial_number"] or usb_serial
        bl_status = details["bootloader_status"]
        bl_detail = details["bootloader_detail"]

        bit_char, bit_num = "", -1
        if bootloader:
            try:
                bit_char, bit_num = parse_bit_from_version(bootloader)
            except ValueError:
                pass

        return DeviceInfo(
            device_id=f"dl:{com_port}",
            mode=DeviceMode.DOWNLOAD_MODE,
            model=model,
            bootloader=bootloader,
            bit_char=bit_char,
            bit_num=bit_num,
            csc=csc,
            com_port=com_port,
            serial_number=serial_number,
            bootloader_status=bl_status,
            bootloader_detail=bl_detail,
            raw_info=raw,
        )

    def _probe_modem_at(self, com_port: str, usb_serial: str = "") -> Optional[DeviceInfo]:
        """Query Samsung Normal Mode USB Modem via AT+DEVCONINFO (no USB Debugging needed)."""
        if is_port_flashing(com_port):
            return None
        try:
            with get_port_lock(com_port):
                with serial.Serial(com_port, baudrate=115200, timeout=1.5, write_timeout=1.5) as ser:
                    ser.reset_input_buffer()
                    ser.write(b"AT+DEVCONINFO\r\n")
                    ser.flush()
                    time.sleep(0.25)
                    raw = ser.read(2048).decode("ascii", errors="ignore").strip()
        except (serial.SerialException, PermissionError, OSError):
            return None

        if "DEVCONINFO" not in raw and "MN(" not in raw:
            return None

        details = self._parse_devconinfo_details(raw)
        model = details["model"]
        bootloader = details["bootloader"]
        csc = details["csc"]
        serial_number = details["serial_number"] or usb_serial
        bl_status = details["bootloader_status"]
        bl_detail = details["bootloader_detail"]

        bit_char, bit_num = "", -1
        if bootloader:
            try:
                bit_char, bit_num = parse_bit_from_version(bootloader)
            except ValueError:
                pass

        return DeviceInfo(
            device_id=f"modem:{com_port}",
            mode=DeviceMode.MODEM_NORMAL,
            model=model,
            bootloader=bootloader,
            bit_char=bit_char,
            bit_num=bit_num,
            csc=csc,
            com_port=com_port,
            serial_number=serial_number,
            bootloader_status=bl_status,
            bootloader_detail=bl_detail,
            raw_info=raw,
        )

    @staticmethod
    def _classify_lock_value(val: str) -> BootloaderStatus:
        """Interpret OEM/BL lock flag values like OFF, OFF(U), ON, ON(L), UNLOCKED, LOCKED, 0, 1."""
        up = val.strip().upper()
        if not up:
            return BootloaderStatus.UNKNOWN
        if up in {"0", "OFF", "OFF(U)", "UNLOCK", "UNLOCKED", "FALSE"} or "UNLOCK" in up or up.startswith("OFF"):
            return BootloaderStatus.UNLOCKED
        if up in {"1", "ON", "ON(L)", "LOCK", "LOCKED", "TRUE"} or up.startswith("ON") or "LOCK" in up:
            return BootloaderStatus.LOCKED
        return BootloaderStatus.UNKNOWN

    @classmethod
    def _parse_dvif_details(cls, raw: str) -> dict[str, object]:
        """Parse DVIF response including model, version, CSC, serial number, and OEM/BL lock status."""
        kv: dict[str, str] = {}
        for key, val in re.findall(r"([A-Z0-9_]+)=([^;@#\r\n]+)", raw.upper()):
            kv[key] = val.strip()

        model = normalize_model(kv.get("MODEL", ""))
        ver = kv.get("VER", "") or kv.get("AP", "") or kv.get("BL", "")
        csc = kv.get("SALES", "") or kv.get("CSC", "")
        serial_number = kv.get("SN", "") or kv.get("SERIAL", "") or kv.get("UN", "")

        bl_status = BootloaderStatus.UNKNOWN
        bl_detail = "Cek layar DL (OEM LOCK)"
        for key in ("OEM_LOCK", "OEMLOCK", "OEM", "BL_LOCK", "BOOTLOADER_LOCK", "FLASH_LOCK"):
            if key in kv:
                parsed = cls._classify_lock_value(kv[key])
                if parsed != BootloaderStatus.UNKNOWN:
                    bl_status = parsed
                    bl_detail = f"{key}={kv[key]}"
                    break

        return {
            "model": model,
            "bootloader": ver,
            "csc": csc,
            "serial_number": serial_number,
            "bootloader_status": bl_status,
            "bootloader_detail": bl_detail,
        }

    @classmethod
    def _parse_dvif_text(cls, raw: str) -> tuple[str, str, str]:
        """Parse DVIF response like '@#MODEL=SM-A045F;VER=A045FXXS4CWL1;SALES=XID;#'."""
        d = cls._parse_dvif_details(raw)
        return str(d["model"]), str(d["bootloader"]), str(d["csc"])

    @classmethod
    def _parse_devconinfo_details(cls, raw: str) -> dict[str, object]:
        """Parse AT+DEVCONINFO response including SN and optional OEM/BL lock tags."""
        mn_match = re.search(r"MN\(([^)]+)\)", raw, re.IGNORECASE)
        ver_match = re.search(r"VER\(([^)]+)\)", raw, re.IGNORECASE)
        base_match = re.search(r"BASE\(([^)]+)\)", raw, re.IGNORECASE)
        aid_match = re.search(r"AID\(([^)]+)\)", raw, re.IGNORECASE)
        sn_match = re.search(r"SN\(([^)]+)\)", raw, re.IGNORECASE)
        un_match = re.search(r"UN\(([^)]+)\)", raw, re.IGNORECASE)

        model = normalize_model(mn_match.group(1)) if mn_match else ""
        ver_raw = ver_match.group(1) if ver_match else (base_match.group(1) if base_match else "")
        bootloader = ver_raw.split("/")[0].strip().upper() if ver_raw else ""
        csc = aid_match.group(1).strip().upper() if aid_match else ""
        serial_number = (
            sn_match.group(1).strip().upper()
            if sn_match
            else (un_match.group(1).strip().upper() if un_match else "")
        )

        bl_status = BootloaderStatus.UNKNOWN
        bl_detail = "Perlu ADB / cek layar DL"
        for tag in ("OEMLOCK", "OEM_LOCK", "BTLOCK", "BL_LOCK", "OEM"):
            m = re.search(rf"\b{tag}\(([^)]+)\)", raw, re.IGNORECASE)
            if m:
                parsed = cls._classify_lock_value(m.group(1))
                if parsed != BootloaderStatus.UNKNOWN:
                    bl_status = parsed
                    bl_detail = f"{tag}={m.group(1).strip().upper()}"
                    break

        return {
            "model": model,
            "bootloader": bootloader,
            "csc": csc,
            "serial_number": serial_number,
            "bootloader_status": bl_status,
            "bootloader_detail": bl_detail,
        }

    @classmethod
    def _parse_devconinfo(cls, raw: str) -> tuple[str, str, str]:
        """Parse AT+DEVCONINFO response."""
        d = cls._parse_devconinfo_details(raw)
        return str(d["model"]), str(d["bootloader"]), str(d["csc"])
