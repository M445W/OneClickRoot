"""Streaming LZ4 Frame decompression & header parser for Samsung .img.lz4 firmware entries.

Supports:
1. Optional `lz4.frame` C-extension
2. Streaming external `lz4.exe` CLI binary (`tools/lz4.exe` or PATH) — <4 MB RAM even for 6.4 GB super.img!
3. Pure-Python LZ4 Frame decoder fallback (zero external dependencies)
"""

from __future__ import annotations

import io
import struct
import subprocess
import threading
from typing import BinaryIO, Iterator, Optional

LZ4_FRAME_MAGIC = 0x184D2204
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def peek_lz4_content_size(header_bytes: bytes) -> Optional[int]:
    """Extract uncompressed 64-bit content size from LZ4 Frame header if present."""
    if len(header_bytes) < 15:
        return None
    (magic,) = struct.unpack_from("<I", header_bytes, 0)
    if magic != LZ4_FRAME_MAGIC:
        return None
    flg = header_bytes[4]
    has_content_size = bool(flg & 0x08)
    if not has_content_size:
        return None
    (content_size,) = struct.unpack_from("<Q", header_bytes, 6)
    return int(content_size)


def get_lz4_uncompressed_size(src_factory, lz4_bin: Optional[str] = None) -> int:
    """Determine exact uncompressed byte length of an LZ4 stream (fast O(1) header check first)."""
    with src_factory() as fh:
        hdr = fh.read(19)
        size = peek_lz4_content_size(hdr)
        if size is not None and size > 0:
            return size

    total = 0
    with src_factory() as fh:
        for chunk in decompress_lz4_stream(fh, lz4_bin=lz4_bin):
            total += len(chunk)
    return total


class ChunkStreamReader:
    """Wraps an Iterator[bytes] into a constant-memory reader supporting exact-size reads."""

    def __init__(self, chunks: Iterator[bytes]) -> None:
        self._chunks = chunks
        self._buf = bytearray()
        self._eof = False

    def read(self, size: int) -> bytes:
        if size <= 0:
            return b""
        while len(self._buf) < size and not self._eof:
            try:
                nxt = next(self._chunks)
                if nxt:
                    self._buf.extend(nxt)
            except StopIteration:
                self._eof = True
                break
        if not self._buf:
            return b""
        take = min(size, len(self._buf))
        out = bytes(self._buf[:take])
        del self._buf[:take]
        return out


def decompress_lz4_stream(
    src: BinaryIO,
    lz4_bin: Optional[str] = None,
    chunk_size: int = 1024 * 1024,
) -> Iterator[bytes]:
    """Yield decompressed bytes from an LZ4 frame stream with bounded O(chunk_size) RAM."""
    try:
        import lz4.frame  # type: ignore

        dctx = lz4.frame.LZ4FrameDecompressor()
        while True:
            buf = src.read(chunk_size)
            if not buf:
                break
            out = dctx.decompress(buf)
            if out:
                yield out
        return
    except ImportError:
        pass

    if lz4_bin:
        proc = subprocess.Popen(
            [lz4_bin, "-d", "-c"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=_NO_WINDOW,
        )
        assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
        feed_err: list[BaseException] = []

        def _feeder() -> None:
            try:
                while True:
                    data = src.read(chunk_size)
                    if not data:
                        break
                    proc.stdin.write(data)  # type: ignore[union-attr]
            except BaseException as exc:  # noqa: BLE001
                feed_err.append(exc)
            finally:
                try:
                    proc.stdin.close()  # type: ignore[union-attr]
                except Exception:  # noqa: BLE001
                    pass

        t = threading.Thread(target=_feeder, daemon=True)
        t.start()
        try:
            while True:
                out = proc.stdout.read(chunk_size)
                if not out:
                    break
                yield out
            t.join(timeout=10)
            stderr_bytes = proc.stderr.read()
            rc = proc.wait(timeout=30)
            if rc != 0:
                raise RuntimeError(f"lz4 CLI failed (rc={rc}): {stderr_bytes.decode(errors='ignore').strip()}")
            if feed_err:
                raise RuntimeError(f"lz4 input stream error: {feed_err[0]}")
        finally:
            if proc.poll() is None:
                proc.kill()
        return

    # Pure-Python LZ4 Frame decoder fallback
    yield from _pure_python_lz4_frame_decompress(src)


def _decode_lz4_block(block: bytes, history: bytearray) -> bytes:
    """Decode a single LZ4 raw block using optional 64KB sliding history."""
    out = bytearray()
    pos = 0
    end = len(block)

    while pos < end:
        token = block[pos]
        pos += 1

        lit_len = token >> 4
        if lit_len == 15:
            while pos < end:
                extra = block[pos]
                pos += 1
                lit_len += extra
                if extra != 255:
                    break

        if lit_len:
            out.extend(block[pos : pos + lit_len])
            pos += lit_len

        if pos >= end:
            break

        offset = block[pos] | (block[pos + 1] << 8)
        pos += 2
        if offset == 0:
            raise ValueError("Invalid LZ4 block: offset == 0")

        match_len = (token & 0x0F) + 4
        if (token & 0x0F) == 15:
            while pos < end:
                extra = block[pos]
                pos += 1
                match_len += extra
                if extra != 255:
                    break

        cur_len = len(out)
        if offset <= cur_len:
            start = cur_len - offset
            if offset >= match_len:
                out.extend(out[start : start + match_len])
            else:
                for i in range(match_len):
                    out.append(out[start + i])
        else:
            hist_needed = offset - cur_len
            hist_start = len(history) - hist_needed
            for i in range(match_len):
                if i < hist_needed and 0 <= hist_start + i < len(history):
                    out.append(history[hist_start + i])
                else:
                    out.append(out[len(out) - offset])

    return bytes(out)


def _pure_python_lz4_frame_decompress(src: BinaryIO) -> Iterator[bytes]:
    """Decode standard LZ4 Frame format (magic 0x184D2204)."""
    magic_bytes = src.read(4)
    if len(magic_bytes) < 4:
        return
    (magic,) = struct.unpack("<I", magic_bytes)
    if magic != LZ4_FRAME_MAGIC:
        raise ValueError(f"Not a valid LZ4 frame (magic=0x{magic:08X})")

    flg, bd = struct.unpack("<BB", src.read(2))
    block_indep = bool(flg & 0x20)
    block_checksum = bool(flg & 0x10)
    has_content_size = bool(flg & 0x08)
    has_content_checksum = bool(flg & 0x04)
    has_dict_id = bool(flg & 0x01)
    _ = bd

    if has_content_size:
        src.read(8)
    if has_dict_id:
        src.read(4)
    src.read(1)  # Header checksum byte

    history = bytearray()
    while True:
        hdr = src.read(4)
        if len(hdr) < 4:
            break
        (block_size_raw,) = struct.unpack("<I", hdr)
        if block_size_raw == 0:
            if has_content_checksum:
                src.read(4)
            break

        uncompressed = bool(block_size_raw & 0x80000000)
        block_size = block_size_raw & 0x7FFFFFFF
        block_data = src.read(block_size)
        if block_checksum:
            src.read(4)

        if uncompressed:
            decoded = block_data
        else:
            decoded = _decode_lz4_block(block_data, history if not block_indep else bytearray())

        if not block_indep:
            history.extend(decoded)
            if len(history) > 65536:
                del history[:-65536]

        yield decoded


def decompress_lz4_bytes(data: bytes, lz4_bin: Optional[str] = None) -> bytes:
    """Convenience helper to decompress an in-memory LZ4 frame."""
    return b"".join(decompress_lz4_stream(io.BytesIO(data), lz4_bin=lz4_bin))
