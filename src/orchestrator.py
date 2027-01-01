"""Parallel mass-flashing orchestrator with anti-rollback safety and JSONL logging."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .backends import create_backend
from .backends.base import FlashBackend, FlashError
from .backends.mtk_earth_cli import MtkEarthBackend
from .config import AppConfig
from .detector import HybridDetector
from .firmware_manager import FirmwareManager
from .models import TERMINAL_JOB_STATUSES, BootloaderStatus, DeviceBrand, DeviceInfo, DeviceMode, FlashJob, JobStatus


class MassFlashOrchestrator:
    """Coordinates parallel flashing across multiple USB ports/devices."""

    def __init__(
        self,
        config: AppConfig,
        detector: Optional[HybridDetector] = None,
        fw_manager: Optional[FirmwareManager] = None,
        backend: Optional[FlashBackend] = None,
    ) -> None:
        self.config = config
        self.detector = detector or HybridDetector(config)
        self.fw_manager = fw_manager or FirmwareManager(config)
        self.backend = backend or create_backend(config)
        self._earth_backend: Optional[MtkEarthBackend] = None

        self._lock = threading.Lock()
        self._reboot_lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._jobs: dict[str, FlashJob] = {}
        self._futures: dict[str, Future[None]] = {}
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, config.flashing.max_workers),
            thread_name_prefix="flash-worker",
        )

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_path: Path = config.logs_dir / f"session_{ts}.jsonl"

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def reset_cancel(self) -> None:
        self._cancel_event.clear()

    def get_jobs_snapshot(self) -> list[FlashJob]:
        with self._lock:
            return list(self._jobs.values())

    def submit_device(self, device: DeviceInfo, *, force_retry: bool = False) -> Optional[FlashJob]:
        """Register and queue a detected device if not already active."""
        with self._lock:
            existing = self._jobs.get(device.device_id)
            if existing and existing.status not in TERMINAL_JOB_STATUSES:
                return None
            if existing and existing.status == JobStatus.DONE and not force_retry:
                return None

            job = FlashJob(device=device, status=JobStatus.DETECTED, started_at=time.time())
            self._jobs[device.device_id] = job
            fut = self._executor.submit(self._process_job, job)
            self._futures[device.device_id] = fut
            return job

    def stop_pending(self) -> int:
        """Signal stop to pending/pre-flash jobs without aborting in-flight serial partition writes."""
        self._cancel_event.set()
        cancelled_n = 0
        to_log: list[FlashJob] = []
        with self._lock:
            for dev_id, fut in list(self._futures.items()):
                job = self._jobs.get(dev_id)
                if fut.cancel() and job is not None and job.status not in TERMINAL_JOB_STATUSES:
                    job.status = JobStatus.CANCELLED
                    job.message = "Antrean dihentikan (Stop Queue)"
                    job.error = job.message
                    job.finished_at = time.time()
                    cancelled_n += 1
                    to_log.append(job)
        for job in to_log:
            self._write_log(job)
        return cancelled_n

    def wait_all(self) -> list[FlashJob]:
        """Block until all currently submitted jobs complete."""
        with self._lock:
            futures = list(self._futures.values())
        for fut in futures:
            fut.result()
        return self.get_jobs_snapshot()

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait)

    # ------------------------------------------------------------------
    # Worker Pipeline
    # ------------------------------------------------------------------
    def _update_job(
        self,
        job: FlashJob,
        *,
        status: Optional[JobStatus] = None,
        progress: Optional[float] = None,
        message: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        with self._lock:
            if status is not None:
                job.status = status
            if progress is not None:
                job.progress = progress
            if message is not None:
                job.message = message
            if error is not None:
                job.error = error

    def _abort_if_cancelled(self, job: FlashJob) -> bool:
        if not self._cancel_event.is_set():
            return False
        msg = "Dihentikan sebelum flash (Stop Queue)"
        self._update_job(job, status=JobStatus.CANCELLED, message=msg, error=msg)
        return True

    def _process_job(self, job: FlashJob) -> None:
        dev = job.device
        try:
            if self._abort_if_cancelled(job):
                return

            if dev.brand == DeviceBrand.XIAOMI_MTK:
                self._process_xiaomi_mtk_job(job)
                return

            if dev.mode == DeviceMode.ADB_UNAUTHORIZED and not dev.com_port:
                msg = "USB Debugging belum diizinkan — klik 'Allow/Izinkan' di layar HP lalu scan ulang"
                self._update_job(job, status=JobStatus.SKIPPED, progress=0.0, message=msg, error=msg)
                return

            if (
                dev.bootloader_status == BootloaderStatus.LOCKED
                and self.config.flashing.ap_mode == "root"
                and self.backend.name != "dry_run"
            ):
                msg = "Bootloader LOCKED — unlock bootloader dulu (atau pilih AP Bawaan/Stock untuk non-root)"
                self._update_job(job, status=JobStatus.SKIPPED, progress=0.0, message=msg, error=msg)
                return

            self._update_job(job, status=JobStatus.MATCHING_FW, progress=2.0, message="Matching firmware & BIT")
            fw, reason = self.fw_manager.match_firmware(dev.model, dev.bit_num)
            if fw is None:
                self._update_job(
                    job,
                    status=JobStatus.SKIPPED,
                    progress=0.0,
                    message=reason,
                    error=reason,
                )
                return

            if (
                not fw.is_stock_ap
                and dev.bootloader_status == BootloaderStatus.LOCKED
                and self.backend.name != "dry_run"
            ):
                msg = "Bootloader LOCKED — Custom AP Patched butuh BL UNLOCKED (pilih AP Bawaan untuk non-root)"
                self._update_job(job, status=JobStatus.SKIPPED, progress=0.0, message=msg, error=msg)
                return

            with self._lock:
                job.firmware = fw

            if self._abort_if_cancelled(job):
                return

            # Ensure device is in Download Mode (auto-reboot from normal powered-on state)
            if self.backend.name != "dry_run" and dev.mode != DeviceMode.DOWNLOAD_MODE:
                if dev.mode == DeviceMode.ADB_NORMAL and dev.adb_serial:
                    self._update_job(
                        job,
                        status=JobStatus.REBOOTING_DL,
                        progress=5.0,
                        message="HP nyala normal -> Auto-reboot ke Download Mode (ADB)...",
                    )
                    com_port = self._reboot_normal_and_capture_port(
                        adb_serial=dev.adb_serial,
                        modem_port=dev.com_port,
                        expected_serial=dev.serial_number,
                    )
                    if not com_port:
                        raise FlashError("Timeout menunggu COM port Download Mode setelah reboot ADB.")
                    dev.com_port = com_port
                    dev.mode = DeviceMode.DOWNLOAD_MODE
                elif dev.com_port and dev.mode in (DeviceMode.MODEM_NORMAL, DeviceMode.ADB_UNAUTHORIZED):
                    self._update_job(
                        job,
                        status=JobStatus.REBOOTING_DL,
                        progress=5.0,
                        message=f"HP nyala normal -> Auto-reboot ke Download Mode (AT {dev.com_port})...",
                    )
                    com_port = self._reboot_normal_and_capture_port(
                        adb_serial=None,
                        modem_port=dev.com_port,
                        expected_serial=dev.serial_number,
                    )
                    if not com_port:
                        raise FlashError(
                            "HP tidak masuk Download Mode via Modem AT. Aktifkan USB Debugging (ADB) di HP."
                        )
                    dev.com_port = com_port
                    dev.mode = DeviceMode.DOWNLOAD_MODE

                if dev.com_port and dev.mode == DeviceMode.DOWNLOAD_MODE:
                    # Verify DVIF on captured Download Mode port to ensure exact BIT/Model match
                    dl_probe = self.detector._probe_download_dvif(dev.com_port)
                    if dl_probe and dl_probe.bit_num >= 0 and dl_probe.bit_num != dev.bit_num:
                        dev.model = dl_probe.model or dev.model
                        dev.bootloader = dl_probe.bootloader or dev.bootloader
                        dev.bit_char = dl_probe.bit_char
                        dev.bit_num = dl_probe.bit_num
                        fw_recheck, reason_recheck = self.fw_manager.match_firmware(dev.model, dev.bit_num)
                        if fw_recheck is None:
                            raise FlashError(f"Port {dev.com_port} BIT mismatch: {reason_recheck}")
                        with self._lock:
                            job.firmware = fw_recheck
                            fw = fw_recheck

            if self._abort_if_cancelled(job):
                return

            mode_label = "Stock" if fw.is_stock_ap else "Root"
            self._update_job(
                job,
                status=JobStatus.FLASHING,
                progress=8.0,
                message=f"Flashing {fw.model} BIT_{fw.bit_char} [{mode_label} + {fw.active_csc_slot}] ({self.backend.name})",
            )

            def on_progress(pct: float, msg: str) -> None:
                self._update_job(job, progress=pct, message=msg)

            self.backend.flash(dev, fw, on_progress)
            if self.config.flashing.quick_root_only:
                done_detail = "Quick Stock boot+vbmeta" if fw.is_stock_ap else "Quick Root boot+vbmeta"
            else:
                ap_tag = "Stock Non-Root" if fw.is_stock_ap else "Rooted"
                csc_tag = "HOME_CSC kept" if fw.active_csc_slot == "HOME_CSC" else "CSC Wiped"
                done_detail = f"{ap_tag} • {csc_tag}"
            self._update_job(job, status=JobStatus.DONE, progress=100.0, message=f"DONE ({done_detail})")
        except Exception as exc:  # noqa: BLE001
            self._update_job(
                job,
                status=JobStatus.FAILED,
                message=f"ERROR: {exc}",
                error=str(exc),
            )
        finally:
            job.finished_at = time.time()
            self._write_log(job)

    def _process_xiaomi_mtk_job(self, job: FlashJob) -> None:
        """Isolated pipeline for Xiaomi Redmi 12C (earth, MT6768); never alters Samsung path."""
        dev = job.device
        if self.backend.name == "dry_run":
            self._update_job(job, status=JobStatus.MATCHING_FW, progress=15.0, message="Dry-Run matching Redmi 12C...")
            time.sleep(0.1)
            if self._abort_if_cancelled(job):
                return
            self._update_job(job, status=JobStatus.FLASHING, progress=60.0, message="Dry-Run flash LK/boot/vbmeta (earth)...")
            time.sleep(0.1)
            self._update_job(job, status=JobStatus.DONE, progress=100.0, message="DONE (Dry-Run Redmi 12C)")
            return

        self._update_job(
            job,
            status=JobStatus.MATCHING_FW,
            progress=4.0,
            message=f"Matching cache Redmi 12C ({dev.os_incremental or 'auto-dump'})...",
        )
        earth_fw = self.fw_manager.match_earth_firmware(dev.os_incremental)
        if self._earth_backend is None:
            self._earth_backend = MtkEarthBackend(self.config)

        if self._abort_if_cancelled(job):
            return

        mode_label = (
            "Stock/Rescue"
            if self.config.flashing.ap_mode == "stock"
            else ("Fast Root Cached" if (earth_fw and earth_fw.has_fast_root_set) else "Auto-Dump & Root")
        )
        self._update_job(
            job,
            status=JobStatus.FLASHING,
            progress=8.0,
            message=f"Redmi 12C [{mode_label}] ({self._earth_backend.name})",
        )

        def on_progress(pct: float, msg: str) -> None:
            self._update_job(job, progress=pct, message=msg)

        detail = self._earth_backend.flash_earth(
            dev,
            earth_fw,
            on_progress,
            cancel_event=self._cancel_event,
        )
        self._update_job(job, status=JobStatus.DONE, progress=100.0, message=f"DONE ({detail})")

    def _reboot_normal_and_capture_port(
        self,
        adb_serial: Optional[str],
        modem_port: Optional[str],
        expected_serial: str = "",
    ) -> Optional[str]:
        """Serialize Normal->Download reboot port capture so parallel devices map to the right COM port."""
        with self._reboot_lock:
            before_ports = self.detector.list_download_mode_ports()
            triggered = False
            if adb_serial:
                triggered = self.detector.reboot_adb_to_download(adb_serial)
            if not triggered and modem_port:
                triggered = self.detector.reboot_modem_to_download(modem_port)
            if not triggered:
                return None
            return self.detector.wait_for_new_download_port(
                before_ports,
                timeout_sec=self.config.flashing.reboot_download_timeout,
                expected_serial=expected_serial,
            )

    def _write_log(self, job: FlashJob) -> None:
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "device_id": job.device.device_id,
            "port": job.device.display_port,
            "serial_number": job.device.display_serial,
            "model": job.device.model,
            "bootloader": job.device.bootloader,
            "bootloader_status": job.device.bootloader_status.value,
            "bit": job.device.bit_char or job.device.bit_num,
            "csc": job.device.csc,
            "firmware_folder": str(job.firmware.folder) if job.firmware else "",
            "backend": self.backend.name,
            "status": job.status.value,
            "duration_sec": round(max(0.0, job.finished_at - job.started_at), 2),
            "message": job.message,
            "error": job.error,
        }
        with self._lock:
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
