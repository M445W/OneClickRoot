# OneClickRoot — Linux Package Guide

Paket Linux berjalan dari kode Python yang sama tanpa mengubah atau mengganggu build Windows (`OneClickRoot.exe`).

## 1. Install dari `.deb` (Ubuntu / Debian / Linux Mint / Pop!_OS)
```bash
sudo apt update
sudo apt install ./oneclickroot_1.7.0_all.deb
```
Atau build sendiri di Ubuntu/Debian dari root repo:
```bash
chmod +x packaging/linux/build_deb.sh
./packaging/linux/build_deb.sh
sudo apt install ./dist/oneclickroot_1.7.0_all.deb
```
Setelah terpasang:
- Jalankan GUI dari menu aplikasi (**OneClickRoot**) atau terminal: `oneclickroot-gui`
- Jalankan CLI: `oneclickroot scan` / `oneclickroot check-firmware`
- Taruh firmware per BIT di `~/.local/share/oneclickroot/firmware/SM-A045F/BIT_<X>/`
- Edit konfigurasi di `/etc/oneclickroot/config.yaml` (atau `~/.config/oneclickroot/config.yaml`)

## 2. Install via `pip` / `pipx` (Arch, Fedora, openSUSE, dll.)
Pastikan `python3-tk` (`tk`), `adb` (`android-tools`), dan `lz4` terpasang di sistem, lalu:
```bash
pip install .
# atau dengan C-extension lz4 lebih cepat:
pip install ".[fast-lz4]"
```
Pasang aturan `udev` Samsung agar port `/dev/ttyACM*` tidak terkunci `ModemManager` dan bisa diakses tanpa `sudo`:
```bash
sudo cp packaging/linux/99-samsung-oneclickroot.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --attr-match=idVendor=04e8
sudo usermod -aG dialout "$USER"
```
*(Log out dan log in ulang setelah `usermod -aG dialout`.)*
