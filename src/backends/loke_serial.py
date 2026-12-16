"""Native Windows Odin/LOKE v2/v3/v4 flashing backend over Samsung Download Mode COM port.

Matches the verified Odin v3/v4 protocol (Thor Odin.cs / Odin3 v3.14.4):
- COM port open retry loop (handles Windows TapiSrv / Modem PnP initial 3-10s lock)
- Handshake: 'ODIN' -> 'LOKE'
- BeginSession: (0x64, 0x00, 0x7FFFFFFF) -> negotiates v2+ 1 MiB chunks & 30 MiB sequences
- SendFilePartSize: (0x64, 0x05, 1048576) when proto_ver >= 2
- DumpPIT: (0x65, 0x01 / 0x02 / 0x03) with trailing block-padding drain
- SetTotalBytes: (0x64, 0x02, uint64 total_uncompressed_bytes)
- FlashPartition: (0x66, 0x00), per-sequence (0x66, 0x02, aligned_size) + exact part_size chunks
  + (0x66, 0x03, 0x00/0x01, real_size, ...) with 120s eMMC write timeout + ResetFlashCount (0x64, 0x01)
- EndSession (0x67, 0x00) followed by Reboot (0x67, 0x01)
"""

from __future__ import annotations

import contextlib
import struct
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable, Optional

import serial

from ..lz4_stream import ChunkStreamReader, decompress_lz4_stream, get_lz4_uncompressed_size
from ..models import DeviceInfo, FirmwareSet
from ..port_locks import detect_conflicting_flasher_apps, get_port_lock, mark_port_flashing
from .base import FlashBackend, FlashError, ProgressCallback

# LOKE command categories
CMD_SESSION = 0x64
CMD_PIT = 0x65
CMD_FILE_TRANSFER = 0x66
CMD_END_SESSION = 0x67

# Session sub-commands
SUB_BEGIN_SESSION = 0x00
SUB_RESET_FLASH_COUNT = 0x01
SUB_TOTAL_BYTES = 0x02
SUB_FILE_PART_SIZE = 0x05

# PIT sub-commands
SUB_PIT_DUMP = 0x01
SUB_PIT_DUMP_PART = 0x02
SUB_PIT_END = 0x03

# File transfer sub-commands
SUB_XFER_FLASH = 0x00
SUB_XFER_PART = 0x02
SUB_XFER_END = 0x03

# End session sub-commands
SUB_END_ONLY = 0x00
SUB_END_REBOOT = 0x01

PACKET_SIZE = 1024
LEGACY_FILE_PART_SIZE = 131072   # 128 KiB (proto <= 1)
LEGACY_SEQUENCE_PARTS = 240      # 30 MiB
MODERN_FILE_PART_SIZE = 1048576  # 1 MiB (proto >= 2)
MODERN_SEQUENCE_PARTS = 30       # 30 MiB

PIT_MAGIC = 0x12349876
PIT_HEADER_SIZE = 28
PIT_ENTRY_SIZE = 132

QUICK_ROOT_IMAGES = {"boot.img", "init_boot.img", "vbmeta.img", "vbmeta_system.img", "vbmeta_vendor.img"}

LOKE_END_ERRORS: dict[int, str] = {
    -2: "WP (Write Protection)",
    -3: "Erase Error",
    -4: "Write Error",
    -5: "Auth / Signature Fail (cek Bootloader sudah UNLOCKED & KG State tidak Prenormal)",
    -6: "Size Error (partisi terlalu besar)",
    -7: "Ext4 / Sparse Error",
}


@dataclass
class PitEntry:
    binary_type: int
    device_type: int
    partition_id: int
    attributes: int
    update_attributes: int
    partition_name: str
    flash_filename: str


@dataclass
class FlashPlanItem:
    slot: str
    tar_path: Path
    member_name: str
    short_name: str
    is_lz4: bool
    uncompressed_size: int
    pit_entry: PitEntry


def parse_pit(data: bytes) -> dict[str, PitEntry]:
    """Parse Samsung PIT binary and map lowercase flash_filename -> PitEntry."""
    if len(data) < PIT_HEADER_SIZE:
        raise FlashError(f"PIT data too small ({len(data)} bytes)")
    magic, count = struct.unpack_from("<II", data, 0)
    if magic != PIT_MAGIC:
        raise FlashError(f"Invalid PIT magic: 0x{magic:08X}")

    mapping: dict[str, PitEntry] = {}
    offset = PIT_HEADER_SIZE
    for _ in range(count):
        if offset + PIT_ENTRY_SIZE > len(data):
            break
        b_type, d_type, part_id, attrs, upd_attrs = struct.unpack_from("<IIIII", data, offset)
        part_name = data[offset + 36 : offset + 68].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
        flash_file = data[offset + 68 : offset + 100].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
        entry = PitEntry(
            binary_type=b_type,
            device_type=d_type,
            partition_id=part_id,
            attributes=attrs,
            update_attributes=upd_attrs,
            partition_name=part_name,
            flash_filename=flash_file,
        )
        if flash_file:
            mapping[flash_file.lower()] = entry
        if part_name:
            mapping.setdefault(f"{part_name.lower()}.img", entry)
        offset += PIT_ENTRY_SIZE
    return mapping


class LokeSerialBackend(FlashBackend):
    name = "loke_serial"

    def flash(
        self,
        device: DeviceInfo,
        firmware: FirmwareSet,
        on_progress: ProgressCallback,
    ) -> None:
        if not device.com_port:
            raise FlashError(f"Device {device.device_id} belum memiliki COM port Download Mode.")

        com_port = device.com_port
        lz4_bin = self.config.resolve_binary("lz4")
        base_timeout = max(15.0, float(self.config.flashing.serial_timeout))
        tar_files = firmware.active_files()
        if not tar_files:
            raise FlashError("Tidak ada file firmware untuk di-flash.")

        port_lock = get_port_lock(com_port)
        mark_port_flashing(com_port, True)
        try:
            with port_lock:
                ser = self._open_serial_with_retry(com_port, base_timeout, on_progress)
                try:
                    self._run_flash_session(ser, com_port, tar_files, lz4_bin, base_timeout, on_progress)
                finally:
                    with contextlib.suppress(Exception):
                        ser.close()
        except (serial.SerialException, OSError) as exc:
            raise FlashError(f"Serial error on {com_port}: {exc}") from exc
        finally:
            mark_port_flashing(com_port, False)

    def _open_serial_with_retry(
        self,
        com_port: str,
        timeout: float,
        on_progress: ProgressCallback,
        max_attempts: int = 26,
        retry_delay: float = 0.8,
    ) -> serial.Serial:
        """Open Download Mode COM port with retries while Windows Modem PnP / TapiSrv finishes init."""
        last_exc: Optional[Exception] = None
        for attempt in range(1, max_attempts + 1):
            try:
                on_progress(
                    2.0,
                    f"Opening {com_port}..." if attempt == 1 else f"Menunggu port {com_port} siap ({attempt}/{max_attempts})...",
                )
                return serial.Serial(
                    com_port,
                    baudrate=115200,
                    timeout=timeout,
                    write_timeout=max(60.0, timeout),
                )
            except (serial.SerialException, PermissionError, OSError) as exc:
                last_exc = exc
                msg_low = str(exc).lower()
                is_access_denied = isinstance(exc, PermissionError) or "access is denied" in msg_low or "permissionerror" in msg_low
                if not is_access_denied and attempt >= 5:
                    break
                time.sleep(retry_delay)

        conflicts = detect_conflicting_flasher_apps()
        if conflicts:
            apps = ", ".join(conflicts)
            raise FlashError(
                f"Port {com_port} dikunci oleh aplikasi lain ({apps}). Tutup {apps} terlebih dahulu lalu klik Flash ulang!"
            )
        raise FlashError(f"Gagal membuka port {com_port} setelah {max_attempts}x percobaan: {last_exc}")

    def _run_flash_session(
        self,
        ser: serial.Serial,
        com_port: str,
        tar_files: list[tuple[str, Path]],
        lz4_bin: Optional[str],
        base_timeout: float,
        on_progress: ProgressCallback,
    ) -> None:
        self._handshake(ser, com_port)
        on_progress(4.0, "Handshake ODIN->LOKE OK → Begin Session")

        proto_ver, part_size, seq_parts, flash_timeout = self._begin_session(ser)
        on_progress(6.0, f"LOKE v{proto_ver} (chunk={part_size // 1024}KB) → Reading PIT")

        pit_bytes = self._dump_pit(ser)
        pit_map = parse_pit(pit_bytes)
        if not pit_map:
            raise FlashError("Device PIT table returned 0 partition entries.")

        on_progress(8.0, "Menyiapkan daftar partisi & ukuran uncompressed...")
        flash_plan = self._build_flash_plan(
            tar_files=tar_files,
            pit_map=pit_map,
            lz4_bin=lz4_bin,
            quick_root_only=self.config.flashing.quick_root_only,
        )
        if not flash_plan:
            raise FlashError("Tidak ada partisi di firmware yang cocok dengan PIT HP.")

        grand_total_bytes = sum(item.uncompressed_size for item in flash_plan)
        self._set_total_bytes(ser, grand_total_bytes)

        bytes_done_before = 0
        for idx, item in enumerate(flash_plan, start=1):
            on_progress(
                10.0 + (bytes_done_before / max(grand_total_bytes, 1)) * 86.0,
                f"[{item.slot} {idx}/{len(flash_plan)}] Flashing {item.short_name} -> {item.pit_entry.partition_name}",
            )

            with tarfile.open(item.tar_path, "r:*") as tf:
                extracted = tf.extractfile(item.member_name)
                if extracted is None:
                    continue
                if item.is_lz4:
                    reader = ChunkStreamReader(
                        decompress_lz4_stream(extracted, lz4_bin=lz4_bin, chunk_size=part_size)
                    )
                    read_fn: Callable[[int], bytes] = reader.read
                else:
                    read_fn = lambda n, s=extracted: self._read_from_bio(s, n)

                self._flash_partition_stream(
                    ser=ser,
                    read_fn=read_fn,
                    total_len=item.uncompressed_size,
                    pit_entry=item.pit_entry,
                    part_size=part_size,
                    seq_parts=seq_parts,
                    flash_timeout=max(flash_timeout, base_timeout),
                    on_bytes=lambda sent_in_file, base_done=bytes_done_before, it=item: on_progress(
                        min(97.0, 10.0 + ((base_done + sent_in_file) / max(grand_total_bytes, 1)) * 87.0),
                        f"[{it.slot}] {it.pit_entry.partition_name} ({int(min(100, sent_in_file * 100 / max(it.uncompressed_size, 1)))}%)",
                    ),
                )

            bytes_done_before += item.uncompressed_size

        on_progress(98.0, "Ending Odin session & rebooting...")
        self._end_session_and_reboot(ser, reboot=self.config.flashing.auto_reboot)
        on_progress(100.0, "DONE (Rooted + HOME_CSC data aman)")

    @staticmethod
    def _build_flash_plan(
        tar_files: list[tuple[str, Path]],
        pit_map: dict[str, PitEntry],
        lz4_bin: Optional[str],
        quick_root_only: bool = False,
    ) -> list[FlashPlanItem]:
        """Build ordered, deduplicated partition flash plan (later slots like AP override BL vbmeta)."""
        raw_items: list[FlashPlanItem] = []
        for slot, tar_path in tar_files:
            if quick_root_only and slot != "AP":
                continue
            with tarfile.open(tar_path, "r:*") as tf:
                for member in tf.getmembers():
                    if not member.isfile():
                        continue
                    # Ignore files inside subdirectories such as meta-data/fota.zip
                    if "/" in member.name.strip("/") or "\\" in member.name.strip("\\"):
                        continue
                    fname = Path(member.name).name
                    if fname.lower().endswith(".pit"):
                        continue
                    is_lz4 = fname.lower().endswith(".lz4")
                    base_name = fname[:-4] if is_lz4 else fname
                    if quick_root_only and base_name.lower() not in QUICK_ROOT_IMAGES:
                        continue
                    pit_entry = pit_map.get(base_name.lower())
                    if pit_entry is None:
                        continue

                    if is_lz4:
                        m_name = member.name
                        t_path = tar_path

                        @contextlib.contextmanager
                        def _open_member(tp: Path = t_path, mn: str = m_name):
                            with tarfile.open(tp, "r:*") as inner_tf:
                                fobj = inner_tf.extractfile(mn)
                                if fobj is None:
                                    raise FlashError(f"Cannot extract {mn} from {tp.name}")
                                yield fobj

                        uncomp_size = get_lz4_uncompressed_size(_open_member, lz4_bin=lz4_bin)
                    else:
                        uncomp_size = int(member.size)

                    if uncomp_size <= 0:
                        continue

                    raw_items.append(
                        FlashPlanItem(
                            slot=slot,
                            tar_path=tar_path,
                            member_name=member.name,
                            short_name=fname,
                            is_lz4=is_lz4,
                            uncompressed_size=uncomp_size,
                            pit_entry=pit_entry,
                        )
                    )

        # Deduplicate by partition_id keeping the LAST slot (so AP's patched vbmeta.img overrides BL's stock vbmeta.img.lz4)
        last_idx_by_part: dict[int, int] = {}
        for i, item in enumerate(raw_items):
            last_idx_by_part[item.pit_entry.partition_id] = i
        return [item for i, item in enumerate(raw_items) if last_idx_by_part.get(item.pit_entry.partition_id) == i]

    # ------------------------------------------------------------------
    # Low-level LOKE packet helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _read_from_bio(stream: BinaryIO, size: int) -> bytes:
        buf = bytearray()
        while len(buf) < size:
            chunk = stream.read(size - len(buf))
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)

    @staticmethod
    def _read_exact(ser: serial.Serial, size: int, timeout_override: Optional[float] = None) -> bytes:
        old_timeout = ser.timeout
        if timeout_override is not None:
            ser.timeout = timeout_override
        try:
            buf = bytearray()
            deadline = time.monotonic() + (timeout_override if timeout_override is not None else (old_timeout or 15.0))
            while len(buf) < size:
                chunk = ser.read(size - len(buf))
                if chunk:
                    buf.extend(chunk)
                elif time.monotonic() >= deadline:
                    break
            return bytes(buf)
        finally:
            if timeout_override is not None:
                ser.timeout = old_timeout

    @classmethod
    def _check_odin_resp(cls, resp: bytes, label: str, is_end: bool = False) -> tuple[int, int]:
        if len(resp) < 8:
            raise FlashError(f"Timeout menunggu respon HP pada {label} (got {len(resp)}/8 bytes)")
        r_cmd, r_val = struct.unpack("<Ii", resp[:8])
        if resp[0] == 0xFF or (r_cmd & 0xFFFFFFFF) == 0xFFFFFFFF:
            detail = LOKE_END_ERRORS.get(r_val, f"code={r_val} / 0x{r_val & 0xFFFFFFFF:08X}") if is_end else f"0x{r_val & 0xFFFFFFFF:08X}"
            raise FlashError(f"HP menolak {label}: {detail}")
        return r_cmd, r_val

    @classmethod
    def _send_packet(
        cls,
        ser: serial.Serial,
        cmd: int,
        sub: int,
        *ints: int,
        label: str = "",
        timeout_override: Optional[float] = None,
        is_end: bool = False,
    ) -> bytes:
        buf = bytearray(PACKET_SIZE)
        struct.pack_into("<II", buf, 0, cmd, sub)
        for i, val in enumerate(ints):
            struct.pack_into("<I", buf, 8 + i * 4, val & 0xFFFFFFFF)
        ser.write(buf)
        ser.flush()
        resp = cls._read_exact(ser, 8, timeout_override=timeout_override)
        cls._check_odin_resp(resp, label or f"cmd=0x{cmd:02X}/0x{sub:02X}", is_end=is_end)
        return resp

    def _handshake(self, ser: serial.Serial, com_port: str) -> None:
        for attempt in range(2):
            ser.reset_input_buffer()
            ser.reset_output_buffer()
            ser.write(b"ODIN")
            ser.flush()
            resp = self._read_exact(ser, 4, timeout_override=5.0)
            if resp == b"LOKE":
                return
            if b"LOKE" in resp:
                return
            time.sleep(0.3)
        raise FlashError(
            f"LOKE handshake gagal di {com_port} (got {resp!r}). Pastikan HP ada di layar Download Mode biru (bukan layar Warning awal — tekan Vol+ dulu jika masih di Warning)."
        )

    def _begin_session(self, ser: serial.Serial) -> tuple[int, int, int, float]:
        # Send int.MaxValue (0x7FFFFFFF) at offset 8 per Odin v3/v4 spec so bootloader enables modern protocol
        resp = self._send_packet(ser, CMD_SESSION, SUB_BEGIN_SESSION, 0x7FFFFFFF, label="BeginSession")
        (proto_ver,) = struct.unpack_from("<h", resp, 6)
        if proto_ver >= 2:
            part_size = MODERN_FILE_PART_SIZE
            seq_parts = MODERN_SEQUENCE_PARTS
            flash_timeout = 120.0
            self._send_packet(ser, CMD_SESSION, SUB_FILE_PART_SIZE, part_size, label="SendFilePartSize")
        else:
            part_size = LEGACY_FILE_PART_SIZE
            seq_parts = LEGACY_SEQUENCE_PARTS
            flash_timeout = 60.0
        return int(proto_ver), part_size, seq_parts, flash_timeout

    def _set_total_bytes(self, ser: serial.Serial, total_bytes: int) -> None:
        buf = bytearray(PACKET_SIZE)
        struct.pack_into("<IIQ", buf, 0, CMD_SESSION, SUB_TOTAL_BYTES, max(0, total_bytes))
        ser.write(buf)
        ser.flush()
        resp = self._read_exact(ser, 8)
        self._check_odin_resp(resp, "SetTotalBytes")

    def _dump_pit(self, ser: serial.Serial) -> bytes:
        resp = self._send_packet(ser, CMD_PIT, SUB_PIT_DUMP, label="RequestPitDump")
        (pit_size,) = struct.unpack_from("<I", resp, 4)
        if pit_size == 0 or pit_size > 1024 * 1024:
            raise FlashError(f"Ukuran PIT tidak valid: {pit_size}")

        blocks = (pit_size + 499) // 500
        pit_buf = bytearray()
        for idx in range(blocks):
            pkt = bytearray(PACKET_SIZE)
            struct.pack_into("<III", pkt, 0, CMD_PIT, SUB_PIT_DUMP_PART, idx)
            ser.write(pkt)
            ser.flush()

            is_last_block = idx + 1 == blocks
            need = (pit_size - len(pit_buf)) if is_last_block else 500
            chunk = self._read_exact(ser, need, timeout_override=10.0)
            if len(chunk) < need:
                raise FlashError(f"Timeout membaca PIT block {idx}/{blocks} ({len(chunk)}/{need} bytes).")
            pit_buf.extend(chunk)

            # Drain optional 500-byte block padding / ZLP on the final PIT block so RX stays aligned
            if is_last_block and need < 500:
                time.sleep(0.04)
                waiting = ser.in_waiting
                if waiting > 0:
                    ser.read(min(500 - need, waiting))

        self._send_packet(ser, CMD_PIT, SUB_PIT_END, label="EndPitDump")
        return bytes(pit_buf[:pit_size])

    def _flash_partition_stream(
        self,
        ser: serial.Serial,
        read_fn: Callable[[int], bytes],
        total_len: int,
        pit_entry: PitEntry,
        part_size: int,
        seq_parts: int,
        flash_timeout: float,
        on_bytes: Callable[[int], None],
    ) -> None:
        self._send_packet(ser, CMD_FILE_TRANSFER, SUB_XFER_FLASH, label=f"BeginFlash({pit_entry.partition_name})")

        seq_max = part_size * seq_parts
        sequences = (total_len + seq_max - 1) // seq_max
        file_bytes_read = 0

        for seq_idx in range(sequences):
            is_last_seq = (seq_idx + 1) == sequences
            real_size = (total_len - seq_idx * seq_max) if is_last_seq else seq_max
            aligned_size = real_size
            rem = real_size % part_size
            if rem != 0:
                aligned_size += part_size - rem

            self._send_packet(
                ser,
                CMD_FILE_TRANSFER,
                SUB_XFER_PART,
                aligned_size,
                label=f"RequestSeq({pit_entry.partition_name} {seq_idx + 1}/{sequences})",
            )

            parts = aligned_size // part_size
            for part_j in range(parts):
                to_pull = min(part_size, max(0, total_len - file_bytes_read))
                raw_chunk = read_fn(to_pull) if to_pull > 0 else b""
                file_bytes_read += len(raw_chunk)

                if len(raw_chunk) < part_size:
                    raw_chunk = raw_chunk + (b"\x00" * (part_size - len(raw_chunk)))

                ser.write(raw_chunk)
                ser.flush()
                ack = self._read_exact(ser, 8, timeout_override=30.0)
                self._check_odin_resp(ack, f"ChunkAck({pit_entry.partition_name} seq={seq_idx} part={part_j})")
                on_bytes(min(total_len, file_bytes_read))

            if pit_entry.binary_type == 1:
                # Modem binary end packet
                self._send_packet(
                    ser,
                    CMD_FILE_TRANSFER,
                    SUB_XFER_END,
                    0x01,
                    real_size,
                    pit_entry.binary_type,
                    pit_entry.device_type,
                    1 if is_last_seq else 0,
                    label=f"EndModemSeq({pit_entry.partition_name})",
                    timeout_override=flash_timeout,
                    is_end=True,
                )
            else:
                # Phone/AP binary end packet (EfsClear=0, BootloaderUpdate=0)
                self._send_packet(
                    ser,
                    CMD_FILE_TRANSFER,
                    SUB_XFER_END,
                    0x00,
                    real_size,
                    pit_entry.binary_type,
                    pit_entry.device_type,
                    pit_entry.partition_id,
                    1 if is_last_seq else 0,
                    0,
                    0,
                    label=f"EndPhoneSeq({pit_entry.partition_name})",
                    timeout_override=flash_timeout,
                    is_end=True,
                )

        self._send_packet(
            ser,
            CMD_SESSION,
            SUB_RESET_FLASH_COUNT,
            label=f"ResetFlashCount({pit_entry.partition_name})",
        )

    def _end_session_and_reboot(self, ser: serial.Serial, reboot: bool = True) -> None:
        self._send_packet(ser, CMD_END_SESSION, SUB_END_ONLY, label="EndSession")
        if reboot:
            with contextlib.suppress(Exception):
                self._send_packet(ser, CMD_END_SESSION, SUB_END_REBOOT, label="Reboot", timeout_override=5.0)
