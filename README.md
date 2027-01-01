**🇮🇩 Bahasa Indonesia** | [🇺🇸 English](README.en.md)

# OneClickRoot — Multi-Brand Mass-Root (Samsung Galaxy A04 & Xiaomi Redmi 12C)

Aplikasi Windows (**`OneClickRoot.exe`**) untuk **root massal paralel** **Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`)** dan **Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768)** melalui USB Hub dengan menu terpisah per brand, panduan root in-app, serta deteksi otomatis **Serial Number**, **BIT / OS Build**, **Slot A/B**, **Status Unlock Bootloader**, **Status Root**, dan **Kitsune Mask / Magisk**.

---

## Fitur Utama
- **Menu Terpisah Samsung & Redmi 12C (`OneClickRoot.exe`)**: Navigasi sidebar vertikal memisahkan **`Samsung Root`** dan **`Redmi 12C Root`** lengkap dengan kontrol opsi, kolom tabel, header Firmware Repo, dan menu `Reboot ▾` / `ADB & Tools ▾` khusus tiap brand.
- **Panduan Root In-App (`Panduan Root`)**: Tata cara root lengkap dari awal sampai akhir untuk tiap tipe HP (ringkasan cepat, peringatan wipe/OTA, 5 tahap langkah demi langkah, tombol cek driver/bentrok port, dan troubleshooting cepat). Lihat juga [PANDUAN_ROOT_SAMSUNG_REDMI.md](PANDUAN_ROOT_SAMSUNG_REDMI.md).
- **Dukungan Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768)**:
  - **Bypass UBL Otomatis via BROM**: Patch `lk` + rebuild hash `cert2` (`src/earth_lk_tool.py`) **tanpa tunggu Mi Unlock 7 hari & tanpa wipe data**.
  - **Deteksi Otomatis Slot A/B (`_a`/`_b`)**: Membaca slot aktif via ADB (`ro.boot.slot_suffix`) dan Fastboot (`current-slot`).
  - **Jalur Universal & Jalur Cepat (Auto-Cache)**: Auto-dump `preloader/lk/boot/vbmeta` ke `logs/backups/<serial>/backup/`, simpan cache build ke `firmware/REDMI-12C-EARTH/<build_id>/`, sehingga HP berikutnya dengan build sama langsung flash cepat tanpa patch Magisk manual di HP.
  - **Mode Unroot / Stock & Preflight Driver MTK/UsbDk**: Restore otomatis `vbmeta`, `boot`, dan opsional `lk` asli, plus dialog **`Cek & Install Driver MTK / UsbDk (Redmi 12C)`**.
- **Brand-Aware Magisk APK**: Dropdown **`Magisk: Auto (Brand)`** otomatis memilih `27.2-kitsune-4-magisk.apk` (Samsung) atau `Magisk-v31.1.apk` (Redmi 12C), atau pilih manual file `*.apk` lain di `tools/`.
- **Frosted Glassmorphism Desktop GUI (`OneClickRoot.exe`)**: Antarmuka modern bersudut membulat dengan efek kaca *frosted*, ikon vektor `Segoe Fluent Icons`, dan skala **High-DPI otomatis (100%–250%+ / 4K)** — langsung klik ganda tanpa terminal atau install Python.
- **Hybrid Device Detection**: Mendeteksi HP dalam kondisi **Menyala Normal (ADB / Modem AT)**, **Download Mode (DVIF)**, **Fastboot**, dan **MTK BROM / Preloader** sekaligus membaca:
  - **Port / ID** & **Serial Number**
  - **Model / Codename**, **BIT** (Samsung) atau **OS Build & Slot** (Redmi 12C)
  - **Status Bootloader** (`UNLOCKED` / `LOCKED` — HP Samsung dengan BL `LOCKED` otomatis di-skip saat flash root)
  - **Status Root** (`ROOTED` / `BELUM ROOT` via ADB)
  - **Status Aplikasi Kitsune / Magisk** (`ADA` / `BELUM ADA`, plus auto-install APK dari `tools/`)
- **Connect WiFi Massal (ADB)**: Kirim konfigurasi `SSID` & `Password` (`auto`, `wpa2`, `wpa3`, `open`) ke seluruh HP ADB secara paralel dalam sekali klik.
- **Auto-Reboot & Auto-Match BIT Campuran (Samsung)**: Otomatis reboot HP ADB/Modem AT ke Download Mode dan mencocokkan BIT berbeda (BIT 1–4+) ke folder firmware masing-masing secara paralel (`Workers`, default `4`, maks `20` di GUI).
- **Quick Root, Full Root & Stock Non-Root (Custom AP & CSC)**:
  - **Pilihan Mode AP**: `AP: Patched (Root)` untuk root Magisk/Kitsune, `AP: Bawaan (Stock)` untuk unroot / flash firmware resmi non-root (mendukung HP `BL LOCKED`), atau `AP: Custom File...` (`.tar`/`.tar.md5` bebas).
  - **Pilihan Mode CSC**: `CSC: HOME_CSC (Aman)` agar data pengguna tidak terhapus, `CSC: Full CSC (Wipe)` untuk factory reset bersih, atau `CSC: Custom File...`.
  - **Quick Mode (`boot + vbmeta`)**: Flash cepat hanya `boot.img` + `vbmeta.img` (~10 detik).
- **Seleksi Per-Device (`☑/☐`), Klik-Kanan, Retry Failed & Stop Queue**: Centang/hapus pilihan HP tertentu, menu klik-kanan per baris, ulang hanya HP `FAILED`/`CANCELLED`, dan batalkan antrean pending secara aman.
- **Identify Physical Device & Proteksi Keamanan**: Lacak posisi fisik HP di USB Hub (`Identify`), **HOME_CSC Guard** (menolak `CSC_*` biasa secara default), dan **Anti-Rollback BIT**.

---

## 1. Struktur Folder Firmware & Tools
Taruh file firmware Samsung sesuai Model/BIT dan biarkan cache Redmi 12C terisi otomatis per build (file biner `.tar`/`.tar.md5`/`.img` tidak disertakan di Git, hanya placeholder `.gitkeep`):

```text
oneclickroot/
├── OneClickRoot.exe
├── config.yaml
├── PANDUAN_ROOT_SAMSUNG_REDMI.md
├── tools/
│   ├── 27.2-kitsune-4-magisk.apk     # Default Samsung
│   ├── Magisk-v31.1.apk              # Default Redmi 12C
│   ├── adb.exe
│   ├── AdbWinApi.dll
│   ├── AdbWinUsbApi.dll
│   ├── fastboot.exe                  # Wajib untuk Redmi 12C
│   ├── lz4.exe
│   └── mtkclient/                    # Opsional untuk BROM Redmi 12C
├── firmware/
│   ├── SM-A045F/
│   │   ├── BIT_1/   (BL_*.tar.md5, magisk_patched_*.tar, CP_*.tar.md5, HOME_CSC_*.tar.md5)
│   │   ├── BIT_2/
│   │   ├── BIT_3/
│   │   └── BIT_4/
│   └── REDMI-12C-EARTH/              # Cache otomatis per build (<build_id>/)
└── logs/
    └── backups/<serial>/backup/      # Backup otomatis partisi asli Redmi 12C
```

> **PENTING:** Jangan hapus `HOME_CSC_*` untuk Samsung dan jangan hapus `logs/backups/<serial>/backup/` untuk Redmi 12C.

---

## 2. Persiapan Windows (Termasuk Laptop Lain)
1. **Untuk Samsung**: Install **Samsung USB Driver for Mobile Phones** di Windows.
2. **Untuk Redmi 12C**: Buka `OneClickRoot.exe` → **`ADB & Tools ▾` → `Cek & Install Driver MTK / UsbDk (Redmi 12C)`**, pastikan **UsbDk**, **MTK USB Driver**, **fastboot.exe**, dan **mtkclient** berstatus **`[OK]`**. *(Tidak mengganggu driver Samsung.)*
3. Pastikan isi folder `oneclickroot/` lengkap (`OneClickRoot.exe`, `config.yaml`, `tools/`, dan `firmware/`).

---

## 3. Cara Pakai (GUI — `OneClickRoot.exe`)
### Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`)
1. Pastikan **Bootloader HP sudah UNLOCKED** (panduan lengkap tersedia di menu **`Panduan Root`**) dan aktifkan **USB Debugging**, atau langsung masuk ke **Download Mode**.
2. Pilih menu **`Samsung Root`** di sidebar → colok satu atau banyak HP ke **USB Hub** → klik **Scan**.
3. Atur **AP** (`Patched (Root)` / `Bawaan (Stock)` / `Custom File...`), **CSC** (`HOME_CSC (Aman)` / `Full CSC (Wipe)` / `Custom File...`), dan **Magisk** (`Auto (Brand)`).
4. Centang (`☑`) HP target → klik **Flash Ready**. Tutup **Odin3 / SmartSwitch** agar COM port tidak bentrok.

### Xiaomi Redmi 12C / POCO C55 (`earth`)
1. Aktifkan **USB Debugging** & mode USB **File Transfer** di HP, lalu pilih menu **`Redmi 12C Root`** di sidebar.
2. Pastikan **`Mode: Root (Magisk)`** dan **`Magisk: Auto (Brand)`** (`Magisk-v31.1.apk`), colok HP → klik **Scan** → centang HP → klik **Flash Ready**.
3. Jika HP masih `BL LOCKED`, ikuti instruksi layar untuk masuk **BROM** (`Vol Up + Vol Down` + colok USB) lalu **Fastboot** (`Vol Down + Power`). Untuk build baru tanpa cache, lakukan 1x patch `boot_<slot>.img` di aplikasi Magisk di HP; build berikutnya otomatis memakai **Jalur Cepat**.
4. Setelah root selesai, **matikan Update Otomatis OTA** di Pengaturan HyperOS/MIUI. Panduan lengkap tersedia di menu **`Panduan Root`** atau [PANDUAN_ROOT_SAMSUNG_REDMI.md](PANDUAN_ROOT_SAMSUNG_REDMI.md).

---

## 4. Menggunakan Model Samsung Lain
Edit `config.yaml` pada bagian `allowed_models`, misalnya menambahkan `SM-A055F`:
```yaml
allowed_models:
  - "SM-A045F"
  - "SM-A045M"
  - "SM-A055F"
```
Lalu buat folder `firmware/SM-A055F/BIT_<X>/` dan isi dengan firmware patched + `HOME_CSC` model tersebut.

---

## 5. Mode CLI & Developer (Opsional)
Jika menjalankan dari source Python:
```powershell
python -m pip install -r requirements.txt
python main.py                  # Buka GUI
python main.py check-firmware   # Cek validitas firmware & HOME_CSC
python main.py scan             # Scan HP (Serial, BIT, BL, Root, Kitsune)
python main.py flash --dry-run --simulate-devices --yes
```

### Backend Flasher (`config.yaml`)
- `loke_serial` *(default)*: Native Windows protokol Odin/LOKE langsung via COM port (`Samsung Mobile USB Modem`).
- `thor_cli`: Wrapper Thor CLI (butuh `tools/thor.exe`).
- `odin4_cli`: Official Samsung `odin4` CLI (Linux / WSL2).
- `dry_run`: Simulasi aman tanpa menyentuh HP.
