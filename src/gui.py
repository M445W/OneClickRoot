"""Modern Dark Desktop GUI for OneClickRoot (Samsung Galaxy A04 Auto-BIT + HOME_CSC)."""

from __future__ import annotations

import ctypes
import os
import queue
import threading
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Optional

from .backends import BACKENDS, create_backend
from .config import AppConfig, load_config
from .detector import HybridDetector
from .firmware_manager import FirmwareManager
from .models import BootloaderStatus, DeviceInfo, DeviceMode, FirmwareSet, FlashJob, JobStatus, MagiskAppStatus, RootStatus
from .orchestrator import MassFlashOrchestrator
from .port_locks import detect_conflicting_flasher_apps

# Palette (Dark Slate)
BG_MAIN = "#0f172a"
BG_CARD = "#1e293b"
BG_INPUT = "#0b1120"
BG_HOVER = "#334155"
FG_PRIMARY = "#f8fafc"
FG_MUTED = "#94a3b8"
ACCENT_BLUE = "#0284c7"
ACCENT_BLUE_HOVER = "#0369a1"
ACCENT_GREEN = "#16a34a"
ACCENT_AMBER = "#d97706"
ACCENT_RED = "#dc2626"


def _enable_high_dpi() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def build_simulated_devices() -> list[DeviceInfo]:
    """Sample Samsung A04 devices showing Serial Number, BIT, and Bootloader Unlock states."""
    return [
        DeviceInfo(
            device_id="dl:COM11",
            mode=DeviceMode.DOWNLOAD_MODE,
            model="SM-A045F",
            bootloader="A045FXXU1BWD1",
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
            bootloader="A045FXXS4CWK2",
            bit_char="4",
            bit_num=4,
            csc="XID",
            adb_serial="R9JT20001A",
            serial_number="R9JT20001A",
            bootloader_status=BootloaderStatus.LOCKED,
            bootloader_detail="flash.locked=1",
            root_status=RootStatus.NOT_ROOTED,
            root_detail="Belum root",
            magisk_app_status=MagiskAppStatus.NOT_INSTALLED,
            magisk_app_detail="Belum terinstall",
        ),
        DeviceInfo(
            device_id="dl:COM13",
            mode=DeviceMode.DOWNLOAD_MODE,
            model="SM-A045F",
            bootloader="A045FXXU3CWG1",
            bit_char="3",
            bit_num=3,
            csc="XID",
            com_port="COM13",
            serial_number="R9JT30001A",
            bootloader_status=BootloaderStatus.UNLOCKED,
            bootloader_detail="OEM=OFF",
        ),
    ]


class OneClickRootGUI:
    """Windows Desktop Application for OneClickRoot."""

    def __init__(self, root: tk.Tk, config_path: str = "config.yaml", self_test: bool = False) -> None:
        self.root = root
        self.config_path = config_path
        self.self_test = self_test

        self.cfg: AppConfig = load_config(config_path)
        self.fw_mgr = FirmwareManager(self.cfg)
        self.detector = HybridDetector(self.cfg)

        self.devices: list[DeviceInfo] = []
        self.orch: Optional[MassFlashOrchestrator] = None
        self.is_scanning = False
        self.is_flashing = False
        self.watch_active = False
        self._last_job_states: dict[str, tuple[str, str]] = {}
        self._last_wifi_ssid = ""
        self._last_wifi_pass = ""
        self._last_wifi_sec = "auto"
        self._ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self._configure_window()
        self._configure_styles()
        self._build_layout()

        self._refresh_firmware_tab()
        self._log("Aplikasi siap. Klik 'Scan Devices' untuk deteksi Serial Number, BIT & Status Bootloader.")

        self.root.after(150, self._poll_ui_tick)
        if self.self_test:
            self.root.after(250, self._run_self_test)
        else:
            self.root.after(300, self.on_scan_clicked)

    # ------------------------------------------------------------------
    # Window & Theme Styling
    # ------------------------------------------------------------------
    def _configure_window(self) -> None:
        self.root.title("OneClickRoot — Samsung Galaxy A04 (Auto-BIT + Bootloader Detector + HOME_CSC)")
        self.root.geometry("1260x760")
        self.root.minsize(1040, 620)
        self.root.configure(bg=BG_MAIN)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")

        style.configure(".", background=BG_MAIN, foreground=FG_PRIMARY, font=("Segoe UI", 10))
        style.configure("TFrame", background=BG_MAIN)
        style.configure("Card.TFrame", background=BG_CARD)
        style.configure("TLabel", background=BG_MAIN, foreground=FG_PRIMARY)
        style.configure("CardTitle.TLabel", background=BG_CARD, foreground=FG_MUTED, font=("Segoe UI", 9))
        style.configure("CardValue.TLabel", background=BG_CARD, foreground=FG_PRIMARY, font=("Segoe UI Semibold", 15))
        style.configure("Header.TLabel", background=BG_MAIN, foreground=FG_PRIMARY, font=("Segoe UI Semibold", 16))
        style.configure("SubHeader.TLabel", background=BG_MAIN, foreground=FG_MUTED, font=("Segoe UI", 9))

        # Notebook tabs
        style.configure("TNotebook", background=BG_MAIN, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=BG_CARD,
            foreground=FG_MUTED,
            padding=(16, 8),
            font=("Segoe UI Semibold", 10),
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", ACCENT_BLUE), ("active", BG_HOVER)],
            foreground=[("selected", "#ffffff"), ("active", FG_PRIMARY)],
        )

        # Treeview tables
        style.configure(
            "Treeview",
            background=BG_CARD,
            fieldbackground=BG_CARD,
            foreground=FG_PRIMARY,
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Treeview.Heading",
            background="#0b1120",
            foreground="#cbd5e1",
            padding=(8, 7),
            font=("Segoe UI Semibold", 9),
            borderwidth=0,
        )
        style.map(
            "Treeview",
            background=[("selected", "#1d4ed8")],
            foreground=[("selected", "#ffffff")],
        )

        # Progressbar & Combobox
        style.configure(
            "Cyan.Horizontal.TProgressbar",
            troughcolor=BG_CARD,
            background="#38bdf8",
            bordercolor=BG_CARD,
            lightcolor="#38bdf8",
            darkcolor="#0284c7",
            thickness=14,
        )
        style.configure(
            "TCombobox",
            fieldbackground=BG_CARD,
            background=BG_HOVER,
            foreground=FG_PRIMARY,
            arrowcolor=FG_PRIMARY,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG_CARD)],
            foreground=[("readonly", FG_PRIMARY)],
            selectbackground=[("readonly", BG_CARD)],
            selectforeground=[("readonly", FG_PRIMARY)],
        )

    # ------------------------------------------------------------------
    # UI Layout Construction
    # ------------------------------------------------------------------
    def _make_btn(
        self,
        parent: tk.Widget,
        text: str,
        command: object,
        bg: str = BG_CARD,
        hover_bg: str = BG_HOVER,
        fg: str = "#ffffff",
        width: int = 0,
    ) -> tk.Button:
        btn = tk.Button(
            parent,
            text=text,
            command=command,  # type: ignore[arg-type]
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=14,
            pady=7,
            cursor="hand2",
            font=("Segoe UI Semibold", 10),
            width=width,
        )
        btn.bind("<Enter>", lambda _e: btn.configure(bg=hover_bg) if str(btn["state"]) == "normal" else None)
        btn.bind("<Leave>", lambda _e: btn.configure(bg=bg) if str(btn["state"]) == "normal" else None)
        return btn

    def _build_layout(self) -> None:
        # 1. Top Header
        header = ttk.Frame(self.root, padding=(18, 14, 18, 8))
        header.pack(fill="x")

        title_box = ttk.Frame(header)
        title_box.pack(side="left")
        ttk.Label(title_box, text="OneClickRoot Studio — Samsung Galaxy A04", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            title_box,
            text="Hybrid Detector (Serial Number • BIT • Bootloader Unlock Status) + Parallel HOME_CSC Flasher",
            style="SubHeader.TLabel",
        ).pack(anchor="w")

        status_box = ttk.Frame(header)
        status_box.pack(side="right")
        self.status_badge = tk.Label(
            status_box,
            text="  IDLE  ",
            bg=BG_CARD,
            fg="#38bdf8",
            font=("Segoe UI Semibold", 10),
            padx=10,
            pady=5,
        )
        self.status_badge.pack(side="right")

        # 2. Action Toolbar
        toolbar = tk.Frame(self.root, bg=BG_CARD, padx=14, pady=10)
        toolbar.pack(fill="x", padx=18, pady=(0, 10))

        self.btn_scan = self._make_btn(
            toolbar, "Scan Devices", self.on_scan_clicked, bg=ACCENT_BLUE, hover_bg=ACCENT_BLUE_HOVER
        )
        self.btn_scan.pack(side="left", padx=(0, 8))

        self.btn_flash = self._make_btn(
            toolbar, "Flash All Ready", self.on_flash_clicked, bg=ACCENT_GREEN, hover_bg="#15803d"
        )
        self.btn_flash.pack(side="left", padx=(0, 8))

        self.btn_watch = self._make_btn(
            toolbar, "Watch USB Hub: OFF", self.on_toggle_watch, bg="#334155", hover_bg="#475569"
        )
        self.btn_watch.pack(side="left", padx=(0, 8))

        self.btn_sim = self._make_btn(
            toolbar, "Simulasi (Dry-Run)", self.on_simulate_clicked, bg=ACCENT_AMBER, hover_bg="#b45309"
        )
        self.btn_sim.pack(side="left", padx=(0, 8))

        self.btn_reload_fw = self._make_btn(
            toolbar, "Reload Firmware", self.on_reload_firmware, bg="#334155", hover_bg="#475569"
        )
        self.btn_reload_fw.pack(side="left", padx=(0, 8))

        self.btn_install_kitsune = self._make_btn(
            toolbar, "Install Kitsune (ADB)", self.on_install_kitsune_clicked, bg="#7c3aed", hover_bg="#6d28d9"
        )
        self.btn_install_kitsune.pack(side="left", padx=(0, 8))

        self.btn_wifi = self._make_btn(
            toolbar, "Connect WiFi (ADB)", self.on_connect_wifi_clicked, bg="#0d9488", hover_bg="#0f766e"
        )
        self.btn_wifi.pack(side="left", padx=(0, 8))

        # Right side controls: Quick Root, Backend & Workers
        cfg_box = tk.Frame(toolbar, bg=BG_CARD)
        cfg_box.pack(side="right")

        self.auto_kitsune_var = tk.BooleanVar(value=True)
        self.auto_kitsune_chk = tk.Checkbutton(
            cfg_box,
            text="Auto-Install Kitsune",
            variable=self.auto_kitsune_var,
            bg=BG_CARD,
            fg="#c4b5fd",
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground="#c4b5fd",
            font=("Segoe UI Semibold", 9),
        )
        self.auto_kitsune_chk.pack(side="left", padx=(0, 12))

        self.quick_root_var = tk.BooleanVar(value=self.cfg.flashing.quick_root_only)
        self.quick_root_chk = tk.Checkbutton(
            cfg_box,
            text="Quick Root (boot+vbmeta)",
            variable=self.quick_root_var,
            bg=BG_CARD,
            fg="#4ade80",
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground="#4ade80",
            font=("Segoe UI Semibold", 9),
        )
        self.quick_root_chk.pack(side="left", padx=(0, 14))

        tk.Label(cfg_box, text="Backend:", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(0, 6)
        )
        self.backend_var = tk.StringVar(value=self.cfg.backend)
        self.backend_combo = ttk.Combobox(
            cfg_box,
            textvariable=self.backend_var,
            values=sorted(BACKENDS.keys()),
            state="readonly",
            width=13,
        )
        self.backend_combo.pack(side="left", padx=(0, 12))

        tk.Label(cfg_box, text="Workers:", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(0, 6)
        )
        self.workers_var = tk.IntVar(value=self.cfg.flashing.max_workers)
        self.workers_spin = tk.Spinbox(
            cfg_box,
            from_=1,
            to=20,
            textvariable=self.workers_var,
            width=4,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            buttonbackground=BG_HOVER,
            relief="flat",
            font=("Segoe UI", 10),
        )
        self.workers_spin.pack(side="left")

        # 3. KPI Summary Cards
        cards_row = ttk.Frame(self.root, padding=(18, 0, 18, 10))
        cards_row.pack(fill="x")
        for idx in range(4):
            cards_row.columnconfigure(idx, weight=1)

        self.kpi_devices_val = self._create_kpi_card(cards_row, 0, "HP Terdeteksi", "0 Device")
        self.kpi_bl_val = self._create_kpi_card(cards_row, 1, "Status Bootloader", "0 Unlocked / 0 Locked")
        self.kpi_root_val = self._create_kpi_card(cards_row, 2, "Status Root & Kitsune", "0 Rooted / 0 App")
        self.kpi_fw_val = self._create_kpi_card(cards_row, 3, "Firmware Ready", "0 BIT Set")

        # 4. Main Notebook Tabs
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        self._build_devices_tab()
        self._build_firmware_tab()
        self._build_logs_tab()

    def _create_kpi_card(self, parent: ttk.Frame, col: int, title: str, initial: str) -> ttk.Label:
        padx = (0, 8) if col < 3 else (0, 0)
        card = ttk.Frame(parent, style="Card.TFrame", padding=(14, 10))
        card.grid(row=0, column=col, sticky="nsew", padx=padx)
        ttk.Label(card, text=title, style="CardTitle.TLabel").pack(anchor="w")
        val_lbl = ttk.Label(card, text=initial, style="CardValue.TLabel")
        val_lbl.pack(anchor="w", pady=(2, 0))
        return val_lbl

    def _build_devices_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=(0, 8, 0, 0))
        self.notebook.add(tab, text="  Devices & Live Flash  ")

        tree_frame = ttk.Frame(tab)
        tree_frame.pack(fill="both", expand=True)

        cols = (
            "port",
            "serial",
            "mode",
            "model",
            "bootloader",
            "bit",
            "bl_status",
            "root_status",
            "magisk_app",
            "csc",
            "firmware",
            "status",
            "progress",
            "message",
        )
        self.dev_tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")

        headings = [
            ("port", "Port / ID", 75, "w"),
            ("serial", "Serial Number", 115, "w"),
            ("mode", "Mode", 105, "w"),
            ("model", "Model", 80, "center"),
            ("bootloader", "Bootloader Ver", 120, "w"),
            ("bit", "BIT", 45, "center"),
            ("bl_status", "BL Unlock", 135, "w"),
            ("root_status", "Status Root", 110, "w"),
            ("magisk_app", "Kitsune/Magisk", 115, "w"),
            ("csc", "CSC", 50, "center"),
            ("firmware", "Matched FW", 80, "center"),
            ("status", "Status", 90, "center"),
            ("progress", "Progress", 70, "e"),
            ("message", "Keterangan", 220, "w"),
        ]
        for col_id, title, width, anchor in headings:
            self.dev_tree.heading(col_id, text=title)
            self.dev_tree.column(col_id, width=width, minwidth=45, anchor=anchor)  # type: ignore[arg-type]

        # Color tags for instant visual status
        self.dev_tree.tag_configure("unlocked", foreground="#4ade80")
        self.dev_tree.tag_configure("locked", foreground="#f87171")
        self.dev_tree.tag_configure("unknown", foreground="#fbbf24")
        self.dev_tree.tag_configure("flashing", foreground="#38bdf8")
        self.dev_tree.tag_configure("done", foreground="#22c55e")
        self.dev_tree.tag_configure("failed", foreground="#ef4444")

        yscroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.dev_tree.yview)
        self.dev_tree.configure(yscrollcommand=yscroll.set)
        self.dev_tree.pack(side="left", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")
        self.dev_tree.bind("<<TreeviewSelect>>", self._on_device_selected)

        # Bottom detail + overall progress bar
        bottom = tk.Frame(tab, bg=BG_CARD, padx=12, pady=8)
        bottom.pack(fill="x", pady=(8, 0))

        self.detail_var = tk.StringVar(
            value="Pilih baris HP untuk melihat detail Serial Number, BIT & Status Unlock Bootloader."
        )
        tk.Label(bottom, textvariable=self.detail_var, bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 9)).pack(
            anchor="w", pady=(0, 6)
        )

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progressbar = ttk.Progressbar(
            bottom,
            variable=self.progress_var,
            maximum=100.0,
            style="Cyan.Horizontal.TProgressbar",
        )
        self.progressbar.pack(fill="x")

    def _build_firmware_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=(0, 8, 0, 0))
        self.notebook.add(tab, text="  Firmware Repository (HOME_CSC)  ")

        top_bar = tk.Frame(tab, bg=BG_CARD, padx=12, pady=8)
        top_bar.pack(fill="x", pady=(0, 8))
        tk.Label(
            top_bar,
            text=f"Folder Firmware: {self.cfg.firmware_dir}",
            bg=BG_CARD,
            fg=FG_PRIMARY,
            font=("Segoe UI", 9),
        ).pack(side="left")
        self._make_btn(
            top_bar, "Buka Folder Firmware", self.on_open_firmware_dir, bg="#334155", hover_bg="#475569"
        ).pack(side="right")

        cols = ("model", "bit", "bl", "ap", "cp", "home_csc")
        self.fw_tree = ttk.Treeview(tab, columns=cols, show="headings", height=10)
        fw_headings = [
            ("model", "Model", 95, "center"),
            ("bit", "BIT", 60, "center"),
            ("bl", "BL Archive", 250, "w"),
            ("ap", "AP (Magisk Patched)", 250, "w"),
            ("cp", "CP Archive", 250, "w"),
            ("home_csc", "HOME_CSC (Keep Data)", 260, "w"),
        ]
        for col_id, title, width, anchor in fw_headings:
            self.fw_tree.heading(col_id, text=title)
            self.fw_tree.column(col_id, width=width, anchor=anchor)  # type: ignore[arg-type]
        self.fw_tree.pack(fill="both", expand=True)

        self.fw_warn_lbl = tk.Label(
            tab,
            text="",
            bg=BG_CARD,
            fg="#fbbf24",
            justify="left",
            anchor="w",
            padx=12,
            pady=8,
            font=("Consolas", 9),
        )
        self.fw_warn_lbl.pack(fill="x", pady=(8, 0))

    def _build_logs_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=(0, 8, 0, 0))
        self.notebook.add(tab, text="  Activity Logs  ")

        bar = tk.Frame(tab, bg=BG_CARD, padx=12, pady=6)
        bar.pack(fill="x", pady=(0, 8))
        tk.Label(bar, text=f"Log Directory: {self.cfg.logs_dir}", bg=BG_CARD, fg=FG_MUTED).pack(side="left")
        self._make_btn(bar, "Buka Folder Logs", self.on_open_logs_dir, bg="#334155", hover_bg="#475569").pack(
            side="right", padx=(6, 0)
        )
        self._make_btn(bar, "Clear Log", self._clear_log, bg="#334155", hover_bg="#475569").pack(side="right")

        self.log_text = tk.Text(
            tab,
            bg=BG_INPUT,
            fg="#e2e8f0",
            insertbackground=FG_PRIMARY,
            relief="flat",
            font=("Consolas", 10),
            padx=12,
            pady=10,
        )
        self.log_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Helpers & Formatting
    # ------------------------------------------------------------------
    def _set_status(self, text: str, fg: str = "#38bdf8") -> None:
        self.status_badge.configure(text=f"  {text}  ", fg=fg)

    def _log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{ts}] {msg}\n")
        self.log_text.see("end")

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", "end")

    @staticmethod
    def _format_bl_text(dev: DeviceInfo) -> str:
        if dev.bootloader_status == BootloaderStatus.UNLOCKED:
            return f"UNLOCKED ({dev.bootloader_detail})" if dev.bootloader_detail else "UNLOCKED"
        if dev.bootloader_status == BootloaderStatus.LOCKED:
            return f"LOCKED ({dev.bootloader_detail})" if dev.bootloader_detail else "LOCKED"
        return f"UNKNOWN ({dev.bootloader_detail})" if dev.bootloader_detail else "UNKNOWN"

    @staticmethod
    def _format_root_text(dev: DeviceInfo) -> str:
        if dev.root_status == RootStatus.ROOTED:
            return f"ROOTED ({dev.root_detail})" if dev.root_detail else "ROOTED"
        if dev.root_status == RootStatus.NOT_ROOTED:
            return "BELUM ROOT"
        return "UNKNOWN (Perlu ADB)" if dev.mode != DeviceMode.ADB_NORMAL else "UNKNOWN"

    @staticmethod
    def _format_app_text(dev: DeviceInfo) -> str:
        if dev.magisk_app_status == MagiskAppStatus.INSTALLED:
            return f"ADA ({dev.magisk_app_detail})" if dev.magisk_app_detail else "TERINSTALL"
        if dev.magisk_app_status == MagiskAppStatus.NOT_INSTALLED:
            return "BELUM ADA"
        return "-"

    def _refresh_firmware_tab(self) -> None:
        for item in self.fw_tree.get_children():
            self.fw_tree.delete(item)

        available = self.fw_mgr.list_available()
        for fw in available:
            self.fw_tree.insert(
                "",
                "end",
                values=(
                    fw.model,
                    f"BIT {fw.bit_char}",
                    fw.bl_path.name if fw.bl_path else "-",
                    fw.ap_path.name if fw.ap_path else "-",
                    fw.cp_path.name if fw.cp_path else "-",
                    fw.home_csc_path.name if fw.home_csc_path else "-",
                ),
            )

        bits_str = ", ".join(f"BIT_{fw.bit_char}" for fw in available) if available else "Kosong"
        self.kpi_fw_val.configure(text=f"{len(available)} Ready ({bits_str})")

        if self.fw_mgr.warnings:
            self.fw_warn_lbl.configure(
                text="HOME_CSC Safety Guard:\n" + "\n".join(f"• {w}" for w in self.fw_mgr.warnings)
            )
        else:
            self.fw_warn_lbl.configure(text="Semua folder firmware bersih dan valid.")

    def _render_scanned_devices(self, devices: list[DeviceInfo]) -> None:
        self.devices = devices
        for item in self.dev_tree.get_children():
            self.dev_tree.delete(item)

        unlocked_n = sum(1 for d in devices if d.bootloader_status == BootloaderStatus.UNLOCKED)
        locked_n = sum(1 for d in devices if d.bootloader_status == BootloaderStatus.LOCKED)
        rooted_n = sum(1 for d in devices if d.root_status == RootStatus.ROOTED)
        app_n = sum(1 for d in devices if d.magisk_app_status == MagiskAppStatus.INSTALLED)
        self.kpi_devices_val.configure(text=f"{len(devices)} Device")
        self.kpi_bl_val.configure(text=f"{unlocked_n} Unlocked / {locked_n} Locked")
        self.kpi_root_val.configure(text=f"{rooted_n} Rooted / {app_n} Kitsune")

        for dev in devices:
            fw, reason = self.fw_mgr.match_firmware(dev.model, dev.bit_num)
            fw_str = f"BIT_{fw.bit_char}" if fw else "-"
            if dev.mode == DeviceMode.ADB_UNAUTHORIZED and not dev.model:
                status_str = "IZINKAN ADB"
                msg = "Klik 'Izinkan USB Debugging' di layar HP lalu klik Scan"
                tag = "unknown"
            elif dev.bootloader_status == BootloaderStatus.LOCKED:
                status_str = "BL LOCKED"
                msg = "Unlock bootloader terlebih dahulu sebelum root"
                tag = "locked"
            elif fw:
                status_str = "READY"
                if dev.mode != DeviceMode.DOWNLOAD_MODE:
                    msg = f"HP Nyala -> Auto-Reboot DL + Flash {fw.folder.name}"
                else:
                    msg = f"Download Mode -> Siap flash {fw.folder.name}"
                tag = "unlocked" if dev.bootloader_status == BootloaderStatus.UNLOCKED else "unknown"
            else:
                status_str = "NO FW"
                msg = reason
                tag = "unknown"

            self.dev_tree.insert(
                "",
                "end",
                iid=dev.device_id,
                values=(
                    dev.display_port,
                    dev.display_serial,
                    dev.mode.value,
                    dev.model or "?",
                    dev.bootloader or "?",
                    dev.bit_char or "?",
                    self._format_bl_text(dev),
                    self._format_root_text(dev),
                    self._format_app_text(dev),
                    dev.csc or "-",
                    fw_str,
                    status_str,
                    "0.0%",
                    msg,
                ),
                tags=(tag,),
            )

    def _render_jobs_snapshot(self, jobs: list[FlashJob]) -> None:
        if not jobs:
            return
        total_pct = 0.0
        for job in jobs:
            dev = job.device
            total_pct += job.progress
            fw_str = f"BIT_{job.firmware.bit_char}" if job.firmware else "-"
            tag = "flashing"
            if job.status == JobStatus.DONE:
                tag = "done"
            elif job.status == JobStatus.FAILED:
                tag = "failed"
            elif job.status == JobStatus.SKIPPED:
                tag = "locked" if dev.bootloader_status == BootloaderStatus.LOCKED else "unknown"

            vals = (
                dev.display_port,
                dev.display_serial,
                dev.mode.value,
                dev.model or "?",
                dev.bootloader or "?",
                dev.bit_char or "?",
                self._format_bl_text(dev),
                self._format_root_text(dev),
                self._format_app_text(dev),
                dev.csc or "-",
                fw_str,
                job.status.value,
                f"{job.progress:5.1f}%",
                job.message,
            )
            if self.dev_tree.exists(dev.device_id):
                self.dev_tree.item(dev.device_id, values=vals, tags=(tag,))
            else:
                self.dev_tree.insert("", "end", iid=dev.device_id, values=vals, tags=(tag,))

            prev = self._last_job_states.get(dev.device_id)
            cur = (job.status.value, job.message)
            if prev != cur:
                self._last_job_states[dev.device_id] = cur
                self._log(f"[{dev.display_port} | SN:{dev.display_serial}] {job.status.value} -> {job.message}")

        self.progress_var.set(total_pct / len(jobs))

    def _on_device_selected(self, _event: object) -> None:
        sel = self.dev_tree.selection()
        if not sel:
            return
        vals = self.dev_tree.item(sel[0], "values")
        if vals:
            self.detail_var.set(
                f"Port: {vals[0]}  |  Serial: {vals[1]}  |  Model: {vals[3]} (BIT {vals[5]})  |  "
                f"BL: {vals[6]}  |  Root: {vals[7]}  |  App: {vals[8]}  |  {vals[13]}"
            )

    # ------------------------------------------------------------------
    # Button Actions
    # ------------------------------------------------------------------
    def on_reload_firmware(self) -> None:
        self.fw_mgr.reload()
        self._refresh_firmware_tab()
        if self.devices and not self.is_flashing:
            self._render_scanned_devices(self.devices)
        self._log("Repository firmware berhasil di-reload.")

    def on_open_firmware_dir(self) -> None:
        self.cfg.firmware_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(self.cfg.firmware_dir))  # type: ignore[attr-defined]

    def on_open_logs_dir(self) -> None:
        self.cfg.logs_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(self.cfg.logs_dir))  # type: ignore[attr-defined]

    def on_install_kitsune_clicked(self) -> None:
        if self.is_scanning or self.is_flashing:
            return
        apk_path = self.cfg.resolve_apk()
        if not apk_path:
            messagebox.showerror(
                "APK Tidak Ditemukan",
                "Tidak ada file APK Magisk/Kitsune (*.apk) di folder tools/.",
            )
            return

        targets = [
            d
            for d in self.devices
            if d.mode == DeviceMode.ADB_NORMAL
            and d.adb_serial
            and d.magisk_app_status != MagiskAppStatus.INSTALLED
        ]
        if not targets:
            messagebox.showinfo(
                "Kitsune/Magisk",
                "Tidak ada HP ADB yang perlu di-install (semua sudah terinstall Kitsune/Magisk atau tidak ada HP ADB).",
            )
            return

        self._install_kitsune_for_devices(targets, apk_path)

    def _install_kitsune_for_devices(self, targets: list[DeviceInfo], apk_path: str) -> None:
        self._set_status("INSTALLING KITSUNE...", "#a78bfa")
        self.btn_install_kitsune.configure(state="disabled")
        self._log(f"Menginstall {Path(apk_path).name} ke {len(targets)} HP via ADB...")

        def worker() -> None:
            for dev in targets:
                assert dev.adb_serial is not None
                ok, msg = self.detector.install_apk_adb(dev.adb_serial, apk_path)
                if ok:
                    dev.magisk_app_status = MagiskAppStatus.INSTALLED
                    dev.magisk_app_detail = "Kitsune Mask"
                self._ui_queue.put(("log", f"[{dev.display_serial}] Install Kitsune: {msg}"))
            self._ui_queue.put(("kitsune_done", None))

        threading.Thread(target=worker, daemon=True).start()

    def on_connect_wifi_clicked(self) -> None:
        if self.is_scanning or self.is_flashing:
            return
        targets = [d for d in self.devices if d.mode == DeviceMode.ADB_NORMAL and d.adb_serial]
        if not targets:
            messagebox.showwarning(
                "Tidak Ada HP ADB",
                "Tidak ada HP dalam mode ADB yang terdeteksi.\nPastikan HP menyala normal + USB Debugging aktif, lalu klik Scan Devices.",
            )
            return

        dlg = tk.Toplevel(self.root)
        dlg.title(f"Connect WiFi Massal ({len(targets)} HP ADB)")
        dlg.configure(bg=BG_MAIN)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        frame = tk.Frame(dlg, bg=BG_CARD, padx=18, pady=16)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        tk.Label(
            frame,
            text=f"Kirim WiFi ke {len(targets)} HP ADB secara paralel",
            bg=BG_CARD,
            fg=FG_PRIMARY,
            font=("Segoe UI Semibold", 11),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        tk.Label(frame, text="Nama WiFi (SSID):", bg=BG_CARD, fg=FG_MUTED).grid(row=1, column=0, sticky="w", pady=4)
        ssid_var = tk.StringVar(value=self._last_wifi_ssid)
        ssid_entry = tk.Entry(
            frame, textvariable=ssid_var, width=28, bg=BG_INPUT, fg=FG_PRIMARY, insertbackground=FG_PRIMARY, relief="flat"
        )
        ssid_entry.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=4, ipady=4)

        tk.Label(frame, text="Password:", bg=BG_CARD, fg=FG_MUTED).grid(row=2, column=0, sticky="w", pady=4)
        pass_var = tk.StringVar(value=self._last_wifi_pass)
        pass_entry = tk.Entry(
            frame,
            textvariable=pass_var,
            width=28,
            show="*",
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
        )
        pass_entry.grid(row=2, column=1, sticky="ew", padx=(10, 0), pady=4, ipady=4)

        show_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            frame,
            text="Tampilkan Password",
            variable=show_var,
            command=lambda: pass_entry.configure(show="" if show_var.get() else "*"),
            bg=BG_CARD,
            fg=FG_MUTED,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
        ).grid(row=3, column=1, sticky="w", padx=(10, 0), pady=(0, 6))

        tk.Label(frame, text="Keamanan:", bg=BG_CARD, fg=FG_MUTED).grid(row=4, column=0, sticky="w", pady=4)
        sec_var = tk.StringVar(value=self._last_wifi_sec)
        sec_combo = ttk.Combobox(
            frame,
            textvariable=sec_var,
            values=["auto", "wpa2", "wpa3", "open"],
            state="readonly",
            width=25,
        )
        sec_combo.grid(row=4, column=1, sticky="ew", padx=(10, 0), pady=4)

        def submit() -> None:
            ssid = ssid_var.get().strip()
            pwd = pass_var.get()
            sec = sec_var.get().strip().lower()
            if not ssid:
                messagebox.showwarning("SSID Kosong", "Masukkan Nama WiFi (SSID).", parent=dlg)
                return
            self._last_wifi_ssid = ssid
            self._last_wifi_pass = pwd
            self._last_wifi_sec = sec
            dlg.destroy()
            self._run_mass_wifi_connect(targets, ssid, pwd, sec)

        btn_row = tk.Frame(frame, bg=BG_CARD)
        btn_row.grid(row=5, column=0, columnspan=2, sticky="e", pady=(14, 0))
        self._make_btn(btn_row, "Batal", dlg.destroy, bg="#334155", hover_bg="#475569").pack(side="left", padx=(0, 8))
        self._make_btn(btn_row, "Connect Sekarang", submit, bg="#0d9488", hover_bg="#0f766e").pack(side="left")

        ssid_entry.focus_set()

    def _run_mass_wifi_connect(self, targets: list[DeviceInfo], ssid: str, password: str, security: str) -> None:
        self._set_status("CONNECTING WIFI...", "#2dd4bf")
        self.btn_wifi.configure(state="disabled")
        self._log(f"Menghubungkan {len(targets)} HP ADB ke WiFi '{ssid}' ({security})...")

        def worker() -> None:
            ok_count = 0
            with ThreadPoolExecutor(max_workers=min(len(targets), max(1, int(self.workers_var.get())))) as pool:
                futures = {
                    pool.submit(self.detector.connect_wifi_adb, dev.adb_serial or "", ssid, password, security): dev
                    for dev in targets
                }
                for fut, dev in futures.items():
                    ok, msg = fut.result()
                    if ok:
                        ok_count += 1
                    self._ui_queue.put(("log", f"[{dev.display_serial}] WiFi: {msg}"))
            self._ui_queue.put(("wifi_done", (ok_count, len(targets), ssid)))

        threading.Thread(target=worker, daemon=True).start()

    def on_scan_clicked(self) -> None:
        if self.is_scanning or self.is_flashing:
            return
        self.is_scanning = True
        self._set_status("SCANNING...", "#fbbf24")
        self.btn_scan.configure(state="disabled")

        def worker() -> None:
            try:
                found = self.detector.scan_all()
                if self.auto_kitsune_var.get():
                    apk_path = self.cfg.resolve_apk()
                    if apk_path:
                        for dev in found:
                            if (
                                dev.mode == DeviceMode.ADB_NORMAL
                                and dev.adb_serial
                                and dev.magisk_app_status == MagiskAppStatus.NOT_INSTALLED
                            ):
                                ok, msg = self.detector.install_apk_adb(dev.adb_serial, apk_path)
                                if ok:
                                    dev.magisk_app_status = MagiskAppStatus.INSTALLED
                                    dev.magisk_app_detail = "Kitsune Mask (Auto)"
                                self._ui_queue.put(("log", f"[{dev.display_serial}] Auto-Install Kitsune: {msg}"))
                self._ui_queue.put(("scan_done", found))
            except Exception as exc:  # noqa: BLE001
                self._ui_queue.put(("error", f"Scan gagal: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def on_connect_wifi_clicked(self) -> None:
        if self.is_scanning or self.is_flashing:
            return
        targets = [d for d in self.devices if d.mode == DeviceMode.ADB_NORMAL and d.adb_serial]
        if not targets:
            messagebox.showwarning(
                "Tidak Ada HP ADB",
                "Tidak ada HP dalam mode ADB yang terdeteksi.\nPastikan HP menyala normal + USB Debugging aktif, lalu klik Scan Devices.",
            )
            return

        dlg = tk.Toplevel(self.root)
        dlg.title(f"Connect WiFi Massal ({len(targets)} HP ADB)")
        dlg.configure(bg=BG_MAIN)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        frame = tk.Frame(dlg, bg=BG_CARD, padx=18, pady=16)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        tk.Label(
            frame,
            text=f"Kirim WiFi ke {len(targets)} HP ADB secara paralel",
            bg=BG_CARD,
            fg=FG_PRIMARY,
            font=("Segoe UI Semibold", 11),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        tk.Label(frame, text="Nama WiFi (SSID):", bg=BG_CARD, fg=FG_MUTED).grid(row=1, column=0, sticky="w", pady=4)
        ssid_var = tk.StringVar(value=self._last_wifi_ssid)
        ssid_entry = tk.Entry(
            frame, textvariable=ssid_var, width=28, bg=BG_INPUT, fg=FG_PRIMARY, insertbackground=FG_PRIMARY, relief="flat"
        )
        ssid_entry.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=4, ipady=4)

        tk.Label(frame, text="Password:", bg=BG_CARD, fg=FG_MUTED).grid(row=2, column=0, sticky="w", pady=4)
        pass_var = tk.StringVar(value=self._last_wifi_pass)
        pass_entry = tk.Entry(
            frame,
            textvariable=pass_var,
            width=28,
            show="*",
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
        )
        pass_entry.grid(row=2, column=1, sticky="ew", padx=(10, 0), pady=4, ipady=4)

        show_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            frame,
            text="Tampilkan Password",
            variable=show_var,
            command=lambda: pass_entry.configure(show="" if show_var.get() else "*"),
            bg=BG_CARD,
            fg=FG_MUTED,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
        ).grid(row=3, column=1, sticky="w", padx=(10, 0), pady=(0, 6))

        tk.Label(frame, text="Keamanan:", bg=BG_CARD, fg=FG_MUTED).grid(row=4, column=0, sticky="w", pady=4)
        sec_var = tk.StringVar(value=self._last_wifi_sec)
        sec_combo = ttk.Combobox(
            frame,
            textvariable=sec_var,
            values=["auto", "wpa2", "wpa3", "open"],
            state="readonly",
            width=25,
        )
        sec_combo.grid(row=4, column=1, sticky="ew", padx=(10, 0), pady=4)

        def submit() -> None:
            ssid = ssid_var.get().strip()
            pwd = pass_var.get()
            sec = sec_var.get().strip().lower()
            if not ssid:
                messagebox.showwarning("SSID Kosong", "Masukkan Nama WiFi (SSID).", parent=dlg)
                return
            self._last_wifi_ssid = ssid
            self._last_wifi_pass = pwd
            self._last_wifi_sec = sec
            dlg.destroy()
            self._run_mass_wifi_connect(targets, ssid, pwd, sec)

        btn_row = tk.Frame(frame, bg=BG_CARD)
        btn_row.grid(row=5, column=0, columnspan=2, sticky="e", pady=(14, 0))
        self._make_btn(btn_row, "Batal", dlg.destroy, bg="#334155", hover_bg="#475569").pack(side="left", padx=(0, 8))
        self._make_btn(btn_row, "Connect Sekarang", submit, bg="#0d9488", hover_bg="#0f766e").pack(side="left")

        ssid_entry.focus_set()

    def _run_mass_wifi_connect(self, targets: list[DeviceInfo], ssid: str, password: str, security: str) -> None:
        self._set_status("CONNECTING WIFI...", "#2dd4bf")
        self.btn_wifi.configure(state="disabled")
        self._log(f"Menghubungkan {len(targets)} HP ADB ke WiFi '{ssid}' ({security})...")

        def worker() -> None:
            ok_count = 0
            with ThreadPoolExecutor(max_workers=min(len(targets), max(1, int(self.workers_var.get())))) as pool:
                futures = {
                    pool.submit(self.detector.connect_wifi_adb, dev.adb_serial or "", ssid, password, security): dev
                    for dev in targets
                }
                for fut, dev in futures.items():
                    ok, msg = fut.result()
                    if ok:
                        ok_count += 1
                    self._ui_queue.put(("log", f"[{dev.display_serial}] WiFi: {msg}"))
            self._ui_queue.put(("wifi_done", (ok_count, len(targets), ssid)))

        threading.Thread(target=worker, daemon=True).start()

    def on_simulate_clicked(self) -> None:
        if self.is_flashing:
            return
        sim_devs = build_simulated_devices()
        self._render_scanned_devices(sim_devs)
        self._log("Menjalankan simulasi Dry-Run paralel pada 3 sample Samsung A04...")
        self._start_orchestrator(sim_devs, backend_override="dry_run")

    def on_flash_clicked(self) -> None:
        if self.is_flashing:
            return
        if not self.devices:
            messagebox.showwarning("Tidak Ada HP", "Belum ada HP Samsung terdeteksi. Klik 'Scan Devices' terlebih dahulu.")
            return

        backend_name = self.backend_var.get()
        if backend_name != "dry_run":
            conflicts = detect_conflicting_flasher_apps()
            conflict_note = (
                f"\n\nPERINGATAN: Aplikasi [{', '.join(conflicts)}] terdeteksi sedang terbuka!\n"
                "Sebaiknya TUTUP Odin3 terlebih dahulu agar COM port tidak bentrok.\n"
                if conflicts
                else ""
            )
            mode_desc = (
                "Quick Root (hanya boot.img + vbmeta.img — ~10 detik)"
                if self.quick_root_var.get()
                else "Full Firmware Root (BL + AP Magisk + CP + HOME_CSC)"
            )
            ok = messagebox.askyesno(
                "Konfirmasi Mass-Flash",
                f"Mulai flash paralel pada {len(self.devices)} device menggunakan '{backend_name}'?\n\n"
                f"• Mode: {mode_desc}\n"
                "• Proteksi HOME_CSC aktif (Data Aman)\n"
                "• Proteksi Anti-Rollback BIT aktif"
                f"{conflict_note}",
            )
            if not ok:
                return

        self._start_orchestrator(self.devices, backend_override=backend_name)

    def _start_orchestrator(self, target_devices: list[DeviceInfo], backend_override: str) -> None:
        self.cfg.flashing.max_workers = max(1, int(self.workers_var.get()))
        self.cfg.flashing.quick_root_only = bool(self.quick_root_var.get())
        backend = create_backend(self.cfg, override=backend_override)
        self._last_job_states.clear()
        self.progress_var.set(0.0)
        self.is_flashing = True
        self._set_status(f"FLASHING ({backend.name})", "#38bdf8")

        self.orch = MassFlashOrchestrator(
            self.cfg,
            detector=self.detector,
            fw_manager=self.fw_mgr,
            backend=backend,
        )
        for dev in target_devices:
            self.orch.submit_device(dev)

    def on_toggle_watch(self) -> None:
        if not self.watch_active:
            if self.is_flashing:
                return
            self.watch_active = True
            self.cfg.flashing.max_workers = max(1, int(self.workers_var.get()))
            self.cfg.flashing.quick_root_only = bool(self.quick_root_var.get())
            backend = create_backend(self.cfg, override=self.backend_var.get())
            self._last_job_states.clear()
            self.orch = MassFlashOrchestrator(
                self.cfg,
                detector=self.detector,
                fw_manager=self.fw_mgr,
                backend=backend,
            )
            self.btn_watch.configure(text="Watch USB Hub: ON", bg=ACCENT_RED)
            self._set_status(f"WATCHING ({backend.name})", "#4ade80")
            self._log(f"Watch Mode AKTIF (backend={backend.name}). Colok HP ke USB Hub untuk auto-flash.")
            threading.Thread(target=self._watch_loop, daemon=True).start()
        else:
            self.watch_active = False
            self.btn_watch.configure(text="Watch USB Hub: OFF", bg="#334155")
            self._set_status("IDLE", "#38bdf8")
            self._log("Watch Mode dihentikan.")

    def _watch_loop(self) -> None:
        while self.watch_active and self.orch is not None:
            try:
                for dev in self.detector.scan_all():
                    self.orch.submit_device(dev)
            except Exception as exc:  # noqa: BLE001
                self._ui_queue.put(("log", f"Watch scan warning: {exc}"))
            time.sleep(self.cfg.detection.poll_interval_sec)

    # ------------------------------------------------------------------
    # UI Event Loop Tick
    # ------------------------------------------------------------------
    def _poll_ui_tick(self) -> None:
        while True:
            try:
                kind, payload = self._ui_queue.get_nowait()
            except queue.Empty:
                break

            if kind == "scan_done":
                self.is_scanning = False
                self.btn_scan.configure(state="normal")
                devs = payload if isinstance(payload, list) else []
                self._render_scanned_devices(devs)
                self._set_status("IDLE", "#38bdf8")
                if devs:
                    for d in devs:
                        self._log(
                            f"Detected: Port={d.display_port} | SN={d.display_serial} | "
                            f"Model={d.model} | BIT={d.bit_char or '?'} | BL={self._format_bl_text(d)} | "
                            f"Root={self._format_root_text(d)} | App={self._format_app_text(d)}"
                        )
                else:
                    self._log("Scan selesai: tidak ada HP Samsung yang terhubung.")
            elif kind == "kitsune_done":
                self.btn_install_kitsune.configure(state="normal")
                self._set_status("IDLE", "#38bdf8")
                self._render_scanned_devices(self.devices)
            elif kind == "wifi_done":
                self.btn_wifi.configure(state="normal")
                self._set_status("IDLE", "#38bdf8")
                if isinstance(payload, tuple) and len(payload) == 3:
                    ok_n, total_n, ssid_name = payload
                    self._log(f"Connect WiFi '{ssid_name}' selesai: {ok_n}/{total_n} HP berhasil.")
            elif kind == "error":
                self.is_scanning = False
                self.btn_scan.configure(state="normal")
                self._set_status("ERROR", "#ef4444")
                self._log(str(payload))
            elif kind == "log":
                self._log(str(payload))

        if self.orch is not None:
            jobs = self.orch.get_jobs_snapshot()
            self._render_jobs_snapshot(jobs)

            if self.is_flashing and not self.watch_active:
                if jobs and all(j.status in (JobStatus.DONE, JobStatus.FAILED, JobStatus.SKIPPED) for j in jobs):
                    log_path = self.orch.log_path
                    self.orch.shutdown()
                    self.orch = None
                    self.is_flashing = False
                    self._set_status("DONE", "#22c55e")
                    self._log(f"Batch selesai. Session log tersimpan: {log_path}")

        self.root.after(150, self._poll_ui_tick)

    def _run_self_test(self) -> None:
        """Automated smoke-test for headless verification of compiled GUI .exe."""
        self.on_simulate_clicked()
        self.root.after(1600, self.on_close)

    def on_close(self) -> None:
        self.watch_active = False
        if self.orch is not None:
            try:
                self.orch.shutdown()
            except Exception:  # noqa: BLE001
                pass
            self.orch = None
        self.root.destroy()


def launch_gui(config_path: str = "config.yaml", self_test: bool = False) -> int:
    _enable_high_dpi()
    root = tk.Tk()
    OneClickRootGUI(root, config_path=config_path, self_test=self_test)
    root.mainloop()
    return 0
