# OneClickRoot — Mass-Root Samsung Galaxy A04 (Auto-BIT + HOME_CSC)

Otomasi root massal paralel untuk Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`) dengan deteksi **BIT** otomatis (Hybrid: ADB / Modem AT / Download Mode DVIF), proteksi **anti-rollback**, dan proteksi **HOME_CSC** (keep data).

## 1. Struktur Folder Firmware
Taruh firmware yang sudah di-patch Magisk sesuai BIT-nya:
```text
firmware/
└── SM-A045F/
    ├── BIT_1/   (BL_*.tar.md5, magisk_patched_AP_*.tar, CP_*.tar.md5, HOME_CSC_*.tar.md5)
    ├── BIT_2/
    ├── BIT_3/
    └── BIT_4/
```
> **PENTING:** Jangan masukkan file `CSC_*` biasa (hanya `HOME_CSC_*`). Script otomatis menolak/mengabaikan `CSC_*` demi menjaga data tidak ter-wipe.

## 2. Persiapan Windows
1. Install **Samsung USB Driver for Mobile Phones**.
2. (Opsional untuk mode ADB) Taruh `adb.exe` + DLL-nya di folder `tools/` atau tambahkan ke `PATH`.
3. Install dependency Python:
   ```powershell
   python -m pip install -r requirements.txt
   ```

## 3. Cara Pakai
- **Cek validitas firmware & HOME_CSC:**
  ```powershell
  python main.py check-firmware
  ```
- **Scan HP yang terhubung & cek kecocokan BIT:**
  ```powershell
  python main.py scan
  ```
- **Uji coba simulasi aman (Dry-Run):**
  ```powershell
  python main.py flash --dry-run --simulate-devices
  ```
- **Flash paralel semua HP yang tercolok:**
  ```powershell
  python main.py flash
  ```
- **Mode Watch (colok massal di USB Hub otomatis flash):**
  ```powershell
  python main.py watch
  ```

## 4. Backend Flasher (`config.yaml`)
- `loke_serial` *(default)*: Native Windows protokol Odin/LOKE langsung via COM port (`Samsung Mobile USB Modem`).
- `thor_cli`: Wrapper Thor CLI (taruh `thor.exe` di `tools/`).
- `odin4_cli`: Official Samsung `odin4` CLI (Linux / WSL2).
- `dry_run`: Simulasi aman tanpa menyentuh HP.
