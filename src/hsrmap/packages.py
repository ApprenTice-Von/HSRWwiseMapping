"""Windows AKPK 和本地化媒体。"""

import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path


def fnv(name, bits=64):
    h, prime = {64: (0xCBF29CE484222325, 1099511628211), 32: (2166136261, 16777619)}[
        bits
    ]
    mask = (1 << bits) - 1
    for b in name.lower().encode():
        h = (h * prime & mask) ^ b
    return h


def bank_key(language, package, ident, size):
    basename = str(package).replace("\\", "/").split("/")[-1]
    raw = f"{language.casefold()}/{basename.casefold()}/{ident}/{size}".encode()
    return int.from_bytes(
        hashlib.blake2b(raw, digest_size=8, person=b"HSR bank media").digest(), "big"
    )


@dataclass(frozen=True, slots=True)
class Entry:
    package: Path
    ident: int
    offset: int
    size: int
    bank: int | None = None

    def read(self):
        with self.package.open("rb") as stream:
            stream.seek(self.offset)
            data = stream.read(self.size)
        if len(data) != self.size:
            raise ValueError(f"截断 {self}")
        return data

    def complete(self):
        with self.package.open("rb") as stream:
            return self.complete_in(stream, self.package.stat().st_size)

    def complete_in(self, stream, length):
        if self.size < 12 or self.offset + self.size > length:
            return False
        stream.seek(self.offset)
        head = stream.read(12)
        order = {b"RIFF": "little", b"RIFX": "big"}.get(head[:4])
        return bool(
            order
            and head[8:] == b"WAVE"
            and int.from_bytes(head[4:8], order) + 8 == self.size
        )

    def key(self, lang):
        ident = self.ident if self.bank is None else f"{self.bank}_{self.ident}"
        return bank_key(lang, self.package, ident, self.size)


def entries(path):
    length = path.stat().st_size
    with path.open("rb") as stream:
        head = stream.read(28)
        if len(head) != 28 or head[:4] != b"AKPK":
            raise ValueError(f"无效 AKPK {path}")
        header, flag, langs, banks, sounds, ext = struct.unpack("<6I", head[4:])
        if flag != 1 or header + 8 > length:
            raise ValueError(f"无效 Windows 包头 {path}")
        if header <= 16 + langs + banks + sounds:
            ext = 0
        stream.seek(28 + langs)
        for kind, n in zip(("bank", "sound", "external"), (banks, sounds, ext)):
            if not n:
                continue
            if n < 4 or stream.tell() + n > header + 8:
                raise ValueError(f"索引越界 {path} {kind}")
            raw = stream.read(n)
            count = int.from_bytes(raw[:4], "little")
            width = (n - 4) // count if count else 24
            if (
                n != 4 + count * width
                or width not in (20, 24)
                or (kind == "external" and width != 24)
            ):
                raise ValueError(f"索引宽度错误 {path} {kind} {width}")
            fmt = "<Q4I" if kind == "external" else ("<IIQII" if width == 24 else "<5I")
            for ident, block, size, pos, _ in struct.iter_unpack(fmt, raw[4:]):
                offset = pos * (block or 1)
                if offset + size > length:
                    raise ValueError(f"媒体越界 {path} {ident}")
                yield kind, Entry(path, ident, offset, size)


def packages(game):
    paths = sorted(game.glob("StarRail_Data/*/Audio/AudioPackage/Windows/**/*.pck"))
    if not paths:
        raise ValueError(f"未找到 PCK {game}")
    return paths


def chunks(data):
    i = 0
    while i < len(data):
        size = int.from_bytes(data[i + 4 : i + 8], "little")
        end = i + 8 + size
        if end > len(data):
            raise ValueError(f"BNK 区块越界 @{i}")
        yield data[i : i + 4], (i + 8, size)
        i = end


def embedded(entry):
    raw = entry.read()
    blocks = dict(chunks(raw))
    if b"DIDX" not in blocks:
        return
    start, n = blocks[b"DIDX"]
    base, length = blocks.get(b"DATA", (0, 0))
    if n % 12:
        raise ValueError(f"DIDX 长度错误 {entry}")
    for ident, pos, size in struct.iter_unpack("<III", raw[start : start + n]):
        if pos + size > length:
            raise ValueError(f"DATA 越界 {entry}")
        yield Entry(entry.package, ident, entry.offset + base + pos, size, entry.ident)
