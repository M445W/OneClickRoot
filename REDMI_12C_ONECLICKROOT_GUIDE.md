# Redmi 12C / POCO C55 (`earth`, MT6768) — Root & Integration Blueprint for `M445W/OneClickRoot`

Dokumen ini dirancang sebagai:
1. **Panduan SOP Lengkap** dari awal sampai selesai untuk root Xiaomi Redmi 12C / POCO C55 (`earth`, MediaTek Helio G85 / MT6768) tanpa kehilangan data pengguna.
2. **Blueprint Implementasi Langsung** untuk proyek [`M445W/OneClickRoot`](https://github.com/M445W/OneClickRoot) (arsitektur `src/models.py`, `src/detector.py`, `src/firmware_manager.py`, `src/backends/`, `src/orchestrator.py`, dan `config.yaml`) agar AI/developer di repo tersebut bisa langsung membangun dukungan Redmi 12C.

---

## 1. Ringkasan Target Perangkat & Prasyarat

| Parameter | Nilai / Keterangan |
| :--- | :--- |
| **Codename** | `earth` (Xiaomi Redmi 12C / POCO C55) |
| **SoC / Platform** | MediaTek MT6768 / MT6769 (Helio G85, HW Code `0x707`) |
| **USB VID:PID** | BROM: `0E8D:0003` · Preloader VCOM: `0E8D:2000` · Fastboot: `18D1:D00D` · ADB: `2717:FF48` / `2717:FF40` |
| **Skema Partisi** | A/B Seamless (`lk_a`/`lk_b`, `boot_a`/`boot_b`, `vbmeta_a`/`vbmeta_b`) |
| **Contoh Firmware Teruji** | HyperOS Indonesia `1.0.10.0.UCVIDXM` (`ro.build.version.incremental = V816.0.10.0.UCVIDXM`, Preloader `20260331-142005`) |
| **Driver Windows Wajib** | MediaTek VCOM / USB Driver + **UsbDk 1.0.22 x64** (`UsbDk_1.0.22_x64.msi`) + Google Platform-Tools (`adb.exe`, `fastboot.exe`) |
| **Tools Utama** | `mtkclient` (`mtk.py` dengan Python venv), script verifikasi/rebuild header `cert2` (`sbc_craft.py`), `Magisk-v31.1.apk` |

### Cara Cek Versi Firmware & Slot Aktif
- **Via Pengaturan HP**: **Setelan -> Tentang Telepon -> Versi OS** (contoh: `1.0.10.0.UCVIDXM` = `V816.0.10.0.UCVIDXM`).
- **Via ADB**:
  ```powershell
  adb shell getprop ro.product.device
  # Output wajib: earth
  adb shell getprop ro.build.version.incremental
  # Contoh output: V816.0.10.0.UCVIDXM
  adb shell getprop ro.boot.slot_suffix
  # Contoh output: _a  (atau _b)
  ```
- **Via Fastboot**:
  ```powershell
  fastboot getvar product
  fastboot getvar current-slot
  fastboot getvar unlocked
  ```

---

## 2. Alur Kerja Lengkap (Step-by-Step SOP Manual)

> **PENTING**: Selalu sesuaikan suffix slot aktif (`_a` atau `_b`). Jika `current-slot: b`, ganti `lk_a`, `boot_a`, `vbmeta_a` menjadi `lk_b`, `boot_b`, `vbmeta_b`.

### Tahap A — Persiapan Driver & Environment
1. Install `UsbDk_1.0.22_x64.msi` dan pastikan `adb.exe` serta `fastboot.exe` tersedia di `tools/` atau `PATH`.
2. Siapkan `mtkclient` beserta virtual environment Python (`mtkclient\.venv\Scripts\python.exe`) dengan paket `capstone`, `pyusb`, `pyserial`, `pycryptodome`, `colorama`.

### Tahap B — Backup Partisi Asli via Mode Data/DA (`mtkclient`)
1. Matikan HP sepenuhnya (cabut kabel USB).
2. Jalankan perintah dump untuk membaca `boot`, `vbmeta`, `lk`, dan `preloader` (`--parttype boot1` untuk preloader):
   ```powershell
   cd d:\Project\Xiaomi-Root\dumps

   # 1. Dump preloader dari EMMC_BOOT1
   ..\mtkclient\.venv\Scripts\python.exe ..\mtkclient\mtk.py r preloader preloader_earth.bin --parttype boot1

   # 2. Dump lk_a, boot_a, vbmeta_a dari userarea
   ..\mtkclient\.venv\Scripts\python.exe ..\mtkclient\mtk.py r lk_a,boot_a,vbmeta_a stock_lk.img,boot_a.img,vbmeta_a.img --preloader preloader_earth.bin
   ```
3. Saat muncul `Waiting for PreLoader VCOM`, tahan **Vol+ dan Vol-** bersamaan lalu colok kabel USB hingga pembacaan `100.0%` selesai.
4. Simpan salinan cadangan murni ke folder `backup/` (`stock_lk.img`, `boot_a.img`, `vbmeta_a.img`, `preloader_earth.bin`) dan jangan pernah modifikasi salinan di `backup/`.

### Tahap C — Modifikasi State Unlock pada Image `lk` & Update Header `cert2`
Pada partisi `lk_a` (`stock_lk.img`), header sub-image `lk` berukuran `0x200` byte (magic `0x58881688`), sehingga alamat fungsi di dalam LK (`LK_VA_OFFSET`) berada pada offset file `0x200 + LK_VA_OFFSET`.

1. **Temukan fungsi pembaca state kunci (`get_lock_state`)** di dalam payload `lk`:
   - Pada firmware `V816.0.10.0.UCVIDXM`, fungsi ini berada di alamat LK `0x250BC` (offset file `0x252BC`).
   - Untuk mendukung semua versi firmware Redmi 12C secara otomatis (lintas region/build), cari pola byte unik prolog fungsi ARM Thumb-2 berikut di dalam payload `lk` (`data[0x200:]`):
     ```text
     Signature 24-byte (muncul tepat 1 kali di seluruh binary LK):
     70 b5 04 25 86 b0 06 46 0d eb 05 00 01 95 02 95 48 f0 72 fe 04 46 c0 b9
     ```
     *(Catatan: 4 byte `48 f0 72 fe` adalah instruksi `bl` relatif yang offsetnya bisa sedikit bergeser antar-build, sehingga gunakan pencocokan wildcard pada 4 byte `bl` tersebut: `70b5042586b006460deb050001950295` [16 byte awal sudah 100% unik]).*
2. **Ubah 8 byte pertama fungsi tersebut** agar langsung menulis nilai `3` (`LKS_UNLOCK`) ke pointer argumen `r0` dan mengembalikan kode sukses `0`:
   - Instruksi ARM Thumb-2 pengganti (8 byte):
     - `movs r1, #3` (`03 21`)
     - `str r1, [r0]` (`01 60`)
     - `movs r0, #0` (`00 20`)
     - `bx lr` (`70 47`)
   - Hex 8-byte: `0321016000207047` -> simpan sebagai `lk_a_patched.img`.
3. **Sinkronkan hash payload `lk` ke sub-image `cert2`** menggunakan `sbc_craft.py`:
   ```powershell
   python ..\earth-sbc-bypass\sbc_craft.py forge lk_a_patched.img lk_a_flash.img
   python ..\earth-sbc-bypass\sbc_craft.py verify lk_a_flash.img
   # Pastikan output menampilkan: match yes
   ```

### Tahap D — Tulis `lk_a_flash.img` & Verifikasi Fastboot
1. Pastikan kabel USB tercabut dan HP mati (tahan Power 10-15 detik jika sebelumnya masih di mode BROM).
2. Tulis `lk_a_flash.img` ke partisi `lk_a`:
   ```powershell
   ..\mtkclient\.venv\Scripts\python.exe ..\mtkclient\mtk.py w lk_a lk_a_flash.img --preloader preloader_earth.bin
   ```
   *(Tahan **Vol+ dan Vol-** sambil colok USB sampai `100.0%`).*
3. Cabut kabel USB, lalu tahan **Vol- + Power** selama 10-15 detik hingga muncul logo **FASTBOOT**.
4. Colok USB dan verifikasi status:
   ```powershell
   fastboot devices
   fastboot getvar unlocked
   # Output wajib: unlocked: yes
   ```

### Tahap E — Patch `boot_a.img` dengan Magisk & Flash via Fastboot
1. Nyalakan HP ke Android normal (`fastboot reboot`), aktifkan **USB Debugging** & mode **File Transfer**.
2. Kirim `boot_a.img` dan install `Magisk-v31.1.apk`:
   ```powershell
   adb push boot_a.img /sdcard/Download/boot_a.img
   adb install -r ..\installers\Magisk-v31.1.apk
   ```
3. Buka aplikasi **Magisk** di HP -> **Install** -> **Select and Patch a File** -> pilih `Download/boot_a.img` -> **Let's Go** -> tunggu `All done!`.
4. Tarik file hasil patch ke PC:
   ```powershell
   adb shell "ls -t /sdcard/Download/magisk_patched*.img | head -n 1"
   adb pull /sdcard/Download/magisk_patched-<kode>.img magisk_patched_boot.img
   ```
5. Masuk ke Fastboot dan flash `vbmeta_a` (dengan verity dinonaktifkan) serta `boot_a`:
   ```powershell
   adb reboot bootloader
   fastboot --disable-verity --disable-verification flash vbmeta_a vbmeta_a.img
   fastboot flash boot_a magisk_patched_boot.img
   fastboot reboot
   ```
6. Verifikasi root setelah HP menyala:
   ```powershell
   adb shell "su -v"
   # Output: 31.1:MAGISKSU
   ```
   Buka aplikasi **Magisk** (setujui **Additional Setup** bila diminta) dan matikan **Update Otomatis OTA** di pengaturan HyperOS.

### Tahap F — Prosedur Pemulihan / Unroot (Kembali ke Stock)
Jika ingin mengembalikan HP ke kondisi standar pabrik atau terjadi kegagalan boot:
```powershell
# Pulihkan boot_a dan vbmeta_a via Fastboot (atau mtk.py w)
fastboot flash vbmeta_a backup\vbmeta_a.img
fastboot flash boot_a backup\boot_a.img

# Pulihkan lk_a asli via mtkclient
..\mtkclient\.venv\Scripts\python.exe ..\mtkclient\mtk.py w lk_a backup\stock_lk.img --preloader backup\preloader_earth.bin
```

---

## 3. Modul Python Mandiri untuk Auto-Patch & Rebuild `lk` (`earth_lk_tool.py`)

Modul ini menggabungkan pencarian otomatis signature fungsi `get_lock_state` (lintas versi firmware Redmi 12C) dan pembaruan struktur sub-image `cert2` tanpa ketergantungan eksternal (hanya standard library Python 3):

```python
"""Auto-locator, patcher, and cert2 hash rebuilder for Redmi 12C (earth) lk image."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

MTK_IMG_MAGIC = 0x58881688
ALIGN = 16

# DER OIDs inside MTK cert2 sub-image
OID_PAYLOAD = bytes.fromhex("060760867693160201")  # 2.16.886.2454.2.1
OID_HEADER = bytes.fromhex("060760867693160204")   # 2.16.886.2454.2.4

# 16-byte unique Thumb-2 prologue of get_lock_state(uint32_t *state) across earth builds:
# push {r4, r5, r6, lr}; movs r5, #4; sub sp, #0x18; mov r6, r0;
# add.w r0, sp, r5; str r5, [sp, #4]; str r5, [sp, #8]
LOCK_FN_PROLOGUE = bytes.fromhex("70b5042586b006460deb050001950295")

# Thumb-2 replacement (8 bytes): movs r1, #3; str r1, [r0]; movs r0, #0; bx lr
UNLOCK_STUB_8B = bytes.fromhex("0321016000207047")


def _align16(n: int) -> int:
    return (n + 15) & ~15


def parse_subimages(data: bytes) -> list[tuple[str, int, int, int, int]]:
    """Parse 0x200-byte MTK partition headers -> [(name, hdr_off, pay_off, size, next_off)]."""
    out: list[tuple[str, int, int, int, int]] = []
    off = 0
    while off + 0x200 <= len(data):
        magic, size = struct.unpack_from("<II", data, off)
        if magic != MTK_IMG_MAGIC:
            break
        end = off + 0x200 + size
        if end > len(data):
            break
        name = data[off + 8 : off + 0x28].split(b"\0", 1)[0].decode("latin1")
        out.append((name, off, off + 0x200, size, _align16(end)))
        off = _align16(end)
    return out


def locate_lock_state_fn(lk_payload: bytes) -> int:
    """Locate unique get_lock_state offset inside LK payload (raises ValueError if ambiguous)."""
    first = lk_payload.find(LOCK_FN_PROLOGUE)
    if first < 0:
        # Check if already patched with UNLOCK_STUB_8B + remaining 8 bytes of prologue
        already = lk_payload.find(UNLOCK_STUB_8B + LOCK_FN_PROLOGUE[8:])
        if already >= 0:
            return already
        raise ValueError("Signature get_lock_state tidak ditemukan pada image LK ini.")
    second = lk_payload.find(LOCK_FN_PROLOGUE, first + 1)
    if second >= 0:
        raise ValueError(f"Signature get_lock_state ambigu (ditemukan di 0x{first:x} dan 0x{second:x}).")
    return first


def build_unlocked_lk(stock_lk_bytes: bytes) -> tuple[bytes, int]:
    """Patch get_lock_state in LK payload and update cert2 hash prefix.

    Returns:
        (flashable_lk_bytes, lk_function_offset)
    """
    subs = parse_subimages(stock_lk_bytes)
    if not subs or subs[0][0] != "lk":
        raise ValueError("File bukan image partisi LK MediaTek yang valid.")

    cert2_idx = next((i for i, s in enumerate(subs) if s[0] == "cert2"), None)
    if cert2_idx is None:
        raise ValueError("Sub-image cert2 tidak ditemukan di dalam partisi LK.")

    lk_name, lk_hoff, lk_poff, lk_size, _ = subs[0]
    lk_payload = bytearray(stock_lk_bytes[lk_poff : lk_poff + lk_size])

    fn_off = locate_lock_state_fn(lk_payload)
    lk_payload[fn_off : fn_off + 8] = UNLOCK_STUB_8B
    payload_sha256 = hashlib.sha256(lk_payload).digest()

    _, _, c2_poff, c2_size, _ = subs[cert2_idx]
    cert_payload = stock_lk_bytes[c2_poff : c2_poff + c2_size]

    prefix = OID_PAYLOAD + b"\x03\x21\x00" + payload_sha256
    if cert_payload.startswith(OID_PAYLOAD) and cert_payload[9:12] == b"\x03\x21\x00":
        cert_payload = cert_payload[:12] + payload_sha256 + cert_payload[44:]
    else:
        cert_payload = prefix + cert_payload

    overrides = {
        ("lk", 0): bytes(lk_payload),
        ("cert2", cert2_idx): cert_payload,
    }

    out = bytearray()
    for idx, (name, hoff, poff, size, _) in enumerate(subs):
        body = overrides.get((name, idx), stock_lk_bytes[poff : poff + size])
        header = bytearray(stock_lk_bytes[hoff : hoff + 0x200])
        struct.pack_into("<I", header, 4, len(body))
        out += header + body
        out += b"\0" * (_align16(len(out)) - len(out))

    return bytes(out), fn_off


def build_disabled_vbmeta(stock_vbmeta_bytes: bytes) -> bytes:
    """Set AVB flags (offset 120, uint32 BE) to 0x03 (DISABLE_VERITY | DISABLE_VERIFICATION)."""
    if len(stock_vbmeta_bytes) < 256 or stock_vbmeta_bytes[:4] != b"AVB0":
        raise ValueError("File bukan image AVB vbmeta yang valid (magic AVB0 tidak cocok).")
    buf = bytearray(stock_vbmeta_bytes)
    struct.pack_into(">I", buf, 120, 3)
    return bytes(buf)
```

---

## 4. Blueprint Integrasi ke Repo `M445W/OneClickRoot`

Saat ini `OneClickRoot` dirancang untuk Samsung (`SM-A045F` / `SM-A045M`) dengan arsitektur modular yang sudah sangat rapi (`HybridDetector` -> `FirmwareManager` -> `FlashBackend` -> `MassFlashOrchestrator` -> `GUI`). Berikut panduan spesifik bagi agent/developer di repo `OneClickRoot` untuk menambahkan dukungan **Xiaomi Redmi 12C (`earth`)**:

### 4.1. Struktur Folder Firmware & Tools Baru
Tambahkan struktur berikut agar sejalan dengan `firmware/SM-A045F/BIT_<X>/`:
```text
OneClickRoot/
├── firmware/
│   ├── SM-A045F/
│   │   └── BIT_1..BIT_4/
│   └── REDMI-12C-EARTH/                 # <-- Baru: folder profil Xiaomi Redmi 12C
│       └── V816.0.10.0.UCVIDXM/         # <-- Keyed by ro.build.version.incremental
│           ├── preloader_earth.bin      # Preloader cocok untuk DA init
│           ├── lk_patched.img           # lk_a_flash.img siap tulis
│           ├── boot_magisk.img          # boot_a yang sudah di-patch Magisk v31.1
│           ├── vbmeta_disabled.img      # vbmeta dengan flag 0x03 (verity off)
│           └── stock/                   # Untuk mode "AP: Bawaan (Stock)" / Unroot
│               ├── stock_lk.img
│               ├── boot.img
│               └── vbmeta.img
├── tools/
│   ├── adb.exe
│   ├── fastboot.exe                     # <-- Tambahkan fastboot.exe
│   ├── Magisk-v31.1.apk                 # <-- Untuk auto-install APK & on-device patch fallback
│   └── mtkclient/                       # <-- Bundled mtkclient + .venv (atau standalone runner)
└── src/
    ├── earth_lk_tool.py                 # <-- Modul auto-patch LK & vbmeta di Bagian 3
    └── backends/
        └── mtk_earth_cli.py             # <-- Backend baru turunan FlashBackend
```

### 4.2. Perluasan `src/models.py`
1. Tambahkan enum `DeviceBrand` (`SAMSUNG`, `XIAOMI_MTK`) dan mode baru pada `DeviceMode`:
   - `FASTBOOT_MODE = "FASTBOOT_MODE"`
   - `MTK_BROM_PRELOADER = "MTK_BROM_PRELOADER"`
2. Tambahkan field opsional pada `DeviceInfo`:
   - `brand: str = "SAMSUNG"`
   - `codename: str = ""` (contoh: `"earth"`)
   - `os_incremental: str = ""` (contoh: `"V816.0.10.0.UCVIDXM"`, menggantikan peran `BIT_X` untuk pencocokan paket firmware Xiaomi)
   - `active_slot: str = "a"` (`"a"` atau `"b"`)

### 4.3. Perluasan `src/detector.py` (`HybridDetector`)
Tambahkan 3 jalur deteksi pendamping Samsung:
1. **ADB (`_scan_adb`)**:
   - Baca `ro.product.manufacturer`, `ro.product.device`, `ro.build.version.incremental`, `ro.boot.slot_suffix`, dan `ro.boot.vbmeta.device_state`.
   - Jika `ro.product.device == "earth"`, set `model = "REDMI-12C-EARTH"`, `codename = "earth"`, `os_incremental = <nilai incremental>`, `active_slot = slot_suffix.lstrip("_") or "a"`.
2. **Fastboot (`_scan_fastboot`)**:
   - Jalankan `fastboot devices`, lalu untuk tiap serial jalankan `fastboot getvar product`, `fastboot getvar unlocked`, `fastboot getvar current-slot`.
   - Jika `product == "earth"`, set `mode = DeviceMode.FASTBOOT_MODE` dan `bootloader_status = UNLOCKED` bila `unlocked == "yes"`.
3. **MediaTek BROM / Preloader USB (`_scan_serial_ports`)**:
   - Deteksi USB VID `0x0E8D` dengan PID `0x0003` (BROM) atau `0x2000` (Preloader VCOM) melalui `serial.tools.list_ports.comports()`.
   - Tampilkan di tabel GUI sebagai `MTK_BROM_PRELOADER (COMx)`.

### 4.4. Dua Mode Operasi di Backend Baru `src/backends/mtk_earth_cli.py`
Buat class `MtkEarthBackend(FlashBackend)` yang mendukung dua skenario:

1. **Mode Cepat (Cached Firmware Match — Tanpa perlu patch manual di HP)**:
   - Jika `firmware/REDMI-12C-EARTH/<os_incremental>/` sudah memiliki `lk_patched.img`, `boot_magisk.img`, dan `vbmeta_disabled.img`:
     - **Bila HP masih `LOCKED`**: minta user masuk BROM (tahan `Vol+ & Vol-` sambil colok USB), backup `lk_{slot}` asli ke `logs/backups/<serial>/stock_lk.img`, lalu flash `lk_patched.img` via `mtk.py w lk_{slot}`.
     - **Bila HP sudah `UNLOCKED` (di Fastboot atau reboot dari ADB `adb reboot bootloader`)**: langsung jalankan:
       ```powershell
       fastboot --disable-verity --disable-verification flash vbmeta_{slot} vbmeta.img
       fastboot flash boot_{slot} boot_magisk.img
       fastboot reboot
       ```
       *(Selesai dalam ~5 detik, mirip fitur **Quick Mode `boot + vbmeta`** di OneClickRoot!)*

2. **Mode Universal Auto-Dump & Auto-Patch (Untuk versi firmware `earth` baru yang belum ada di folder `firmware/`)**:
   - **Step 1 (BROM Dump & Auto-Unlock LK)**:
     - Jalankan `mtk.py r preloader` (`--parttype boot1`) dan `mtk.py r lk_{slot},boot_{slot},vbmeta_{slot}` ke folder `logs/backups/<serial>/`.
     - Panggil `earth_lk_tool.build_unlocked_lk(stock_lk_bytes)` untuk memodifikasi `get_lock_state` dan membangun ulang `cert2` secara otomatis di memori.
     - Tulis hasilnya kembali dengan `mtk.py w lk_{slot},vbmeta_{slot}` (sekalian menulis `build_disabled_vbmeta` agar satu kali koneksi BROM langsung membereskan `lk` dan `vbmeta`!).
   - **Step 2 (Auto-Magisk Boot Patch via ADB)**:
     - Setelah HP menyala ke Android, otomatis `adb install -r tools/Magisk-v31.1.apk` dan `adb push boot_{slot}.img /sdcard/Download/boot_to_patch.img`.
     - Tampilkan dialog instruksi 1-klik di GUI (*"Ketuk Install -> Select and Patch `boot_to_patch.img` di layar HP"*), sambil backend mem-polling `adb shell ls /sdcard/Download/magisk_patched*.img` setiap 2 detik.
     - Begitu file muncul, otomatis `adb pull`, simpan juga ke cache `firmware/REDMI-12C-EARTH/<os_incremental>/boot_magisk.img` (agar HP Redmi 12C berikutnya dengan versi OS sama langsung memakai **Mode Cepat** tanpa perlu klik Magisk lagi!), lalu `adb reboot bootloader` -> `fastboot flash boot_{slot}` -> `fastboot reboot`.

### 4.5. Penyesuaian `config.yaml`
Tambahkan bagian konfigurasi untuk profil MediaTek/Xiaomi tanpa merusak konfigurasi Samsung yang sudah ada:
```yaml
allowed_models:
  - "SM-A045F"
  - "SM-A045M"
  - "REDMI-12C-EARTH"

binaries:
  adb: ""
  fastboot: ""
  mtk_python: "tools/mtkclient/.venv/Scripts/python.exe"
  mtk_script: "tools/mtkclient/mtk.py"
  magisk_apk: "tools/Magisk-v31.1.apk"
```

### 4.6. Catatan Konkurensi USB Hub (Mass-Flashing)
- Untuk **tahap Fastboot & ADB**, `fastboot -s <serial>` dan `adb -s <serial>` aman dijalankan paralel (`max_workers: 4+`) di USB Hub sebagaimana Samsung.
- Untuk **tahap BROM (`mtkclient`)**, `UsbDk` membuka perangkat berdasarkan VID:PID `0E8D:0003` tanpa nomor seri unik sebelum handshake selesai; gunakan mutex global (`threading.Lock()`) khusus fase BROM sehingga pencolokan BROM diproses satu per satu, lalu setelah masuk Fastboot/ADB langsung lanjut paralel di worker pool.
