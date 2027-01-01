**🇮🇩 Bahasa Indonesia** | [🇺🇸 English](CHANGELOG.en.md)

# Changelog — OneClickRoot

Semua perubahan utama pada aplikasi **OneClickRoot (Samsung Galaxy A04 & Xiaomi Redmi 12C Multi-Brand Mass-Root)** didokumentasikan di file ini.

## [1.8.1] - 2027-01-02
### Added
- **Download & Install Driver Otomatis (MTK / UsbDk)**: Jika installer `UsbDk_1.0.22_x64.msi` atau `MTK_USB_All_v1.0.8.exe` belum ada di folder `tools/`, dialog preflight Redmi 12C kini menampilkan tombol `Download & Install` yang mengunduh langsung dari GitHub Release `drivers-v1` ke `tools/` lalu menjalankan installer (dengan fallback buka browser jika gagal).
- **Cek & Install Driver Samsung USB**: Tambah `check_samsung_environment()` di `src/detector.py`, deteksi installer lokal Samsung di `src/config.py`, serta menu `Cek & Install Driver Samsung USB` di `ADB & Tools ▾` dengan tombol install lokal atau tautan download resmi Samsung (`developer.samsung.com/android-usb-driver`).
- **Abaikan Installer Driver Besar & Dump Lokal di Git (`.gitignore`)**: Kecualikan `tools/MTK_USB_All_*.exe`, `tools/UsbDk_*.msi`, installer Samsung USB, dan `dumps/` dari repositori Git agar ukuran repo tetap ringan dan aman.

### Fixed
- **Redmi 12C Unroot Stuck di 80% (`Menunggu BROM`)**: Hapus tahap tunggu BROM otomatis untuk restore `lk_a` setelah flash `vbmeta` & `boot` stock di mode Fastboot (`src/backends/mtk_earth_cli.py`). Proses unroot kini langsung menjalankan `fastboot reboot` ke Android stock tanpa macet di 80% dan perbarui keterangan panduan di `src/root_guides.py`.

### Changed
- **Build Ulang Binary**: Rebuild `OneClickRoot.exe` v1.8.1 dengan seluruh perbaikan unroot dan manajemen driver Samsung & MTK/UsbDk.

## [1.8.0] - 2027-01-02
### Added
- **Dukungan Multi-Brand: Xiaomi Redmi 12C / POCO C55 (`earth`, MT6768)**: Bypass UBL otomatis via MTK BROM (`src/earth_lk_tool.py`, `src/backends/mtk_earth_cli.py`, patch `lk` + rebuild hash `cert2` tanpa tunggu Mi Unlock 7 hari & tanpa wipe data), deteksi otomatis slot A/B (`_a`/`_b`) via ADB/Fastboot, jalur Universal auto-dump/patch + auto-cache (`firmware/REDMI-12C-EARTH/<build_id>/`) untuk Jalur Cepat, serta Unroot/Stock restore dari `logs/backups/<serial>/backup/`.
- **Pemisahan Menu Sidebar Samsung & Redmi 12C**: Menu terpisah `Samsung Root` dan `Redmi 12C Root` dengan kontrol opsi, kolom tabel, header Firmware Repo, serta menu `Reboot ▾` / `ADB & Tools ▾` khusus per brand.
- **Halaman Panduan Root In-App (`Panduan Root`)**: Tambah menu panduan lengkap awal sampai akhir per tipe HP (`src/root_guides.py` + `src/gui.py`) dengan ringkasan cepat, peringatan penting, 5 tahap langkah demi langkah, tombol cek driver/bentrok port, dan troubleshooting cepat.
- **Brand-Aware Magisk APK & Driver Preflight MTK/UsbDk**: Dropdown `Magisk: Auto (Brand)` (`27.2-kitsune-4-magisk.apk` untuk Samsung, `Magisk-v31.1.apk` untuk Redmi 12C, atau pilih manual `tools/*.apk`) + dialog `Cek & Install Driver MTK / UsbDk (Redmi 12C)`.
- **Packaging Linux & CLI (`src/cli.py`, `.deb`)**: Refactor entrypoint CLI ke `src/cli.py`, tambah `pyproject.toml`, skrip build Debian (`packaging/linux/build_deb.sh`), dan workflow CI `.github/workflows/linux-package.yml`.

### Changed
- **Dokumentasi & Build**: Perbarui `README.md`, `README.en.md`, `CHANGELOG.md`, `CHANGELOG.en.md`, serta `OneClickRoot.exe` agar selaras dengan fitur Multi-Brand dan panduan in-app.

## [1.7.0] - 2026-12-17
### Changed
- **Tema "Soft Slate" Mid-Tone (Tidak Gelap, Tidak Silau)**: Ganti seluruh palet gelap menjadi abu-biru lembut (`#e9eef5` latar, `#f8fafc` kartu, teks `#1e293b`) dengan rasio kontras teks WCAG AA (≥ 4.5:1), warna status/aksen diperdalam (`#2563eb`, `#047857`, `#b45309`, `#b91c1c`) agar terbaca di latar terang, serta caption & border jendela Windows 11 ikut terang.
- **Layout Sidebar Modern**: Navigasi pindah ke *sidebar* vertikal (brand + `Devices & Flash` / `Firmware Repo` / `Activity Logs`, item aktif berupa kartu putih + aksen biru), top bar berisi judul halaman dinamis + status capsule, KPI card berikon pastel, tombol aksi berwarna solid berteks putih.
- **Tabel Lebih Rapi**: Perlebar kolom `Port`, `Mode`, `BL Unlock`, `Root`, `Status`, `Keterangan` agar teks tidak terpotong, serta ratakan header kolom sesuai rata isi kolom.

## [1.6.1] - 2026-12-17
### Fixed
- **Watch Mode Thread Leak & Race Condition**: Bersihkan `ThreadPoolExecutor` (`shutdown(wait=False)`) saat Watch Mode dihentikan atau tunggu hingga job aktif selesai, serta pindahkan mutasi `selected_ids` dari background thread `_watch_loop` ke UI queue di thread utama.
- **Guard Install Custom APK**: Blokir aksi `Install Custom APK...` pada menu klik-kanan saat proses scan atau flashing sedang berjalan.
- **Pesan Error Custom AP tanpa HOME_CSC**: Tampilkan instruksi yang jelas saat memilih `Custom AP` tanpa `HOME_CSC` (pilih `Custom File...` di CSC atau aktifkan `Quick Root`) dan hapus pengecekan BIT ganda pada jalur fallback Custom AP.

### Added
- **Unit Tests Core (`tests/test_core.py`)**: Tambah 7 unit test otomatis untuk validasi mode `Root`/`Stock`/`CSC Wipe`/`Custom AP`, proteksi Anti-Rollback BIT, dan pembatalan antrean `stop_pending`.

## [1.6.0] - 2026-12-17
### Added
- **Custom & Stock AP + CSC Selection (Root & Non-Root)**: Tambah dropdown `AP` (`Patched (Root)`, `Bawaan (Stock)`, `Custom File...`) dan `CSC` (`HOME_CSC (Aman)`, `Full CSC (Wipe)`, `Custom File...`) dengan validasi Anti-Rollback BIT otomatis serta dukungan flash Stock Non-Root pada HP berstatus `BL LOCKED`.
- **Seleksi Per-Device (`☑/☐`) & Menu Klik-Kanan**: Tambah kolom centang per-baris (klik header untuk pilih/hapus semua, `Space` untuk toggle) dan menu konteks klik-kanan (`Flash`, `Identify`, `Reboot`, `Install Kitsune/Custom APK`, `Connect WiFi`, `Salin Serial/Detail`).
- **Retry Failed & Stop Queue**: Tambah tombol `Retry Failed` untuk mengulang hanya HP berstatus `FAILED`/`CANCELLED` tanpa mereset baris `DONE`, serta `Stop Queue` untuk membatalkan antrean pending secara aman tanpa memutus penulisan partisi aktif.
- **Identify Physical Device (USB Hub)**: Tambah fitur `Identify` untuk menyalakan layar, getar, menampilkan notifikasi `Port/SN/BIT`, membuka layar *About Phone* via ADB, serta mendeteksi lokasi port fisik USB Hub pada mode Download/Modem.
- **Mass Reboot & ADB Quick Tools**: Tambah menu `Reboot ▾` (`Download Mode`, `Recovery Mode`, `Normal System / Exit Download Mode` via protokol LOKE) dan `ADB & Tools ▾` (`Install Kitsune`, `Install Custom APK`, `Connect WiFi`, `Cek Bentrok Odin3/SmartSwitch`).

### Changed
- **Auto-Install Kitsune Default OFF**: Ubah status awal switch `Auto Kitsune` saat aplikasi dibuka menjadi `OFF`.

## [1.5.0] - 2026-12-17
### Changed
- **Frosted Glassmorphism Desktop UI**: Desain ulang antarmuka `OneClickRoot.exe` dengan panel kaca *frosted* bersudut membulat (renderer RGBA anti-aliased tanpa dependensi tambahan + *specular top highlight*) serta integrasi *Windows 11 DWM rounded corners & dark caption*.
- **Komponen Modern & Ikon Vektor (`Segoe Fluent Icons`)**: Ganti tab `Notebook`, checkbox, combobox, dan spinbox kaku dengan *Segmented Glass Pill Navigation*, 4 *Floating Glass KPI Cards*, *Glass Pill Buttons*, *Glass Capsule Switch*, *Glass Dropdown*, *Glass Stepper* (`1–20` workers), *Rounded Capsule Progress Bar*, serta ikon vektor native Windows (`Segoe Fluent Icons` / `Segoe MDL2 Assets`).
- **Responsif High-DPI (100%–250%+ / 4K)**: Ukuran jendela, tinggi baris tabel, dan lebar seluruh tombol/kontrol kini dihitung dinamis dari `dpi_scale` dan metrik piksel font sehingga bebas teks terpotong di layar laptop resolusi tinggi.

## [1.4.0] - 2026-12-17
### Added
- **Connect WiFi Massal (ADB)**: Tombol `Connect WiFi (ADB)` dengan popup input `SSID`, `Password` (aman karakter khusus seperti `!`, `@`, `$`), dan pilihan keamanan `auto` (`wpa2`/`wpa3`), `wpa2`, `wpa3`, atau `open` yang dikirim paralel ke semua HP ADB.
- **Universal Magisk / Kitsune APK Resolver**: Pindahkan `27.2-kitsune-4-magisk.apk` ke folder `tools/` dan dukung deteksi otomatis file `*kitsune*.apk` / `*magisk*.apk` / `*.apk` di `tools/`.
- **Firmware Placeholder & Dokumentasi**: Tambahkan `.gitkeep` pada folder `firmware/` (`BIT_1..4`) agar struktur folder ikut tersimpan di Git tanpa file biner firmware, serta pembaruan `README.md`.

### Changed
- **Maksimal Workers GUI**: Naikkan batas `Workers` pada GUI dari `16` menjadi `20`.

## [1.3.0] - 2026-12-16
### Added
- **Deteksi Status Root**: Cek otomatis `ROOTED` / `BELUM ROOT` pada device ADB (`su`, `magisk -v`, `uid=0`).
- **Deteksi & Auto-Install Kitsune / Magisk**: Cek paket `io.github.huskydg.magisk` & `com.topjohnwu.magisk`, serta tombol `Install Kitsune (ADB)` dan opsi `Auto-Install Kitsune` saat scan.

## [1.2.0] - 2026-12-16
### Fixed
- **Perbaikan Flash Download Mode (`loke_serial`)**:
  - Retry otomatis saat membuka COM port (`PermissionError` / lock sementara driver Windows Modem PnP) dan deteksi bentrokan aplikasi flasher lain (seperti Odin3).
  - Sinkronisasi protokol Odin/LOKE v2/v3/v4 (`BeginSession 0x7FFFFFFF`, `SendFilePartSize 1 MiB`, `SetTotalBytes`, deduplikasi partisi seperti `vbmeta.img` AP menimpa BL, serta `ResetFlashCount`).
  - Streaming dekompresi `.img.lz4` menggunakan `tools/lz4.exe` agar hemat RAM untuk `super.img.lz4`.
- **Opsi Quick Root**: Centang `Quick Root (boot+vbmeta)` untuk flash cepat hanya `boot.img` + `vbmeta.img`.

## [1.1.0] - 2026-12-16
### Added
- **Windows Desktop GUI (`OneClickRoot.exe`)**: Aplikasi standalone berbasis `tkinter` (tanpa terminal) dengan tabel device real-time, tab Firmware Repository, Activity Logs, Watch USB Hub mode, dan Simulasi Dry-Run.
- **Auto-Reboot Normal -> Download Mode**: HP yang menyala normal (`ADB` / `Modem AT`) otomatis di-reboot ke Download Mode saat klik `Flash All Ready`.
- **Deteksi Serial Number, BIT & Bootloader Unlock Status**: Membaca Serial Number, BIT (`BIT_1..4`, dst.), dan status bootloader `UNLOCKED` / `LOCKED` / `UNKNOWN`.
