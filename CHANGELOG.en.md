[🇮🇩 Bahasa Indonesia](CHANGELOG.md) | **🇺🇸 English**

# Changelog — OneClickRoot

All notable changes to **OneClickRoot (Samsung Galaxy A04 & Xiaomi Redmi 12C Multi-Brand Mass-Root)** are documented in this file.

## [1.8.1] - 2027-01-02
### Added
- **On-Demand Driver Download & Install (MTK / UsbDk)**: When `UsbDk_1.0.22_x64.msi` or `MTK_USB_All_v1.0.8.exe` is missing from `tools/`, the Redmi 12C preflight dialog now shows a `Download & Install` button that fetches the installer from the `drivers-v1` GitHub Release into `tools/` and launches it (with browser fallback on error).
- **Samsung USB Driver Check & Official Link**: Added `check_samsung_environment()` in `src/detector.py`, local Samsung installer discovery in `src/config.py`, and `Cek & Install Driver Samsung USB` under `ADB & Tools ▾` with local install or official Samsung portal download (`developer.samsung.com/android-usb-driver`).
- **Ignore Large Driver Installers & Local Dumps (`.gitignore`)**: Excluded `tools/MTK_USB_All_*.exe`, `tools/UsbDk_*.msi`, Samsung USB installers, and `dumps/` from Git to keep the repository lightweight and safe.

### Fixed
- **Redmi 12C Unroot Stuck at 80% (`Waiting for BROM`)**: Removed the blocking BROM wait step for restoring `lk_a` after flashing stock `vbmeta` & `boot` in Fastboot mode (`src/backends/mtk_earth_cli.py`). Unroot now runs `fastboot reboot` directly into stock Android without hanging at 80%, and updated the matching guide text in `src/root_guides.py`.

### Changed
- **Rebuilt Binary**: Rebuilt `OneClickRoot.exe` v1.8.1 with the unroot hang fix and Samsung / MTK / UsbDk driver manager updates.

## [1.8.0] - 2027-01-02
### Added
- **Multi-Brand Support: Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768)**: Automated UBL bypass via MTK BROM (`src/earth_lk_tool.py`, `src/backends/mtk_earth_cli.py`, `lk` patch + `cert2` hash rebuild with no 7-day Mi Unlock wait and no data wipe), automatic A/B slot (`_a`/`_b`) detection via ADB/Fastboot, Universal auto-dump/patch + build auto-cache (`firmware/REDMI-12C-EARTH/<build_id>/`) for Fast Path flashing, and Unroot/Stock restore from `logs/backups/<serial>/backup/`.
- **Split Sidebar Menus for Samsung & Redmi 12C**: Separate `Samsung Root` and `Redmi 12C Root` menus with brand-specific control bars, table columns, Firmware Repo headers, and `Reboot ▾` / `ADB & Tools ▾` actions.
- **In-App Rooting Guide Page (`Panduan Root`)**: Added an end-to-end per-device guide (`src/root_guides.py` + `src/gui.py`) with quick specs, warning/info banner, 5 step-by-step phases, context-aware driver/conflict check button, and quick troubleshooting.
- **Brand-Aware Magisk APK & MTK/UsbDk Driver Preflight**: Added `Magisk: Auto (Brand)` selector (`27.2-kitsune-4-magisk.apk` for Samsung, `Magisk-v31.1.apk` for Redmi 12C, or manual `tools/*.apk`) plus `Cek & Install Driver MTK / UsbDk (Redmi 12C)` dialog.
- **Linux Packaging & CLI (`src/cli.py`, `.deb`)**: Refactored CLI entrypoint into `src/cli.py`, added `pyproject.toml`, Debian package build script (`packaging/linux/build_deb.sh`), and CI workflow `.github/workflows/linux-package.yml`.

### Changed
- **Documentation & Binary**: Updated `README.md`, `README.en.md`, `CHANGELOG.md`, `CHANGELOG.en.md`, and `OneClickRoot.exe` to match the Multi-Brand workflow and in-app rooting guides.

## [1.7.0] - 2026-12-17
### Changed
- **"Soft Slate" Mid-Tone Theme (Neither Dark Nor Glaring)**: Replaced the dark palette with soft blue-slate tones (`#e9eef5` background, `#f8fafc` cards, `#1e293b` text) meeting WCAG AA text contrast (≥ 4.5:1), deepened status/accent colors (`#2563eb`, `#047857`, `#b45309`, `#b91c1c`) for legibility on light surfaces, and switched Windows 11 window caption & border to light mode.
- **Modern Sidebar Layout**: Moved navigation to a vertical sidebar (brand + `Devices & Flash` / `Firmware Repo` / `Activity Logs`, active item styled as white card + blue accent), dynamic page title + status capsule in the top bar, pastel-icon KPI cards, and solid action buttons with white text.
- **Cleaner Table Alignment**: Widened `Port`, `Mode`, `BL Unlock`, `Root`, `Status`, and `Keterangan` columns to prevent text truncation, and aligned column headers to match cell alignment.

## [1.6.1] - 2026-12-17
### Fixed
- **Watch Mode Thread Leak & Race Condition**: Properly clean up `ThreadPoolExecutor` (`shutdown(wait=False)`) when stopping Watch Mode or wait for active jobs, and moved `selected_ids` mutations from background `_watch_loop` thread to the main-thread UI queue.
- **Install Custom APK Guard**: Blocked `Install Custom APK...` in the right-click context menu while scanning or flashing is in progress.
- **Custom AP Without HOME_CSC Error Message**: Displayed clearer instructions when selecting `Custom AP` without `HOME_CSC` (pick `Custom File...` for CSC or enable `Quick Root`) and removed duplicate BIT validation on the Custom AP fallback path.

### Added
- **Core Unit Tests (`tests/test_core.py`)**: Added 7 automated unit tests covering `Root`/`Stock`/`CSC Wipe`/`Custom AP` modes, Anti-Rollback BIT protection, and `stop_pending` queue cancellation.

## [1.6.0] - 2026-12-17
### Added
- **Custom & Stock AP + CSC Selection (Root & Non-Root)**: Added `AP` (`Patched (Root)`, `Bawaan (Stock)`, `Custom File...`) and `CSC` (`HOME_CSC (Aman)`, `Full CSC (Wipe)`, `Custom File...`) dropdowns with automatic Anti-Rollback BIT validation and support for flashing Stock Non-Root firmware on `BL LOCKED` devices.
- **Per-Device Selection (`☑/☐`) & Context Menu**: Added per-row checkboxes (click header to select/deselect all, `Space` to toggle) and right-click context menu (`Flash`, `Identify`, `Reboot`, `Install Kitsune/Custom APK`, `Connect WiFi`, `Copy Serial/Details`).
- **Retry Failed & Stop Queue**: Added `Retry Failed` to re-run only `FAILED`/`CANCELLED` devices without resetting `DONE` rows, and `Stop Queue` to safely cancel pending jobs without interrupting active partition writes.
- **Identify Physical Device (USB Hub)**: Added `Identify` to wake the screen, vibrate, display a `Port/SN/BIT` notification, open *About Phone* via ADB, and resolve physical USB Hub port location in Download/Modem modes.
- **Mass Reboot & ADB Quick Tools**: Added `Reboot ▾` (`Download Mode`, `Recovery Mode`, `Normal System / Exit Download Mode` via LOKE protocol) and `ADB & Tools ▾` (`Install Kitsune`, `Install Custom APK`, `Connect WiFi`, `Check Odin3/SmartSwitch Conflicts`).

### Changed
- **Auto-Install Kitsune Default OFF**: Changed the initial `Auto Kitsune` switch state on startup to `OFF`.

## [1.5.0] - 2026-12-17
### Changed
- **Frosted Glassmorphism Desktop UI**: Redesigned the `OneClickRoot.exe` interface with rounded frosted-glass panels (pure-stdlib anti-aliased RGBA renderer + specular top highlight) and Windows 11 DWM rounded corners & caption integration.
- **Modern Controls & Vector Icons (`Segoe Fluent Icons`)**: Replaced rigid `Notebook` tabs, checkboxes, comboboxes, and spinboxes with Segmented Glass Pill Navigation, 4 Floating Glass KPI Cards, Glass Pill Buttons, Glass Capsule Switch, Glass Dropdown, Glass Stepper (`1–20` workers), Rounded Capsule Progress Bar, and native Windows vector icons (`Segoe Fluent Icons` / `Segoe MDL2 Assets`).
- **Responsive High-DPI (100%–250%+ / 4K)**: Window size, table row height, and all button/control widths are dynamically computed from `dpi_scale` and font pixel metrics to eliminate clipped text on high-resolution displays.

## [1.4.0] - 2026-12-17
### Added
- **Mass WiFi Connect (ADB)**: Added `Connect WiFi (ADB)` button with popup for `SSID`, `Password` (safe with special characters like `!`, `@`, `$`), and security mode `auto` (`wpa2`/`wpa3`), `wpa2`, `wpa3`, or `open` sent in parallel to all ADB devices.
- **Universal Magisk / Kitsune APK Resolver**: Moved `27.2-kitsune-4-magisk.apk` into `tools/` and added automatic detection for `*kitsune*.apk` / `*magisk*.apk` / `*.apk` in `tools/`.
- **Firmware Placeholders & Documentation**: Added `.gitkeep` placeholders inside `firmware/` (`BIT_1..4`) to preserve folder structure in Git without firmware binaries, and updated `README.md`.

### Changed
- **Max GUI Workers**: Raised the GUI `Workers` limit from `16` to `20`.

## [1.3.0] - 2026-12-16
### Added
- **Root Status Detection**: Automatic `ROOTED` / `BELUM ROOT` check on ADB devices (`su`, `magisk -v`, `uid=0`).
- **Kitsune / Magisk Detection & Auto-Install**: Checks `io.github.huskydg.magisk` & `com.topjohnwu.magisk` packages, plus `Install Kitsune (ADB)` button and `Auto-Install Kitsune` scan option.

## [1.2.0] - 2026-12-16
### Fixed
- **Download Mode Flashing Fixes (`loke_serial`)**:
  - Automatic COM port open retry (`PermissionError` / temporary Windows Modem PnP driver locks) and conflict detection for external flashers (such as Odin3).
  - Synchronized Odin/LOKE v2/v3/v4 protocol (`BeginSession 0x7FFFFFFF`, `SendFilePartSize 1 MiB`, `SetTotalBytes`, partition deduplication such as AP `vbmeta.img` overriding BL, and `ResetFlashCount`).
  - Streaming `.img.lz4` decompression using `tools/lz4.exe` for low RAM usage on `super.img.lz4`.
- **Quick Root Option**: Check `Quick Root (boot+vbmeta)` to fast-flash only `boot.img` + `vbmeta.img`.

## [1.1.0] - 2026-12-16
### Added
- **Windows Desktop GUI (`OneClickRoot.exe`)**: Standalone `tkinter` application (no terminal required) with real-time device table, Firmware Repository tab, Activity Logs, Watch USB Hub mode, and Dry-Run Simulation.
- **Auto-Reboot Normal -> Download Mode**: Phones in normal mode (`ADB` / `Modem AT`) are automatically rebooted into Download Mode when clicking `Flash All Ready`.
- **Serial Number, BIT & Bootloader Unlock Detection**: Reads Serial Number, BIT (`BIT_1..4`, etc.), and bootloader status `UNLOCKED` / `LOCKED` / `UNKNOWN`.
