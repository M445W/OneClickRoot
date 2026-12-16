"""Frosted Glassmorphism High-DPI Desktop GUI for OneClickRoot (Samsung Galaxy A04)."""

from __future__ import annotations

import ctypes
import math
import os
import queue
import struct
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Optional

from .backends import BACKENDS, create_backend
from .config import AppConfig, load_config
from .detector import HybridDetector
from .firmware_manager import FirmwareManager
from .models import BootloaderStatus, DeviceInfo, DeviceMode, FlashJob, JobStatus, MagiskAppStatus, RootStatus
from .orchestrator import MassFlashOrchestrator
from .port_locks import detect_conflicting_flasher_apps

# ---------------------------------------------------------------------------
# Frosted Midnight Glass Palette
# ---------------------------------------------------------------------------
BG_APP = "#0b111e"
BG_GLASS_BODY = "#141e30"
BG_GLASS_DEEP = "#0e1524"
BG_INPUT = "#0c1322"
BG_HOVER = "#233350"
BORDER_SUBTLE = "#263754"

FG_PRIMARY = "#f1f5f9"
FG_SECONDARY = "#cbd5e1"
FG_MUTED = "#7f92b0"
FG_DISABLED = "#55657e"

ROW_EVEN = "#141e30"
ROW_ODD = "#111a2a"

# RGB tuples for anti-aliased RGBA glass rendering
RGB_PANEL_TOP = (33, 47, 74)
RGB_PANEL_BOT = (20, 30, 48)
RGB_PANEL_RIM_TOP = (76, 107, 158)
RGB_PANEL_RIM_BOT = (34, 49, 76)

RGB_CARD_TOP = (32, 46, 73)
RGB_CARD_BOT = (19, 28, 45)
RGB_CARD_HOVER_TOP = (40, 57, 89)
RGB_CARD_HOVER_BOT = (23, 34, 54)

RGB_RECESSED_TOP = (13, 20, 35)
RGB_RECESSED_BOT = (16, 24, 41)
RGB_RECESSED_RIM_TOP = (32, 46, 72)
RGB_RECESSED_RIM_BOT = (46, 65, 98)

# Tasteful Frosted Jewel Button Themes: (top_rgb, bot_rgb, hover_top, hover_bot, rim_top, rim_bot)
GlassTheme = tuple[
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
]

THEME_BLUE: GlassTheme = (
    (41, 112, 238),
    (26, 80, 190),
    (58, 128, 248),
    (34, 94, 212),
    (122, 176, 255),
    (36, 94, 204),
)
THEME_EMERALD: GlassTheme = (
    (22, 158, 98),
    (15, 116, 72),
    (30, 178, 112),
    (19, 134, 84),
    (98, 218, 160),
    (22, 132, 84),
)
THEME_AMETHYST: GlassTheme = (
    (106, 66, 204),
    (78, 45, 162),
    (122, 80, 222),
    (90, 54, 180),
    (172, 142, 248),
    (92, 56, 178),
)
THEME_TEAL: GlassTheme = (
    (19, 142, 133),
    (13, 104, 98),
    (25, 162, 152),
    (17, 120, 113),
    (92, 208, 198),
    (19, 120, 112),
)
THEME_RUBY: GlassTheme = (
    (216, 50, 68),
    (166, 32, 48),
    (232, 66, 84),
    (184, 40, 56),
    (255, 130, 144),
    (180, 42, 58),
)
THEME_NEUTRAL: GlassTheme = (
    (35, 49, 76),
    (24, 34, 54),
    (46, 64, 98),
    (31, 44, 69),
    (80, 108, 156),
    (38, 53, 80),
)

# Fluent / MDL2 Vector Icon Codepoints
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
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def _apply_win11_glass_window(win: tk.Misc) -> None:
    """Apply Windows 11 dark caption, rounded window corners, and subtle border tint."""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        dwm = ctypes.windll.dwmapi

        dark = ctypes.c_int(1)
        for attr in (20, 19):
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark))

        # DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2
        corner = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))

        # DWMWA_CAPTION_COLOR = 35 (#0b111e -> COLORREF 0x001E110B)
        caption_col = ctypes.c_int(0x001E110B)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_col), ctypes.sizeof(caption_col))

        # DWMWA_BORDER_COLOR = 34 (#263754 -> COLORREF 0x00543726)
        border_col = ctypes.c_int(0x00543726)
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
            top_c, bot_c = (24, 33, 50), (19, 26, 40)
            rim_t, rim_b = (42, 56, 82), (30, 41, 62)
            fg = FG_DISABLED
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
            t_top, t_bot = (22, 31, 49), (16, 23, 38)
            r_top, r_bot = (45, 62, 92), (34, 48, 72)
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
                    (40, 60, 96),
                    (26, 40, 66),
                    (98, 142, 212),
                    (42, 62, 96),
                )
                p_img = tk.PhotoImage(data=pill_png)
                self._pill_photos.append(p_img)
                self.create_image(x0, self._pad_outer, anchor="nw", image=p_img)
                ic_col, tx_col = "#38bdf8", "#ffffff"
            elif is_hov:
                pill_png = _make_glass_png(
                    sw,
                    self._seg_h,
                    self._s(9),
                    (24, 35, 56),
                    (20, 29, 48),
                    (48, 68, 102),
                    (32, 46, 72),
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
            (min(255, br + 14), min(255, bg + 14), min(255, bb + 14)),
            (br, bg, bb),
            self._rim_top,
            (br + 10, bg + 10, bb + 10),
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
    ) -> None:
        self._s = scale_fn
        self.variable = variable
        self.values = values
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
            bg="#152034",
            fg=FG_PRIMARY,
            activebackground="#2563eb",
            activeforeground="#ffffff",
            relief="flat",
            bd=1,
            font=(text_family, 9),
        )
        for val in values:
            self._menu.add_command(label=f"  {val}  ", command=lambda v=val: self.variable.set(v))

        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._open_menu)
        self.variable.trace_add("write", lambda *_: self._redraw())
        self._redraw()

    def _set_hover(self, state: bool) -> None:
        self._hovered = state
        self._redraw()

    def _open_menu(self, _e: object) -> None:
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self._ph + self._s(2)
        self._menu.tk_popup(x, y)

    def _redraw(self) -> None:
        self.delete("all")
        rim_t = (64, 92, 138) if self._hovered else RGB_RECESSED_RIM_TOP
        rim_b = (76, 108, 160) if self._hovered else RGB_RECESSED_RIM_BOT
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
            fill="#38bdf8",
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
        dec_col = "#38bdf8" if self._hover_zone == "dec" else FG_SECONDARY
        inc_col = "#38bdf8" if self._hover_zone == "inc" else FG_SECONDARY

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
        self._fg = "#38bdf8"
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
            (24, 35, 56),
            (17, 25, 42),
            (58, 84, 126),
            (32, 46, 72),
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
            (11, 17, 30),
            (14, 21, 36),
            (30, 44, 68),
            (40, 56, 86),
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
                (56, 189, 248),
                (37, 99, 235),
                (148, 226, 255),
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
        self.orch: Optional[MassFlashOrchestrator] = None
        self.is_scanning = False
        self.is_flashing = False
        self.watch_active = False
        self.active_page = "devices"
        self._last_job_states: dict[str, tuple[str, str]] = {}
        self._last_wifi_ssid = ""
        self._last_wifi_pass = ""
        self._last_wifi_sec = "auto"
        self._ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._brand_photo: Optional[tk.PhotoImage] = None

        self.dpi_scale = max(1.0, float(self.root.winfo_fpixels("1i")) / 96.0)
        self.icon_family = _pick_font_family(("Segoe Fluent Icons", "Segoe MDL2 Assets"), "Segoe UI Symbol")
        self.display_family = _pick_font_family(("Segoe UI Variable Display", "Segoe UI"), "Segoe UI")
        self.text_family = _pick_font_family(("Segoe UI Variable Text", "Segoe UI"), "Segoe UI")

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

        target_w = min(self._s(1430), int(sw * 0.94))
        target_h = min(self._s(810), int(sh * 0.87))
        pos_x = max(0, (sw - target_w) // 2)
        pos_y = max(0, (sh - target_h) // 2 - self._s(16))

        self.root.geometry(f"{target_w}x{target_h}+{pos_x}+{pos_y}")
        self.root.minsize(min(self._s(1020), int(sw * 0.75)), min(self._s(600), int(sh * 0.68)))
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
            foreground="#94a8c6",
            padding=(self._s(8), self._s(7)),
            font=(self.text_family, 9, "bold"),
            borderwidth=0,
            relief="flat",
        )
        style.map(
            "Treeview.Heading",
            background=[("active", "#18243b")],
            foreground=[("active", FG_PRIMARY)],
        )
        style.map(
            "Treeview",
            background=[("selected", "#1e3f8a")],
            foreground=[("selected", "#ffffff")],
        )

        for orient in ("Vertical", "Horizontal"):
            style.configure(
                f"{orient}.TScrollbar",
                background="#253654",
                troughcolor=BG_GLASS_DEEP,
                bordercolor=BG_GLASS_DEEP,
                arrowcolor=FG_MUTED,
                relief="flat",
                width=self._s(9),
            )
            style.map(f"{orient}.TScrollbar", background=[("active", "#364f7a")])

    # ------------------------------------------------------------------
    # Frosted Glass Layout Construction
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        pad_x = self._s(18)

        # 1. Floating Top Header + Segmented Pill Switcher + Status Capsule
        header = tk.Frame(self.root, bg=BG_APP, padx=pad_x, pady=self._s(12))
        header.pack(fill="x")

        # Left Brand Emblem
        brand = tk.Frame(header, bg=BG_APP)
        brand.pack(side="left")

        bsz = self._s(38)
        emblem = tk.Canvas(brand, width=bsz, height=bsz, bg=BG_APP, highlightthickness=0, bd=0)
        emblem.pack(side="left", padx=(0, self._s(11)))
        brand_png = _make_glass_png(
            bsz,
            bsz,
            self._s(11),
            (41, 118, 242),
            (25, 76, 184),
            (132, 188, 255),
            (36, 94, 204),
        )
        self._brand_photo = tk.PhotoImage(data=brand_png)
        emblem.create_image(0, 0, anchor="nw", image=self._brand_photo)
        emblem.create_text(
            bsz // 2,
            bsz // 2,
            text=ICO_BOLT,
            anchor="center",
            fill="#ffffff",
            font=(self.icon_family, 13),
        )

        title_col = tk.Frame(brand, bg=BG_APP)
        title_col.pack(side="left")
        tk.Label(
            title_col,
            text="OneClickRoot",
            bg=BG_APP,
            fg=FG_PRIMARY,
            font=(self.display_family, 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Samsung Galaxy A04  •  Auto-BIT & HOME_CSC Safe Flasher",
            bg=BG_APP,
            fg=FG_MUTED,
            font=(self.text_family, 8),
        ).pack(anchor="w")

        # Far-right Status Pill
        self.status_badge = GlassStatusPill(header, scale_fn=self._s, text_family=self.text_family, outer_bg=BG_APP)
        self.status_badge.pack(side="right", anchor="center", padx=(self._s(14), 0))

        # Center-right Segmented Glass Tab Navigation
        self.seg_nav = GlassSegmentedNav(
            header,
            items=[
                ("devices", ICO_PHONE, "Devices & Flash"),
                ("firmware", ICO_PACKAGE, "Firmware Repo"),
                ("logs", ICO_CONSOLE, "Activity Logs"),
            ],
            on_select=self._switch_page,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
            outer_bg=BG_APP,
        )
        self.seg_nav.pack(side="right", anchor="center")

        # 2. Four Floating Frosted Glass KPI Cards
        kpi_row = tk.Frame(self.root, bg=BG_APP, padx=pad_x)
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
            accent_hex="#38bdf8",
            badge_rgb=(18, 52, 86),
            rim_accent_rgb=(72, 146, 214),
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
            accent_hex="#34d399",
            badge_rgb=(16, 62, 52),
            rim_accent_rgb=(66, 168, 128),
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
            accent_hex="#c084fc",
            badge_rgb=(48, 32, 88),
            rim_accent_rgb=(134, 102, 214),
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
            accent_hex="#fbbf24",
            badge_rgb=(68, 48, 20),
            rim_accent_rgb=(176, 132, 62),
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.card_fw.grid(row=0, column=3, sticky="ew")

        # 3. Frosted Glass Command Deck (Actions + Options)
        self.cmd_panel = GlassPanel(self.root, scale_fn=self._s, radius=15, pad_x=14, pad_y=10, outer_bg=BG_APP)
        self.cmd_panel.pack(fill="x", padx=pad_x, pady=(0, self._s(10)))
        self._build_command_deck(self.cmd_panel.body)
        self.cmd_panel.sync_height_to_body()

        # 4. Main Frosted Glass Content Card (Hosts Devices / Firmware / Logs pages)
        self.main_glass = GlassPanel(self.root, scale_fn=self._s, radius=16, pad_x=14, pad_y=12, outer_bg=BG_APP)
        self.main_glass.pack(fill="both", expand=True, padx=pad_x, pady=(0, self._s(14)))

        self.page_devices = tk.Frame(self.main_glass.body, bg=BG_GLASS_BODY)
        self.page_firmware = tk.Frame(self.main_glass.body, bg=BG_GLASS_BODY)
        self.page_logs = tk.Frame(self.main_glass.body, bg=BG_GLASS_BODY)

        self._build_devices_page(self.page_devices)
        self._build_firmware_page(self.page_firmware)
        self._build_logs_page(self.page_logs)

        self._switch_page("devices")

    def _build_command_deck(self, host: tk.Frame) -> None:
        # Row 1: Rounded Glass Buttons with Fluent Icons
        row1 = tk.Frame(host, bg=BG_GLASS_BODY)
        row1.pack(fill="x")

        gap = self._s(8)
        self.btn_scan = GlassButton(
            row1,
            text="Scan Devices",
            icon=ICO_SCAN,
            command=self.on_scan_clicked,
            theme=THEME_BLUE,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.btn_scan.pack(side="left", padx=(0, gap))

        self.btn_flash = GlassButton(
            row1,
            text="Flash All Ready",
            icon=ICO_BOLT,
            command=self.on_flash_clicked,
            theme=THEME_EMERALD,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.btn_flash.pack(side="left", padx=(0, gap))

        self.btn_watch = GlassButton(
            row1,
            text="Watch Hub: OFF",
            icon=ICO_USB,
            command=self.on_toggle_watch,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.btn_watch.pack(side="left", padx=(0, self._s(10)))

        # Soft vertical glass divider
        tk.Frame(row1, bg=BORDER_SUBTLE, width=1, height=self._s(22)).pack(side="left", padx=(0, self._s(10)))

        self.btn_install_kitsune = GlassButton(
            row1,
            text="Install Kitsune",
            icon=ICO_APK,
            command=self.on_install_kitsune_clicked,
            theme=THEME_AMETHYST,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.btn_install_kitsune.pack(side="left", padx=(0, gap))

        self.btn_wifi = GlassButton(
            row1,
            text="Connect WiFi",
            icon=ICO_WIFI,
            command=self.on_connect_wifi_clicked,
            theme=THEME_TEAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.btn_wifi.pack(side="left", padx=(0, gap))

        self.btn_reload_fw = GlassButton(
            row1,
            text="Reload FW",
            icon=ICO_SCAN,
            command=self.on_reload_firmware,
            theme=THEME_NEUTRAL,
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.btn_reload_fw.pack(side="right")

        # Frosted hairline divider
        tk.Frame(host, bg="#21314d", height=1).pack(fill="x", pady=(self._s(8), self._s(8)))

        # Row 2: Smooth Glass Toggle Switches + Recessed Glass Selectors
        row2 = tk.Frame(host, bg=BG_GLASS_BODY)
        row2.pack(fill="x")

        self.auto_kitsune_var = tk.BooleanVar(value=True)
        self.auto_kitsune_switch = GlassSwitch(
            row2,
            text="Auto-Install Kitsune",
            variable=self.auto_kitsune_var,
            accent_theme=THEME_AMETHYST,
            scale_fn=self._s,
            text_family=self.text_family,
        )
        self.auto_kitsune_switch.pack(side="left", padx=(0, self._s(18)))

        self.quick_root_var = tk.BooleanVar(value=self.cfg.flashing.quick_root_only)
        self.quick_root_switch = GlassSwitch(
            row2,
            text="Quick Root (boot + vbmeta)",
            variable=self.quick_root_var,
            accent_theme=THEME_EMERALD,
            scale_fn=self._s,
            text_family=self.text_family,
        )
        self.quick_root_switch.pack(side="left")

        # Right side controls
        cfg_right = tk.Frame(row2, bg=BG_GLASS_BODY)
        cfg_right.pack(side="right")

        tk.Label(
            cfg_right,
            text="Backend",
            bg=BG_GLASS_BODY,
            fg=FG_MUTED,
            font=(self.text_family, 9),
        ).pack(side="left", padx=(0, self._s(7)))

        self.backend_var = tk.StringVar(value=self.cfg.backend)
        self.backend_pill = GlassDropdown(
            cfg_right,
            variable=self.backend_var,
            values=sorted(BACKENDS.keys()),
            scale_fn=self._s,
            icon_family=self.icon_family,
            text_family=self.text_family,
        )
        self.backend_pill.pack(side="left", padx=(0, self._s(16)))

        tk.Label(
            cfg_right,
            text="Workers",
            bg=BG_GLASS_BODY,
            fg=FG_MUTED,
            font=(self.text_family, 9),
        ).pack(side="left", padx=(0, self._s(7)))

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
        table_wrap = tk.Frame(parent, bg=ROW_EVEN, highlightthickness=1, highlightbackground="#1f2e48")
        table_wrap.pack(fill="both", expand=True)
        table_wrap.rowconfigure(0, weight=1)
        table_wrap.columnconfigure(0, weight=1)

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
        self.dev_tree = ttk.Treeview(table_wrap, columns=cols, show="headings", selectmode="browse")

        hdr_font = tkfont.Font(family=self.text_family, size=9, weight="bold")
        headings = [
            ("port", "Port / ID", 64, "w"),
            ("serial", "Serial Number", 98, "w"),
            ("mode", "Mode", 94, "w"),
            ("model", "Model", 68, "center"),
            ("bootloader", "Bootloader", 104, "w"),
            ("bit", "BIT", 38, "center"),
            ("bl_status", "BL Unlock", 114, "w"),
            ("root_status", "Root", 88, "w"),
            ("magisk_app", "Kitsune/Magisk", 102, "w"),
            ("csc", "CSC", 42, "center"),
            ("firmware", "Firmware", 72, "center"),
            ("status", "Status", 80, "center"),
            ("progress", "Progress", 62, "e"),
            ("message", "Keterangan", 195, "w"),
        ]
        for col_id, title, base_w, anchor in headings:
            min_hdr_w = hdr_font.measure(title) + self._s(18)
            col_w = max(self._s(base_w), min_hdr_w)
            self.dev_tree.heading(col_id, text=title)
            self.dev_tree.column(
                col_id,
                width=col_w,
                minwidth=min_hdr_w,
                stretch=(col_id == "message"),
                anchor=anchor,  # type: ignore[arg-type]
            )

        self.dev_tree.tag_configure("even", background=ROW_EVEN)
        self.dev_tree.tag_configure("odd", background=ROW_ODD)
        self.dev_tree.tag_configure("unlocked", foreground="#34d399")
        self.dev_tree.tag_configure("locked", foreground="#f87171")
        self.dev_tree.tag_configure("unknown", foreground="#fbbf24")
        self.dev_tree.tag_configure("flashing", foreground="#38bdf8")
        self.dev_tree.tag_configure("done", foreground="#4ade80")
        self.dev_tree.tag_configure("failed", foreground="#f87171")

        yscroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.dev_tree.yview)
        xscroll = ttk.Scrollbar(table_wrap, orient="horizontal", command=self.dev_tree.xview)
        self.dev_tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)

        self.dev_tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        self.dev_tree.bind("<<TreeviewSelect>>", self._on_device_selected)

        # Footer Inspector + Rounded Capsule Progress Bar
        footer = tk.Frame(parent, bg=BG_GLASS_BODY, pady=self._s(4))
        footer.pack(fill="x", pady=(self._s(8), 0))

        info_row = tk.Frame(footer, bg=BG_GLASS_BODY)
        info_row.pack(fill="x", pady=(0, self._s(6)))

        tk.Label(
            info_row,
            text=ICO_INFO,
            bg=BG_GLASS_BODY,
            fg="#38bdf8",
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
            fg="#38bdf8",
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
            fg="#fbbf24",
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

        fw_box = tk.Frame(parent, bg=ROW_EVEN, highlightthickness=1, highlightbackground="#1f2e48")
        fw_box.pack(fill="both", expand=True)
        fw_box.rowconfigure(0, weight=1)
        fw_box.columnconfigure(0, weight=1)

        cols = ("model", "bit", "bl", "ap", "cp", "home_csc")
        self.fw_tree = ttk.Treeview(fw_box, columns=cols, show="headings", height=10)
        hdr_font = tkfont.Font(family=self.text_family, size=9, weight="bold")
        fw_headings = [
            ("model", "Model", 95, "center"),
            ("bit", "BIT", 65, "center"),
            ("bl", "BL Archive", 230, "w"),
            ("ap", "AP (Magisk Patched)", 240, "w"),
            ("cp", "CP Archive", 230, "w"),
            ("home_csc", "HOME_CSC (Keep Data)", 250, "w"),
        ]
        for col_id, title, base_w, anchor in fw_headings:
            min_w = hdr_font.measure(title) + self._s(18)
            self.fw_tree.heading(col_id, text=title)
            self.fw_tree.column(
                col_id,
                width=max(self._s(base_w), min_w),
                minwidth=min_w,
                stretch=(col_id == "home_csc"),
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

        status_strip = tk.Frame(parent, bg=BG_GLASS_DEEP, highlightthickness=1, highlightbackground="#1f2e48")
        status_strip.pack(fill="x", pady=(self._s(8), 0))
        self.fw_warn_lbl = tk.Label(
            status_strip,
            text="",
            bg=BG_GLASS_DEEP,
            fg="#34d399",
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
            fg="#38bdf8",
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

        log_box = tk.Frame(parent, bg=BG_GLASS_DEEP, highlightthickness=1, highlightbackground="#1f2e48")
        log_box.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_box,
            bg=BG_GLASS_DEEP,
            fg="#e2e8f0",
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
        self.log_text.tag_configure("ok", foreground="#34d399")
        self.log_text.tag_configure("warn", foreground="#fbbf24")
        self.log_text.tag_configure("err", foreground="#f87171")
        self.log_text.tag_configure("info", foreground="#e2e8f0")

    # ------------------------------------------------------------------
    # Helpers & Formatting
    # ------------------------------------------------------------------
    def _set_status(self, text: str, fg: str = "#38bdf8") -> None:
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
                    fw.ap_path.name if fw.ap_path else "-",
                    fw.cp_path.name if fw.cp_path else "-",
                    fw.home_csc_path.name if fw.home_csc_path else "-",
                ),
                tags=(stripe,),
            )

        bits_str = ", ".join(f"BIT_{fw.bit_char}" for fw in available) if available else "Folder firmware kosong"
        self.card_fw.set_values(f"{len(available)} BIT Ready", bits_str)

        if self.fw_mgr.warnings:
            self.fw_warn_lbl.configure(
                fg="#fbbf24",
                text="HOME_CSC Safety Guard:\n" + "\n".join(f"• {w}" for w in self.fw_mgr.warnings),
            )
        else:
            self.fw_warn_lbl.configure(fg="#34d399", text="Semua folder firmware bersih dan valid (HOME_CSC Guard aktif).")

    def _render_scanned_devices(self, devices: list[DeviceInfo]) -> None:
        self.devices = devices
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

        for idx, dev in enumerate(devices):
            stripe = "even" if idx % 2 == 0 else "odd"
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
                tags=(stripe, tag),
            )

    def _render_jobs_snapshot(self, jobs: list[FlashJob]) -> None:
        if not jobs:
            return
        total_pct = 0.0
        for idx, job in enumerate(jobs):
            stripe = "even" if idx % 2 == 0 else "odd"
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

    def _on_device_selected(self, _event: object) -> None:
        sel = self.dev_tree.selection()
        if not sel:
            return
        vals = self.dev_tree.item(sel[0], "values")
        if vals:
            self.detail_var.set(
                f"Port: {vals[0]}  •  Serial: {vals[1]}  •  Model: {vals[3]} (BIT {vals[5]})  •  "
                f"BL: {vals[6]}  •  Root: {vals[7]}  •  App: {vals[8]}  •  {vals[13]}"
            )

    # ------------------------------------------------------------------
    # Button Actions (100% Preserved Functionality)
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
        self._set_status("INSTALLING KITSUNE", "#c084fc")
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
        tk.Label(hdr, text=ICO_WIFI, bg=BG_GLASS_BODY, fg="#2dd4bf", font=(self.icon_family, 12)).pack(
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
        self._set_status("CONNECTING WIFI", "#2dd4bf")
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
        self._set_status("SCANNING", "#fbbf24")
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

    def on_simulate_clicked(self) -> None:
        if self.is_flashing:
            return
        self._switch_page("devices")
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

        self._switch_page("devices")
        self._start_orchestrator(self.devices, backend_override=backend_name)

    def _start_orchestrator(self, target_devices: list[DeviceInfo], backend_override: str) -> None:
        self.cfg.flashing.max_workers = max(1, int(self.workers_var.get()))
        self.cfg.flashing.quick_root_only = bool(self.quick_root_var.get())
        backend = create_backend(self.cfg, override=backend_override)
        self._last_job_states.clear()
        self.progress_var.set(0.0)
        self.pct_label.configure(text="0.0%")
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
            self.btn_watch.set_appearance(text="Watch Hub: ON", theme=THEME_RUBY)
            self._set_status(f"WATCHING ({backend.name})", "#34d399")
            self._log(f"Watch Mode AKTIF (backend={backend.name}). Colok HP ke USB Hub untuk auto-flash.")
            threading.Thread(target=self._watch_loop, daemon=True).start()
        else:
            self.watch_active = False
            self.btn_watch.set_appearance(text="Watch Hub: OFF", theme=THEME_NEUTRAL)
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
                self._set_status("ERROR", "#f87171")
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
                    self._set_status("DONE", "#34d399")
                    self._log(f"Batch selesai. Session log tersimpan: {log_path}")

        self.root.after(150, self._poll_ui_tick)

    def _run_self_test(self) -> None:
        """Automated smoke-test for headless verification of compiled GUI .exe."""
        self._render_scanned_devices(build_simulated_devices())
        self.root.after(400, self.on_close)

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
