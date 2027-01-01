"""Frosted Glassmorphism High-DPI Desktop GUI for OneClickRoot (Samsung Galaxy A04)."""

from __future__ import annotations

import ctypes
import math
import os
import queue
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from .backends import BACKENDS, create_backend
from .config import AppConfig, load_config
from .detector import HybridDetector
from .firmware_manager import FirmwareManager
from .models import (
    TERMINAL_JOB_STATUSES,
    BootloaderStatus,
    DeviceBrand,
    DeviceInfo,
    DeviceMode,
    FlashJob,
    JobStatus,
    MagiskAppStatus,
    RootStatus,
)
from .orchestrator import MassFlashOrchestrator
from .port_locks import detect_conflicting_flasher_apps

# ---------------------------------------------------------------------------
# Frosted Midnight Glass Palette
# ---------------------------------------------------------------------------
BG_APP = "#e9eef5"
BG_SIDEBAR = "#dde5f0"
BG_GLASS_BODY = "#f8fafc"
BG_GLASS_DEEP = "#eef2f7"
BG_INPUT = "#ffffff"
BG_HOVER = "#dde5f0"
BORDER_SUBTLE = "#cbd5e1"

FG_PRIMARY = "#1e293b"
FG_SECONDARY = "#475569"
FG_MUTED = "#64748b"
FG_DISABLED = "#94a3b8"

ROW_EVEN = "#fbfcfe"
ROW_ODD = "#f1f5f9"

# RGB tuples for anti-aliased RGBA surface rendering (soft light / mid-tone palette)
RGB_PANEL_TOP = (252, 253, 254)
RGB_PANEL_BOT = (248, 250, 252)
RGB_PANEL_RIM_TOP = (214, 222, 234)
RGB_PANEL_RIM_BOT = (203, 213, 227)

RGB_CARD_TOP = (255, 255, 255)
RGB_CARD_BOT = (248, 250, 252)
RGB_CARD_HOVER_TOP = (255, 255, 255)
RGB_CARD_HOVER_BOT = (238, 243, 250)

RGB_RECESSED_TOP = (255, 255, 255)
RGB_RECESSED_BOT = (247, 249, 252)
RGB_RECESSED_RIM_TOP = (196, 207, 222)
RGB_RECESSED_RIM_BOT = (186, 198, 214)

# Button themes: (top_rgb, bot_rgb, hover_top, hover_bot, rim_top, rim_bot). All carry white text (>=4.5:1).
GlassTheme = tuple[
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
]

THEME_BLUE: GlassTheme = ((37, 99, 235), (29, 78, 216), (59, 130, 246), (37, 99, 235), (96, 165, 250), (29, 78, 216))
THEME_EMERALD: GlassTheme = ((4, 120, 87), (6, 95, 70), (5, 150, 105), (4, 120, 87), (52, 211, 153), (6, 95, 70))
THEME_AMETHYST: GlassTheme = ((124, 58, 237), (91, 33, 182), (139, 92, 246), (109, 40, 217), (196, 181, 253), (91, 33, 182))
THEME_TEAL: GlassTheme = ((15, 118, 110), (19, 94, 89), (13, 148, 136), (15, 118, 110), (94, 234, 212), (19, 94, 89))
THEME_RUBY: GlassTheme = ((220, 38, 38), (185, 28, 28), (239, 68, 68), (220, 38, 38), (252, 165, 165), (185, 28, 28))
THEME_AMBER: GlassTheme = ((180, 83, 9), (146, 64, 14), (194, 98, 12), (161, 75, 10), (252, 211, 77), (146, 64, 14))
THEME_NEUTRAL: GlassTheme = ((71, 85, 105), (51, 65, 85), (100, 116, 139), (71, 85, 105), (148, 163, 184), (51, 65, 85))

_IS_WIN = sys.platform == "win32"

# Fluent / MDL2 Vector Icon Codepoints on Windows; monochrome BMP symbols on Linux/macOS
if _IS_WIN:
    ICO_SCAN = "\uE72C"
    ICO_BOLT = "\uE945"
    ICO_USB = "\uE88E"
    ICO_APK = "\uE896"
    ICO_WIFI = "\uE701"
    ICO_PHONE = "\uE8EA"
    ICO_UNLOCK = "\uE785"
    ICO_SHIELD = "\uEA18"
    ICO_PACKAGE = "\uE7B8"
    ICO_CONSOLE = "\uE756"
    ICO_FOLDER = "\uE8B7"
    ICO_CLEAR = "\uE74D"
    ICO_CHECK = "\uE73E"
    ICO_INFO = "\uE946"
    ICO_CHEVRON = "\uE70D"
    ICO_PLUS = "\uE710"
    ICO_MINUS = "\uE738"
    ICO_STOP = "\uE71A"
    ICO_RETRY = "\uE777"
    ICO_POWER = "\uE7E8"
    ICO_IDENTIFY = "\uE706"
    ICO_TOOLS = "\uE90F"
else:
    ICO_SCAN = "\u21BB"
    ICO_BOLT = "\u26A1"
    ICO_USB = "\u21C4"
    ICO_APK = "\u2B07"
    ICO_WIFI = "\u25C9"
    ICO_PHONE = "\u25AF"
    ICO_UNLOCK = "\u26BF"
    ICO_SHIELD = "\u26E8"
    ICO_PACKAGE = "\u25A3"
    ICO_CONSOLE = "\u276F"
    ICO_FOLDER = "\u25A4"
    ICO_CLEAR = "\u2715"
    ICO_CHECK = "\u2713"
    ICO_INFO = "\u24D8"
    ICO_CHEVRON = "\u25BE"
    ICO_PLUS = "+"
    ICO_MINUS = "\u2212"
    ICO_STOP = "\u25A0"
    ICO_RETRY = "\u21BA"
    ICO_POWER = "\u23FB"
    ICO_IDENTIFY = "\u2316"
    ICO_TOOLS = "\u2699"

AP_OPT_ROOT = "AP: Patched (Root)"
AP_OPT_STOCK = "AP: Bawaan (Stock)"
AP_OPT_CUSTOM = "AP: Custom File..."
AP_OPTIONS = [AP_OPT_ROOT, AP_OPT_STOCK, AP_OPT_CUSTOM]

CSC_OPT_HOME = "CSC: HOME_CSC (Aman)"
CSC_OPT_WIPE = "CSC: Full CSC (Wipe)"
CSC_OPT_CUSTOM = "CSC: Custom File..."
CSC_OPTIONS = [CSC_OPT_HOME, CSC_OPT_WIPE, CSC_OPT_CUSTOM]

_PNG_CACHE: dict[tuple[object, ...], bytes] = {}


def _make_glass_png(
    w: int,
    h: int,
    r: int,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    rim_top_rgb: tuple[int, int, int],
    rim_bot_rgb: tuple[int, int, int],
    body_lock_y: int = 0,
) -> bytes:
    """Render an anti-aliased 32-bit RGBA rounded frosted-glass surface in pure stdlib."""
    w = max(6, int(w))
    h = max(6, int(h))
    r = max(2, min(int(r), w // 2 - 1, h // 2 - 1))
    key = (w, h, r, top_rgb, bot_rgb, rim_top_rgb, rim_bot_rgb, body_lock_y)
    cached = _PNG_CACHE.get(key)
    if cached is not None:
        return cached

    grad_h = max(1, body_lock_y if body_lock_y > 0 else (h - 1))
    rows: list[bytes] = []

    # Fast path for uniform locked middle rows on tall containers
    lock_start = max(r, body_lock_y) if body_lock_y > 0 else h
    lock_end = h - r

    y = 0
    while y < h:
        if lock_start <= y < lock_end and (lock_end - lock_start) > 4:
            # Rim still subtly interpolates, or lock middle span cleanly for speed
            mid_rt = 0.5
            br = int(rim_top_rgb[0] + (rim_bot_rgb[0] - rim_top_rgb[0]) * mid_rt)
            bg = int(rim_top_rgb[1] + (rim_bot_rgb[1] - rim_top_rgb[1]) * mid_rt)
            bb = int(rim_top_rgb[2] + (rim_bot_rgb[2] - rim_top_rgb[2]) * mid_rt)
            rim_px = bytes((br, bg, bb, 255))
            fill_px = bytes((bot_rgb[0], bot_rgb[1], bot_rgb[2], 255))
            span_row = b"\x00" + rim_px + fill_px * (w - 2) + rim_px
            count = lock_end - y
            rows.extend([span_row] * count)
            y = lock_end
            continue

        t = min(1.0, y / grad_h)
        fr = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * t)
        fg = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * t)
        fb = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * t)

        rt = y / max(1, h - 1)
        br = int(rim_top_rgb[0] + (rim_bot_rgb[0] - rim_top_rgb[0]) * rt)
        bg = int(rim_top_rgb[1] + (rim_bot_rgb[1] - rim_top_rgb[1]) * rt)
        bb = int(rim_top_rgb[2] + (rim_bot_rgb[2] - rim_top_rgb[2]) * rt)

        fill_px = bytes((fr, fg, fb, 255))
        rim_px = bytes((br, bg, bb, 255))

        if r <= y < h - r:
            rows.append(b"\x00" + rim_px + fill_px * (w - 2) + rim_px)
            y += 1
            continue

        cy = (r - 0.5) if y < r else (h - 1 - r + 0.5)
        dy = y - cy
        cx = r - 0.5
        left = bytearray()
        for x in range(r):
            dist = math.hypot(x - cx, dy)
            outer_a = max(0.0, min(1.0, r + 0.5 - dist))
            if outer_a <= 0.0:
                left.extend(b"\x00\x00\x00\x00")
            else:
                rim_mix = max(0.0, min(1.0, dist - (r - 1.45)))
                pr = int(fr + (br - fr) * rim_mix)
                pg = int(fg + (bg - fg) * rim_mix)
                pb = int(fb + (bb - fb) * rim_mix)
                left.extend((pr, pg, pb, int(255 * outer_a)))

        right = bytearray()
        for i in range(r - 1, -1, -1):
            right.extend(left[i * 4 : (i + 1) * 4])

        if y == 0 or y == h - 1:
            mid_px = rim_px
        elif y == 1:
            # Top inner frosted specular sheen
            mid_px = bytes(
                (
                    min(255, int(fr * 0.55 + br * 0.45)),
                    min(255, int(fg * 0.55 + bg * 0.45)),
                    min(255, int(fb * 0.55 + bb * 0.45)),
                    255,
                )
            )
        else:
            mid_px = fill_px

        rows.append(b"\x00" + bytes(left) + mid_px * (w - 2 * r) + bytes(right))
        y += 1

    raw = b"".join(rows)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 1)) + _chunk(b"IEND", b"")
    if len(_PNG_CACHE) < 160:
        _PNG_CACHE[key] = png
    return png


def _enable_high_dpi() -> None:
    if not _IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def _apply_win11_glass_window(win: tk.Misc) -> None:
    """Apply Windows 11 light caption, rounded window corners, and subtle border tint."""
    if not _IS_WIN:
        return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        dwm = ctypes.windll.dwmapi

        dark = ctypes.c_int(0)
        for attr in (20, 19):
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark))

        # DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2
        corner = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))

        # DWMWA_CAPTION_COLOR = 35 (#e9eef5 -> COLORREF 0x00F5EEE9)
        caption_col = ctypes.c_int(0x00F5EEE9)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_col), ctypes.sizeof(caption_col))

        # DWMWA_BORDER_COLOR = 34 (#cbd5e1 -> COLORREF 0x00E1D5CB)
        border_col = ctypes.c_int(0x00E1D5CB)
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border_col), ctypes.sizeof(border_col))
    except Exception:  # noqa: BLE001
        pass


def _pick_font_family(candidates: tuple[str, ...], fallback: str = "Segoe UI") -> str:
    try:
        avail = set(tkfont.families())
        for name in candidates:
            if name in avail:
                return name
    except Exception:  # noqa: BLE001
        pass
    return fallback


# ---------------------------------------------------------------------------
# Custom Anti-Aliased Glassmorphism Widgets
# ---------------------------------------------------------------------------
class GlassPanel(tk.Canvas):
    """Resizable rounded frosted-glass container with seamless body interior."""

    def __init__(
        self,
        parent: tk.Widget,
        scale_fn: Callable[[int], int],
        radius: int = 16,
        pad_x: int = 14,
        pad_y: int = 12,
        outer_bg: str = BG_APP,
    ) -> None:
        super().__init__(parent, bg=outer_bg, highlightthickness=0, bd=0)
        self._s = scale_fn
        self._radius = self._s(radius)
        self._pad_x = self._s(pad_x)
        self._pad_y = self._s(pad_y)
        self._last_size = (0, 0)
        self._photo: Optional[tk.PhotoImage] = None

        self.body = tk.Frame(self, bg=BG_GLASS_BODY)
        self._bg_item = self.create_image(0, 0, anchor="nw")
        self._win_item = self.create_window(self._pad_x, self._pad_y, anchor="nw", window=self.body)
        self.bind("<Configure>", self._on_resize)

    def sync_height_to_body(self) -> None:
        self.body.update_idletasks()
        req_h = self.body.winfo_reqheight() + 2 * self._pad_y
        self.configure(height=req_h)

    def _on_resize(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        w, h = event.width, event.height
        if w < 20 or h < 20:
            return
        inner_w = max(10, w - 2 * self._pad_x)
        inner_h = max(10, h - 2 * self._pad_y)
        self.itemconfigure(self._win_item, width=inner_w, height=inner_h)
        if (w, h) != self._last_size:
            self._last_size = (w, h)
            png = _make_glass_png(
                w,
                h,
                self._radius,
                RGB_PANEL_TOP,
                RGB_PANEL_BOT,
                RGB_PANEL_RIM_TOP,
                RGB_PANEL_RIM_BOT,
                body_lock_y=max(self._pad_y, self._s(18)),
            )
            self._photo = tk.PhotoImage(data=png)
            self.itemconfigure(self._bg_item, image=self._photo)


class GlassButton(tk.Canvas):
    """Smooth anti-aliased frosted glass pill button with Fluent vector icon."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        scale_fn: Callable[[int], int],
        icon: str = "",
        theme: GlassTheme = THEME_NEUTRAL,
        outer_bg: str = BG_GLASS_BODY,
        icon_family: str = "Segoe Fluent Icons",
        text_family: str = "Segoe UI",
        font_size: int = 9,
        pad_x: int = 14,
        height: int = 34,
        radius: int = 10,
    ) -> None:
        self._s = scale_fn
        self._text = text
        self._icon = icon
        self._command = command
        self._theme = theme
        self._enabled = True
        self._hovered = False
        self._radius = self._s(radius)
        self._pad_x = self._s(pad_x)

        self._text_font = tkfont.Font(family=text_family, size=font_size, weight="bold")
        self._icon_font = tkfont.Font(family=icon_family, size=font_size + 1)

        btn_h = max(self._s(height), self._text_font.metrics("linespace") + self._s(14))
        btn_w = self._measure_width()

        super().__init__(
            parent,
            width=btn_w,
            height=btn_h,
            bg=outer_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._pw = btn_w
        self._ph = btn_h
        self._photo: Optional[tk.PhotoImage] = None

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._on_click)
        self._redraw()

    def _measure_width(self) -> int:
        tw = self._text_font.measure(self._text)
        iw = (self._icon_font.measure(self._icon) + self._s(7)) if self._icon else 0
        return tw + iw + 2 * self._pad_x

    def set_appearance(self, text: Optional[str] = None, theme: Optional[GlassTheme] = None) -> None:
        if text is not None:
            self._text = text
        if theme is not None:
            self._theme = theme
        new_w = self._measure_width()
        if new_w != self._pw:
            self._pw = new_w
            super().configure(width=new_w)
        self._redraw()

    def configure(self, cnf: Optional[dict[str, object]] = None, **kw: object) -> object:  # type: ignore[override]
        if "state" in kw:
            st = str(kw.pop("state"))
            self._enabled = st != "disabled"
            super().configure(cursor="hand2" if self._enabled else "arrow")
            self._redraw()
        if "text" in kw:
            self._text = str(kw.pop("text"))
            self.set_appearance(text=self._text)
        if cnf or kw:
            return super().configure(cnf or {}, **kw)
        return None

    config = configure

    def _on_enter(self, _e: object) -> None:
        if self._enabled:
            self._hovered = True
            self._redraw()

    def _on_leave(self, _e: object) -> None:
        if self._hovered:
            self._hovered = False
            self._redraw()

    def _on_click(self, _e: object) -> None:
        if self._enabled:
            self._command()

    def _redraw(self) -> None:
        self.delete("all")
        if not self._enabled:
            top_c, bot_c = (226, 232, 240), (219, 226, 236)
            rim_t, rim_b = (203, 213, 225), (193, 204, 218)
            fg = "#7b8aa0"
        elif self._hovered:
            top_c, bot_c = self._theme[2], self._theme[3]
            rim_t, rim_b = self._theme[4], self._theme[5]
            fg = "#ffffff"
        else:
            top_c, bot_c = self._theme[0], self._theme[1]
            rim_t, rim_b = self._theme[4], self._theme[5]
            fg = "#ffffff"

        png = _make_glass_png(self._pw, self._ph, self._radius, top_c, bot_c, rim_t, rim_b)
        self._photo = tk.PhotoImage(data=png)
        self.create_image(0, 0, anchor="nw", image=self._photo)

        cy = self._ph // 2
        if self._icon:
            iw = self._icon_font.measure(self._icon)
            gap = self._s(7)
            tw = self._text_font.measure(self._text)
            start_x = (self._pw - (iw + gap + tw)) // 2
            self.create_text(start_x, cy, text=self._icon, anchor="w", fill=fg, font=self._icon_font)
            self.create_text(start_x + iw + gap, cy, text=self._text, anchor="w", fill=fg, font=self._text_font)
        else:
            self.create_text(self._pw // 2, cy, text=self._text, anchor="center", fill=fg, font=self._text_font)


class GlassSwitch(tk.Canvas):
    """Anti-aliased frosted capsule toggle switch."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        variable: tk.BooleanVar,
        scale_fn: Callable[[int], int],
        accent_theme: GlassTheme = THEME_EMERALD,
        outer_bg: str = BG_GLASS_BODY,
        text_family: str = "Segoe UI",
        font_size: int = 9,
    ) -> None:
        self._s = scale_fn
        self.variable = variable
        self.text = text
        self._theme = accent_theme
        self._font = tkfont.Font(family=text_family, size=font_size)

        self._track_w = self._s(38)
        self._track_h = self._s(20)
        h = max(self._track_h + self._s(4), self._font.metrics("linespace") + self._s(6))
        w = self._track_w + self._s(9) + self._font.measure(text) + self._s(4)

        super().__init__(parent, width=w, height=h, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._pw = w
        self._ph = h
        self._track_photo: Optional[tk.PhotoImage] = None
        self._knob_photo: Optional[tk.PhotoImage] = None

        self.bind("<Button-1>", lambda _e: self.variable.set(not self.variable.get()))
        self.variable.trace_add("write", lambda *_: self._redraw())
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        on = bool(self.variable.get())
        if on:
            t_top, t_bot, r_top, r_bot = self._theme[0], self._theme[1], self._theme[4], self._theme[5]
            lbl_col = FG_PRIMARY
        else:
            t_top, t_bot = (176, 190, 210), (160, 175, 197)
            r_top, r_bot = (148, 163, 184), (126, 142, 166)
            lbl_col = FG_SECONDARY

        rad = self._track_h // 2 - 1
        png = _make_glass_png(self._track_w, self._track_h, rad, t_top, t_bot, r_top, r_bot)
        self._track_photo = tk.PhotoImage(data=png)
        ty = (self._ph - self._track_h) // 2
        self.create_image(0, ty, anchor="nw", image=self._track_photo)

        knob_d = self._track_h - self._s(6)
        knob_png = _make_glass_png(
            knob_d,
            knob_d,
            knob_d // 2 - 1,
            (255, 255, 255),
            (226, 234, 246),
            (255, 255, 255),
            (205, 218, 235),
        )
        self._knob_photo = tk.PhotoImage(data=knob_png)
        kx = (self._track_w - knob_d - self._s(3)) if on else self._s(3)
        ky = ty + (self._track_h - knob_d) // 2
        self.create_image(kx, ky, anchor="nw", image=self._knob_photo)

        self.create_text(
            self._track_w + self._s(9),
            self._ph // 2,
            text=self.text,
            anchor="w",
            fill=lbl_col,
            font=self._font,
        )


class GlassSegmentedNav(tk.Canvas):
    """Floating frosted glass segmented pill tab switcher."""

    def __init__(
        self,
        parent: tk.Widget,
        items: list[tuple[str, str, str]],
        on_select: Callable[[str], None],
        scale_fn: Callable[[int], int],
        icon_family: str = "Segoe Fluent Icons",
        text_family: str = "Segoe UI",
        outer_bg: str = BG_APP,
    ) -> None:
        self._s = scale_fn
        self._items = items
        self._on_select = on_select
        self._active = items[0][0]
        self._hovered: Optional[str] = None

        self._text_font = tkfont.Font(family=text_family, size=9, weight="bold")
        self._icon_font = tkfont.Font(family=icon_family, size=10)

        pad_outer = self._s(4)
        seg_pad_x = self._s(13)
        seg_h = max(self._s(30), self._text_font.metrics("linespace") + self._s(10))

        self._bounds: list[tuple[str, int, int]] = []
        cur_x = pad_outer
        for key, icon, label in items:
            sw = self._icon_font.measure(icon) + self._s(7) + self._text_font.measure(label) + 2 * seg_pad_x
            self._bounds.append((key, cur_x, cur_x + sw))
            cur_x += sw + self._s(4)

        total_w = cur_x - self._s(4) + pad_outer
        total_h = seg_h + 2 * pad_outer

        super().__init__(parent, width=total_w, height=total_h, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._pw = total_w
        self._ph = total_h
        self._seg_h = seg_h
        self._pad_outer = pad_outer
        self._bg_photo: Optional[tk.PhotoImage] = None
        self._pill_photos: list[tk.PhotoImage] = []

        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._redraw()

    def set_active(self, key: str) -> None:
        if self._active != key:
            self._active = key
            self._redraw()

    def _key_at(self, x: int) -> Optional[str]:
        for key, x0, x1 in self._bounds:
            if x0 <= x <= x1:
                return key
        return None

    def _on_motion(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        hit = self._key_at(event.x)
        if hit != self._hovered:
            self._hovered = hit
            self._redraw()

    def _on_leave(self, _e: object) -> None:
        if self._hovered is not None:
            self._hovered = None
            self._redraw()

    def _on_click(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        hit = self._key_at(event.x)
        if hit and hit != self._active:
            self._active = hit
            self._redraw()
            self._on_select(hit)

    def _redraw(self) -> None:
        self.delete("all")
        self._pill_photos.clear()

        bg_png = _make_glass_png(
            self._pw,
            self._ph,
            self._s(12),
            RGB_RECESSED_TOP,
            RGB_RECESSED_BOT,
            RGB_RECESSED_RIM_TOP,
            RGB_RECESSED_RIM_BOT,
        )
        self._bg_photo = tk.PhotoImage(data=bg_png)
        self.create_image(0, 0, anchor="nw", image=self._bg_photo)

        cy = self._ph // 2
        for (key, icon, label), (_, x0, x1) in zip(self._items, self._bounds):
            sw = x1 - x0
            is_act = key == self._active
            is_hov = key == self._hovered
            if is_act:
                pill_png = _make_glass_png(
                    sw,
                    self._seg_h,
                    self._s(9),
                    (255, 255, 255),
                    (246, 249, 253),
                    (170, 196, 240),
                    (190, 207, 232),
                )
                p_img = tk.PhotoImage(data=pill_png)
                self._pill_photos.append(p_img)
                self.create_image(x0, self._pad_outer, anchor="nw", image=p_img)
                ic_col, tx_col = "#2563eb", FG_PRIMARY
            elif is_hov:
                pill_png = _make_glass_png(
                    sw,
                    self._seg_h,
                    self._s(9),
                    (240, 244, 250),
                    (234, 239, 247),
                    (214, 224, 238),
                    (206, 217, 232),
                )
                p_img = tk.PhotoImage(data=pill_png)
                self._pill_photos.append(p_img)
                self.create_image(x0, self._pad_outer, anchor="nw", image=p_img)
                ic_col, tx_col = FG_SECONDARY, FG_PRIMARY
            else:
                ic_col, tx_col = FG_MUTED, FG_MUTED

            iw = self._icon_font.measure(icon)
            gap = self._s(7)
            tw = self._text_font.measure(label)
            sx = x0 + (sw - (iw + gap + tw)) // 2
            self.create_text(sx, cy, text=icon, anchor="w", fill=ic_col, font=self._icon_font)
            self.create_text(sx + iw + gap, cy, text=label, anchor="w", fill=tx_col, font=self._text_font)


class SidebarNav(tk.Canvas):
    """Vertical sidebar navigation with icon + label, white active card and accent bar."""

    def __init__(
        self,
        parent: tk.Widget,
        items: list[tuple[str, str, str]],
        on_select: Callable[[str], None],
        scale_fn: Callable[[int], int],
        icon_family: str = "Segoe Fluent Icons",
        text_family: str = "Segoe UI",
        outer_bg: str = BG_SIDEBAR,
    ) -> None:
        self._s = scale_fn
        self._items = items
        self._on_select = on_select
        self._active = items[0][0]
        self._hovered: Optional[str] = None

        self._text_font = tkfont.Font(family=text_family, size=10, weight="bold")
        self._icon_font = tkfont.Font(family=icon_family, size=12)

        self._item_h = max(self._s(44), self._text_font.metrics("linespace") + self._s(20))
        self._gap = self._s(6)
        self._margin = self._s(10)
        label_w = max(self._text_font.measure(lbl) for _, _, lbl in items)
        icon_w = max(self._icon_font.measure(ic) for _, ic, _ in items)
        total_w = self._margin * 2 + self._s(16) + icon_w + self._s(12) + label_w + self._s(16)
        total_h = len(items) * (self._item_h + self._gap) + self._margin
        super().__init__(parent, width=total_w, height=total_h, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._pw = total_w
        self._photos: list[tk.PhotoImage] = []

        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._redraw()

    def set_active(self, key: str) -> None:
        if self._active != key:
            self._active = key
            self._redraw()

    def _key_at(self, y: int) -> Optional[str]:
        for idx, (key, _i, _l) in enumerate(self._items):
            y0 = idx * (self._item_h + self._gap)
            if y0 <= y <= y0 + self._item_h:
                return key
        return None

    def _on_motion(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        hit = self._key_at(event.y)
        if hit != self._hovered:
            self._hovered = hit
            self._redraw()

    def _on_leave(self, _e: object) -> None:
        if self._hovered is not None:
            self._hovered = None
            self._redraw()

    def _on_click(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        hit = self._key_at(event.y)
        if hit and hit != self._active:
            self._active = hit
            self._redraw()
            self._on_select(hit)

    def _redraw(self) -> None:
        self.delete("all")
        self._photos.clear()
        w = self._pw - 2 * self._margin
        for idx, (key, icon, label) in enumerate(self._items):
            y0 = idx * (self._item_h + self._gap)
            is_act = key == self._active
            is_hov = key == self._hovered and not is_act
            if is_act or is_hov:
                if is_act:
                    png = _make_glass_png(w, self._item_h, self._s(12), (255, 255, 255), (250, 252, 254), (200, 214, 236), (190, 205, 228))
                else:
                    png = _make_glass_png(w, self._item_h, self._s(12), (234, 240, 248), (230, 236, 246), (218, 227, 240), (212, 222, 237))
                img = tk.PhotoImage(data=png)
                self._photos.append(img)
                self.create_image(self._margin, y0, anchor="nw", image=img)
            if is_act:
                bar_h = self._item_h - self._s(22)
                self.create_rectangle(
                    self._margin + self._s(5), y0 + (self._item_h - bar_h) // 2,
                    self._margin + self._s(8), y0 + (self._item_h + bar_h) // 2,
                    fill="#2563eb", outline="#2563eb",
                )
            cy = y0 + self._item_h // 2
            ic_col = "#2563eb" if is_act else (FG_SECONDARY if is_hov else FG_MUTED)
            tx_col = FG_PRIMARY if is_act else (FG_PRIMARY if is_hov else FG_SECONDARY)
            ix = self._margin + self._s(20)
            self.create_text(ix, cy, text=icon, anchor="w", fill=ic_col, font=self._icon_font)
            self.create_text(ix + self._icon_font.measure(icon) + self._s(12), cy, text=label, anchor="w", fill=tx_col, font=self._text_font)


class GlassStatCard(tk.Canvas):
    """Compact floating frosted-glass KPI card with squircle icon badge."""

    def __init__(
        self,
        parent: tk.Widget,
        icon: str,
        title: str,
        value: str,
        subtitle: str,
        accent_hex: str,
        badge_rgb: tuple[int, int, int],
        rim_accent_rgb: tuple[int, int, int],
        scale_fn: Callable[[int], int],
        icon_family: str = "Segoe Fluent Icons",
        text_family: str = "Segoe UI",
        outer_bg: str = BG_APP,
    ) -> None:
        self._s = scale_fn
        self._icon = icon
        self._title = title.upper()
        self._value = value
        self._subtitle = subtitle
        self._accent_hex = accent_hex
        self._badge_rgb = badge_rgb
        self._rim_top = rim_accent_rgb
        self._hovered = False

        self._title_font = tkfont.Font(family=text_family, size=8, weight="bold")
        self._val_font = tkfont.Font(family=text_family, size=12, weight="bold")
        self._sub_font = tkfont.Font(family=text_family, size=8)
        self._icon_font = tkfont.Font(family=icon_family, size=13)

        card_h = max(
            self._s(66),
            self._title_font.metrics("linespace")
            + self._val_font.metrics("linespace")
            + self._sub_font.metrics("linespace")
            + self._s(18),
        )
        super().__init__(parent, height=card_h, bg=outer_bg, highlightthickness=0, bd=0)
        self._pw = 0
        self._ph = card_h
        self._bg_photo: Optional[tk.PhotoImage] = None
        self._badge_photo: Optional[tk.PhotoImage] = None

        self.bind("<Configure>", self._on_resize)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))

    def set_values(self, value: str, subtitle: Optional[str] = None) -> None:
        self._value = value
        if subtitle is not None:
            self._subtitle = subtitle
        self._redraw()

    def _set_hover(self, state: bool) -> None:
        if self._hovered != state:
            self._hovered = state
            self._redraw()

    def _on_resize(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        if event.width > 20 and (event.width != self._pw or event.height != self._ph):
            self._pw = event.width
            self._ph = event.height
            self._redraw()

    def _redraw(self) -> None:
        if self._pw < 20:
            return
        self.delete("all")
        top_c = RGB_CARD_HOVER_TOP if self._hovered else RGB_CARD_TOP
        bot_c = RGB_CARD_HOVER_BOT if self._hovered else RGB_CARD_BOT
        png = _make_glass_png(self._pw, self._ph, self._s(14), top_c, bot_c, self._rim_top, RGB_PANEL_RIM_BOT)
        self._bg_photo = tk.PhotoImage(data=png)
        self.create_image(0, 0, anchor="nw", image=self._bg_photo)

        # Frosted jewel squircle icon badge
        bsz = self._s(40)
        bx = self._s(13)
        by = (self._ph - bsz) // 2
        br, bg, bb = self._badge_rgb
        badge_png = _make_glass_png(
            bsz,
            bsz,
            self._s(11),
            (br, bg, bb),
            (max(0, br - 10), max(0, bg - 10), max(0, bb - 10)),
            self._rim_top,
            (max(0, br - 24), max(0, bg - 24), max(0, bb - 24)),
        )
        self._badge_photo = tk.PhotoImage(data=badge_png)
        self.create_image(bx, by, anchor="nw", image=self._badge_photo)
        self.create_text(
            bx + bsz // 2,
            by + bsz // 2,
            text=self._icon,
            anchor="center",
            fill=self._accent_hex,
            font=self._icon_font,
        )

        tx = bx + bsz + self._s(12)
        t_lh = self._title_font.metrics("linespace")
        v_lh = self._val_font.metrics("linespace")
        s_lh = self._sub_font.metrics("linespace")
        block_h = t_lh + v_lh + s_lh + self._s(2)
        y0 = max(self._s(7), (self._ph - block_h) // 2)

        self.create_text(tx, y0, text=self._title, anchor="nw", fill=FG_MUTED, font=self._title_font)
        self.create_text(tx, y0 + t_lh, text=self._value, anchor="nw", fill=FG_PRIMARY, font=self._val_font)
        self.create_text(
            tx,
            y0 + t_lh + v_lh + self._s(1),
            text=self._subtitle,
            anchor="nw",
            fill=FG_SECONDARY,
            font=self._sub_font,
        )


class GlassDropdown(tk.Canvas):
    """Rounded recessed glass selector pill with dark popup menu."""

    def __init__(
        self,
        parent: tk.Widget,
        variable: tk.StringVar,
        values: list[str],
        scale_fn: Callable[[int], int],
        icon_family: str = "Segoe Fluent Icons",
        text_family: str = "Segoe UI",
        outer_bg: str = BG_GLASS_BODY,
        on_select: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._s = scale_fn
        self.variable = variable
        self.values = values
        self._on_select = on_select
        self._hovered = False

        self._font = tkfont.Font(family=text_family, size=9, weight="bold")
        self._icon_font = tkfont.Font(family=icon_family, size=8)

        max_text_w = max((self._font.measure(v) for v in values), default=60)
        w = max_text_w + self._icon_font.measure(ICO_CHEVRON) + self._s(28)
        h = max(self._s(28), self._font.metrics("linespace") + self._s(10))

        super().__init__(parent, width=w, height=h, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._pw = w
        self._ph = h
        self._photo: Optional[tk.PhotoImage] = None

        self._menu = tk.Menu(
            self,
            tearoff=0,
            bg="#ffffff",
            fg=FG_PRIMARY,
            activebackground="#2563eb",
            activeforeground="#ffffff",
            relief="flat",
            bd=1,
            font=(text_family, 9),
        )
        for val in values:
            self._menu.add_command(label=f"  {val}  ", command=lambda v=val: self._pick(v))

        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._open_menu)
        self.variable.trace_add("write", lambda *_: self._redraw())
        self._redraw()

    def _pick(self, val: str) -> None:
        self.variable.set(val)
        if self._on_select is not None:
            self._on_select(val)

    def _set_hover(self, state: bool) -> None:
        self._hovered = state
        self._redraw()

    def _open_menu(self, _e: object) -> None:
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self._ph + self._s(2)
        self._menu.tk_popup(x, y)

    def _redraw(self) -> None:
        self.delete("all")
        rim_t = (96, 165, 250) if self._hovered else RGB_RECESSED_RIM_TOP
        rim_b = (59, 130, 246) if self._hovered else RGB_RECESSED_RIM_BOT
        png = _make_glass_png(self._pw, self._ph, self._s(8), RGB_RECESSED_TOP, RGB_RECESSED_BOT, rim_t, rim_b)
        self._photo = tk.PhotoImage(data=png)
        self.create_image(0, 0, anchor="nw", image=self._photo)

        cy = self._ph // 2
        self.create_text(self._s(11), cy, text=self.variable.get(), anchor="w", fill=FG_PRIMARY, font=self._font)
        self.create_text(
            self._pw - self._s(10),
            cy,
            text=ICO_CHEVRON,
            anchor="e",
            fill="#2563eb",
            font=self._icon_font,
        )


class GlassStepper(tk.Canvas):
    """Rounded recessed glass numeric stepper [-  4  +] bound to IntVar."""

    def __init__(
        self,
        parent: tk.Widget,
        variable: tk.IntVar,
        min_val: int,
        max_val: int,
        scale_fn: Callable[[int], int],
        icon_family: str = "Segoe Fluent Icons",
        text_family: str = "Segoe UI",
        outer_bg: str = BG_GLASS_BODY,
    ) -> None:
        self._s = scale_fn
        self.variable = variable
        self.min_val = min_val
        self.max_val = max_val
        self._hover_zone: Optional[str] = None

        self._font = tkfont.Font(family=text_family, size=9, weight="bold")
        self._icon_font = tkfont.Font(family=icon_family, size=8)

        self._btn_w = self._s(26)
        num_w = self._font.measure("20") + self._s(16)
        w = 2 * self._btn_w + num_w
        h = max(self._s(28), self._font.metrics("linespace") + self._s(10))

        super().__init__(parent, width=w, height=h, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._pw = w
        self._ph = h
        self._photo: Optional[tk.PhotoImage] = None

        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.variable.trace_add("write", lambda *_: self._redraw())
        self._redraw()

    def _zone(self, x: int) -> Optional[str]:
        if x <= self._btn_w:
            return "dec"
        if x >= self._pw - self._btn_w:
            return "inc"
        return None

    def _on_motion(self, e: tk.Event) -> None:  # type: ignore[type-arg]
        z = self._zone(e.x)
        if z != self._hover_zone:
            self._hover_zone = z
            self._redraw()

    def _on_leave(self, _e: object) -> None:
        if self._hover_zone is not None:
            self._hover_zone = None
            self._redraw()

    def _on_click(self, e: tk.Event) -> None:  # type: ignore[type-arg]
        z = self._zone(e.x)
        cur = int(self.variable.get())
        if z == "dec" and cur > self.min_val:
            self.variable.set(cur - 1)
        elif z == "inc" and cur < self.max_val:
            self.variable.set(cur + 1)

    def _redraw(self) -> None:
        self.delete("all")
        png = _make_glass_png(
            self._pw,
            self._ph,
            self._s(8),
            RGB_RECESSED_TOP,
            RGB_RECESSED_BOT,
            RGB_RECESSED_RIM_TOP,
            RGB_RECESSED_RIM_BOT,
        )
        self._photo = tk.PhotoImage(data=png)
        self.create_image(0, 0, anchor="nw", image=self._photo)

        cy = self._ph // 2
        dec_col = "#2563eb" if self._hover_zone == "dec" else FG_SECONDARY
        inc_col = "#2563eb" if self._hover_zone == "inc" else FG_SECONDARY

        self.create_text(self._btn_w // 2, cy, text=ICO_MINUS, anchor="center", fill=dec_col, font=self._icon_font)
        self.create_text(self._pw // 2, cy, text=str(self.variable.get()), anchor="center", fill=FG_PRIMARY, font=self._font)
        self.create_text(
            self._pw - self._btn_w // 2,
            cy,
            text=ICO_PLUS,
            anchor="center",
            fill=inc_col,
            font=self._icon_font,
        )


class GlassStatusPill(tk.Canvas):
    """Rounded frosted status badge capsule in header."""

    def __init__(
        self,
        parent: tk.Widget,
        scale_fn: Callable[[int], int],
        text_family: str = "Segoe UI",
        outer_bg: str = BG_APP,
    ) -> None:
        self._s = scale_fn
        self._text = "IDLE"
        self._fg = "#2563eb"
        self._font = tkfont.Font(family=text_family, size=9, weight="bold")
        h = max(self._s(30), self._font.metrics("linespace") + self._s(10))
        w = self._measure_w()
        super().__init__(parent, width=w, height=h, bg=outer_bg, highlightthickness=0, bd=0)
        self._pw = w
        self._ph = h
        self._photo: Optional[tk.PhotoImage] = None
        self._redraw()

    def _measure_w(self) -> int:
        return self._s(26) + self._font.measure(self._text) + self._s(14)

    def set_status(self, text: str, fg: str) -> None:
        self._text = text
        self._fg = fg
        nw = self._measure_w()
        if nw != self._pw:
            self._pw = nw
            self.configure(width=nw)
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        png = _make_glass_png(
            self._pw,
            self._ph,
            self._ph // 2 - 1,
            (255, 255, 255),
            (246, 249, 252),
            (196, 207, 222),
            (186, 198, 214),
        )
        self._photo = tk.PhotoImage(data=png)
        self.create_image(0, 0, anchor="nw", image=self._photo)

        r = self._s(4)
        cx = self._s(14)
        cy = self._ph // 2
        self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=self._fg, outline=self._fg)
        self.create_text(cx + self._s(10), cy, text=self._text, anchor="w", fill=self._fg, font=self._font)


class GlassProgressBar(tk.Canvas):
    """Smooth rounded capsule progress bar."""

    def __init__(
        self,
        parent: tk.Widget,
        variable: tk.DoubleVar,
        scale_fn: Callable[[int], int],
        outer_bg: str = BG_GLASS_BODY,
    ) -> None:
        self._s = scale_fn
        self.variable = variable
        h = self._s(10)
        super().__init__(parent, height=h, bg=outer_bg, highlightthickness=0, bd=0)
        self._pw = 0
        self._ph = h
        self._trough_photo: Optional[tk.PhotoImage] = None
        self._fill_photo: Optional[tk.PhotoImage] = None

        self.bind("<Configure>", self._on_resize)
        self.variable.trace_add("write", lambda *_: self._redraw())

    def _on_resize(self, e: tk.Event) -> None:  # type: ignore[type-arg]
        if e.width > 20 and e.width != self._pw:
            self._pw = e.width
            self._redraw()

    def _redraw(self) -> None:
        if self._pw < 20:
            return
        self.delete("all")
        rad = self._ph // 2 - 1
        trough_png = _make_glass_png(
            self._pw,
            self._ph,
            rad,
            (214, 222, 234),
            (222, 229, 239),
            (196, 207, 222),
            (204, 214, 228),
        )
        self._trough_photo = tk.PhotoImage(data=trough_png)
        self.create_image(0, 0, anchor="nw", image=self._trough_photo)

        pct = max(0.0, min(100.0, float(self.variable.get())))
        if pct > 0.4:
            fw = max(self._ph, int(round(self._pw * (pct / 100.0))))
            fill_png = _make_glass_png(
                fw,
                self._ph,
                rad,
                (59, 130, 246),
                (37, 99, 235),
                (147, 197, 253),
                (37, 99, 235),
            )
            self._fill_photo = tk.PhotoImage(data=fill_png)
            self.create_image(0, 0, anchor="nw", image=self._fill_photo)


# ---------------------------------------------------------------------------
# Simulated Sample Data
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Main Application Window
# ---------------------------------------------------------------------------
class OneClickRootGUI:
    """Windows Desktop Application for OneClickRoot (Frosted Glassmorphism + High-DPI)."""

    def __init__(self, root: tk.Tk, config_path: str = "config.yaml", self_test: bool = False) -> None:
        self.root = root
        self.config_path = config_path
        self.self_test = self_test

        self.cfg: AppConfig = load_config(config_path)
        self.fw_mgr = FirmwareManager(self.cfg)
        self.detector = HybridDetector(self.cfg)

        self.devices: list[DeviceInfo] = []
        self.selected_ids: set[str] = set()
        self.orch: Optional[MassFlashOrchestrator] = None
        self.is_scanning = False
        self.is_flashing = False
        self.watch_active = False
        self.active_page = "devices"
        self._last_job_states: dict[str, tuple[str, str]] = {}
        self._last_jobs_by_id: dict[str, FlashJob] = {}
        self._prev_ap_opt = AP_OPT_STOCK if self.cfg.flashing.ap_mode == "stock" else AP_OPT_ROOT
        self._prev_csc_opt = CSC_OPT_WIPE if self.cfg.flashing.csc_mode == "csc" else CSC_OPT_HOME
        self._last_wifi_ssid = ""
        self._last_wifi_pass = ""
        self._last_wifi_sec = "auto"
        self._ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._brand_photo: Optional[tk.PhotoImage] = None

        self.dpi_scale = max(1.0, float(self.root.winfo_fpixels("1i")) / 96.0)
        if _IS_WIN:
            self.icon_family = _pick_font_family(("Segoe Fluent Icons", "Segoe MDL2 Assets"), "Segoe UI Symbol")
            self.display_family = _pick_font_family(("Segoe UI Variable Display", "Segoe UI"), "Segoe UI")
            self.text_family = _pick_font_family(("Segoe UI Variable Text", "Segoe UI"), "Segoe UI")
        else:
            self.icon_family = _pick_font_family(("DejaVu Sans", "Noto Sans", "Liberation Sans"), "TkDefaultFont")
            self.display_family = _pick_font_family(
                ("Noto Sans", "Ubuntu", "DejaVu Sans", "Liberation Sans", "SF Pro Display"),
                "TkDefaultFont",
            )
            self.text_family = _pick_font_family(
                ("Noto Sans", "Ubuntu", "DejaVu Sans", "Liberation Sans", "SF Pro Text"),
                "TkDefaultFont",
            )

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

    def _s(self, px: int) -> int:
        return max(1, int(round(px * self.dpi_scale)))

    # ------------------------------------------------------------------
    # Window & Theme Styling
    # ------------------------------------------------------------------
    def _configure_window(self) -> None:
        self.root.title("OneClickRoot — Samsung Galaxy A04 (Auto-BIT + HOME_CSC)")
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()

        target_w = min(self._s(1560), int(sw * 0.95))
        target_h = min(self._s(810), int(sh * 0.87))
        pos_x = max(0, (sw - target_w) // 2)
        pos_y = max(0, (sh - target_h) // 2 - self._s(16))

        self.root.geometry(f"{target_w}x{target_h}+{pos_x}+{pos_y}")
        self.root.minsize(min(self._s(1180), int(sw * 0.8)), min(self._s(620), int(sh * 0.7)))
        self.root.configure(bg=BG_APP)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        _apply_win11_glass_window(self.root)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")

        body_font = tkfont.Font(family=self.text_family, size=9)
        row_h = max(self._s(32), body_font.metrics("linespace") + self._s(12))

        style.configure(
            "Treeview",
            background=ROW_EVEN,
            fieldbackground=ROW_EVEN,
            foreground=FG_PRIMARY,
            rowheight=row_h,
            borderwidth=0,
            relief="flat",
            font=(self.text_family, 9),
        )
        style.configure(
            "Treeview.Heading",
            background=BG_GLASS_DEEP,
            foreground="#475569",
            padding=(self._s(8), self._s(7)),
            font=(self.text_family, 9, "bold"),
            borderwidth=0,
            relief="flat",
        )
        style.map(
            "Treeview.Heading",
            background=[("active", "#d5deea")],
            foreground=[("active", FG_PRIMARY)],
        )
        style.map(
            "Treeview",
            background=[("selected", "#cfe0fb")],
            foreground=[("selected", FG_PRIMARY)],
        )

        for orient in ("Vertical", "Horizontal"):
            style.configure(
                f"{orient}.TScrollbar",
                background="#c3cddb",
                troughcolor=BG_GLASS_DEEP,
                bordercolor=BG_GLASS_DEEP,
                arrowcolor=FG_MUTED,
                relief="flat",
                width=self._s(9),
            )
            style.map(f"{orient}.TScrollbar", background=[("active", "#a5b3c7")])

    # ------------------------------------------------------------------
    # Frosted Glass Layout Construction
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        pad_x = self._s(18)

        # 0. Left sidebar (brand + vertical navigation) and right main area
        sidebar = tk.Frame(self.root, bg=BG_SIDEBAR)
        sidebar.pack(side="left", fill="y")
        tk.Frame(self.root, bg=BORDER_SUBTLE, width=1).pack(side="left", fill="y")
        main_area = tk.Frame(self.root, bg=BG_APP)
        main_area.pack(side="left", fill="both", expand=True)

        brand = tk.Frame(sidebar, bg=BG_SIDEBAR, padx=self._s(16), pady=self._s(18))
        brand.pack(fill="x")
        bsz = self._s(40)
        emblem = tk.Canvas(brand, width=bsz, height=bsz, bg=BG_SIDEBAR, highlightthickness=0, bd=0)
        emblem.pack(side="left", padx=(0, self._s(11)))
        brand_png = _make_glass_png(bsz, bsz, self._s(12), (59, 130, 246), (29, 78, 216), (147, 197, 253), (29, 78, 216))
        self._brand_photo = tk.PhotoImage(data=brand_png)
        emblem.create_image(0, 0, anchor="nw", image=self._brand_photo)
        emblem.create_text(bsz // 2, bsz // 2, text=ICO_BOLT, anchor="center", fill="#ffffff", font=(self.icon_family, 14))

        title_col = tk.Frame(brand, bg=BG_SIDEBAR)
        title_col.pack(side="left")
        tk.Label(title_col, text="OneClickRoot", bg=BG_SIDEBAR, fg=FG_PRIMARY, font=(self.display_family, 13, "bold")).pack(anchor="w")
        tk.Label(title_col, text="Galaxy A04 Mass-Root", bg=BG_SIDEBAR, fg=FG_MUTED, font=(self.text_family, 8)).pack(anchor="w")

        tk.Frame(sidebar, bg=BORDER_SUBTLE, height=1).pack(fill="x", padx=self._s(14), pady=(0, self._s(12)))

        self.seg_nav = SidebarNav(
            sidebar,
            items=[
                ("devices", ICO_PHONE, "Devices & Flash"),
                ("firmware", ICO_PACKAGE, "Firmware Repo"),
                ("logs", ICO_CONSOLE, "Activity Logs"),
            ],
            on_select=self._switch_page,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            outer_bg=BG_SIDEBAR,
        )
        self.seg_nav.pack(anchor="n", padx=0)

        tk.Label(
            sidebar,
            text="Auto-BIT  •  HOME_CSC Safe\nAnti-Rollback aktif",
            bg=BG_SIDEBAR,
            fg=FG_SECONDARY,
            justify="left",
            font=(self.text_family, 8),
        ).pack(side="bottom", anchor="w", padx=self._s(18), pady=self._s(16))

        # 1. Top bar: page title + status capsule
        header = tk.Frame(main_area, bg=BG_APP, padx=pad_x, pady=self._s(14))
        header.pack(fill="x")
        self.page_title_var = tk.StringVar(value="Devices & Flash")
        title_box = tk.Frame(header, bg=BG_APP)
        title_box.pack(side="left")
        tk.Label(title_box, textvariable=self.page_title_var, bg=BG_APP, fg=FG_PRIMARY, font=(self.display_family, 17, "bold")).pack(anchor="w")
        tk.Label(
            title_box,
            text="Samsung Galaxy A04  •  Auto-BIT & HOME_CSC Safe Flasher",
            bg=BG_APP,
            fg=FG_MUTED,
            font=(self.text_family, 9),
        ).pack(anchor="w")
        self.status_badge = GlassStatusPill(header, scale_fn=self._s, text_family=self.text_family, outer_bg=BG_APP)
        self.status_badge.pack(side="right", anchor="center")

        # 2. Four Floating Frosted Glass KPI Cards
        kpi_row = tk.Frame(main_area, bg=BG_APP, padx=pad_x)
        kpi_row.pack(fill="x", pady=(0, self._s(10)))
        for idx in range(4):
            kpi_row.columnconfigure(idx, weight=1, uniform="kpi")

        gap_kpi = self._s(10)
        self.card_devices = GlassStatCard(
            kpi_row,
            icon=ICO_PHONE,
            title="HP Terdeteksi",
            value="0 Device",
            subtitle="Menunggu scan USB Hub",
            accent_hex="#2563eb",
            badge_rgb=(219, 234, 254),
            rim_accent_rgb=(147, 197, 253),
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.card_devices.grid(row=0, column=0, sticky="ew", padx=(0, gap_kpi))

        self.card_bl = GlassStatCard(
            kpi_row,
            icon=ICO_UNLOCK,
            title="Bootloader Status",
            value="0 Unlocked",
            subtitle="0 Locked  •  0 Unknown",
            accent_hex="#047857",
            badge_rgb=(209, 250, 229),
            rim_accent_rgb=(110, 231, 183),
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.card_bl.grid(row=0, column=1, sticky="ew", padx=(0, gap_kpi))

        self.card_root = GlassStatCard(
            kpi_row,
            icon=ICO_SHIELD,
            title="Root & Kitsune",
            value="0 Rooted",
            subtitle="0 Kitsune Mask aktif",
            accent_hex="#7e22ce",
            badge_rgb=(237, 233, 254),
            rim_accent_rgb=(196, 181, 253),
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.card_root.grid(row=0, column=2, sticky="ew", padx=(0, gap_kpi))

        self.card_fw = GlassStatCard(
            kpi_row,
            icon=ICO_PACKAGE,
            title="Firmware Ready",
            value="0 BIT Set",
            subtitle="HOME_CSC Guard aktif",
            accent_hex="#b45309",
            badge_rgb=(254, 243, 199),
            rim_accent_rgb=(252, 211, 77),
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.card_fw.grid(row=0, column=3, sticky="ew")

        # 3. Frosted Glass Command Deck (Actions + Options)
        self.cmd_panel = GlassPanel(main_area, scale_fn=self._s, radius=15, pad_x=14, pad_y=10, outer_bg=BG_APP)
        self.cmd_panel.pack(fill="x", padx=pad_x, pady=(0, self._s(10)))
        self._build_command_deck(self.cmd_panel.body)
        self.cmd_panel.sync_height_to_body()

        # 4. Main Frosted Glass Content Card (Hosts Devices / Firmware / Logs pages)
        self.main_glass = GlassPanel(main_area, scale_fn=self._s, radius=16, pad_x=14, pad_y=12, outer_bg=BG_APP)
        self.main_glass.pack(fill="both", expand=True, padx=pad_x, pady=(0, self._s(14)))

        self.page_devices = tk.Frame(self.main_glass.body, bg=BG_GLASS_BODY)
        self.page_firmware = tk.Frame(self.main_glass.body, bg=BG_GLASS_BODY)
        self.page_logs = tk.Frame(self.main_glass.body, bg=BG_GLASS_BODY)

        self._build_devices_page(self.page_devices)
        self._build_firmware_page(self.page_firmware)
        self._build_logs_page(self.page_logs)

        self._switch_page("devices")

    def _make_dark_menu(self, parent: tk.Widget) -> tk.Menu:
        return tk.Menu(
            parent,
            tearoff=0,
            bg="#ffffff",
            fg=FG_PRIMARY,
            activebackground="#2563eb",
            activeforeground="#ffffff",
            relief="flat",
            bd=1,
            font=(self.text_family, 9),
        )

    def _build_command_deck(self, host: tk.Frame) -> None:
        # Row 1: Rounded Glass Action Pills with Fluent Icons
        row1 = tk.Frame(host, bg=BG_GLASS_BODY)
        row1.pack(fill="x")

        gap = self._s(6)
        self.btn_scan = GlassButton(
            row1,
            text="Scan",
            icon=ICO_SCAN,
            command=self.on_scan_clicked,
            theme=THEME_BLUE,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_scan.pack(side="left", padx=(0, gap))

        self.btn_flash = GlassButton(
            row1,
            text="Flash Ready",
            icon=ICO_BOLT,
            command=self.on_flash_clicked,
            theme=THEME_EMERALD,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=12,
        )
        self.btn_flash.pack(side="left", padx=(0, gap))

        self.btn_retry = GlassButton(
            row1,
            text="Retry Failed",
            icon=ICO_RETRY,
            command=self.on_retry_failed_clicked,
            theme=THEME_AMBER,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_retry.configure(state="disabled")
        self.btn_retry.pack(side="left", padx=(0, gap))

        self.btn_stop = GlassButton(
            row1,
            text="Stop Queue",
            icon=ICO_STOP,
            command=self.on_stop_clicked,
            theme=THEME_RUBY,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_stop.configure(state="disabled")
        self.btn_stop.pack(side="left", padx=(0, gap))

        self.btn_watch = GlassButton(
            row1,
            text="Watch: OFF",
            icon=ICO_USB,
            command=self.on_toggle_watch,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_watch.pack(side="left", padx=(0, self._s(8)))

        # Soft vertical glass divider
        tk.Frame(row1, bg=BORDER_SUBTLE, width=1, height=self._s(22)).pack(side="left", padx=(0, self._s(8)))

        self.btn_identify = GlassButton(
            row1,
            text="Identify",
            icon=ICO_IDENTIFY,
            command=self.on_identify_clicked,
            theme=THEME_TEAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_identify.pack(side="left", padx=(0, gap))

        self.btn_reboot = GlassButton(
            row1,
            text="Reboot ▾",
            icon=ICO_POWER,
            command=self._open_reboot_menu,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_reboot.pack(side="left", padx=(0, gap))

        self._reboot_menu = self._make_dark_menu(self.btn_reboot)
        self._reboot_menu.add_command(
            label="  Reboot -> Download Mode  ",
            command=lambda: self._run_mass_reboot(self._get_checked_devices(), "download"),
        )
        self._reboot_menu.add_command(
            label="  Reboot -> Recovery Mode (ADB)  ",
            command=lambda: self._run_mass_reboot(self._get_checked_devices(), "recovery"),
        )
        self._reboot_menu.add_command(
            label="  Reboot -> Normal System / Exit Download  ",
            command=lambda: self._run_mass_reboot(self._get_checked_devices(), "normal"),
        )

        self.btn_tools = GlassButton(
            row1,
            text="ADB & Tools ▾",
            icon=ICO_TOOLS,
            command=self._open_tools_menu,
            theme=THEME_AMETHYST,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_tools.pack(side="left", padx=(0, gap))

        self._tools_menu = self._make_dark_menu(self.btn_tools)
        self._tools_menu.add_command(label="  Install Kitsune / Magisk (ADB)  ", command=self.on_install_kitsune_clicked)
        self._tools_menu.add_command(label="  Install Custom APK... (ADB)  ", command=self.on_install_custom_apk_clicked)
        self._tools_menu.add_command(label="  Connect WiFi Massal... (ADB)  ", command=self.on_connect_wifi_clicked)
        self._tools_menu.add_separator()
        self._tools_menu.add_command(label="  Pilih File Custom AP (.tar/.tar.md5)...  ", command=self._prompt_custom_ap)
        self._tools_menu.add_command(label="  Pilih File Custom CSC (.tar/.tar.md5)...  ", command=self._prompt_custom_csc)
        self._tools_menu.add_command(label="  Reset AP & CSC ke Default (Root + HOME_CSC)  ", command=self._reset_ap_csc_defaults)
        self._tools_menu.add_separator()
        self._tools_menu.add_command(label="  Cek & Install Driver MTK / UsbDk (Redmi 12C)  ", command=self.on_check_mtk_drivers_clicked)
        self._tools_menu.add_command(label="  Cek Bentrok Port (Odin3 / SmartSwitch)  ", command=self.on_check_conflicts_clicked)
        self._tools_menu.add_command(label="  Pilih Semua Device (☑)  ", command=lambda: self._set_all_selection(True))
        self._tools_menu.add_command(label="  Hapus Semua Pilihan (☐)  ", command=lambda: self._set_all_selection(False))

        self.btn_reload_fw = GlassButton(
            row1,
            text="Reload FW",
            icon=ICO_SCAN,
            command=self.on_reload_firmware,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            pad_x=11,
        )
        self.btn_reload_fw.pack(side="right")

        # Frosted hairline divider
        tk.Frame(host, bg="#d9e0ea", height=1).pack(fill="x", pady=(self._s(8), self._s(8)))

        # Row 2: AP & CSC Selectors + Toggle Switches + Backend & Workers
        row2 = tk.Frame(host, bg=BG_GLASS_BODY)
        row2.pack(fill="x")

        init_ap = (
            AP_OPT_CUSTOM
            if self.cfg.flashing.ap_mode == "custom" and self.cfg.flashing.custom_ap_path
            else (AP_OPT_STOCK if self.cfg.flashing.ap_mode == "stock" else AP_OPT_ROOT)
        )
        self.ap_choice_var = tk.StringVar(value=init_ap)
        self.ap_pill = GlassDropdown(
            row2,
            variable=self.ap_choice_var,
            values=AP_OPTIONS,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            on_select=self._on_ap_mode_selected,
        )
        self.ap_pill.pack(side="left", padx=(0, self._s(8)))

        init_csc = (
            CSC_OPT_CUSTOM
            if self.cfg.flashing.csc_mode == "custom" and self.cfg.flashing.custom_csc_path
            else (CSC_OPT_WIPE if self.cfg.flashing.csc_mode == "csc" else CSC_OPT_HOME)
        )
        self.csc_choice_var = tk.StringVar(value=init_csc)
        self.csc_pill = GlassDropdown(
            row2,
            variable=self.csc_choice_var,
            values=CSC_OPTIONS,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            on_select=self._on_csc_mode_selected,
        )
        self.csc_pill.pack(side="left", padx=(0, self._s(14)))

        self.quick_root_var = tk.BooleanVar(value=self.cfg.flashing.quick_root_only)
        self.quick_root_switch = GlassSwitch(
            row2,
            text="Quick (boot+vbmeta)",
            variable=self.quick_root_var,
            accent_theme=THEME_EMERALD,
            scale_fn=self._s,
            text_family=self.text_family,
        )
        self.quick_root_switch.pack(side="left", padx=(0, self._s(14)))
        self.quick_root_var.trace_add("write", lambda *_: self._on_flash_option_changed())

        self.auto_kitsune_var = tk.BooleanVar(value=False)
        self.auto_kitsune_switch = GlassSwitch(
            row2,
            text="Auto Kitsune",
            variable=self.auto_kitsune_var,
            accent_theme=THEME_AMETHYST,
            scale_fn=self._s,
            text_family=self.text_family,
        )
        self.auto_kitsune_switch.pack(side="left", padx=(0, self._s(10)))

        apk_choices = ["Magisk: Auto (Brand)", *[f"Magisk: {p.name}" for p in self.cfg.list_available_apks()]]
        cur_choice = (self.cfg.flashing.magisk_apk_choice or "auto").strip()
        init_magisk = (
            f"Magisk: {cur_choice}"
            if cur_choice.lower() != "auto" and f"Magisk: {cur_choice}" in apk_choices
            else apk_choices[0]
        )
        self.magisk_apk_var = tk.StringVar(value=init_magisk)
        self.magisk_pill = GlassDropdown(
            row2,
            variable=self.magisk_apk_var,
            values=apk_choices,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            on_select=self._on_magisk_apk_selected,
        )
        self.magisk_pill.pack(side="left")

        # Right side controls
        cfg_right = tk.Frame(row2, bg=BG_GLASS_BODY)
        cfg_right.pack(side="right")

        tk.Label(
            cfg_right,
            text="Backend",
            bg=BG_GLASS_BODY,
            fg=FG_MUTED,
            font=(self.text_family, 9),
        ).pack(side="left", padx=(0, self._s(6)))

        self.backend_var = tk.StringVar(value=self.cfg.backend)
        self.backend_pill = GlassDropdown(
            cfg_right,
            variable=self.backend_var,
            values=sorted(BACKENDS.keys()),
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.backend_pill.pack(side="left", padx=(0, self._s(12)))

        tk.Label(
            cfg_right,
            text="Workers",
            bg=BG_GLASS_BODY,
            fg=FG_MUTED,
            font=(self.text_family, 9),
        ).pack(side="left", padx=(0, self._s(6)))

        self.workers_var = tk.IntVar(value=self.cfg.flashing.max_workers)
        self.workers_stepper = GlassStepper(
            cfg_right,
            variable=self.workers_var,
            min_val=1,
            max_val=20,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.workers_stepper.pack(side="left")

    def _switch_page(self, key: str) -> None:
        self.active_page = key
        self.seg_nav.set_active(key)
        self.page_title_var.set({"devices": "Devices & Flash", "firmware": "Firmware Repository", "logs": "Activity Logs"}.get(key, key))
        self.page_devices.pack_forget()
        self.page_firmware.pack_forget()
        self.page_logs.pack_forget()

        if key == "devices":
            self.page_devices.pack(fill="both", expand=True)
        elif key == "firmware":
            self.page_firmware.pack(fill="both", expand=True)
        elif key == "logs":
            self.page_logs.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Pages Inside Main Frosted Glass Card
    # ------------------------------------------------------------------
    def _build_devices_page(self, parent: tk.Frame) -> None:
        table_wrap = tk.Frame(parent, bg=ROW_EVEN, highlightthickness=1, highlightbackground="#d3dbe7")
        table_wrap.pack(fill="both", expand=True)
        table_wrap.rowconfigure(0, weight=1)
        table_wrap.columnconfigure(0, weight=1)

        cols = (
            "sel",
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
        self.dev_tree = ttk.Treeview(table_wrap, columns=cols, show="headings", selectmode="extended")

        hdr_font = tkfont.Font(family=self.text_family, size=9, weight="bold")
        headings = [
            ("sel", "☑", 34, "center"),
            ("port", "Port / ID", 84, "w"),
            ("serial", "Serial Number", 98, "w"),
            ("mode", "Mode", 122, "w"),
            ("model", "Model", 68, "center"),
            ("bootloader", "Bootloader", 104, "w"),
            ("bit", "BIT", 38, "center"),
            ("bl_status", "BL Unlock", 170, "w"),
            ("root_status", "Root", 118, "w"),
            ("magisk_app", "Kitsune/Magisk", 100, "w"),
            ("csc", "CSC", 42, "center"),
            ("firmware", "Firmware", 110, "center"),
            ("status", "Status", 96, "center"),
            ("progress", "Progress", 60, "e"),
            ("message", "Keterangan", 260, "w"),
        ]
        for col_id, title, base_w, anchor in headings:
            min_hdr_w = hdr_font.measure(title) + self._s(16)
            col_w = max(self._s(base_w), min_hdr_w)
            self.dev_tree.heading(col_id, text=title, anchor=anchor)  # type: ignore[arg-type]
            self.dev_tree.column(
                col_id,
                width=col_w,
                minwidth=min_hdr_w,
                stretch=(col_id == "message"),
                anchor=anchor,  # type: ignore[arg-type]
            )

        self.dev_tree.tag_configure("even", background=ROW_EVEN)
        self.dev_tree.tag_configure("odd", background=ROW_ODD)
        self.dev_tree.tag_configure("unlocked", foreground="#047857")
        self.dev_tree.tag_configure("locked", foreground="#b91c1c")
        self.dev_tree.tag_configure("unknown", foreground="#b45309")
        self.dev_tree.tag_configure("flashing", foreground="#2563eb")
        self.dev_tree.tag_configure("done", foreground="#15803d")
        self.dev_tree.tag_configure("failed", foreground="#b91c1c")
        self.dev_tree.tag_configure("cancelled", foreground="#b45309")

        yscroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.dev_tree.yview)
        xscroll = ttk.Scrollbar(table_wrap, orient="horizontal", command=self.dev_tree.xview)
        self.dev_tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)

        self.dev_tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        self.dev_tree.bind("<<TreeviewSelect>>", self._on_device_selected)
        self.dev_tree.bind("<Button-1>", self._on_tree_left_click, add="+")
        self.dev_tree.bind("<Button-3>", self._on_tree_right_click)
        self.dev_tree.bind("<space>", self._on_tree_space_toggle)

        self._ctx_menu = self._make_dark_menu(self.dev_tree)

        # Footer Inspector + Rounded Capsule Progress Bar
        footer = tk.Frame(parent, bg=BG_GLASS_BODY, pady=self._s(4))
        footer.pack(fill="x", pady=(self._s(8), 0))

        info_row = tk.Frame(footer, bg=BG_GLASS_BODY)
        info_row.pack(fill="x", pady=(0, self._s(6)))

        tk.Label(
            info_row,
            text=ICO_INFO,
            bg=BG_GLASS_BODY,
            fg="#2563eb",
            font=(self.icon_family, 10),
        ).pack(side="left", padx=(0, self._s(7)))

        self.detail_var = tk.StringVar(
            value="Pilih baris HP untuk melihat detail Serial Number, BIT & Status Bootloader."
        )
        tk.Label(
            info_row,
            textvariable=self.detail_var,
            bg=BG_GLASS_BODY,
            fg=FG_SECONDARY,
            font=(self.text_family, 9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        self.pct_label = tk.Label(
            info_row,
            text="0.0%",
            bg=BG_GLASS_BODY,
            fg="#2563eb",
            font=("Consolas", 9, "bold"),
        )
        self.pct_label.pack(side="right", padx=(self._s(8), 0))

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progressbar = GlassProgressBar(footer, variable=self.progress_var, scale_fn=self._s)
        self.progressbar.pack(fill="x")

    def _build_firmware_page(self, parent: tk.Frame) -> None:
        top_bar = tk.Frame(parent, bg=BG_GLASS_BODY)
        top_bar.pack(fill="x", pady=(0, self._s(10)))

        tk.Label(
            top_bar,
            text=ICO_FOLDER,
            bg=BG_GLASS_BODY,
            fg="#b45309",
            font=(self.icon_family, 11),
        ).pack(side="left", padx=(0, self._s(8)))

        tk.Label(
            top_bar,
            text=f"Folder Firmware: {self.cfg.firmware_dir}",
            bg=BG_GLASS_BODY,
            fg=FG_SECONDARY,
            font=(self.text_family, 9),
        ).pack(side="left")

        GlassButton(
            top_bar,
            text="Buka Folder Firmware",
            icon=ICO_FOLDER,
            command=self.on_open_firmware_dir,
            theme=THEME_BLUE,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            height=30,
        ).pack(side="right")

        fw_box = tk.Frame(parent, bg=ROW_EVEN, highlightthickness=1, highlightbackground="#d3dbe7")
        fw_box.pack(fill="both", expand=True)
        fw_box.rowconfigure(0, weight=1)
        fw_box.columnconfigure(0, weight=1)

        cols = ("model", "bit", "bl", "ap_root", "ap_stock", "cp", "home_csc", "csc_wipe")
        self.fw_tree = ttk.Treeview(fw_box, columns=cols, show="headings", height=10)
        hdr_font = tkfont.Font(family=self.text_family, size=9, weight="bold")
        fw_headings = [
            ("model", "Model", 85, "center"),
            ("bit", "BIT", 55, "center"),
            ("bl", "BL Archive", 180, "w"),
            ("ap_root", "AP (Patched/Root)", 190, "w"),
            ("ap_stock", "AP Bawaan (Stock)", 190, "w"),
            ("cp", "CP Archive", 175, "w"),
            ("home_csc", "HOME_CSC (Aman)", 195, "w"),
            ("csc_wipe", "CSC (Wipe Data)", 210, "w"),
        ]
        for col_id, title, base_w, anchor in fw_headings:
            min_w = hdr_font.measure(title) + self._s(18)
            self.fw_tree.heading(col_id, text=title, anchor=anchor)  # type: ignore[arg-type]
            self.fw_tree.column(
                col_id,
                width=max(self._s(base_w), min_w),
                minwidth=min_w,
                stretch=(col_id == "csc_wipe"),
                anchor=anchor,  # type: ignore[arg-type]
            )

        self.fw_tree.tag_configure("even", background=ROW_EVEN)
        self.fw_tree.tag_configure("odd", background=ROW_ODD)

        fw_y = ttk.Scrollbar(fw_box, orient="vertical", command=self.fw_tree.yview)
        fw_x = ttk.Scrollbar(fw_box, orient="horizontal", command=self.fw_tree.xview)
        self.fw_tree.configure(yscrollcommand=fw_y.set, xscrollcommand=fw_x.set)
        self.fw_tree.grid(row=0, column=0, sticky="nsew")
        fw_y.grid(row=0, column=1, sticky="ns")
        fw_x.grid(row=1, column=0, sticky="ew")

        status_strip = tk.Frame(parent, bg=BG_GLASS_DEEP, highlightthickness=1, highlightbackground="#d3dbe7")
        status_strip.pack(fill="x", pady=(self._s(8), 0))
        self.fw_warn_lbl = tk.Label(
            status_strip,
            text="",
            bg=BG_GLASS_DEEP,
            fg="#047857",
            justify="left",
            anchor="w",
            padx=self._s(12),
            pady=self._s(7),
            font=("Consolas", 9),
        )
        self.fw_warn_lbl.pack(fill="x")

    def _build_logs_page(self, parent: tk.Frame) -> None:
        bar = tk.Frame(parent, bg=BG_GLASS_BODY)
        bar.pack(fill="x", pady=(0, self._s(10)))

        tk.Label(
            bar,
            text=ICO_CONSOLE,
            bg=BG_GLASS_BODY,
            fg="#2563eb",
            font=(self.icon_family, 10),
        ).pack(side="left", padx=(0, self._s(8)))

        tk.Label(
            bar,
            text=f"Log Directory: {self.cfg.logs_dir}",
            bg=BG_GLASS_BODY,
            fg=FG_SECONDARY,
            font=(self.text_family, 9),
        ).pack(side="left")

        GlassButton(
            bar,
            text="Buka Folder Logs",
            icon=ICO_FOLDER,
            command=self.on_open_logs_dir,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            height=30,
        ).pack(side="right", padx=(self._s(8), 0))

        GlassButton(
            bar,
            text="Clear Log",
            icon=ICO_CLEAR,
            command=self._clear_log,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            height=30,
        ).pack(side="right")

        log_box = tk.Frame(parent, bg=BG_GLASS_DEEP, highlightthickness=1, highlightbackground="#d3dbe7")
        log_box.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_box,
            bg=BG_GLASS_DEEP,
            fg="#1e293b",
            insertbackground=FG_PRIMARY,
            relief="flat",
            font=("Consolas", 9),
            padx=self._s(12),
            pady=self._s(10),
            wrap="word",
        )
        log_scroll = ttk.Scrollbar(log_box, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")

        self.log_text.tag_configure("ts", foreground="#64748b")
        self.log_text.tag_configure("ok", foreground="#047857")
        self.log_text.tag_configure("warn", foreground="#b45309")
        self.log_text.tag_configure("err", foreground="#b91c1c")
        self.log_text.tag_configure("info", foreground="#1e293b")

    # ------------------------------------------------------------------
    # Helpers & Formatting
    # ------------------------------------------------------------------
    def _set_status(self, text: str, fg: str = "#2563eb") -> None:
        self.status_badge.set_status(text, fg)

    def _log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        lower = msg.lower()
        if any(k in lower for k in ("gagal", "error", "failed")):
            tag = "err"
        elif any(k in lower for k in ("warning", "locked", "skip", "tidak ada")):
            tag = "warn"
        elif any(k in lower for k in ("selesai", "done", "berhasil", "ready", "aktif")):
            tag = "ok"
        else:
            tag = "info"

        self.log_text.insert("end", f"[{ts}] ", ("ts",))
        self.log_text.insert("end", f"{msg}\n", (tag,))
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

    def _format_fw_mode_summary(self) -> str:
        ap_m = self.cfg.flashing.ap_mode
        csc_m = self.cfg.flashing.csc_mode
        if ap_m == "custom" and self.cfg.flashing.custom_ap_path:
            ap_lbl = f"AP:{Path(self.cfg.flashing.custom_ap_path).name[:18]}"
        elif ap_m == "stock":
            ap_lbl = "Stock (Non-Root)"
        else:
            ap_lbl = "Patched (Root)"

        if csc_m == "custom" and self.cfg.flashing.custom_csc_path:
            csc_lbl = f"CSC:{Path(self.cfg.flashing.custom_csc_path).name[:18]}"
        elif csc_m == "csc":
            csc_lbl = "CSC (Wipe)"
        else:
            csc_lbl = "HOME_CSC"
        return f"{ap_lbl} • {csc_lbl}"

    @staticmethod
    def _format_mode_text(dev: DeviceInfo) -> str:
        if dev.mode == DeviceMode.FASTBOOT_MODE:
            return "Fastboot"
        if dev.mode == DeviceMode.MTK_BROM_PRELOADER:
            return "MTK BROM"
        return dev.mode.value

    @staticmethod
    def _apk_display_label(apk_path: str) -> str:
        stem = Path(apk_path).stem
        if "kitsune" in stem.lower():
            return "Kitsune Mask"
        return stem

    def _on_magisk_apk_selected(self, choice: str) -> None:
        raw = choice.removeprefix("Magisk: ").strip()
        if raw.lower().startswith("auto"):
            self.cfg.flashing.magisk_apk_choice = "auto"
            self._log("Magisk APK -> Auto (Samsung: Kitsune Mask, Redmi 12C: Magisk v31.1)")
        else:
            self.cfg.flashing.magisk_apk_choice = raw
            self._log(f"Magisk APK dipilih manual: {raw}")

    def _refresh_firmware_tab(self) -> None:
        for item in self.fw_tree.get_children():
            self.fw_tree.delete(item)

        available = self.fw_mgr.list_available()
        for idx, fw in enumerate(available):
            stripe = "even" if idx % 2 == 0 else "odd"
            self.fw_tree.insert(
                "",
                "end",
                values=(
                    fw.model,
                    f"BIT {fw.bit_char}",
                    fw.bl_path.name if fw.bl_path else "-",
                    fw.ap_patched_path.name if fw.ap_patched_path else "-",
                    fw.ap_stock_path.name if fw.ap_stock_path else "-",
                    fw.cp_path.name if fw.cp_path else "-",
                    fw.home_csc_path.name if fw.home_csc_path else "-",
                    fw.csc_wipe_path.name if fw.csc_wipe_path else "-",
                ),
                tags=(stripe,),
            )

        earth_list = self.fw_mgr.list_earth_firmware()
        for idx, efw in enumerate(earth_list):
            stripe = "even" if (len(available) + idx) % 2 == 0 else "odd"
            self.fw_tree.insert(
                "",
                "end",
                values=(
                    efw.model,
                    efw.os_incremental,
                    efw.lk_patched_path.name if efw.lk_patched_path else "-",
                    efw.boot_magisk_path.name if efw.boot_magisk_path else "-",
                    efw.stock_boot_path.name if efw.stock_boot_path else "-",
                    efw.preloader_path.name if efw.preloader_path else "-",
                    efw.vbmeta_disabled_path.name if efw.vbmeta_disabled_path else "-",
                    efw.stock_vbmeta_path.name if efw.stock_vbmeta_path else "-",
                ),
                tags=(stripe,),
            )

        mode_summary = self._format_fw_mode_summary()
        total_n = len(available) + len(earth_list)
        val_txt = (
            f"{total_n} FW Ready"
            if total_n
            else ("Custom AP" if self.cfg.flashing.ap_mode == "custom" and self.cfg.flashing.custom_ap_path else "0 BIT Ready")
        )
        self.card_fw.set_values(val_txt, mode_summary)

        if self.fw_mgr.warnings:
            self.fw_warn_lbl.configure(
                fg="#b45309",
                text=f"Mode Aktif: {mode_summary}\n" + "\n".join(f"• {w}" for w in self.fw_mgr.warnings),
            )
        else:
            self.fw_warn_lbl.configure(
                fg="#047857",
                text=f"Mode Aktif: {mode_summary}  |  Semua folder firmware valid.",
            )

    def _update_flash_button_label(self) -> None:
        n = sum(1 for d in self.devices if d.device_id in self.selected_ids)
        if self.devices:
            self.btn_flash.set_appearance(text=f"Flash ({n}/{len(self.devices)})")
        else:
            self.btn_flash.set_appearance(text="Flash Ready")
        all_checked = bool(self.devices) and n == len(self.devices)
        self.dev_tree.heading("sel", text="☑" if all_checked else "☐")

    def _update_retry_button_state(self) -> None:
        retry_n = sum(
            1 for j in self._last_jobs_by_id.values() if j.status in (JobStatus.FAILED, JobStatus.CANCELLED)
        )
        if retry_n > 0 and not self.is_flashing:
            self.btn_retry.set_appearance(text=f"Retry ({retry_n})")
            self.btn_retry.configure(state="normal")
        else:
            self.btn_retry.set_appearance(text="Retry Failed")
            self.btn_retry.configure(state="disabled")

    def _render_scanned_devices(self, devices: list[DeviceInfo], *, reset_selection: bool = True) -> None:
        self.devices = devices
        valid_ids = {d.device_id for d in devices}
        if reset_selection:
            self.selected_ids = set(valid_ids)
        else:
            self.selected_ids &= valid_ids

        for item in self.dev_tree.get_children():
            self.dev_tree.delete(item)

        unlocked_n = sum(1 for d in devices if d.bootloader_status == BootloaderStatus.UNLOCKED)
        locked_n = sum(1 for d in devices if d.bootloader_status == BootloaderStatus.LOCKED)
        unknown_n = max(0, len(devices) - unlocked_n - locked_n)
        rooted_n = sum(1 for d in devices if d.root_status == RootStatus.ROOTED)
        app_n = sum(1 for d in devices if d.magisk_app_status == MagiskAppStatus.INSTALLED)
        adb_n = sum(1 for d in devices if d.mode == DeviceMode.ADB_NORMAL)
        dl_n = sum(1 for d in devices if d.mode == DeviceMode.DOWNLOAD_MODE)

        self.card_devices.set_values(
            f"{len(devices)} Device",
            f"{adb_n} ADB  •  {dl_n} Download" if devices else "Menunggu scan USB Hub",
        )
        self.card_bl.set_values(f"{unlocked_n} Unlocked", f"{locked_n} Locked  •  {unknown_n} Unknown")
        self.card_root.set_values(f"{rooted_n} Rooted", f"{app_n} Kitsune Mask aktif")

        self.cfg.flashing.quick_root_only = bool(self.quick_root_var.get())

        for idx, dev in enumerate(devices):
            stripe = "even" if idx % 2 == 0 else "odd"
            if dev.brand == DeviceBrand.XIAOMI_MTK:
                efw = self.fw_mgr.match_earth_firmware(dev.os_incremental)
                if efw and efw.has_fast_root_set:
                    fw_str = f"CACHE ({efw.os_incremental[:10]})"
                    status_str = "READY"
                    tag = "unlocked" if dev.bootloader_status == BootloaderStatus.UNLOCKED else "unknown"
                    msg = (
                        f"Fast Root ({efw.os_incremental})"
                        if dev.bootloader_status == BootloaderStatus.UNLOCKED
                        else "BL LOCKED -> Bypass LK (BROM) + Fast Root"
                    )
                else:
                    fw_str = "AUTO-DUMP"
                    status_str = "READY"
                    tag = "unknown"
                    msg = f"Auto-Dump + Bypass LK + Patch Magisk (Slot _{dev.active_slot})"
                chk = "☑" if dev.device_id in self.selected_ids else "☐"
                self.dev_tree.insert(
                    "",
                    "end",
                    iid=dev.device_id,
                    values=(
                        chk,
                        dev.display_port,
                        dev.display_serial,
                        self._format_mode_text(dev),
                        dev.model or "REDMI-12C-EARTH",
                        dev.os_incremental or "earth",
                        dev.os_incremental or f"Slot _{dev.active_slot}",
                        self._format_bl_text(dev),
                        self._format_root_text(dev),
                        self._format_app_text(dev),
                        f"_{dev.active_slot}",
                        fw_str,
                        status_str,
                        "0.0%",
                        msg,
                    ),
                    tags=(stripe, tag),
                )
                continue

            fw, reason = self.fw_mgr.match_firmware(dev.model, dev.bit_num)
            if fw:
                fw_tag = "Stock" if fw.is_stock_ap else "Root"
                fw_str = f"BIT_{fw.bit_char} ({fw_tag})"
            else:
                fw_str = "-"

            is_stock_flash = fw.is_stock_ap if fw else (self.cfg.flashing.ap_mode == "stock")
            if dev.mode == DeviceMode.ADB_UNAUTHORIZED and not dev.model:
                status_str = "IZINKAN ADB"
                msg = "Klik 'Izinkan USB Debugging' di layar HP lalu klik Scan"
                tag = "unknown"
            elif dev.bootloader_status == BootloaderStatus.LOCKED and not is_stock_flash:
                status_str = "BL LOCKED"
                msg = "Unlock BL dulu (atau ubah AP ke Bawaan/Stock untuk flash non-root)"
                tag = "locked"
            elif fw:
                status_str = "READY"
                target_desc = f"{'Stock' if fw.is_stock_ap else 'Root'} + {fw.active_csc_slot}"
                if dev.mode != DeviceMode.DOWNLOAD_MODE:
                    msg = f"HP Nyala -> Auto-Reboot DL + Flash BIT_{fw.bit_char} ({target_desc})"
                else:
                    msg = f"Download Mode -> Siap flash BIT_{fw.bit_char} ({target_desc})"
                tag = "unlocked" if (dev.bootloader_status == BootloaderStatus.UNLOCKED or is_stock_flash) else "unknown"
            else:
                status_str = "NO FW"
                msg = reason
                tag = "unknown"

            chk = "☑" if dev.device_id in self.selected_ids else "☐"
            self.dev_tree.insert(
                "",
                "end",
                iid=dev.device_id,
                values=(
                    chk,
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
                tags=(stripe, tag),
            )
        self._update_flash_button_label()
        self._update_retry_button_state()

    def _render_jobs_snapshot(self, jobs: list[FlashJob]) -> None:
        if not jobs:
            return
        total_pct = 0.0
        for idx, job in enumerate(jobs):
            self._last_jobs_by_id[job.device.device_id] = job
            stripe = "even" if idx % 2 == 0 else "odd"
            dev = job.device
            total_pct += job.progress
            if job.firmware:
                fw_str = f"BIT_{job.firmware.bit_char} ({'Stock' if job.firmware.is_stock_ap else 'Root'})"
            else:
                fw_str = "-"
            tag = "flashing"
            if job.status == JobStatus.DONE:
                tag = "done"
            elif job.status == JobStatus.FAILED:
                tag = "failed"
            elif job.status == JobStatus.CANCELLED:
                tag = "cancelled"
            elif job.status == JobStatus.SKIPPED:
                tag = "locked" if dev.bootloader_status == BootloaderStatus.LOCKED else "unknown"

            chk = "☑" if dev.device_id in self.selected_ids else "☐"
            vals = (
                chk,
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
                self.dev_tree.item(dev.device_id, values=vals, tags=(stripe, tag))
            else:
                self.dev_tree.insert("", "end", iid=dev.device_id, values=vals, tags=(stripe, tag))

            prev = self._last_job_states.get(dev.device_id)
            cur = (job.status.value, job.message)
            if prev != cur:
                self._last_job_states[dev.device_id] = cur
                self._log(f"[{dev.display_port} | SN:{dev.display_serial}] {job.status.value} -> {job.message}")

        avg_pct = total_pct / len(jobs)
        self.progress_var.set(avg_pct)
        self.pct_label.configure(text=f"{avg_pct:5.1f}%")

    # ------------------------------------------------------------------
    # Per-Device Selection & Right-Click Context Menu
    # ------------------------------------------------------------------
    def _find_device(self, dev_id: str) -> Optional[DeviceInfo]:
        for d in self.devices:
            if d.device_id == dev_id:
                return d
        return None

    def _get_checked_devices(self) -> list[DeviceInfo]:
        return [d for d in self.devices if d.device_id in self.selected_ids]

    def _get_highlighted_devices(self) -> list[DeviceInfo]:
        found: list[DeviceInfo] = []
        for iid in self.dev_tree.selection():
            d = self._find_device(iid)
            if d is not None:
                found.append(d)
        return found

    def _toggle_device_check(self, dev_id: str) -> None:
        if dev_id in self.selected_ids:
            self.selected_ids.discard(dev_id)
        else:
            self.selected_ids.add(dev_id)
        if self.dev_tree.exists(dev_id):
            self.dev_tree.set(dev_id, "sel", "☑" if dev_id in self.selected_ids else "☐")
        self._update_flash_button_label()

    def _set_all_selection(self, checked: bool) -> None:
        if checked:
            self.selected_ids = {d.device_id for d in self.devices}
        else:
            self.selected_ids.clear()
        for d in self.devices:
            if self.dev_tree.exists(d.device_id):
                self.dev_tree.set(d.device_id, "sel", "☑" if checked else "☐")
        self._update_flash_button_label()

    def _on_tree_left_click(self, event: tk.Event) -> Optional[str]:  # type: ignore[type-arg]
        region = self.dev_tree.identify_region(event.x, event.y)
        col = self.dev_tree.identify_column(event.x)
        if col != "#1":
            return None
        if region == "heading":
            all_on = bool(self.devices) and len(self.selected_ids) == len(self.devices)
            self._set_all_selection(not all_on)
            return "break"
        if region == "cell":
            iid = self.dev_tree.identify_row(event.y)
            if iid:
                self._toggle_device_check(iid)
                return "break"
        return None

    def _on_tree_space_toggle(self, _event: object) -> str:
        for iid in self.dev_tree.selection():
            self._toggle_device_check(iid)
        return "break"

    def _on_tree_right_click(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        iid = self.dev_tree.identify_row(event.y)
        if iid and iid not in self.dev_tree.selection():
            self.dev_tree.selection_set(iid)

        targets = self._get_highlighted_devices()
        if not targets:
            return

        label_tag = f"{targets[0].display_port}" if len(targets) == 1 else f"{len(targets)} HP Terpilih"
        self._ctx_menu.delete(0, "end")
        self._ctx_menu.add_command(
            label=f"  Flash {label_tag} Sekarang  ",
            command=lambda t=targets: self._confirm_and_flash(t),
        )
        self._ctx_menu.add_command(
            label=f"  Identify HP Fisik ({label_tag})  ",
            command=lambda t=targets: self._run_identify_devices(t),
        )
        self._ctx_menu.add_command(
            label=f"  Toggle Centang Pilihan ({label_tag})  ",
            command=lambda t=targets: [self._toggle_device_check(d.device_id) for d in t],
        )
        self._ctx_menu.add_separator()
        self._ctx_menu.add_command(
            label=f"  Reboot -> Download Mode ({label_tag})  ",
            command=lambda t=targets: self._run_mass_reboot(t, "download"),
        )
        self._ctx_menu.add_command(
            label=f"  Reboot -> Recovery Mode ({label_tag})  ",
            command=lambda t=targets: self._run_mass_reboot(t, "recovery"),
        )
        self._ctx_menu.add_command(
            label=f"  Reboot -> Normal / Exit Download ({label_tag})  ",
            command=lambda t=targets: self._run_mass_reboot(t, "normal"),
        )
        self._ctx_menu.add_separator()
        self._ctx_menu.add_command(
            label=f"  Install Kitsune / Magisk ({label_tag})  ",
            command=lambda t=targets: self._trigger_kitsune_on(t),
        )
        self._ctx_menu.add_command(
            label=f"  Install Custom APK... ({label_tag})  ",
            command=lambda t=targets: self._prompt_and_install_custom_apk(t),
        )
        self._ctx_menu.add_command(
            label=f"  Connect WiFi... ({label_tag})  ",
            command=lambda t=targets: self._open_wifi_dialog(t),
        )
        self._ctx_menu.add_separator()
        self._ctx_menu.add_command(
            label="  Salin Serial Number  ",
            command=lambda t=targets: self._copy_to_clipboard(", ".join(d.display_serial for d in t), "Serial Number"),
        )
        self._ctx_menu.add_command(
            label="  Salin Detail Port & Status  ",
            command=lambda t=targets: self._copy_rows_detail(t),
        )
        self._ctx_menu.tk_popup(event.x_root, event.y_root)

    def _copy_to_clipboard(self, text: str, label: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._log(f"{label} disalin ke clipboard: {text}")

    def _copy_rows_detail(self, targets: list[DeviceInfo]) -> None:
        lines = [
            f"{d.display_port}\tSN:{d.display_serial}\t{d.model}\tBIT:{d.bit_char or '?'}\tBL:{d.bootloader_status.value}\tRoot:{d.root_status.value}"
            for d in targets
        ]
        self._copy_to_clipboard("\n".join(lines), f"Detail {len(targets)} HP")

    def _on_device_selected(self, _event: object) -> None:
        sel = self.dev_tree.selection()
        if not sel:
            return
        vals = self.dev_tree.item(sel[0], "values")
        if vals and len(vals) >= 15:
            self.detail_var.set(
                f"Port: {vals[1]}  •  Serial: {vals[2]}  •  Model: {vals[4]} (BIT {vals[6]})  •  "
                f"BL: {vals[7]}  •  Root: {vals[8]}  •  App: {vals[9]}  •  {vals[14]}"
            )

    # ------------------------------------------------------------------
    # AP / CSC Custom & Stock Selection
    # ------------------------------------------------------------------
    def _open_reboot_menu(self) -> None:
        x = self.btn_reboot.winfo_rootx()
        y = self.btn_reboot.winfo_rooty() + self.btn_reboot.winfo_height() + self._s(2)
        self._reboot_menu.tk_popup(x, y)

    def _open_tools_menu(self) -> None:
        x = self.btn_tools.winfo_rootx()
        y = self.btn_tools.winfo_rooty() + self.btn_tools.winfo_height() + self._s(2)
        self._tools_menu.tk_popup(x, y)

    def _on_ap_mode_selected(self, choice: str) -> None:
        if choice == AP_OPT_CUSTOM:
            if not self._prompt_custom_ap():
                self.ap_choice_var.set(self._prev_ap_opt)
            return
        self._prev_ap_opt = choice
        self.cfg.flashing.ap_mode = "stock" if choice == AP_OPT_STOCK else "root"
        self._log(f"Mode AP diubah ke: {choice}")
        self._on_flash_option_changed()

    def _on_csc_mode_selected(self, choice: str) -> None:
        if choice == CSC_OPT_CUSTOM:
            if not self._prompt_custom_csc():
                self.csc_choice_var.set(self._prev_csc_opt)
            return
        self._prev_csc_opt = choice
        self.cfg.flashing.csc_mode = "csc" if choice == CSC_OPT_WIPE else "home_csc"
        self._log(f"Mode CSC diubah ke: {choice}")
        self._on_flash_option_changed()

    def _prompt_custom_ap(self) -> bool:
        init_dir = str(self.cfg.firmware_dir if self.cfg.firmware_dir.exists() else self.cfg.root_dir)
        picked = filedialog.askopenfilename(
            parent=self.root,
            title="Pilih File AP (Stock AP_* atau Patched Magisk .tar / .tar.md5)",
            initialdir=init_dir,
            filetypes=[("Odin Firmware Tar", "*.tar *.md5"), ("All Files", "*.*")],
        )
        if not picked:
            return bool(self.cfg.flashing.custom_ap_path and self.cfg.flashing.ap_mode == "custom")
        self.cfg.flashing.custom_ap_path = picked
        self.cfg.flashing.ap_mode = "custom"
        self.ap_choice_var.set(AP_OPT_CUSTOM)
        self._prev_ap_opt = AP_OPT_CUSTOM
        self._log(f"Custom AP dipilih: {picked}")
        self._on_flash_option_changed()
        return True

    def _prompt_custom_csc(self) -> bool:
        init_dir = str(self.cfg.firmware_dir if self.cfg.firmware_dir.exists() else self.cfg.root_dir)
        picked = filedialog.askopenfilename(
            parent=self.root,
            title="Pilih File CSC / HOME_CSC (.tar / .tar.md5)",
            initialdir=init_dir,
            filetypes=[("Odin Firmware Tar", "*.tar *.md5"), ("All Files", "*.*")],
        )
        if not picked:
            return bool(self.cfg.flashing.custom_csc_path and self.cfg.flashing.csc_mode == "custom")
        self.cfg.flashing.custom_csc_path = picked
        self.cfg.flashing.csc_mode = "custom"
        self.csc_choice_var.set(CSC_OPT_CUSTOM)
        self._prev_csc_opt = CSC_OPT_CUSTOM
        self._log(f"Custom CSC dipilih: {picked}")
        self._on_flash_option_changed()
        return True

    def _reset_ap_csc_defaults(self) -> None:
        self.cfg.flashing.ap_mode = "root"
        self.cfg.flashing.csc_mode = "home_csc"
        self.cfg.flashing.custom_ap_path = ""
        self.cfg.flashing.custom_csc_path = ""
        self._prev_ap_opt = AP_OPT_ROOT
        self._prev_csc_opt = CSC_OPT_HOME
        self.ap_choice_var.set(AP_OPT_ROOT)
        self.csc_choice_var.set(CSC_OPT_HOME)
        self._log("Mode AP & CSC dikembalikan ke default (Patched Root + HOME_CSC Keep Data).")
        self._on_flash_option_changed()

    def _on_flash_option_changed(self) -> None:
        self.cfg.flashing.quick_root_only = bool(self.quick_root_var.get())
        self._refresh_firmware_tab()
        if self.devices and not self.is_flashing:
            self._render_scanned_devices(self.devices, reset_selection=False)

    # ------------------------------------------------------------------
    # Button & Tool Actions
    # ------------------------------------------------------------------
    def on_reload_firmware(self) -> None:
        self.fw_mgr.reload()
        self._refresh_firmware_tab()
        if self.devices and not self.is_flashing:
            self._render_scanned_devices(self.devices, reset_selection=False)
        self._log("Repository firmware berhasil di-reload.")

    @staticmethod
    def _open_folder(path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        if _IS_WIN:
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])

    def on_open_firmware_dir(self) -> None:
        self._open_folder(self.cfg.firmware_dir)

    def on_open_logs_dir(self) -> None:
        self._open_folder(self.cfg.logs_dir)

    def on_check_conflicts_clicked(self) -> None:
        conflicts = detect_conflicting_flasher_apps()
        if conflicts:
            msg = f"Terdeteksi aplikasi flasher terbuka: {', '.join(conflicts)}. Tutup aplikasi tersebut agar COM port tidak terkunci!"
            self._log(f"WARNING: {msg}")
            messagebox.showwarning("Bentrok Port Terdeteksi", msg)
        else:
            msg = (
                "Aman — tidak ada aplikasi Odin3 / SamFw / SmartSwitch / Kies yang mengunci COM port."
                if _IS_WIN
                else "Aman — tidak ada proses pengunci port (ModemManager / odin4 / thor / heimdall) yang aktif."
            )
            self._log(msg)
            messagebox.showinfo("Cek Bentrok Port", msg)

    def on_identify_clicked(self) -> None:
        if not self.devices:
            messagebox.showwarning("Tidak Ada HP", "Scan HP terlebih dahulu untuk menggunakan fitur Identify.")
            return
        targets = self._get_highlighted_devices() or self._get_checked_devices()
        if not targets:
            messagebox.showinfo("Identify Device", "Pilih baris HP di tabel atau centang (☑) device terlebih dahulu.")
            return
        self._run_identify_devices(targets)

    def _run_identify_devices(self, targets: list[DeviceInfo]) -> None:
        self._set_status("IDENTIFYING", "#0f766e")
        self._log(f"Mengirim sinyal Identify ke {len(targets)} HP...")

        def worker() -> None:
            for dev in targets:
                ok, msg = self.detector.identify_device(dev)
                prefix = "Identify OK" if ok else "Identify Gagal"
                self._ui_queue.put(("log", f"[{dev.display_port} | SN:{dev.display_serial}] {prefix}: {msg}"))
            self._ui_queue.put(("tool_done", f"Identify selesai ({len(targets)} HP)."))

        threading.Thread(target=worker, daemon=True).start()

    def _run_mass_reboot(self, targets: list[DeviceInfo], mode_target: str) -> None:
        if self.is_flashing:
            messagebox.showwarning("Sedang Flashing", "Tunggu proses flashing selesai sebelum mengirim perintah Reboot.")
            return
        if not targets:
            messagebox.showwarning("Tidak Ada Target", "Centang (☑) minimal 1 HP di tabel terlebih dahulu.")
            return

        label_map = {
            "download": "Download Mode",
            "recovery": "Recovery Mode",
            "normal": "Normal System (Android)",
        }
        t_label = label_map.get(mode_target, mode_target)
        if not messagebox.askyesno("Konfirmasi Reboot", f"Reboot {len(targets)} HP terpilih ke {t_label}?"):
            return

        self._set_status(f"REBOOTING ({mode_target.upper()})", "#b45309")
        self._log(f"Mengirim perintah Reboot -> {t_label} ke {len(targets)} HP...")

        def worker() -> None:
            ok_n = 0
            with ThreadPoolExecutor(max_workers=min(len(targets), max(1, int(self.workers_var.get())))) as pool:
                futs = {pool.submit(self.detector.reboot_device, dev, mode_target): dev for dev in targets}
                for fut, dev in futs.items():
                    ok, msg = fut.result()
                    if ok:
                        ok_n += 1
                    self._ui_queue.put(("log", f"[{dev.display_port} | SN:{dev.display_serial}] {msg}"))
            self._ui_queue.put(("tool_done", f"Mass Reboot -> {t_label} selesai: {ok_n}/{len(targets)} berhasil."))

        threading.Thread(target=worker, daemon=True).start()

    def on_check_mtk_drivers_clicked(self) -> None:
        self._show_mtk_driver_preflight_dialog(require_confirm=False)

    def _show_mtk_driver_preflight_dialog(self, *, require_confirm: bool = False) -> bool:
        """Show MTK/UsbDk driver checklist and 1-click installers from tools/."""
        result = {"proceed": False}
        dlg = tk.Toplevel(self.root)
        dlg.title("Pre-Flight Driver Redmi 12C (MTK / UsbDk)")
        dlg.configure(bg=BG_GLASS_BODY)
        dlg.transient(self.root)
        dlg.resizable(False, False)

        wrap = tk.Frame(dlg, bg=BG_GLASS_BODY, padx=20, pady=16)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="Peringatan Driver & Tools Redmi 12C (MediaTek MT6768)",
            bg=BG_GLASS_BODY,
            fg=FG_PRIMARY,
            font=(self.text_family, 11, "bold"),
        ).pack(anchor="w")
        tk.Label(
            wrap,
            text="Install driver dari folder tools/ sebelum proses bypass UBL / BROM.\n"
            "(Perangkat Samsung tidak terpengaruh dan tidak memerlukan driver ini.)",
            bg=BG_GLASS_BODY,
            fg=FG_MUTED,
            font=(self.text_family, 9),
            justify="left",
        ).pack(anchor="w", pady=(4, 12))

        rows_host = tk.Frame(wrap, bg=BG_GLASS_BODY)
        rows_host.pack(fill="x")

        def _launch_installer(path: Optional[Path], *, is_msi: bool = False) -> None:
            if not path or not path.is_file():
                messagebox.showerror("File Tidak Ditemukan", f"Installer tidak ditemukan di {self.cfg.tools_dir}", parent=dlg)
                return
            try:
                if is_msi and sys.platform == "win32":
                    subprocess.Popen(["msiexec", "/i", str(path)], creationflags=0)
                elif sys.platform == "win32":
                    os.startfile(str(path))  # type: ignore[attr-defined]
                else:
                    subprocess.Popen([str(path)])
            except OSError as exc:
                messagebox.showerror("Gagal Membuka Installer", str(exc), parent=dlg)

        def _open_tools_dir() -> None:
            try:
                if sys.platform == "win32":
                    os.startfile(str(self.cfg.tools_dir))  # type: ignore[attr-defined]
            except OSError as exc:
                messagebox.showerror("Gagal Membuka Folder", str(exc), parent=dlg)

        def _populate_rows(env: dict[str, object]) -> None:
            if not dlg.winfo_exists():
                return
            for child in rows_host.winfo_children():
                child.destroy()
            usbdk_msi = env.get("usbdk_msi")
            mtk_exe = env.get("mtk_usb_exe")
            items = [
                ("UsbDk Driver (UsbDk_1.0.22_x64.msi)", bool(env.get("usbdk_ok")), usbdk_msi, True),
                ("MTK USB Driver (MTK_USB_All_v1.0.8.exe)", bool(env.get("mtk_driver_ok")), mtk_exe, False),
                ("fastboot.exe (tools/ atau PATH)", bool(env.get("fastboot_path")), None, False),
                ("mtkclient (mtk.py + venv)", bool(env.get("mtk_script")), None, False),
            ]
            for label_txt, ok_flag, inst_path, is_msi in items:
                row = tk.Frame(rows_host, bg=BG_GLASS_BODY, pady=4)
                row.pack(fill="x")
                badge = "OK" if ok_flag else "BELUM"
                badge_fg = "#047857" if ok_flag else "#b91c1c"
                tk.Label(
                    row,
                    text=f"[{badge}]",
                    bg=BG_GLASS_BODY,
                    fg=badge_fg,
                    font=(self.text_family, 9, "bold"),
                    width=8,
                    anchor="w",
                ).pack(side="left")
                tk.Label(
                    row,
                    text=label_txt,
                    bg=BG_GLASS_BODY,
                    fg=FG_PRIMARY,
                    font=(self.text_family, 9),
                    anchor="w",
                ).pack(side="left", padx=(4, 12), fill="x", expand=True)
                if isinstance(inst_path, Path) and inst_path.is_file():
                    tk.Button(
                        row,
                        text="Install" if not ok_flag else "Re-Install",
                        command=lambda p=inst_path, m=is_msi: _launch_installer(p, is_msi=m),
                        font=(self.text_family, 8),
                        padx=8,
                        pady=2,
                    ).pack(side="right")

        def _render_checks() -> None:
            for child in rows_host.winfo_children():
                child.destroy()
            tk.Label(
                rows_host,
                text="Memeriksa driver & tools...",
                bg=BG_GLASS_BODY,
                fg=FG_MUTED,
                font=(self.text_family, 9),
            ).pack(anchor="w", pady=6)

            def _worker() -> None:
                env = self.detector.check_mtk_environment()
                try:
                    if dlg.winfo_exists():
                        dlg.after(0, lambda env=env: _populate_rows(env))
                except (tk.TclError, RuntimeError):
                    pass

            threading.Thread(target=_worker, daemon=True).start()

        _render_checks()

        btn_row = tk.Frame(wrap, bg=BG_GLASS_BODY, pady=12)
        btn_row.pack(fill="x")
        tk.Button(btn_row, text="Buka Folder tools/", command=_open_tools_dir, font=(self.text_family, 9), padx=10, pady=4).pack(
            side="left", padx=(0, 6)
        )
        tk.Button(btn_row, text="Cek Ulang", command=_render_checks, font=(self.text_family, 9), padx=10, pady=4).pack(
            side="left"
        )

        if require_confirm:
            def _proceed() -> None:
                result["proceed"] = True
                dlg.destroy()

            tk.Button(btn_row, text="Batal", command=dlg.destroy, font=(self.text_family, 9), padx=10, pady=4).pack(
                side="right", padx=(6, 0)
            )
            tk.Button(
                btn_row,
                text="Lanjut Eksekusi",
                command=_proceed,
                bg="#2563eb",
                fg="white",
                font=(self.text_family, 9, "bold"),
                padx=12,
                pady=4,
            ).pack(side="right")
        else:
            tk.Button(btn_row, text="Tutup", command=dlg.destroy, font=(self.text_family, 9), padx=12, pady=4).pack(
                side="right"
            )

        dlg.update_idletasks()
        dlg.lift()
        dlg.focus_set()
        dlg.grab_set()
        self.root.wait_window(dlg)
        return result["proceed"]

    def on_install_kitsune_clicked(self) -> None:
        if self.is_scanning or self.is_flashing:
            return
        self._trigger_kitsune_on(self._get_checked_devices())

    def _trigger_kitsune_on(self, pool_devs: list[DeviceInfo]) -> None:
        if self.is_scanning or self.is_flashing:
            return
        targets = [d for d in pool_devs if d.mode == DeviceMode.ADB_NORMAL and d.adb_serial]
        if not targets:
            messagebox.showinfo(
                "Kitsune/Magisk",
                "Tidak ada HP ADB yang terpilih (pastikan HP menyala normal + USB Debugging aktif + tercentang ☑).",
            )
            return

        if not self.cfg.list_available_apks() and not self.cfg.resolve_apk():
            messagebox.showerror(
                "APK Tidak Ditemukan",
                "Tidak ada file APK Magisk/Kitsune (*.apk) di folder tools/.",
            )
            return

        self._install_apk_for_devices(targets, apk_path="", is_kitsune=True)

    def on_install_custom_apk_clicked(self) -> None:
        if self.is_scanning or self.is_flashing:
            return
        self._prompt_and_install_custom_apk(self._get_checked_devices())

    def _prompt_and_install_custom_apk(self, pool_devs: list[DeviceInfo]) -> None:
        if self.is_scanning or self.is_flashing:
            return
        targets = [d for d in pool_devs if d.mode == DeviceMode.ADB_NORMAL and d.adb_serial]
        if not targets:
            messagebox.showwarning(
                "Tidak Ada HP ADB",
                "Tidak ada HP ADB yang tercentang/terpilih.\nPastikan USB Debugging aktif lalu Scan ulang.",
            )
            return
        apk_file = filedialog.askopenfilename(
            parent=self.root,
            title=f"Pilih File APK untuk Di-install ke {len(targets)} HP ADB",
            initialdir=str(self.cfg.tools_dir),
            filetypes=[("Android APK", "*.apk"), ("All Files", "*.*")],
        )
        if not apk_file:
            return
        self._install_apk_for_devices(targets, apk_file, is_kitsune=("kitsune" in Path(apk_file).name.lower() or "magisk" in Path(apk_file).name.lower()))

    def _install_apk_for_devices(self, targets: list[DeviceInfo], apk_path: str, *, is_kitsune: bool = False) -> None:
        if apk_path:
            apk_name = Path(apk_path).name
            per_dev_apk = {d.device_id: apk_path for d in targets}
        else:
            per_dev_apk = {}
            for d in targets:
                resolved = self.cfg.resolve_apk(brand=d.brand.value)
                if resolved:
                    per_dev_apk[d.device_id] = resolved
            if not per_dev_apk:
                messagebox.showerror("APK Tidak Ditemukan", "Tidak ada APK Magisk/Kitsune di folder tools/.")
                return
            unique_names = sorted({Path(p).name for p in per_dev_apk.values()})
            apk_name = unique_names[0] if len(unique_names) == 1 else f"Auto ({', '.join(unique_names)})"

        self._set_status("INSTALLING APK", "#7e22ce")
        self.btn_tools.configure(state="disabled")
        self._log(f"Menginstall {apk_name} ke {len(targets)} HP via ADB...")

        def worker() -> None:
            ok_n = 0
            with ThreadPoolExecutor(max_workers=min(len(targets), max(1, int(self.workers_var.get())))) as pool:
                futs = {
                    pool.submit(self.detector.install_apk_adb, dev.adb_serial or "", per_dev_apk[dev.device_id]): dev
                    for dev in targets
                    if dev.device_id in per_dev_apk
                }
                for fut, dev in futs.items():
                    ok, msg = fut.result()
                    chosen_path = per_dev_apk[dev.device_id]
                    chosen_name = Path(chosen_path).name
                    if ok:
                        ok_n += 1
                        if is_kitsune:
                            dev.magisk_app_status = MagiskAppStatus.INSTALLED
                            dev.magisk_app_detail = self._apk_display_label(chosen_path)
                    self._ui_queue.put(("log", f"[{dev.display_serial}] Install {chosen_name}: {msg}"))
            self._ui_queue.put(("apk_done", (ok_n, len(targets), apk_name)))

        threading.Thread(target=worker, daemon=True).start()

    def on_connect_wifi_clicked(self) -> None:
        if self.is_scanning or self.is_flashing:
            return
        self._open_wifi_dialog(self._get_checked_devices())

    def _open_wifi_dialog(self, pool_devs: list[DeviceInfo]) -> None:
        if self.is_scanning or self.is_flashing:
            return
        targets = [d for d in pool_devs if d.mode == DeviceMode.ADB_NORMAL and d.adb_serial]
        if not targets:
            messagebox.showwarning(
                "Tidak Ada HP ADB",
                "Tidak ada HP ADB yang tercentang/terpilih.\nPastikan HP menyala normal + USB Debugging aktif, lalu Scan.",
            )
            return

        dlg = tk.Toplevel(self.root)
        dlg.title(f"Connect WiFi Massal ({len(targets)} HP ADB)")
        dlg.configure(bg=BG_APP)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        _apply_win11_glass_window(dlg)

        panel = GlassPanel(dlg, scale_fn=self._s, radius=15, pad_x=18, pad_y=16, outer_bg=BG_APP)
        panel.pack(fill="both", expand=True, padx=self._s(14), pady=self._s(14))
        frame = panel.body

        hdr = tk.Frame(frame, bg=BG_GLASS_BODY)
        hdr.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, self._s(12)))
        tk.Label(hdr, text=ICO_WIFI, bg=BG_GLASS_BODY, fg="#0f766e", font=(self.icon_family, 12)).pack(
            side="left", padx=(0, self._s(8))
        )
        tk.Label(
            hdr,
            text=f"Kirim Konfigurasi WiFi ke {len(targets)} HP ADB",
            bg=BG_GLASS_BODY,
            fg=FG_PRIMARY,
            font=(self.display_family, 10, "bold"),
        ).pack(side="left")

        tk.Label(frame, text="Nama WiFi (SSID)", bg=BG_GLASS_BODY, fg=FG_SECONDARY, font=(self.text_family, 9)).grid(
            row=1, column=0, sticky="w", pady=self._s(5)
        )
        ssid_var = tk.StringVar(value=self._last_wifi_ssid)
        ssid_wrap = tk.Frame(frame, bg=BG_INPUT, highlightthickness=1, highlightbackground=BORDER_SUBTLE)
        ssid_wrap.grid(row=1, column=1, sticky="ew", padx=(self._s(12), 0), pady=self._s(5))
        ssid_entry = tk.Entry(
            ssid_wrap,
            textvariable=ssid_var,
            width=26,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
            font=(self.text_family, 9),
        )
        ssid_entry.pack(fill="x", padx=self._s(8), pady=self._s(5))

        tk.Label(frame, text="Password", bg=BG_GLASS_BODY, fg=FG_SECONDARY, font=(self.text_family, 9)).grid(
            row=2, column=0, sticky="w", pady=self._s(5)
        )
        pass_var = tk.StringVar(value=self._last_wifi_pass)
        pass_wrap = tk.Frame(frame, bg=BG_INPUT, highlightthickness=1, highlightbackground=BORDER_SUBTLE)
        pass_wrap.grid(row=2, column=1, sticky="ew", padx=(self._s(12), 0), pady=self._s(5))
        pass_entry = tk.Entry(
            pass_wrap,
            textvariable=pass_var,
            width=26,
            show="*",
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
            font=(self.text_family, 9),
        )
        pass_entry.pack(fill="x", padx=self._s(8), pady=self._s(5))

        show_var = tk.BooleanVar(value=False)
        show_sw = GlassSwitch(
            frame,
            text="Tampilkan Password",
            variable=show_var,
            accent_theme=THEME_TEAL,
            scale_fn=self._s,
            text_family=self.text_family,
        )
        show_sw.grid(row=3, column=1, sticky="w", padx=(self._s(12), 0), pady=(self._s(2), self._s(6)))
        show_var.trace_add("write", lambda *_: pass_entry.configure(show="" if show_var.get() else "*"))

        tk.Label(frame, text="Keamanan", bg=BG_GLASS_BODY, fg=FG_SECONDARY, font=(self.text_family, 9)).grid(
            row=4, column=0, sticky="w", pady=self._s(5)
        )
        sec_var = tk.StringVar(value=self._last_wifi_sec)
        sec_pill = GlassDropdown(
            frame,
            variable=sec_var,
            values=["auto", "wpa2", "wpa3", "open"],
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        sec_pill.grid(row=4, column=1, sticky="w", padx=(self._s(12), 0), pady=self._s(5))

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

        btn_row = tk.Frame(frame, bg=BG_GLASS_BODY)
        btn_row.grid(row=5, column=0, columnspan=2, sticky="e", pady=(self._s(14), 0))
        GlassButton(
            btn_row,
            text="Batal",
            command=dlg.destroy,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            height=30,
        ).pack(side="left", padx=(0, self._s(8)))
        GlassButton(
            btn_row,
            text="Connect Sekarang",
            icon=ICO_WIFI,
            command=submit,
            theme=THEME_TEAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            height=30,
        ).pack(side="left")

        panel.sync_height_to_body()
        panel.configure(width=frame.winfo_reqwidth() + 2 * self._s(18))
        dlg.bind("<Return>", lambda _e: submit())
        ssid_entry.focus_set()

    def _run_mass_wifi_connect(self, targets: list[DeviceInfo], ssid: str, password: str, security: str) -> None:
        self._set_status("CONNECTING WIFI", "#0f766e")
        self.btn_tools.configure(state="disabled")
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
        self._set_status("SCANNING", "#b45309")
        self.btn_scan.configure(state="disabled")

        def worker() -> None:
            try:
                found = self.detector.scan_all()
                if self.auto_kitsune_var.get():
                    for dev in found:
                        if (
                            dev.mode == DeviceMode.ADB_NORMAL
                            and dev.adb_serial
                            and dev.magisk_app_status == MagiskAppStatus.NOT_INSTALLED
                        ):
                            apk_path = self.cfg.resolve_apk(brand=dev.brand.value)
                            if not apk_path:
                                continue
                            ok, msg = self.detector.install_apk_adb(dev.adb_serial, apk_path)
                            if ok:
                                dev.magisk_app_status = MagiskAppStatus.INSTALLED
                                dev.magisk_app_detail = f"{self._apk_display_label(apk_path)} (Auto)"
                            self._ui_queue.put(("log", f"[{dev.display_serial}] Auto-Install {Path(apk_path).name}: {msg}"))
                self._ui_queue.put(("scan_done", found))
            except Exception as exc:  # noqa: BLE001
                self._ui_queue.put(("error", f"Scan gagal: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def on_simulate_clicked(self) -> None:
        if self.is_flashing:
            return
        self._switch_page("devices")
        sim_devs = build_simulated_devices()
        self._last_jobs_by_id.clear()
        self._render_scanned_devices(sim_devs)
        self._log("Menjalankan simulasi Dry-Run paralel pada 3 sample Samsung A04...")
        self._start_orchestrator(sim_devs, backend_override="dry_run")

    def on_flash_clicked(self) -> None:
        if self.is_flashing:
            return
        if not self.devices:
            messagebox.showwarning("Tidak Ada HP", "Belum ada HP terdeteksi. Klik 'Scan' terlebih dahulu.")
            return
        targets = self._get_checked_devices()
        if not targets:
            messagebox.showwarning("Belum Ada Pilihan", "Centang (☑) minimal 1 HP pada tabel untuk di-flash.")
            return
        self._confirm_and_flash(targets, preserve_previous_jobs=False)

    def _confirm_and_flash(self, targets: list[DeviceInfo], *, preserve_previous_jobs: bool = False) -> None:
        if self.is_flashing:
            return
        backend_name = self.backend_var.get()
        if backend_name != "dry_run" and any(d.brand == DeviceBrand.XIAOMI_MTK for d in targets):
            if not self._show_mtk_driver_preflight_dialog(require_confirm=True):
                return
        if backend_name != "dry_run":
            conflicts = detect_conflicting_flasher_apps()
            conflict_note = (
                f"\n\nPERINGATAN PORT: [{', '.join(conflicts)}] terdeteksi sedang terbuka!\n"
                "Tutup aplikasi tersebut dulu agar COM port tidak bentrok.\n"
                if conflicts
                else ""
            )
            ap_m = self.cfg.flashing.ap_mode
            csc_m = self.cfg.flashing.csc_mode
            is_wipe_csc = csc_m == "csc" or (
                csc_m == "custom"
                and self.cfg.flashing.custom_csc_path
                and not Path(self.cfg.flashing.custom_csc_path).name.upper().startswith("HOME_CSC")
            )
            if ap_m == "custom":
                ap_desc = f"Custom AP ({Path(self.cfg.flashing.custom_ap_path).name})"
            elif ap_m == "stock":
                ap_desc = "AP Bawaan / Stock (Non-Root)"
            else:
                ap_desc = "AP Patched Magisk/Kitsune (Root)"

            if self.quick_root_var.get():
                ap_desc += " — Mode Quick (boot + vbmeta)"

            if csc_m == "custom":
                csc_desc = f"Custom CSC ({Path(self.cfg.flashing.custom_csc_path).name})"
            elif csc_m == "csc":
                csc_desc = "Full CSC (WIPE DATA / Factory Reset)"
            else:
                csc_desc = "HOME_CSC (Data Aman / Keep Data)"

            wipe_warn = (
                "\n\nPERINGATAN WIPE DATA: Anda memilih CSC Penuh (bukan HOME_CSC)!\n"
                "Seluruh data pengguna di HP target akan TERHAPUS (Factory Reset)."
                if is_wipe_csc and not self.quick_root_var.get()
                else ""
            )

            ok = messagebox.askyesno(
                "Konfirmasi Flash",
                f"Mulai flash pada {len(targets)} HP terpilih menggunakan '{backend_name}'?\n\n"
                f"• AP : {ap_desc}\n"
                f"• CSC: {csc_desc}\n"
                "• Proteksi Anti-Rollback BIT aktif"
                f"{wipe_warn}"
                f"{conflict_note}",
            )
            if not ok:
                return

        self._switch_page("devices")
        self._start_orchestrator(targets, backend_override=backend_name, preserve_previous_jobs=preserve_previous_jobs)

    def on_retry_failed_clicked(self) -> None:
        if self.is_flashing:
            return
        retry_devs = [
            job.device
            for job in self._last_jobs_by_id.values()
            if job.status in (JobStatus.FAILED, JobStatus.CANCELLED)
        ]
        if not retry_devs:
            messagebox.showinfo("Retry Failed", "Tidak ada HP dengan status FAILED atau CANCELLED.")
            return
        self._log(f"Mengulang flash (Retry) untuk {len(retry_devs)} HP yang gagal/dibatalkan...")
        self._confirm_and_flash(retry_devs, preserve_previous_jobs=True)

    def on_stop_clicked(self) -> None:
        stopped_any = False
        if self.watch_active:
            self.watch_active = False
            self.btn_watch.set_appearance(text="Watch: OFF", theme=THEME_NEUTRAL)
            self._log("Watch Hub dihentikan.")
            stopped_any = True

        if self.orch is not None:
            cancelled_n = self.orch.stop_pending()
            self._log(
                f"Stop Queue aktif: {cancelled_n} antrean dibatalkan (worker yang sedang menulis partisi diselesaikan aman agar HP tidak brick)."
            )
            self._set_status("STOPPING", "#b45309")
            stopped_any = True

        self._release_watch_orchestrator()
        if not self.is_flashing and not self.watch_active:
            self.btn_stop.configure(state="disabled")
            if stopped_any:
                self._set_status("STOPPED", "#b45309")

    def _start_orchestrator(
        self,
        target_devices: list[DeviceInfo],
        backend_override: str,
        *,
        preserve_previous_jobs: bool = False,
    ) -> None:
        self.cfg.flashing.max_workers = max(1, int(self.workers_var.get()))
        self.cfg.flashing.quick_root_only = bool(self.quick_root_var.get())
        backend = create_backend(self.cfg, override=backend_override)
        if not preserve_previous_jobs:
            self._last_job_states.clear()
            self._last_jobs_by_id.clear()
        else:
            for dev in target_devices:
                self._last_job_states.pop(dev.device_id, None)

        self.progress_var.set(0.0)
        self.pct_label.configure(text="0.0%")
        self.is_flashing = True
        self.btn_stop.configure(state="normal")
        self.btn_retry.configure(state="disabled")
        self._set_status(f"FLASHING ({backend.name})", "#2563eb")

        self.orch = MassFlashOrchestrator(
            self.cfg,
            detector=self.detector,
            fw_manager=self.fw_mgr,
            backend=backend,
        )
        for dev in target_devices:
            self.orch.submit_device(dev, force_retry=True)

    def on_toggle_watch(self) -> None:
        if not self.watch_active:
            if self.is_flashing:
                return
            self.watch_active = True
            self.cfg.flashing.max_workers = max(1, int(self.workers_var.get()))
            self.cfg.flashing.quick_root_only = bool(self.quick_root_var.get())
            backend = create_backend(self.cfg, override=self.backend_var.get())
            self._last_job_states.clear()
            self._last_jobs_by_id.clear()
            self.orch = MassFlashOrchestrator(
                self.cfg,
                detector=self.detector,
                fw_manager=self.fw_mgr,
                backend=backend,
            )
            self.btn_watch.set_appearance(text="Watch: ON", theme=THEME_RUBY)
            self.btn_stop.configure(state="normal")
            self._set_status(f"WATCHING ({backend.name})", "#047857")
            self._log(f"Watch Mode AKTIF (backend={backend.name}). Colok HP ke USB Hub untuk auto-flash.")
            threading.Thread(target=self._watch_loop, daemon=True).start()
        else:
            self.watch_active = False
            self.btn_watch.set_appearance(text="Watch: OFF", theme=THEME_NEUTRAL)
            self._release_watch_orchestrator()
            if not self.is_flashing:
                self.btn_stop.configure(state="disabled")
                self._set_status("IDLE", "#2563eb")
            self._log("Watch Mode dihentikan.")

    def _release_watch_orchestrator(self) -> None:
        """After Watch stops: free the worker pool, or let the poll tick finalize if jobs are still running."""
        if self.orch is None or self.is_flashing:
            return
        jobs = self.orch.get_jobs_snapshot()
        if jobs and not all(j.status in TERMINAL_JOB_STATUSES for j in jobs):
            self.is_flashing = True  # poll tick shuts down once all jobs finish
            self.btn_stop.configure(state="normal")
            self._set_status(f"FLASHING ({self.orch.backend.name})", "#2563eb")
            return
        self.orch.shutdown(wait=False)
        self.orch = None

    def _watch_loop(self) -> None:
        while self.watch_active and self.orch is not None:
            try:
                for dev in self.detector.scan_all():
                    self._ui_queue.put(("auto_select", dev.device_id))
                    orch = self.orch
                    if orch is not None and self.watch_active:
                        orch.submit_device(dev)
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
                self._last_jobs_by_id.clear()
                devs = payload if isinstance(payload, list) else []
                self._render_scanned_devices(devs, reset_selection=True)
                self._set_status("IDLE", "#2563eb")
                if devs:
                    for d in devs:
                        self._log(
                            f"Detected: Port={d.display_port} | SN={d.display_serial} | "
                            f"Model={d.model} | BIT={d.bit_char or '?'} | BL={self._format_bl_text(d)} | "
                            f"Root={self._format_root_text(d)} | App={self._format_app_text(d)}"
                        )
                else:
                    self._log("Scan selesai: tidak ada HP yang terhubung.")
            elif kind == "auto_select":
                self.selected_ids.add(str(payload))
            elif kind == "apk_done":
                self.btn_tools.configure(state="normal")
                self._set_status("IDLE", "#2563eb")
                self._render_scanned_devices(self.devices, reset_selection=False)
                if isinstance(payload, tuple) and len(payload) == 3:
                    ok_n, total_n, apk_name = payload
                    self._log(f"Install '{apk_name}' selesai: {ok_n}/{total_n} HP berhasil.")
            elif kind == "wifi_done":
                self.btn_tools.configure(state="normal")
                self._set_status("IDLE", "#2563eb")
                if isinstance(payload, tuple) and len(payload) == 3:
                    ok_n, total_n, ssid_name = payload
                    self._log(f"Connect WiFi '{ssid_name}' selesai: {ok_n}/{total_n} HP berhasil.")
            elif kind == "tool_done":
                self._set_status("IDLE", "#2563eb")
                if payload:
                    self._log(str(payload))
            elif kind == "error":
                self.is_scanning = False
                self.btn_scan.configure(state="normal")
                self._set_status("ERROR", "#b91c1c")
                self._log(str(payload))
            elif kind == "log":
                self._log(str(payload))

        if self.orch is not None:
            jobs = self.orch.get_jobs_snapshot()
            self._render_jobs_snapshot(jobs)

            if self.is_flashing and not self.watch_active:
                if jobs and all(j.status in TERMINAL_JOB_STATUSES for j in jobs):
                    was_cancelled = self.orch.is_cancelled
                    log_path = self.orch.log_path
                    self.orch.shutdown()
                    self.orch = None
                    self.is_flashing = False
                    self.btn_stop.configure(state="disabled")
                    self._update_retry_button_state()
                    if was_cancelled:
                        self._set_status("STOPPED", "#b45309")
                        self._log(f"Antrean dihentikan. Session log tersimpan: {log_path}")
                    else:
                        has_fail = any(j.status == JobStatus.FAILED for j in jobs)
                        self._set_status("DONE (WITH ERRORS)" if has_fail else "DONE", "#b45309" if has_fail else "#047857")
                        self._log(f"Batch selesai. Session log tersimpan: {log_path}")

        self.root.after(150, self._poll_ui_tick)

    def _run_self_test(self) -> None:
        """Automated smoke-test for headless verification of compiled GUI .exe."""
        assert self.auto_kitsune_var.get() is False, "Auto Kitsune must default to OFF"
        devs = build_simulated_devices()
        self._render_scanned_devices(devs)
        assert len(self.selected_ids) == len(devs)
        self._toggle_device_check(devs[0].device_id)
        assert len(self.selected_ids) == len(devs) - 1
        self._set_all_selection(True)
        assert len(self.selected_ids) == len(devs)
        self._on_ap_mode_selected(AP_OPT_STOCK)
        assert self.cfg.flashing.ap_mode == "stock"
        self._on_csc_mode_selected(CSC_OPT_WIPE)
        assert self.cfg.flashing.csc_mode == "csc"
        self._reset_ap_csc_defaults()
        assert self.cfg.flashing.ap_mode == "root" and self.cfg.flashing.csc_mode == "home_csc"
        self.root.update_idletasks()
        self.root.after(300, self.on_close)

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
