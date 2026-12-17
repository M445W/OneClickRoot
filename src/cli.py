"""OneClickRoot CLI & GUI entrypoint - Mass-Root Automation for Samsung Galaxy A04 (Auto-BIT + HOME_CSC)."""

from __future__ import annotations

import argparse
import io
import sys
import time

if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

from rich.console import Console
from rich.live import Live

from .backends import BACKENDS, create_backend
from .config import load_config
from .dashboard import build_jobs_table, print_firmware_table, print_scan_table
from .detector import HybridDetector
from .firmware_manager import FirmwareManager
from .models import TERMINAL_JOB_STATUSES, BootloaderStatus, DeviceInfo, DeviceMode
from .orchestrator import MassFlashOrchestrator

console = Console()


def cmd_check_firmware(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    fw_mgr = FirmwareManager(cfg)
    print_firmware_table(console, fw_mgr.list_available(), fw_mgr.warnings)
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    fw_mgr = FirmwareManager(cfg)
    detector = HybridDetector(cfg)
    devices = detector.scan_all()
    matches = [fw_mgr.match_firmware(d.model, d.bit_num) for d in devices]
    print_scan_table(console, devices, matches)
    return 0


def _build_simulated_devices() -> list[DeviceInfo]:
    """Generate sample Samsung A04 devices across BIT 1, 4, 7 for --simulate-devices."""
    return [
        DeviceInfo(
            device_id="dl:COM11",
            mode=DeviceMode.DOWNLOAD_MODE,
            model="SM-A045F",
            bootloader="A045FXXU1AVI4",
            bit_char="1",
            bit_num=1,
            csc="XID",
            com_port="COM11",
            serial_number="R9JT10001A",
            bootloader_status=BootloaderStatus.UNLOCKED,
            bootloader_detail="OEM=OFF",
        ),
        DeviceInfo(
            device_id="adb:R9JT20001A",
            mode=DeviceMode.ADB_NORMAL,
            model="SM-A045F",
            bootloader="A045FXXS4CWL1",
            bit_char="4",
            bit_num=4,
            csc="XID",
            adb_serial="R9JT20001A",
            serial_number="R9JT20001A",
            bootloader_status=BootloaderStatus.LOCKED,
            bootloader_detail="flash.locked=1",
        ),
        DeviceInfo(
            device_id="dl:COM13",
            mode=DeviceMode.DOWNLOAD_MODE,
            model="SM-A045F",
            bootloader="A045FXXS7DXJ2",
            bit_char="7",
            bit_num=7,
            csc="XID",
            com_port="COM13",
            serial_number="R9JT30001A",
            bootloader_status=BootloaderStatus.UNKNOWN,
            bootloader_detail="Cek layar DL (OEM LOCK)",
        ),
    ]


def cmd_flash(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if args.workers:
        cfg.flashing.max_workers = args.workers

    backend_name = "dry_run" if args.dry_run else (args.backend or cfg.backend)
    backend = create_backend(cfg, override=backend_name)
    fw_mgr = FirmwareManager(cfg)
    detector = HybridDetector(cfg)

    devices = _build_simulated_devices() if args.simulate_devices else detector.scan_all()
    if not devices:
        console.print("[yellow]No Samsung devices detected.[/yellow]")
        return 1

    matches = [fw_mgr.match_firmware(d.model, d.bit_num) for d in devices]
    print_scan_table(console, devices, matches)

    if not args.yes and not args.dry_run:
        ans = input(f"\nStart parallel flash on {len(devices)} device(s) using '{backend.name}'? [y/N]: ").strip().lower()
        if ans != "y":
            console.print("[yellow]Aborted.[/yellow]")
            return 0

    orch = MassFlashOrchestrator(cfg, detector=detector, fw_manager=fw_mgr, backend=backend)
    for dev in devices:
        orch.submit_device(dev)

    with Live(build_jobs_table(orch.get_jobs_snapshot(), backend.name), console=console, refresh_per_second=6) as live:
        while True:
            jobs = orch.get_jobs_snapshot()
            live.update(build_jobs_table(jobs, backend.name))
            if jobs and all(j.status in TERMINAL_JOB_STATUSES for j in jobs):
                break
            time.sleep(0.15)

    orch.wait_all()
    orch.shutdown()
    console.print(f"\n[dim]Session log saved:[/dim] {orch.log_path}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if args.workers:
        cfg.flashing.max_workers = args.workers

    backend_name = "dry_run" if args.dry_run else (args.backend or cfg.backend)
    backend = create_backend(cfg, override=backend_name)
    fw_mgr = FirmwareManager(cfg)
    detector = HybridDetector(cfg)
    orch = MassFlashOrchestrator(cfg, detector=detector, fw_manager=fw_mgr, backend=backend)

    console.print(f"[bold cyan]Watch mode active[/bold cyan] (backend={backend.name}, Ctrl+C to stop)")
    try:
        with Live(build_jobs_table([], backend.name), console=console, refresh_per_second=4) as live:
            while True:
                for dev in detector.scan_all():
                    orch.submit_device(dev)
                live.update(build_jobs_table(orch.get_jobs_snapshot(), backend.name))
                time.sleep(cfg.detection.poll_interval_sec)
    except KeyboardInterrupt:
        console.print("\n[yellow]Stopping watch mode...[/yellow]")
    finally:
        orch.shutdown()
        console.print(f"[dim]Session log saved:[/dim] {orch.log_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oneclickroot",
        description="Mass-Root Automation for Samsung Galaxy A04 (Auto-BIT + HOME_CSC)",
    )
    parser.add_argument("-c", "--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--gui", action="store_true", help="Launch Desktop GUI")
    parser.add_argument("--self-test-gui", action="store_true", help=argparse.SUPPRESS)

    sub = parser.add_subparsers(dest="command", required=False)

    sub.add_parser("check-firmware", help="Verify firmware folders, BIT mapping, and HOME_CSC safety")
    sub.add_parser("scan", help="Scan connected Samsung devices (Hybrid: ADB / Modem AT / Download DVIF)")

    p_flash = sub.add_parser("flash", help="Flash all currently connected devices in parallel")
    p_flash.add_argument("--dry-run", action="store_true", help="Simulate flashing safely without touching phones")
    p_flash.add_argument("--simulate-devices", action="store_true", help="Use mock A04 devices (with --dry-run)")
    p_flash.add_argument("--backend", choices=sorted(BACKENDS), help="Override flasher backend")
    p_flash.add_argument("--workers", type=int, help="Override max parallel workers")
    p_flash.add_argument("-y", "--yes", action="store_true", help="Skip confirmation prompt")

    p_watch = sub.add_parser("watch", help="Continuous hot-plug watch mode for mass USB hub flashing")
    p_watch.add_argument("--dry-run", action="store_true", help="Simulate flashing safely")
    p_watch.add_argument("--backend", choices=sorted(BACKENDS), help="Override flasher backend")
    p_watch.add_argument("--workers", type=int, help="Override max parallel workers")

    return parser


def cmd_interactive(config_path: str) -> int:
    """Interactive menu when launched via double-click (.exe) with no arguments."""
    while True:
        console.print("\n[bold cyan]=== OneClickRoot Samsung A04 (Auto-BIT + HOME_CSC) ===[/bold cyan]")
        console.print("[1] Scan Devices (Serial Number, BIT, Bootloader Unlock Status)")
        console.print("[2] Check Firmware (Validasi BIT & HOME_CSC)")
        console.print("[3] Flash All Connected Devices (Parallel)")
        console.print("[4] Watch Mode (Auto-Flash USB Hub)")
        console.print("[5] Dry-Run Simulation (Aman)")
        console.print("[0] Exit")
        try:
            choice = input("\nPilih menu [0-5]: ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0

        if choice == "0":
            return 0
        if choice == "1":
            cmd_scan(argparse.Namespace(config=config_path))
        elif choice == "2":
            cmd_check_firmware(argparse.Namespace(config=config_path))
        elif choice == "3":
            cmd_flash(
                argparse.Namespace(
                    config=config_path,
                    dry_run=False,
                    simulate_devices=False,
                    backend=None,
                    workers=None,
                    yes=False,
                )
            )
        elif choice == "4":
            cmd_watch(
                argparse.Namespace(
                    config=config_path,
                    dry_run=False,
                    backend=None,
                    workers=None,
                )
            )
        elif choice == "5":
            cmd_flash(
                argparse.Namespace(
                    config=config_path,
                    dry_run=True,
                    simulate_devices=True,
                    backend="dry_run",
                    workers=None,
                    yes=True,
                )
            )
        else:
            console.print("[yellow]Pilihan tidak valid.[/yellow]")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test_gui:
        from .gui import launch_gui

        return launch_gui(config_path=args.config, self_test=True)
    if args.gui or args.command is None:
        from .gui import launch_gui

        return launch_gui(config_path=args.config, self_test=False)
    if args.command == "check-firmware":
        return cmd_check_firmware(args)
    if args.command == "scan":
        return cmd_scan(args)
    if args.command == "flash":
        return cmd_flash(args)
    if args.command == "watch":
        return cmd_watch(args)
    return 1


def main_gui(argv: list[str] | None = None) -> int:
    """Dedicated GUI entrypoint for Linux desktop (.desktop / oneclickroot-gui)."""
    parser = argparse.ArgumentParser(prog="oneclickroot-gui", add_help=True)
    parser.add_argument("-c", "--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--self-test-gui", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    from .gui import launch_gui

    return launch_gui(config_path=args.config, self_test=args.self_test_gui)


if __name__ == "__main__":
    sys.exit(main())
