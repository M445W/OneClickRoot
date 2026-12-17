**🇮🇩 Bahasa Indonesia** | [🇺🇸 English](README.en.md)

# OneClickRoot — Mass-Root Samsung Galaxy A04 (GUI + Auto-BIT + HOME_CSC)

Aplikasi Windows (**`OneClickRoot.exe`**) untuk **root massal paralel** Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`) melalui USB Hub dengan deteksi otomatis **Serial Number**, **BIT**, **Status Unlock Bootloader**, **Status Root**, dan **Kitsune Mask / Magisk**.

---

## Fitur Utama
- **Frosted Glassmorphism Desktop GUI (`OneClickRoot.exe`)**: Antarmuka modern bersudut membulat dengan efek kaca *frosted*, ikon vektor `Segoe Fluent Icons`, navigasi *segmented pill*, dan skala **High-DPI otomatis (100%–250%+ / 4K)** — langsung klik ganda tanpa terminal atau install Python.
- **Hybrid Device Detection**: Mendeteksi HP dalam kondisi **Menyala Normal (ADB / Modem AT)** maupun **Download Mode (DVIF)** sekaligus membaca:
  - **Port / ID** & **Serial Number**
  - **Model** & **Bootloader Version + BIT** (`BIT_1`, `BIT_2`, `BIT_3`, `BIT_4`, dst.)
  - **Status Bootloader** (`UNLOCKED` / `LOCKED` — HP dengan BL `LOCKED` otomatis di-skip)
  - **Status Root** (`ROOTED` / `BELUM ROOT` via ADB)
  - **Status Aplikasi Kitsune / Magisk** (`ADA` / `BELUM ADA`, plus auto-install APK dari `tools/`)
- **Connect WiFi Massal (ADB)**: Kirim konfigurasi `SSID` & `Password` (`auto`, `wpa2`, `wpa3`, `open`) ke seluruh HP ADB secara paralel dalam sekali klik.
- **Auto-Reboot ke Download Mode**: Jika HP masih menyala normal (ADB / Modem AT), klik **Flash All Ready** akan otomatis me-reboot HP ke Download Mode lalu langsung melakukan flashing.
- **Auto-Match BIT Campuran di USB Hub**: Beberapa HP dengan BIT berbeda (misal BIT 1, BIT 2, BIT 3, BIT 4 bersamaan) otomatis dicocokkan ke folder firmware masing-masing secara paralel (`Workers`, default `4`, maks `20` di GUI).
- **Quick Root, Full Root & Stock Non-Root (Custom AP & CSC)**:
  - **Pilihan Mode AP**: `AP: Patched (Root)` untuk root Magisk/Kitsune, `AP: Bawaan (Stock)` untuk unroot / flash firmware resmi non-root (mendukung HP `BL LOCKED`), atau `AP: Custom File...` (`.tar`/`.tar.md5` bebas).
  - **Pilihan Mode CSC**: `CSC: HOME_CSC (Aman)` agar data pengguna tidak terhapus, `CSC: Full CSC (Wipe)` untuk factory reset bersih, atau `CSC: Custom File...`.
  - **Quick Mode (`boot + vbmeta`)**: Flash cepat hanya `boot.img` + `vbmeta.img` (~10 detik).
- **Seleksi Per-Device (`☑/☐`), Klik-Kanan, Retry Failed & Stop Queue**:
  - Centang/hapus pilihan HP tertentu di tabel atau klik-kanan baris HP untuk aksi cepat per-device.
  - **Retry Failed** mengulang hanya HP yang `FAILED`/`CANCELLED`; **Stop Queue** menghentikan antrean pending dengan aman tanpa memutus penulisan partisi yang sedang berjalan.
- **Identify Physical Device & Mass Reboot / ADB Tools**:
  - **Identify**: Menyalakan layar, menggetarkan HP, menampilkan notifikasi `Port/SN/BIT`, membuka info perangkat via ADB, serta menampilkan lokasi port fisik USB Hub (termasuk saat di Download Mode).
  - **Reboot ▾ & ADB & Tools ▾**: Reboot massal ke `Download Mode`, `Recovery`, atau `Normal System / Exit Download Mode` (via protokol LOKE), install `Kitsune` atau `Custom APK`, `Connect WiFi`, dan cek bentrokan `Odin3 / SmartSwitch`.
- **Proteksi Keamanan**:
  - **HOME_CSC Guard**: Default selalu memakai `HOME_CSC_*` (dan memberi peringatan tegas jika pengguna memilih `Full CSC Wipe`).
  - **Anti-Rollback BIT**: Menolak flash (termasuk file Custom AP/CSC) jika BIT firmware lebih rendah dari BIT HP.

---

## 1. Struktur Folder Firmware
Taruh file firmware yang sudah di-patch Magisk/Kitsune ke folder sesuai Model dan BIT-nya (file `.tar`/`.tar.md5` tidak disertakan di Git, hanya placeholder `.gitkeep`):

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

> **PENTING:** Jangan hapus `HOME_CSC_*`. File `CSC_*` biasa otomatis diabaikan agar data HP tidak ter-wipe.

---

## 2. Persiapan Windows (Termasuk Laptop Lain)
1. Install **Samsung USB Driver for Mobile Phones** di Windows.
2. Pastikan isi folder `oneclickroot/` lengkap (`OneClickRoot.exe`, `config.yaml`, `tools/`, dan `firmware/`).
3. *(Opsional)* Pastikan file APK Kitsune/Magisk (`27.2-kitsune-4-magisk.apk` atau `*.apk`) berada di dalam folder `tools/` untuk fitur auto-install via ADB.

---

## 3. Cara Pakai (GUI — `OneClickRoot.exe`)
1. Pastikan **Bootloader HP sudah UNLOCKED** dan aktifkan **USB Debugging** (jika HP dalam kondisi menyala normal), atau langsung masuk ke **Download Mode**.
2. Colokkan satu atau banyak HP ke **USB Hub**.
3. Buka **`OneClickRoot.exe`**, lalu klik **Scan** untuk membaca Serial Number, BIT, Status Bootloader, Status Root, dan Kitsune/Magisk.
4. Pilih kombinasi **AP** (`Patched (Root)` / `Bawaan (Stock)` / `Custom File...`) dan **CSC** (`HOME_CSC (Aman)` / `Full CSC (Wipe)` / `Custom File...`), serta aktifkan **Quick (boot+vbmeta)** bila hanya ingin flash cepat image boot & vbmeta (`Auto Kitsune` default **OFF**).
5. Centang (`☑`) HP target (atau klik-kanan baris HP untuk aksi spesifik, **Identify** untuk melacak posisi fisik HP di USB Hub, **Reboot ▾**, atau **ADB & Tools ▾** untuk Install Kitsune/Custom APK & Connect WiFi).
6. Klik **Flash** (gunakan **Stop Queue** untuk membatalkan antrean pending atau **Retry** untuk mengulang HP yang gagal, dan **Watch** untuk auto-flash setiap HP baru dicolok).
7. Pastikan aplikasi flasher lain seperti **Odin3** ditutup agar COM port tidak bentrok (`Access is denied`).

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
