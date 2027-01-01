[🇮🇩 Bahasa Indonesia](README.md) | **🇺🇸 English**

# OneClickRoot — Multi-Brand Mass-Root (Samsung Galaxy A04 & Xiaomi Redmi 12C)

Windows desktop application (**`OneClickRoot.exe`**) for **parallel mass-rooting** **Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`)** and **Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768)** devices over a USB Hub with separated per-brand menus, an in-app rooting guide, and automatic detection of **Serial Number**, **BIT / OS Build**, **A/B Slot**, **Bootloader Unlock Status**, **Root Status**, and **Kitsune Mask / Magisk**.

---

## Key Features
- **Separate Samsung & Redmi 12C Menus (`OneClickRoot.exe`)**: Vertical sidebar splits **`Samsung Root`** and **`Redmi 12C Root`** with dedicated control bars, table columns, Firmware Repo headers, and `Reboot ▾` / `ADB & Tools ▾` actions per brand.
- **In-App Rooting Guide (`Panduan Root`)**: End-to-end rooting instructions for every supported device (quick specs, wipe/OTA warnings, 5 step-by-step phases, quick driver/conflict check button, and troubleshooting). Also see [PANDUAN_ROOT_SAMSUNG_REDMI.md](PANDUAN_ROOT_SAMSUNG_REDMI.md).
- **Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768) Support**:
  - **Automated BROM UBL Bypass**: Patches `lk` and rebuilds `cert2` hash (`src/earth_lk_tool.py`) with **no 7-day Mi Unlock wait and no data wipe**.
  - **Automatic A/B Slot Detection (`_a`/`_b`)**: Reads the active slot via ADB (`ro.boot.slot_suffix`) and Fastboot (`current-slot`).
  - **Universal & Fast Path (Auto-Cache)**: Auto-dumps `preloader/lk/boot/vbmeta` into `logs/backups/<serial>/backup/` and caches builds in `firmware/REDMI-12C-EARTH/<build_id>/`, allowing subsequent phones on the same build to skip manual on-device Magisk patching.
  - **Unroot / Stock & MTK/UsbDk Preflight**: Automatically restores `vbmeta`, `boot`, and optionally stock `lk`, plus **`Cek & Install Driver MTK / UsbDk (Redmi 12C)`** dialog.
- **Brand-Aware Magisk APK**: **`Magisk: Auto (Brand)`** automatically selects `27.2-kitsune-4-magisk.apk` (Samsung) or `Magisk-v31.1.apk` (Redmi 12C), or choose any `*.apk` in `tools/` manually.
- **Frosted Glassmorphism Desktop GUI (`OneClickRoot.exe`)**: Modern rounded-corner interface with frosted glass surfaces, `Segoe Fluent Icons` vector glyphs, and **automatic High-DPI scaling (100%–250%+ / 4K)** — double-click to launch without a terminal or Python installation.
- **Hybrid Device Detection**: Detects phones in **Normal Mode (ADB / Modem AT)**, **Download Mode (DVIF)**, **Fastboot**, and **MTK BROM / Preloader** while reading:
  - **Port / ID** & **Serial Number**
  - **Model / Codename**, **BIT** (Samsung) or **OS Build & Slot** (Redmi 12C)
  - **Bootloader Status** (`UNLOCKED` / `LOCKED` — Samsung devices with `LOCKED` bootloader are skipped automatically for root flashing)
  - **Root Status** (`ROOTED` / `BELUM ROOT` via ADB)
  - **Kitsune / Magisk App Status** (`ADA` / `BELUM ADA`, plus auto-install APK from `tools/`)
- **Mass WiFi Connect (ADB)**: Send `SSID` & `Password` (`auto`, `wpa2`, `wpa3`, `open`) configuration to all ADB-connected phones in parallel with one click.
- **Auto-Reboot & Mixed-BIT Auto-Matching (Samsung)**: Automatically reboots ADB/Modem AT devices into Download Mode and matches mixed BIT versions (BIT 1–4+) to their corresponding firmware folders in parallel (`Workers`, default `4`, max `20` in GUI).
- **Quick Root, Full Root & Stock Non-Root (Custom AP & CSC)**:
  - **AP Mode**: `AP: Patched (Root)` for Magisk/Kitsune root, `AP: Bawaan (Stock)` for unrooting / official non-root firmware flashing (supports `BL LOCKED` devices), or `AP: Custom File...` (any `.tar`/`.tar.md5`).
  - **CSC Mode**: `CSC: HOME_CSC (Aman)` to preserve user data, `CSC: Full CSC (Wipe)` for a clean factory reset, or `CSC: Custom File...`.
  - **Quick Mode (`boot + vbmeta`)**: Fast-flash only `boot.img` + `vbmeta.img` (~10 seconds).
- **Per-Device Selection (`☑/☐`), Context Menu, Retry Failed & Stop Queue**: Check/uncheck individual phones, right-click for quick actions, retry only `FAILED`/`CANCELLED` jobs, and safely cancel pending queue items.
- **Identify Physical Device & Safety Guards**: Locate physical phones on a USB Hub (`Identify`), **HOME_CSC Guard** (skips regular `CSC_*` by default), and **Anti-Rollback BIT**.

---

## 1. Firmware & Tools Folder Structure
Place Samsung firmware by Model/BIT and let Redmi 12C build caches populate automatically (`.tar`/`.tar.md5`/`.img` binaries are excluded from Git via `.gitkeep` placeholders):

```text
oneclickroot/
├── OneClickRoot.exe
├── config.yaml
├── PANDUAN_ROOT_SAMSUNG_REDMI.md
├── tools/
│   ├── 27.2-kitsune-4-magisk.apk     # Samsung default
│   ├── Magisk-v31.1.apk              # Redmi 12C default
│   ├── adb.exe
│   ├── AdbWinApi.dll
│   ├── AdbWinUsbApi.dll
│   ├── fastboot.exe                  # Required for Redmi 12C
│   ├── lz4.exe
│   └── mtkclient/                    # Optional for Redmi 12C BROM
├── firmware/
│   ├── SM-A045F/
│   │   ├── BIT_1/   (BL_*.tar.md5, magisk_patched_*.tar, CP_*.tar.md5, HOME_CSC_*.tar.md5)
│   │   ├── BIT_2/
│   │   ├── BIT_3/
│   │   └── BIT_4/
│   └── REDMI-12C-EARTH/              # Auto-cached per build (<build_id>/)
└── logs/
    └── backups/<serial>/backup/      # Automatic stock partition backups for Redmi 12C
```

> **IMPORTANT:** Keep `HOME_CSC_*` intact for Samsung and keep `logs/backups/<serial>/backup/` intact for Redmi 12C.

---

## 2. Windows Setup (Including Other PCs)
1. **For Samsung**: Install **Samsung USB Driver for Mobile Phones** on Windows.
2. **For Redmi 12C**: Open `OneClickRoot.exe` → **`ADB & Tools ▾` → `Cek & Install Driver MTK / UsbDk (Redmi 12C)`**, verify **UsbDk**, **MTK USB Driver**, **fastboot.exe**, and **mtkclient** all report **`[OK]`**. *(Does not interfere with Samsung drivers.)*
3. Ensure the `oneclickroot/` directory is complete (`OneClickRoot.exe`, `config.yaml`, `tools/`, and `firmware/`).

---

## 3. Usage (GUI — `OneClickRoot.exe`)
### Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`)
1. Ensure the device **Bootloader is UNLOCKED** (full steps inside **`Panduan Root`**) and enable **USB Debugging**, or boot directly into **Download Mode**.
2. Select **`Samsung Root`** in the sidebar → plug phones into a **USB Hub** → click **Scan**.
3. Pick **AP** (`Patched (Root)` / `Bawaan (Stock)` / `Custom File...`), **CSC** (`HOME_CSC (Aman)` / `Full CSC (Wipe)` / `Custom File...`), and **Magisk** (`Auto (Brand)`).
4. Check (`☑`) target devices → click **Flash Ready**. Close **Odin3 / SmartSwitch** to prevent COM port conflicts.

### Xiaomi Redmi 12C / POCO C55 (`earth`)
1. Enable **USB Debugging** and **File Transfer** mode on the phone, then select **`Redmi 12C Root`** in the sidebar.
2. Keep **`Mode: Root (Magisk)`** and **`Magisk: Auto (Brand)`** (`Magisk-v31.1.apk`), plug the phone in → click **Scan** → check the device → click **Flash Ready**.
3. If `BL LOCKED`, follow on-screen prompts to enter **BROM** (`Vol Up + Vol Down` + plug USB) then **Fastboot** (`Vol Down + Power`). For a new uncached build, perform a one-time `boot_<slot>.img` patch in Magisk on the phone; subsequent phones on the same build use the **Fast Path** automatically.
4. After rooting, **disable automatic OTA updates** in HyperOS/MIUI settings. Full guide available inside **`Panduan Root`** or [PANDUAN_ROOT_SAMSUNG_REDMI.md](PANDUAN_ROOT_SAMSUNG_REDMI.md).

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
