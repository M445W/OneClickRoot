[🇮🇩 Bahasa Indonesia](README.md) | **🇺🇸 English**

# OneClickRoot — Mass-Root Samsung Galaxy A04 (GUI + Auto-BIT + HOME_CSC)

Windows desktop application (**`OneClickRoot.exe`**) for **parallel mass-rooting** Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`) devices over a USB Hub with automatic detection of **Serial Number**, **BIT**, **Bootloader Unlock Status**, **Root Status**, and **Kitsune Mask / Magisk**.

---

## Key Features
- **Frosted Glassmorphism Desktop GUI (`OneClickRoot.exe`)**: Modern rounded-corner interface with frosted glass surfaces, `Segoe Fluent Icons` vector glyphs, segmented pill navigation, and **automatic High-DPI scaling (100%–250%+ / 4K)** — double-click to launch without a terminal or Python installation.
- **Hybrid Device Detection**: Detects phones in both **Normal Mode (ADB / Modem AT)** and **Download Mode (DVIF)** while reading:
  - **Port / ID** & **Serial Number**
  - **Model** & **Bootloader Version + BIT** (`BIT_1`, `BIT_2`, `BIT_3`, `BIT_4`, etc.)
  - **Bootloader Status** (`UNLOCKED` / `LOCKED` — devices with `LOCKED` bootloader are skipped automatically for root flashing)
  - **Root Status** (`ROOTED` / `BELUM ROOT` via ADB)
  - **Kitsune / Magisk App Status** (`ADA` / `BELUM ADA`, plus auto-install APK from `tools/`)
- **Mass WiFi Connect (ADB)**: Send `SSID` & `Password` (`auto`, `wpa2`, `wpa3`, `open`) configuration to all ADB-connected phones in parallel with one click.
- **Auto-Reboot to Download Mode**: If a phone is booted normally (ADB / Modem AT), clicking **Flash All Ready** automatically reboots it into Download Mode and starts flashing immediately.
- **Mixed-BIT Auto-Matching on USB Hubs**: Multiple phones running different BIT versions (e.g., BIT 1, BIT 2, BIT 3, BIT 4 simultaneously) are automatically matched to their corresponding firmware folders and flashed in parallel (`Workers`, default `4`, max `20` in GUI).
- **Quick Root, Full Root & Stock Non-Root (Custom AP & CSC)**:
  - **AP Mode**: `AP: Patched (Root)` for Magisk/Kitsune root, `AP: Bawaan (Stock)` for unrooting / official non-root firmware flashing (supports `BL LOCKED` devices), or `AP: Custom File...` (any `.tar`/`.tar.md5`).
  - **CSC Mode**: `CSC: HOME_CSC (Aman)` to preserve user data, `CSC: Full CSC (Wipe)` for a clean factory reset, or `CSC: Custom File...`.
  - **Quick Mode (`boot + vbmeta`)**: Fast-flash only `boot.img` + `vbmeta.img` (~10 seconds).
- **Per-Device Selection (`☑/☐`), Context Menu, Retry Failed & Stop Queue**:
  - Check/uncheck individual phones in the table or right-click a row for per-device quick actions.
  - **Retry Failed** retries only `FAILED`/`CANCELLED` devices; **Stop Queue** safely cancels pending items without interrupting active partition writes.
- **Identify Physical Device & Mass Reboot / ADB Tools**:
  - **Identify**: Wakes the screen, vibrates the phone, posts a `Port/SN/BIT` notification, opens *About Phone* via ADB, and displays the physical USB Hub port location (including in Download Mode).
  - **Reboot ▾ & ADB & Tools ▾**: Mass reboot to `Download Mode`, `Recovery`, or `Normal System / Exit Download Mode` (via LOKE protocol), install `Kitsune` or `Custom APK`, `Connect WiFi`, and check `Odin3 / SmartSwitch` port conflicts.
- **Safety Protections**:
  - **HOME_CSC Guard**: Defaults to `HOME_CSC_*` (and displays an explicit warning if `Full CSC Wipe` is chosen).
  - **Anti-Rollback BIT**: Blocks flashing (including Custom AP/CSC files) if the firmware BIT is lower than the device BIT.

---

## 1. Firmware Folder Structure
Place Magisk/Kitsune-patched firmware files into folders matching the device Model and BIT (`.tar`/`.tar.md5` binaries are excluded from Git via `.gitkeep` placeholders):

```text
oneclickroot/
├── OneClickRoot.exe
├── config.yaml
├── tools/
│   ├── 27.2-kitsune-4-magisk.apk
│   ├── adb.exe
│   ├── AdbWinApi.dll
│   ├── AdbWinUsbApi.dll
│   └── lz4.exe
└── firmware/
    └── SM-A045F/
        ├── BIT_1/   (BL_*.tar.md5, magisk_patched_*.tar, CP_*.tar.md5, HOME_CSC_*.tar.md5)
        ├── BIT_2/
        ├── BIT_3/
        └── BIT_4/
```

> **IMPORTANT:** Keep `HOME_CSC_*` intact. Regular `CSC_*` files are automatically skipped in `HOME_CSC` mode so user data is not wiped.

---

## 2. Windows Setup (Including Other PCs)
1. Install **Samsung USB Driver for Mobile Phones** on Windows.
2. Ensure the `oneclickroot/` directory is complete (`OneClickRoot.exe`, `config.yaml`, `tools/`, and `firmware/`).
3. *(Optional)* Keep a Kitsune/Magisk APK (`27.2-kitsune-4-magisk.apk` or any `*.apk`) inside `tools/` for ADB auto-install.

---

## 3. Usage (GUI — `OneClickRoot.exe`)
1. Ensure the device **Bootloader is UNLOCKED** and **USB Debugging** is enabled (if booted to Android), or boot directly into **Download Mode**.
2. Plug one or multiple devices into a **USB Hub**.
3. Launch **`OneClickRoot.exe`**, then click **Scan** to read Serial Number, BIT, Bootloader Status, Root Status, and Kitsune/Magisk app status.
4. Select your **AP** (`Patched (Root)` / `Bawaan (Stock)` / `Custom File...`) and **CSC** (`HOME_CSC (Aman)` / `Full CSC (Wipe)` / `Custom File...`) options, and toggle **Quick (boot+vbmeta)** if you only want to flash boot & vbmeta images (`Auto Kitsune` defaults to **OFF**).
5. Check (`☑`) target devices (or right-click a row for device-specific actions, **Identify** to locate the phone on the USB Hub, **Reboot ▾**, or **ADB & Tools ▾** for Kitsune/Custom APK install & WiFi Connect).
6. Click **Flash** (use **Stop Queue** to cancel pending jobs, **Retry** to re-run failed devices, and **Watch** for automatic flashing whenever a new phone is plugged in).
7. Close other flashing tools such as **Odin3** to avoid COM port conflicts (`Access is denied`).

---

## 4. Supporting Other Samsung Models
Edit `allowed_models` in `config.yaml`, for example adding `SM-A055F`:
```yaml
allowed_models:
  - "SM-A045F"
  - "SM-A045M"
  - "SM-A055F"
```
Then create `firmware/SM-A055F/BIT_<X>/` and place the patched firmware + `HOME_CSC` for that model inside.

---

## 5. CLI & Developer Mode (Optional)
Running from Python source:
```powershell
python -m pip install -r requirements.txt
python main.py                  # Launch GUI
python main.py check-firmware   # Verify firmware & HOME_CSC
python main.py scan             # Scan devices (Serial, BIT, BL, Root, Kitsune)
python main.py flash --dry-run --simulate-devices --yes
```

### Flasher Backends (`config.yaml`)
- `loke_serial` *(default)*: Native Windows Odin/LOKE protocol directly over COM port (`Samsung Mobile USB Modem`).
- `thor_cli`: Thor CLI wrapper (requires `tools/thor.exe`).
- `odin4_cli`: Official Samsung `odin4` CLI (Linux / WSL2).
- `dry_run`: Safe simulation without touching physical devices.
