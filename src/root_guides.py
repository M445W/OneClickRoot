"""Structured end-to-end rooting guides for each supported phone model."""

from __future__ import annotations

from dataclasses import dataclass

from .models import DeviceBrand


@dataclass(frozen=True)
class GuideSpec:
    label: str
    value: str


@dataclass(frozen=True)
class GuideStep:
    lead: str
    detail: str


@dataclass(frozen=True)
class GuidePhase:
    number: str
    title: str
    badge: str
    badge_color: str
    steps: tuple[GuideStep, ...]
    note: str = ""


@dataclass(frozen=True)
class GuideTroubleshoot:
    problem: str
    solution: str


@dataclass(frozen=True)
class PhoneRootGuide:
    brand: DeviceBrand
    key: str
    tab_label: str
    title: str
    subtitle: str
    warning: str
    specs: tuple[GuideSpec, ...]
    phases: tuple[GuidePhase, ...]
    troubleshooting: tuple[GuideTroubleshoot, ...]


SAMSUNG_GUIDE = PhoneRootGuide(
    brand=DeviceBrand.SAMSUNG,
    key="samsung",
    tab_label="Samsung Galaxy A04",
    title="Panduan Root — Samsung Galaxy A04",
    subtitle="SM-A045F / SM-A045M  •  Auto-BIT & HOME_CSC Safe Flasher",
    warning=(
        "PERINGATAN: Unlock Bootloader Samsung (Tahap 2) memicu Factory Reset "
        "(hapus semua data). Backup data penting dulu. Setelah UBL, flashing "
        "dengan HOME_CSC aman tanpa hapus data."
    ),
    specs=(
        GuideSpec("Target", "SM-A045F / SM-A045M"),
        GuideSpec("Mode Flash", "Download Mode (Odin/LOKE)"),
        GuideSpec("UBL", "Manual di HP (Sekali, Wipe Data)"),
        GuideSpec("Driver Wajib", "Samsung USB Driver"),
        GuideSpec("Magisk Default", "27.2-kitsune-4-magisk.apk"),
        GuideSpec("Mode Aman", "HOME_CSC + Auto-BIT Guard"),
    ),
    phases=(
        GuidePhase(
            number="1",
            title="Persiapan PC & Firmware",
            badge="WAJIB",
            badge_color="#2563eb",
            steps=(
                GuideStep(
                    "Install Driver:",
                    "Install Samsung USB Driver for Mobile Phones di Windows.",
                ),
                GuideStep(
                    "Cegah Bentrok Port:",
                    "Tutup Odin3 / SmartSwitch agar COM port tidak bentrok (cek lewat tombol Cek Bentrok Port).",
                ),
                GuideStep(
                    "Siapkan Firmware:",
                    "Isi folder firmware/SM-A045F/BIT_<X>/ dengan BL_*.tar.md5, magisk_patched_*.tar (AP), CP_*.tar.md5, dan HOME_CSC_*.tar.md5.",
                ),
            ),
        ),
        GuidePhase(
            number="2",
            title="Unlock Bootloader di HP",
            badge="SEKALI SAJA • WIPE",
            badge_color="#b45309",
            steps=(
                GuideStep(
                    "Aktifkan Mode Pengembang:",
                    "Buka Pengaturan → Tentang ponsel → Informasi perangkat lunak → ketuk Nomor versi 7x.",
                ),
                GuideStep(
                    "OEM Unlock & USB Debugging:",
                    "Masuk Pilihan pengembang → aktifkan Buka kunci OEM (OEM Unlocking) dan Debugging USB. (Jika OEM Unlock belum muncul, sambung WiFi sebentar.)",
                ),
                GuideStep(
                    "Masuk Download Mode:",
                    "Matikan HP (Power Off), tahan Vol Up + Vol Down bersamaan lalu colok USB ke PC sampai layar biru Warning.",
                ),
                GuideStep(
                    "Konfirmasi Unlock:",
                    "Tahan Vol Up beberapa detik untuk masuk Device Unlock Mode, lalu tekan Vol Up untuk Yes (Unlock Bootloader) → HP factory reset & restart.",
                ),
                GuideStep(
                    "Aktivasi Ulang:",
                    "Setelah masuk homescreen, sambung WiFi sebentar (agar status KG/OEM terbaca normal), lalu aktifkan ulang USB Debugging.",
                ),
            ),
        ),
        GuidePhase(
            number="3",
            title="Root Otomatis via OneClickRoot",
            badge="OTOMATIS / MASSAL",
            badge_color="#047857",
            steps=(
                GuideStep(
                    "Pilih Menu & Colok HP:",
                    "Pilih menu Samsung Root di sidebar, lalu colok 1 atau banyak HP (kondisi nyala + USB Debugging atau sudah di Download Mode).",
                ),
                GuideStep(
                    "Scan & Cek Status:",
                    "Klik Scan → pastikan kolom BL Unlock berstatus UNLOCKED (HP LOCKED otomatis di-skip) dan BIT sesuai folder firmware.",
                ),
                GuideStep(
                    "Atur Opsi Flash:",
                    "Pastikan opsi: AP: Patched (Root), CSC: HOME_CSC (Aman), Magisk: Auto (Brand). (Opsional: centang Quick (boot+vbmeta) untuk flash cepat ~10 detik.)",
                ),
                GuideStep(
                    "Mulai Flashing:",
                    "Centang (☑) HP target → klik Flash Ready. App otomatis reboot ke Download Mode, cocokkan BIT, flash paralel, dan auto-reboot.",
                ),
            ),
        ),
        GuidePhase(
            number="4",
            title="Verifikasi & Pasca-Root",
            badge="VERIFIKASI",
            badge_color="#7c3aed",
            steps=(
                GuideStep(
                    "Pasang Aplikasi Magisk:",
                    "Setelah HP menyala, jika Kitsune/Magisk belum terpasang → klik ADB & Tools ▾ → Install Kitsune / Magisk (ADB).",
                ),
                GuideStep(
                    "Cek Root:",
                    "Buka aplikasi Kitsune / Magisk di HP dan setujui setup tambahan bila diminta.",
                ),
                GuideStep(
                    "Tips Massal:",
                    "Gunakan Identify untuk melacak posisi HP di USB Hub, Retry Failed untuk ulang yang gagal, dan Watch untuk auto-flash HP baru.",
                ),
            ),
        ),
        GuidePhase(
            number="5",
            title="Unroot / Kembali ke Stock",
            badge="OPSIONAL",
            badge_color="#475569",
            steps=(
                GuideStep(
                    "Pilih Mode Stock:",
                    "Ubah dropdown ke AP: Bawaan (Stock) dan pilih CSC: HOME_CSC (Aman) (tanpa hapus data) atau CSC: Full CSC (Wipe) (reset pabrik).",
                ),
                GuideStep(
                    "Flash Stock:",
                    "Centang HP target → klik Flash Ready. (Mode Stock juga bisa dijalankan pada HP dengan BL LOCKED.)",
                ),
            ),
        ),
    ),
    troubleshooting=(
        GuideTroubleshoot(
            problem="Access is denied pada COM port",
            solution="Tutup Odin3/SmartSwitch (cek via Cek Bentrok Port), lalu Scan ulang.",
        ),
        GuideTroubleshoot(
            problem="HP otomatis di-skip saat Flash Root",
            solution="Bootloader masih LOCKED atau folder BIT_<X> belum cocok dengan BIT HP.",
        ),
        GuideTroubleshoot(
            problem="Opsi OEM Unlocking tidak muncul",
            solution="Sambungkan HP ke WiFi/internet, pastikan tanggal & waktu otomatis, lalu cek ulang.",
        ),
    ),
)

REDMI_12C_GUIDE = PhoneRootGuide(
    brand=DeviceBrand.XIAOMI_MTK,
    key="redmi",
    tab_label="Redmi 12C (earth)",
    title="Panduan Root — Redmi 12C (earth)",
    subtitle="Xiaomi Redmi 12C / POCO C55  •  MTK BROM Bypass UBL & Fastboot Root",
    warning=(
        "INFO PENTING: Bypass UBL Redmi 12C dilakukan otomatis lewat BROM "
        "(tanpa tunggu Mi Unlock 7 hari & TANPA wipe data). Slot A/B (_a/_b) "
        "terdeteksi otomatis. Matikan Update OTA setelah root!"
    ),
    specs=(
        GuideSpec("Target", "Redmi 12C / POCO C55 (earth)"),
        GuideSpec("SoC & Partisi", "MT6768 • A/B Auto-Detect (_a/_b)"),
        GuideSpec("UBL", "Bypass BROM (Tanpa Wipe & 7 Hari)"),
        GuideSpec("Mode Flash", "BROM (lk) + Fastboot (vbmeta/boot)"),
        GuideSpec("Driver Wajib", "UsbDk + MTK USB + fastboot + mtkclient"),
        GuideSpec("Magisk Default", "Magisk-v31.1.apk"),
    ),
    phases=(
        GuidePhase(
            number="1",
            title="Persiapan PC, Driver & HP",
            badge="WAJIB",
            badge_color="#2563eb",
            steps=(
                GuideStep(
                    "Cek Driver PC:",
                    "Klik Cek Driver MTK/UsbDk → pastikan 4 item berstatus [OK] (UsbDk, MTK USB Driver, fastboot.exe, mtkclient). Jika belum, klik Install di dialog.",
                ),
                GuideStep(
                    "Aktifkan Opsi Pengembang:",
                    "Di HP: Setelan → Tentang telepon → ketuk Versi OS (HyperOS/MIUI) 7x.",
                ),
                GuideStep(
                    "USB Debugging & File Transfer:",
                    "Masuk Setelan → Setelan tambahan → Opsi pengembang → aktifkan USB Debugging. Saat colok USB, pilih File Transfer dan izinkan popup debugging.",
                ),
            ),
        ),
        GuidePhase(
            number="2",
            title="Scan & Mulai Proses Root",
            badge="AUTO SLOT A/B",
            badge_color="#047857",
            steps=(
                GuideStep(
                    "Pilih Menu & Opsi:",
                    "Pilih menu Redmi 12C Root di sidebar, pastikan opsi Mode: Root (Magisk) dan Magisk: Auto (Brand) (Magisk-v31.1.apk).",
                ),
                GuideStep(
                    "Scan & Jalankan:",
                    "Colok HP dalam kondisi menyala (ADB aktif) → klik Scan → centang (☑) perangkat REDMI-12C-EARTH → klik Flash Ready.",
                ),
                GuideStep(
                    "Deteksi Otomatis:",
                    "Aplikasi otomatis mendeteksi slot aktif (_a atau _b) dan memeriksa apakah cache build OS sudah tersedia.",
                ),
            ),
        ),
        GuidePhase(
            number="3",
            title="Bypass UBL via BROM & Fastboot",
            badge="JIKA BL LOCKED",
            badge_color="#b45309",
            steps=(
                GuideStep(
                    "Matikan HP Total:",
                    "Saat log meminta masuk BROM: cabut kabel USB, matikan HP sepenuhnya (tahan Power 10–15 detik bila perlu).",
                ),
                GuideStep(
                    "Masuk Mode BROM:",
                    "Tahan Vol Up + Vol Down bersamaan lalu colok kabel USB hingga proses dump & write 100% (app otomatis backup preloader/lk/boot/vbmeta asli ke logs/backups/<serial>/backup/ dan flash lk patched).",
                ),
                GuideStep(
                    "Verifikasi Fastboot:",
                    "Cabut kabel USB → tahan Vol Down + Power (10–15 detik) hingga muncul tulisan FASTBOOT → colok USB kembali untuk verifikasi unlocked: yes.",
                ),
            ),
        ),
        GuidePhase(
            number="4",
            title="Patch Magisk & Flash Root",
            badge="UNIVERSAL vs CEPAT",
            badge_color="#7c3aed",
            steps=(
                GuideStep(
                    "HP Pertama / Build Baru (Belum Ada Cache):",
                    "App reboot ke Android, kirim boot_<slot>.img ke /sdcard/Download/ & install Magisk. Di HP: buka Magisk → Install → Select and Patch a File → Download/boot_<slot>.img → Let's Go sampai All done!. App otomatis menarik hasil patch, flash vbmeta + boot, reboot ROOTED, dan menyimpan cache ke firmware/REDMI-12C-EARTH/<build_id>/.",
                ),
                GuideStep(
                    "HP Berikutnya / Build Sama (Jalur Cepat):",
                    "Cache sudah tersimpan → tidak perlu patch Magisk manual di HP! Jika HP sudah UBL, cukup colok ADB/Fastboot lalu Flash Ready (otomatis tanpa BROM).",
                ),
            ),
        ),
        GuidePhase(
            number="5",
            title="Pasca-Root & Unroot / Rescue",
            badge="VERIFIKASI & UNROOT",
            badge_color="#475569",
            steps=(
                GuideStep(
                    "Selesaikan Setup Magisk:",
                    "Buka aplikasi Magisk di HP → setujui Additional Setup jika muncul (HP restart sekali).",
                ),
                GuideStep(
                    "Matikan Update OTA:",
                    "Matikan Update Otomatis OTA di Pengaturan HyperOS/MIUI agar partisi boot/lk tidak tertimpa update sistem.",
                ),
                GuideStep(
                    "Unroot / Kembali Stock:",
                    "Ubah opsi ke Mode: Unroot (Stock) → centang HP → klik Flash Ready (restore otomatis vbmeta & boot asli via Fastboot lalu reboot otomatis ke Android stock tanpa perlu masuk BROM).",
                ),
            ),
        ),
    ),
    troubleshooting=(
        GuideTroubleshoot(
            problem="HP tidak terdeteksi saat mode BROM",
            solution="Cek Driver MTK/UsbDk (semua wajib [OK]). Cabut USB, tahan Power 10–15 detik agar mati total, lalu tahan Vol Up + Vol Down sambil colok USB.",
        ),
        GuideTroubleshoot(
            problem="Di mana lokasi backup partisi asli?",
            solution="Tersimpan otomatis di logs/backups/<serial>/backup/ (preloader, stock_lk, boot, vbmeta). Jangan hapus folder ini.",
        ),
        GuideTroubleshoot(
            problem="Apakah perlu pilih slot _a atau _b manual?",
            solution="Tidak. Aplikasi otomatis membaca slot aktif via ADB (ro.boot.slot_suffix) dan Fastboot (current-slot).",
        ),
    ),
)

ROOT_GUIDES: dict[DeviceBrand, PhoneRootGuide] = {
    DeviceBrand.SAMSUNG: SAMSUNG_GUIDE,
    DeviceBrand.XIAOMI_MTK: REDMI_12C_GUIDE,
}


def get_root_guide(brand: DeviceBrand) -> PhoneRootGuide:
    """Return the rooting guide matching the given device brand."""
    return ROOT_GUIDES.get(brand, SAMSUNG_GUIDE)
