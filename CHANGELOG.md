# Changelog — OneClickRoot

Semua perubahan utama pada aplikasi **OneClickRoot (Samsung Galaxy A04 Mass-Root + Auto-BIT + HOME_CSC)** didokumentasikan di file ini.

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
