"""Minimal read-only reader for Larian LSPK .pak archives (DOS2 Definitive Edition, versions 10/13/15/16/18).

Only what we need: list files and extract individual entries. Never writes to the game folder.
"""
from __future__ import annotations

import os
import struct
import zlib
from dataclasses import dataclass

import lz4.block
import lz4.frame

SIGNATURE = b"LSPK"


@dataclass
class PakEntry:
    name: str
    offset: int
    size_on_disk: int
    uncompressed_size: int
    part: int
    flags: int


def _decompress(data: bytes, flags: int, size: int) -> bytes:
    method = flags & 0x0F
    if method == 0 or size == 0:
        return data
    if method == 1:
        return zlib.decompress(data)
    if method == 2:
        try:
            return lz4.block.decompress(data, uncompressed_size=size)
        except Exception:
            return lz4.frame.decompress(data)
    raise ValueError(f"Unsupported compression method {method}")


class Pak:
    def __init__(self, path: str):
        self.path = path
        self.entries: list[PakEntry] = []
        self.version = 0
        self._read_index()

    def _part_path(self, part: int) -> str:
        if part == 0:
            return self.path
        base, ext = os.path.splitext(self.path)
        return f"{base}_{part}{ext}"

    def _read_index(self) -> None:
        with open(self.path, "rb") as f:
            head = f.read(4)
            file_list_size = None
            if head == SIGNATURE:
                # v15+: signature at the start, header right after it
                self.version, file_list_offset = struct.unpack("<IQ", f.read(12))
            else:
                # v13: header at the end, located via trailing (size, signature);
                # header = Version, FileListOffset, FileListSize, NumParts, Flags, Priority, MD5
                f.seek(-8, os.SEEK_END)
                header_size, sig = struct.unpack("<I4s", f.read(8))
                if sig != SIGNATURE:
                    raise ValueError(f"{self.path}: not an LSPK archive")
                f.seek(-header_size, os.SEEK_END)
                self.version, file_list_offset, file_list_size = struct.unpack("<III", f.read(12))

            f.seek(file_list_offset)
            num_files = struct.unpack("<I", f.read(4))[0]
            if self.version >= 18:
                entry_size = 272
                compressed_size = struct.unpack("<I", f.read(4))[0]
            else:
                entry_size = 280 if self.version == 13 else 296
                compressed_size = file_list_size - 4 if file_list_size else None
            raw = f.read(compressed_size) if compressed_size else f.read()
            table = lz4.block.decompress(raw, uncompressed_size=num_files * entry_size)

        for i in range(num_files):
            rec = table[i * entry_size:(i + 1) * entry_size]
            name = rec[:256].split(b"\0", 1)[0].decode("utf-8", "replace").replace("\\", "/")
            if self.version == 13:
                off, disk, unc, part, flags, _crc = struct.unpack("<IIIIII", rec[256:280])
            elif self.version >= 18:
                off_lo, off_hi, part, flags, _k, disk, unc = struct.unpack("<IHBBBII", rec[256:271] + b"\0")[:7]
                off = off_lo | (off_hi << 32)
            else:  # 15/16
                off, disk, unc, part, flags, _crc, _u = struct.unpack("<QQQIIII", rec[256:296])
            self.entries.append(PakEntry(name, off, disk, unc, part, flags))

    def find(self, predicate) -> list[PakEntry]:
        return [e for e in self.entries if predicate(e.name)]

    def read(self, entry: PakEntry) -> bytes:
        with open(self._part_path(entry.part), "rb") as f:
            f.seek(entry.offset)
            data = f.read(entry.size_on_disk)
        return _decompress(data, entry.flags, entry.uncompressed_size)
