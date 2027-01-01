"""Auto-locator, patcher, verifier, and cert2 rebuilder for Redmi 12C (earth) LK/vbmeta images."""

from __future__ import annotations

import hashlib
import struct

MTK_IMG_MAGIC = 0x58881688
ALIGN = 16

# DER OIDs inside MTK cert2 sub-image
OID_PAYLOAD = bytes.fromhex("060760867693160201")  # 2.16.886.2454.2.1
OID_HEADER = bytes.fromhex("060760867693160204")  # 2.16.886.2454.2.4

# 16-byte unique Thumb-2 prologue of get_lock_state(uint32_t *state) across earth builds
LOCK_FN_PROLOGUE = bytes.fromhex("70b5042586b006460deb050001950295")

# Thumb-2 replacement (8 bytes): movs r1, #3; str r1, [r0]; movs r0, #0; bx lr
UNLOCK_STUB_8B = bytes.fromhex("0321016000207047")

_PATCHED_SIG = UNLOCK_STUB_8B + LOCK_FN_PROLOGUE[8:]
_MIN_BOOT_SIZE = 8 * 1024 * 1024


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
    """Locate unique get_lock_state offset inside LK payload (raises ValueError if missing/ambiguous)."""
    first = lk_payload.find(LOCK_FN_PROLOGUE)
    if first < 0:
        already = lk_payload.find(_PATCHED_SIG)
        if already >= 0:
            second_patched = lk_payload.find(_PATCHED_SIG, already + 1)
            if second_patched >= 0:
                raise ValueError(
                    f"Signature patched get_lock_state ambigu (0x{already:x} dan 0x{second_patched:x})."
                )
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

    _lk_name, _lk_hoff, lk_poff, lk_size, _ = subs[0]
    lk_payload = bytearray(stock_lk_bytes[lk_poff : lk_poff + lk_size])

    fn_off = locate_lock_state_fn(lk_payload)
    lk_payload[fn_off : fn_off + 8] = UNLOCK_STUB_8B
    payload_sha256 = hashlib.sha256(lk_payload).digest()

    _, _, c2_poff, c2_size, _ = subs[cert2_idx]
    cert_payload = stock_lk_bytes[c2_poff : c2_poff + c2_size]

    prefix = OID_PAYLOAD + b"\x03\x21\x00" + payload_sha256
    if cert_payload.startswith(OID_PAYLOAD) and len(cert_payload) >= 44 and cert_payload[9:12] == b"\x03\x21\x00":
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


def verify_unlocked_lk(lk_bytes: bytes, max_size: int | None = None) -> tuple[bool, str]:
    """Verify patched LK image structure, unlock stub, cert2 SHA-256 prefix, and optional size limit."""
    if max_size is not None and len(lk_bytes) > max_size:
        return False, f"Ukuran LK ({len(lk_bytes)} byte) melebihi batas partisi ({max_size} byte)."

    subs = parse_subimages(lk_bytes)
    if not subs or subs[0][0] != "lk":
        return False, "Sub-image 'lk' tidak ditemukan di offset 0 (magic 0x58881688 tidak valid)."

    cert2_idx = next((i for i, s in enumerate(subs) if s[0] == "cert2"), None)
    if cert2_idx is None:
        return False, "Sub-image 'cert2' tidak ditemukan."

    _, _, lk_poff, lk_size, _ = subs[0]
    lk_payload = lk_bytes[lk_poff : lk_poff + lk_size]
    if lk_payload.find(_PATCHED_SIG) < 0:
        return False, "Patch stub LKS_UNLOCK tidak ditemukan di payload LK."

    _, _, c2_poff, c2_size, _ = subs[cert2_idx]
    cert_payload = lk_bytes[c2_poff : c2_poff + c2_size]
    expected_prefix = OID_PAYLOAD + b"\x03\x21\x00" + hashlib.sha256(lk_payload).digest()
    if expected_prefix not in cert_payload:
        return False, "Hash SHA-256 payload LK tidak cocok dengan cert2."

    return True, "OK (cert2 SHA256 match)"


def build_disabled_vbmeta(stock_vbmeta_bytes: bytes) -> bytes:
    """Set AVB flags (offset 120, uint32 BE) to 0x03 (DISABLE_VERITY | DISABLE_VERIFICATION)."""
    if len(stock_vbmeta_bytes) < 256 or stock_vbmeta_bytes[:4] != b"AVB0":
        raise ValueError("File bukan image AVB vbmeta yang valid (magic AVB0 tidak cocok).")
    buf = bytearray(stock_vbmeta_bytes)
    struct.pack_into(">I", buf, 120, 3)
    return bytes(buf)


def verify_android_boot_img(boot_bytes: bytes) -> tuple[bool, str]:
    """Validate Android boot image magic header and minimum sane size."""
    if len(boot_bytes) < _MIN_BOOT_SIZE:
        return False, f"Ukuran boot.img terlalu kecil ({len(boot_bytes)} byte, minimal {_MIN_BOOT_SIZE} byte)."
    if boot_bytes[:8] != b"ANDROID!":
        return False, "Header boot.img tidak valid (magic ANDROID! tidak ditemukan)."
    return True, f"OK ({len(boot_bytes) // (1024 * 1024)} MB)"
