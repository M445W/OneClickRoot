"""Samsung bootloader/BIT (Binary / SW REV) parser and anti-rollback validator."""

from __future__ import annotations

import re

# Samsung bootloader/AP version format:
# e.g. A045FXXS4CWL1 -> model prefix (A045F) + region (XX) + type (U/S/E/B) + BIT (4) + 4 chars (CWL1)
_SAMSUNG_VER_RE = re.compile(r"^[A-Z0-9]{4,9}[A-Z]{2}[USEB]([0-9A-Z])[A-Z0-9]{4}$")


def normalize_model(raw_model: str) -> str:
    """Normalize Samsung model string (e.g. 'A045F' -> 'SM-A045F')."""
    cleaned = raw_model.strip().upper()
    if not cleaned:
        return ""
    if cleaned.startswith("SM-"):
        return cleaned
    if re.match(r"^[A-Z]\d{3}[A-Z0-9]*$", cleaned):
        return f"SM-{cleaned}"
    return cleaned


def bit_char_to_int(bit_char: str) -> int:
    """Convert Samsung BIT char ('0'-'9', 'A'-'Z') to integer (0-35)."""
    ch = bit_char.strip().upper()
    if len(ch) != 1:
        raise ValueError(f"Invalid BIT char: {bit_char!r}")
    if "0" <= ch <= "9":
        return int(ch)
    if "A" <= ch <= "Z":
        return 10 + (ord(ch) - ord("A"))
    raise ValueError(f"Unsupported BIT char: {bit_char!r}")


def int_to_bit_char(bit_num: int) -> str:
    """Convert integer (0-35) to Samsung BIT char ('0'-'9', 'A'-'Z')."""
    if 0 <= bit_num <= 9:
        return str(bit_num)
    if 10 <= bit_num <= 35:
        return chr(ord("A") + (bit_num - 10))
    raise ValueError(f"BIT number out of range: {bit_num}")


def parse_bit_from_version(version_str: str) -> tuple[str, int]:
    """Extract (bit_char, bit_num) from a Samsung bootloader/AP version string.

    Examples:
        'A045FXXS4CWL1' -> ('4', 4)
        'A045FXXUAB123' -> ('A', 10)
    """
    ver = version_str.strip().upper()
    if "/" in ver:
        ver = ver.split("/", 1)[0].strip()

    match = _SAMSUNG_VER_RE.match(ver)
    if match:
        bit_char = match.group(1)
        return bit_char, bit_char_to_int(bit_char)

    # Fallback: 5th character from the end for non-standard length Samsung builds
    if len(ver) >= 10 and ver[-5].isalnum():
        bit_char = ver[-5]
        return bit_char, bit_char_to_int(bit_char)

    raise ValueError(f"Cannot extract BIT from version string: {version_str!r}")


def parse_bit_from_folder_name(folder_name: str) -> tuple[str, int]:
    """Parse BIT from folder name like 'BIT_4', 'BIT4', 'U4', 'S4', 'BIT_A', '10'."""
    name = folder_name.strip().upper()
    m = re.match(r"^(?:BIT[_-]?|U|S|BINARY[_-]?)([0-9A-Z]+)$", name)
    token = m.group(1) if m else name

    if token.isdigit():
        num = int(token)
        return int_to_bit_char(num), num
    if len(token) == 1 and token.isalnum():
        return token, bit_char_to_int(token)
    raise ValueError(f"Cannot parse BIT from folder name: {folder_name!r}")


def check_anti_rollback(
    device_bit: int,
    firmware_bit: int,
    *,
    strict_exact: bool = True,
    allow_higher: bool = False,
) -> tuple[bool, str]:
    """Validate whether firmware_bit is safe to flash on device_bit."""
    if device_bit < 0:
        return False, "Device BIT unknown"
    if firmware_bit < device_bit:
        return False, f"ANTI-ROLLBACK BLOCKED: FW BIT {firmware_bit} < Device BIT {device_bit}"
    if firmware_bit == device_bit:
        return True, f"Exact BIT match (BIT {device_bit})"
    if allow_higher and not strict_exact:
        return True, f"BIT upgrade allowed (Device BIT {device_bit} -> FW BIT {firmware_bit})"
    return False, f"BIT mismatch (Device BIT {device_bit} != FW BIT {firmware_bit})"
