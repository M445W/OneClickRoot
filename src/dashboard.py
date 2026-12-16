"""Rich TUI dashboard and summary tables for OneClickRoot."""

from __future__ import annotations

from rich.console import Console
from rich.table import Table

from .models import BootloaderStatus, DeviceInfo, FirmwareSet, FlashJob, JobStatus, MagiskAppStatus, RootStatus

STATUS_STYLE: dict[JobStatus, str] = {
    JobStatus.DETECTED: "cyan",
    JobStatus.REBOOTING_DL: "yellow",
    JobStatus.MATCHING_FW: "blue",
    JobStatus.FLASHING: "bold magenta",
    JobStatus.DONE: "bold green",
    JobStatus.SKIPPED: "bold yellow",
    JobStatus.FAILED: "bold red",
    JobStatus.CANCELLED: "yellow",
}


def format_bootloader_status(dev: DeviceInfo) -> str:
    if dev.bootloader_status == BootloaderStatus.UNLOCKED:
        suffix = f" ({dev.bootloader_detail})" if dev.bootloader_detail else ""
        return f"[bold green]UNLOCKED[/bold green]{suffix}"
    if dev.bootloader_status == BootloaderStatus.LOCKED:
        suffix = f" ({dev.bootloader_detail})" if dev.bootloader_detail else ""
        return f"[bold red]LOCKED[/bold red]{suffix}"
    suffix = f" ({dev.bootloader_detail})" if dev.bootloader_detail else ""
    return f"[yellow]UNKNOWN[/yellow]{suffix}"


def build_jobs_table(jobs: list[FlashJob], backend_name: str) -> Table:
    table = Table(
        title=f"OneClickRoot Mass-Flash Dashboard [backend: {backend_name}]",
        expand=True,
    )
    table.add_column("Port / ID", style="cyan", no_wrap=True)
    table.add_column("Serial", no_wrap=True)
    table.add_column("Mode", no_wrap=True)
    table.add_column("Model", no_wrap=True)
    table.add_column("BIT", justify="center", no_wrap=True)
    table.add_column("BL Status", no_wrap=True)
    table.add_column("Firmware", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    table.add_column("Progress", justify="right", no_wrap=True)
    table.add_column("Message")

    if not jobs:
        table.add_row("-", "-", "-", "-", "-", "-", "-", "IDLE", "-", "Waiting for Samsung A04 devices...")
        return table

    for job in jobs:
        style = STATUS_STYLE.get(job.status, "white")
        fw_label = f"BIT_{job.firmware.bit_char}" if job.firmware else "-"
        bit_label = job.device.bit_char if job.device.bit_char else "?"
        bl_short = (
            "[bold green]UNLOCKED[/bold green]"
            if job.device.bootloader_status == BootloaderStatus.UNLOCKED
            else (
                "[bold red]LOCKED[/bold red]"
                if job.device.bootloader_status == BootloaderStatus.LOCKED
                else "[yellow]UNKNOWN[/yellow]"
            )
        )
        table.add_row(
            job.device.display_port,
            job.device.display_serial,
            job.device.mode.value,
            job.device.model or "?",
            bit_label,
            bl_short,
            fw_label,
            f"[{style}]{job.status.value}[/{style}]",
            f"{job.progress:5.1f}%",
            job.message,
        )
    return table


def print_firmware_table(console: Console, items: list[FirmwareSet], warnings: list[str]) -> None:
    table = Table(title="Indexed Firmware Repository (HOME_CSC Guard Active)")
    table.add_column("Model", style="cyan")
    table.add_column("BIT", justify="center", style="bold green")
    table.add_column("BL")
    table.add_column("AP (Root/Patched)")
    table.add_column("AP (Stock)")
    table.add_column("CP")
    table.add_column("HOME_CSC")
    table.add_column("CSC (Wipe)")

    for fw in items:
        table.add_row(
            fw.model,
            fw.bit_char,
            fw.bl_path.name if fw.bl_path else "-",
            fw.ap_patched_path.name if fw.ap_patched_path else "-",
            fw.ap_stock_path.name if fw.ap_stock_path else "-",
            fw.cp_path.name if fw.cp_path else "-",
            fw.home_csc_path.name if fw.home_csc_path else "-",
            fw.csc_wipe_path.name if fw.csc_wipe_path else "-",
        )
    if not items:
        table.add_row("-", "-", "-", "-", "-", "-", "-", "No valid firmware found")

    console.print(table)
    for w in warnings:
        console.print(f"[yellow]WARN:[/yellow] {w}")


def format_root_status(dev: DeviceInfo) -> str:
    if dev.root_status == RootStatus.ROOTED:
        suffix = f" ({dev.root_detail})" if dev.root_detail else ""
        return f"[bold green]ROOTED[/bold green]{suffix}"
    if dev.root_status == RootStatus.NOT_ROOTED:
        return "[red]BELUM ROOT[/red]"
    return "[yellow]UNKNOWN[/yellow]"


def format_magisk_app_status(dev: DeviceInfo) -> str:
    if dev.magisk_app_status == MagiskAppStatus.INSTALLED:
        return f"[bold green]{dev.magisk_app_detail or 'INSTALLED'}[/bold green]"
    if dev.magisk_app_status == MagiskAppStatus.NOT_INSTALLED:
        return "[yellow]BELUM ADA[/yellow]"
    return "[dim]-[/dim]"


def print_scan_table(console: Console, devices: list[DeviceInfo], matches: list[tuple[Optional[FirmwareSet], str]]) -> None:
    table = Table(title="Detected Samsung Devices (Hybrid Scan)")
    table.add_column("Port / ID", style="cyan")
    table.add_column("Serial Number", style="bold white")
    table.add_column("Mode")
    table.add_column("Model")
    table.add_column("Bootloader")
    table.add_column("BIT", justify="center", style="bold cyan")
    table.add_column("BL Unlock Status")
    table.add_column("Root Status")
    table.add_column("Kitsune/Magisk")
    table.add_column("CSC")
    table.add_column("Match Status")

    for dev, (fw, reason) in zip(devices, matches):
        status = f"[green]READY ({fw.folder.name})[/green]" if fw else f"[yellow]{reason}[/yellow]"
        if dev.bootloader_status == BootloaderStatus.LOCKED:
            status = "[red]LOCKED (Unlock BL dulu)[/red]"
        table.add_row(
            dev.display_port,
            dev.display_serial,
            dev.mode.value,
            dev.model or "?",
            dev.bootloader or "?",
            dev.bit_char or "?",
            format_bootloader_status(dev),
            format_root_status(dev),
            format_magisk_app_status(dev),
            dev.csc or "-",
            status,
        )
    if not devices:
        table.add_row("-", "-", "-", "-", "-", "-", "-", "-", "-", "-", "No Samsung devices detected")

    console.print(table)
