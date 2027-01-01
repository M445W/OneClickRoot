# Panduan Lengkap Unlock Bootloader & Root — Samsung Galaxy A04 & Xiaomi Redmi 12C (`OneClickRoot.exe`)

Panduan langkah demi langkah berdasarkan alur kerja aktual aplikasi **`OneClickRoot.exe`** untuk:
1. **Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`)** — otomatis dari HP nyala (ADB/Modem AT) maupun Download Mode.
2. **Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768)** — bypass Unlock Bootloader (UBL) via BROM (`mtkclient`) + root via Fastboot, tanpa merusak alur Samsung yang sudah ada.

---

## 1. Perbandingan Alur Samsung vs Redmi 12C

| Aspek | Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`) | Xiaomi Redmi 12C / POCO C55 (`earth`) |
| :--- | :--- | :--- |
| **Cara Unlock Bootloader (UBL)** | Manual di HP via **OEM Unlocking** + tahan **Vol Up** di Download Mode (sekali saja, **memicu Factory Reset / hapus data**). | Otomatis oleh aplikasi via bypass partisi `lk` di mode **BROM** (`mtkclient` + rebuild hash `cert2`), **tanpa tunggu Mi Unlock 7 hari & tanpa wipe data**. |
| **Mode Flashing** | **Download Mode** (protokol Odin/LOKE langsung via COM port). | **BROM** (`Vol Up + Vol Down` + colok USB) untuk flash `lk`, lalu **Fastboot** (`Vol Down + Power`) untuk flash `vbmeta` & `boot`. |
| **Otomatisasi dari HP Nyala** | Penuh (jika BL sudah `UNLOCKED` + firmware BIT tersedia, app auto reboot ke Download Mode & flash paralel). | Penuh jika **sudah UBL & cache ada**; jika **belum UBL** butuh tekan tombol masuk BROM/Fastboot; jika **build baru (belum ada cache)** butuh 1x klik patch Magisk di HP. |
| **Driver PC Wajib** | **Samsung USB Driver for Mobile Phones** | **`UsbDk_1.0.22_x64.msi`**, **`MTK_USB_All_v1.0.8.exe`**, **`fastboot.exe`**, dan **`mtkclient`** |
| **Magisk APK Default (`Magisk: Auto (Brand)`)** | `27.2-kitsune-4-magisk.apk` | `Magisk-v31.1.apk` |
| **Pilihan Manual Magisk APK** | Bisa diganti di dropdown **`Magisk: ...`** pada GUI (auto-scan semua `*.apk` di `tools/`). | Bisa diganti di dropdown **`Magisk: ...`** pada GUI (auto-scan semua `*.apk` di `tools/`). |
| **Mode Unroot / Stock** | Pilih **`AP: Bawaan (Stock)`** + `CSC: HOME_CSC (Aman)` atau `Full CSC (Wipe)`. | Pilih **`AP: Bawaan (Stock)`** untuk restore `vbmeta`, `boot`, dan opsional `lk` asli dari `logs/backups/<serial>/backup/`. |

---

## 2. Persiapan PC & Struktur Folder `OneClickRoot`

Pastikan struktur folder aplikasi lengkap:

```text
OneClickRoot/
├── OneClickRoot.exe
├── config.yaml
├── tools/
│   ├── adb.exe
│   ├── AdbWinApi.dll
│   ├── AdbWinUsbApi.dll
│   ├── fastboot.exe
│   ├── lz4.exe
│   ├── 27.2-kitsune-4-magisk.apk     # Default Samsung (Magisk: Auto (Brand))
│   ├── Magisk-v31.1.apk              # Default Redmi 12C (Magisk: Auto (Brand))
│   ├── UsbDk_1.0.22_x64.msi          # Installer driver UsbDk (khusus Redmi 12C / MTK)
│   ├── MTK_USB_All_v1.0.8.exe        # Installer driver MTK USB (khusus Redmi 12C / MTK)
│   └── mtkclient/                    # Opsional di tools/mtkclient/ (atau sibling Xiaomi-Root/mtkclient/)
├── firmware/
│   ├── SM-A045F/
│   │   ├── BIT_1/                    # BL_*.tar.md5, magisk_patched_*.tar, CP_*.tar.md5, HOME_CSC_*.tar.md5
│   │   ├── BIT_2/
│   │   ├── BIT_3/
│   │   └── BIT_4/
│   └── REDMI-12C-EARTH/              # Cache otomatis per build (<build_id>/) setelah HP pertama berhasil
└── logs/
    └── backups/<serial>/backup/      # Backup otomatis stock preloader, lk, boot, vbmeta Redmi 12C
```

### Checklist Persiapan Windows
1. **Untuk Samsung**: Install **Samsung USB Driver for Mobile Phones**.
2. **Untuk Redmi 12C**: Buka `OneClickRoot.exe`, klik **`ADB & Tools ▾` -> `Cek & Install Driver MTK / UsbDk (Redmi 12C)`**, pastikan 4 item berikut berstatus **`[OK]`**:
   - `UsbDk Driver (UsbDk_1.0.22_x64.msi)`
   - `MTK USB Driver (MTK_USB_All_v1.0.8.exe)`
   - `fastboot.exe (tools/ atau PATH)`
   - `mtkclient (mtk.py + venv)`
   *(Jika ada yang **`[BELUM]`**, klik tombol **Install** langsung di dalam dialog. Driver ini tidak mengganggu driver Samsung.)*
3. **Cegah Bentrok Port**: Tutup **Odin3**, **Samsung SmartSwitch**, atau flasher lain. Bisa diperiksa lewat **`ADB & Tools ▾` -> `Cek Bentrok Port (Odin3 / SmartSwitch)`**.

---

## 3. Bagian A — Alur Lengkap Samsung Galaxy A04 (`SM-A045F` / `SM-A045M`)

### Tahap A1: Unlock Bootloader Samsung (Manual di HP — Sekali Saja)
> **PERINGATAN:** Unlock Bootloader Samsung akan melakukan **Factory Reset (menghapus seluruh data pengguna)**. Backup data penting terlebih dahulu.

1. Nyalakan HP -> masuk **Pengaturan -> Tentang ponsel -> Informasi perangkat lunak** -> ketuk **Nomor versi** sebanyak **7 kali** hingga muncul pesan *Mode pengembang telah diaktifkan*.
2. Kembali ke **Pengaturan -> Pilihan pengembang**:
   - Aktifkan **Buka kunci OEM (OEM Unlocking)**. *(Jika opsi belum muncul, sambungkan HP ke WiFi/internet sebentar, cek tanggal/jam otomatis, lalu cek ulang.)*
   - Aktifkan **Debugging USB (USB Debugging)**.
3. Matikan HP sepenuhnya (**Power Off**).
4. Tahan tombol **Vol Up + Vol Down** secara bersamaan, lalu **colok kabel USB ke PC** hingga muncul layar biru **Warning**.
5. **Tahan tombol Vol Up** selama beberapa detik untuk masuk ke layar *Device Unlock Mode*.
6. Tekan **Vol Up** lagi untuk memilih **Yes (Unlock Bootloader)**. HP akan melakukan **factory reset** dan restart otomatis.
7. Setelah masuk ke homescreen:
   - Lewati setup awal, sambungkan **WiFi** sebentar agar status `KG` / `OEM` terbaca normal oleh sistem.
   - Aktifkan lagi **Pilihan pengembang** dan nyalakan **USB Debugging** (pastikan *Buka kunci OEM* sudah dalam posisi aktif/abu-abu).

### Tahap A2: Root Samsung via `OneClickRoot.exe` (Otomatis / Massal)
1. Pastikan folder `firmware/SM-A045F/BIT_<X>/` sudah berisi file sesuai BIT HP:
   - `BL_*.tar.md5`
   - `magisk_patched_*.tar` *(AP yang sudah di-patch Magisk/Kitsune)*
   - `CP_*.tar.md5`
   - `HOME_CSC_*.tar.md5` *(wajib agar data tidak ter-wipe; file `CSC_*` biasa otomatis diabaikan)*
2. Colok satu atau banyak HP (dalam kondisi **nyala normal + USB Debugging** atau sudah di **Download Mode**) ke PC / USB Hub.
3. Buka **`OneClickRoot.exe`**, lalu klik **`Scan`**.
4. Periksa tabel perangkat:
   - Status Bootloader wajib **`UNLOCKED`** *(HP `LOCKED` otomatis di-skip)*.
   - Nilai **BIT** cocok dengan folder firmware `BIT_<X>`.
5. Atur opsi di GUI:
   - Dropdown AP: **`AP: Patched (Root)`**
   - Dropdown CSC: **`CSC: HOME_CSC (Aman)`**
   - Dropdown Magisk: **`Magisk: Auto (Brand)`** *(otomatis memilih `27.2-kitsune-4-magisk.apk`)* — atau pilih APK lain secara manual.
   - *(Opsional)* Centang **`Quick (boot+vbmeta)`** jika hanya ingin flash cepat partisi boot + vbmeta (~10 detik).
6. Centang (`☑`) HP target lalu klik **`Flash`**.
7. Aplikasi akan otomatis:
   - Me-reboot HP yang masih menyala (ADB / Modem AT) ke **Download Mode**.
   - Memilih firmware sesuai **BIT** masing-masing HP (mendukung BIT campuran di USB Hub).
   - Menjalankan flashing paralel (default `Workers: 4`) dan **auto-reboot** setelah selesai.
8. Jika aplikasi Kitsune/Magisk belum terpasang di HP, buka **`ADB & Tools ▾` -> `Install Kitsune / Magisk (ADB)`**.

> **Tips Massal:** Gunakan tombol **`Identify`** untuk melacak posisi fisik HP di USB Hub, **`Stop Queue`** untuk menghentikan antrean pending dengan aman, **`Retry`** untuk mengulang HP yang gagal, dan **`Watch`** untuk auto-flash setiap HP baru yang dicolok.

### Tahap A3: Unroot / Kembali ke Stock Samsung
1. Di GUI `OneClickRoot.exe`, ubah dropdown AP menjadi **`AP: Bawaan (Stock)`**.
2. Pilih CSC:
   - **`CSC: HOME_CSC (Aman)`** untuk kembali ke stock tanpa hapus data.
   - **`CSC: Full CSC (Wipe)`** jika ingin factory reset bersih.
3. Centang HP target -> klik **`Flash`**. *(Mode Stock juga mendukung HP dengan BL `LOCKED`.)*

---

## 4. Bagian B — Alur Lengkap Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768)

### Tahap B1: Persiapan HP & Driver di `OneClickRoot.exe`
1. Nyalakan HP -> masuk **Setelan -> Tentang telepon** -> ketuk **Versi OS (HyperOS / MIUI)** sebanyak **7 kali** untuk mengaktifkan **Opsi pengembang**.
2. Masuk **Setelan -> Setelan tambahan -> Opsi pengembang** -> aktifkan **USB Debugging**.
3. Saat mencolok kabel USB ke PC, pilih mode USB **File Transfer (Transfer file)** dan setujui popup izin **USB Debugging**.
4. Di **`OneClickRoot.exe`**:
   - Klik **`ADB & Tools ▾` -> `Cek & Install Driver MTK / UsbDk (Redmi 12C)`**.
   - Pastikan **UsbDk**, **MTK USB Driver**, **fastboot.exe**, dan **mtkclient** semuanya **`[OK]`**.
   - Pastikan dropdown Magisk di **`Magisk: Auto (Brand)`** *(otomatis memilih `Magisk-v31.1.apk` untuk Redmi 12C)* — atau pilih APK lain secara manual.

> **Catatan:** Pada Redmi 12C (`earth`), **tidak perlu** mengaitkan akun Mi atau menunggu 7 hari Mi Unlock karena `OneClickRoot.exe` otomatis melakukan bypass unlock pada partisi `lk` via mode **BROM** (tanpa wipe data).

### Tahap B2A: Jalur Universal (HP Pertama / Build Baru — Belum UBL & Belum Ada Cache)
1. Colok HP menyala (ADB aktif) -> buka **`OneClickRoot.exe`** -> klik **`Scan`**.
2. Centang (`☑`) perangkat **`REDMI-12C-EARTH`** lalu klik **`Flash`**.
3. **Masuk Mode BROM (Bypass UBL & Backup Otomatis)**:
   - Saat log/status meminta masuk BROM: **cabut kabel USB** dan **matikan HP sepenuhnya** (jika masih di layar lain, tahan **Power 10–15 detik**).
   - **Tahan Vol Up + Vol Down** secara bersamaan, lalu **colok kabel USB** sampai proses dump & write selesai `100%`.
   - Aplikasi otomatis:
     - Dump `preloader`, `lk`, `boot`, dan `vbmeta` sesuai slot aktif (`_a` atau `_b`) ke `logs/backups/<serial>/backup/`.
     - Auto-patch fungsi unlock pada `lk` (`earth-sbc-bypass`) dan rebuild hash **`cert2`**.
     - Flash `lk` hasil patch ke HP via BROM.
4. **Verifikasi Fastboot (`unlocked: yes`)**:
   - Cabut kabel USB, tahan **Vol Down + Power** (10–15 detik) hingga muncul tulisan **FASTBOOT**.
   - Colok kembali kabel USB; aplikasi memverifikasi `unlocked: yes`.
5. **Patch `boot.img` dengan Magisk (Otomatis + 1x Klik di HP)**:
   - HP reboot ke Android normal -> aplikasi otomatis mengirim `boot_<slot>.img` ke `/sdcard/Download/` dan menginstall **`Magisk-v31.1.apk`** (atau APK pilihanmu).
   - Di layar HP: buka aplikasi **Magisk** -> ketuk **Install** -> **Select and Patch a File** -> pilih **`Download/boot_<slot>.img`** -> ketuk **Let's Go** -> tunggu hingga muncul **`All done!`**.
6. **Flash Root & Auto-Cache**:
   - Aplikasi otomatis menarik file `magisk_patched*.img` terbaru dari HP, me-reboot ke **Fastboot**, lalu mem-flash:
     - `vbmeta_<slot>` dengan `--disable-verity --disable-verification`
     - `boot_<slot>` dengan `magisk_patched*.img`
   - HP reboot otomatis ke Android dalam kondisi **ROOTED**.
   - Aplikasi otomatis menyimpan `preloader`, `lk_patched.img`, `vbmeta_disabled.img`, dan `boot_magisk.img` ke cache **`firmware/REDMI-12C-EARTH/<build_id>/`** agar HP berikutnya dengan build sama bisa memakai **Jalur Cepat**.

### Tahap B2B: Jalur Cepat (HP Berikutnya dengan Build Sama / Cache Sudah Ada)
Jika folder cache `firmware/REDMI-12C-EARTH/<build_id>/` sudah terisi:

- **Kondisi 1 — HP Masih `BL LOCKED`**:
  1. Colok HP -> klik **`Scan`** -> centang HP -> klik **`Flash`**.
  2. Saat diminta masuk **BROM**: matikan HP, tahan **Vol Up + Vol Down** sambil colok USB (app backup `lk` asli lalu flash `lk_patched.img`).
  3. Masuk **Fastboot** (**Vol Down + Power**) -> colok USB.
  4. Aplikasi otomatis flash `vbmeta` + `boot_magisk.img` -> **reboot -> selesai** *(tidak perlu patch Magisk manual di HP)*.
- **Kondisi 2 — HP Sudah `BL UNLOCKED`**:
  1. Colok HP menyala (ADB aktif) atau langsung di **Fastboot**.
  2. Klik **`Scan`** -> centang HP -> klik **`Flash`**.
  3. Aplikasi otomatis reboot ke Fastboot -> flash `vbmeta` + `boot_magisk.img` -> **reboot -> selesai otomatis** *(tanpa perlu masuk BROM)*.

### Tahap B3: Verifikasi Root & Pasca-Root Redmi 12C
1. Setelah HP menyala ke Android, buka aplikasi **Magisk** di HP.
2. Jika muncul popup **Additional Setup**, setujui dan biarkan HP restart sekali.
3. Matikan **Update Otomatis OTA** di Pengaturan HyperOS/MIUI agar partisi `boot` / `lk` tidak tertimpa update sistem.
4. *(Opsional)* Verifikasi via terminal:
   ```powershell
   adb shell "su -v"
   ```

### Tahap B4: Unroot / Rescue Redmi 12C (Kembali ke Stock)
1. Di GUI `OneClickRoot.exe`, ubah dropdown AP menjadi **`AP: Bawaan (Stock)`**.
2. Centang Redmi 12C -> klik **`Flash`**.
3. Aplikasi otomatis me-restore **`vbmeta_<slot>`** dan **`boot_<slot>`** asli dari `logs/backups/<serial>/backup/` (atau dari folder cache firmware).
4. Jika `stock_lk.img`, `preloader_earth.bin`, dan `mtkclient` tersedia, aplikasi juga akan meminta masuk **BROM** (`Vol Up + Vol Down` + colok USB) untuk mengembalikan **`lk_<slot>`** asli pabrik.

---

## 5. Troubleshooting Singkat

| Gejala / Masalah | Penyebab Umum | Solusi |
| :--- | :--- | :--- |
| **`Access is denied` pada COM port (Samsung)** | Odin3 / SmartSwitch / aplikasi flasher lain masih terbuka. | Klik **`ADB & Tools ▾` -> `Cek Bentrok Port`**, tutup aplikasi yang bentrok, lalu **Scan** ulang. |
| **Samsung otomatis di-skip saat Flash Root** | Status Bootloader masih **`LOCKED`** atau **BIT** firmware tidak cocok. | Ulangi **Tahap A1** (UBL Samsung), dan pastikan folder `firmware/SM-A045F/BIT_<X>/` sesuai BIT di tabel GUI. |
| **Redmi 12C gagal / tidak terdeteksi di BROM** | Driver `UsbDk` atau `MTK USB Driver` belum terpasang, atau HP belum benar-benar mati. | Cek lewat **`Cek & Install Driver MTK / UsbDk (Redmi 12C)`** (pastikan semua `[OK]`). Cabut USB, tahan **Power 10–15 detik** agar mati total, lalu tahan **Vol Up + Vol Down** sambil colok USB. |
| **Lokasi backup asli Redmi 12C?** | Perlu restore manual atau cek file dump. | Tersimpan di `logs/backups/<serial>/backup/` (`preloader_earth.bin`, `stock_lk.img`, `boot_<slot>.img`, `vbmeta_<slot>.img`). Jangan hapus atau ubah file di folder ini. |
| **Ingin memastikan slot `_a` atau `_b` (Redmi 12C)** | Partisi A/B seamless. | `OneClickRoot.exe` mendeteksi otomatis via ADB/Fastboot (`ro.boot.slot_suffix` / `current-slot`). |
| **Ingin ganti versi Magisk (v27.2 Kitsune vs v31.1)** | Perlu versi Magisk tertentu. | Pilih langsung di dropdown **`Magisk: ...`** pada GUI (semua file `*.apk` di `tools/` otomatis terbaca). |
