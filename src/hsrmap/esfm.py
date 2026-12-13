"""ESFM 32。各表使用相对字节偏移，整数采用大端序。"""

from dataclasses import dataclass, field
from pathlib import Path

MAGIC = b"ESFM\0\x0032\0\0\x05hkrpg"
SECTIONS = ("languages", "strings", "words", "files", "keys", "music")


@dataclass
class Mapping:
    version: int
    languages: tuple[str, ...]
    records: dict[int, tuple[str, str]] = field(default_factory=dict)
    root: str = ""
    music: dict[int, str] = field(default_factory=dict)

    def add(self, key, language, path):
        value = (language, path)
        if self.records.setdefault(key, value) != value:
            raise ValueError(f"key {key:016x} 冲突 {self.records[key]} / {value}")


def uint(n, width, where):
    if not 0 <= n < 1 << (8 * width):
        raise ValueError(f"{where} 超过 {width} 字节范围 ({n})")
    return n.to_bytes(width, "big")


def sector(n):
    return uint(n, 3, "sector") if n < 0xFFFFFF else b"\xff" * 3 + uint(n, 4, "sector")


def crypt(raw):
    if len(raw) > 104:
        raise ValueError(f"XOR 字符串长度 {len(raw)} 超过 104 字节")
    return bytes(x ^ (151 + len(raw)) for x in raw)


def string(s, where, numeric=False):
    raw = s.encode()
    if numeric and s.isascii() and s.isdecimal() and (s == "0" or s[0] != "0"):
        if len(s) > 306:
            raise ValueError(f"{where} 数字过长")
        n = int(s)
        width = max(1, (n.bit_length() + 7) // 8)
        return uint(128 + width, 1, where) + uint(n, width, where)
    if len(raw) > 104:
        raise ValueError(f"{where} 字符串过长 {s!r}")
    return bytes([len(raw)]) + crypt(raw)


class Table:
    def __init__(self, name, width):
        self.name = name
        self.width = width
        self.offsets = {}
        self.data = bytearray()

    def intern(self, s):
        if s not in self.offsets:
            self.offsets[s] = uint(
                len(self.data), self.width, f"{self.name} offset {s!r}"
            )
            self.data.extend(self.encode(s))
        return self.offsets[s]

    def encode(self, s):
        return string(s, self.name, True)


class Parts(Table):
    def __init__(self, name, sep, child):
        super().__init__(name, 3)
        self.sep = sep
        self.child = child

    def encode(self, s):
        parts = s.split(self.sep)
        return uint(len(parts), 1, f"{self.name} count {s!r}") + b"".join(
            map(self.child.intern, parts)
        )


def dumps(m: Mapping):
    if max(m.version, len(m.languages), len(m.root.encode())) > 127:
        raise ValueError("version/languages/music root 超过 Mapper 有符号字节上限")
    ids = {s: i for i, s in enumerate(m.languages)}
    if not ids or len(ids) != len(m.languages):
        raise ValueError("语言表为空或重复")
    langs = uint(len(ids), 1, "languages") + b"".join(
        string(s, "language") for s in ids
    )
    strings = Table("strings", 2)
    words = Parts("words", "_", strings)
    files = Parts("files", "\\", words)
    keys = bytearray([12])
    for key, (lang, path) in sorted(m.records.items()):
        if lang not in ids:
            raise ValueError(f"key {key:016x} 缺少语言 {lang}")
        keys.extend(files.intern(path) + bytes([ids[lang]]) + uint(key, 8, "key"))
    music = bytearray()
    if m.music or m.root:
        root = m.root.encode()
        music.extend(
            uint(len(root), 1, "music root")
            + root
            + uint(len(m.music), 2, "music count")
        )
        for k, v in sorted(m.music.items()):
            music.extend(uint(k, 4, "music key") + string(v, f"music {k}"))
    data = [langs, strings.data, words.data, files.data, keys, music]
    header = bytearray(MAGIC + uint(m.version, 1, "version"))
    offset = 0
    for block in data:
        header.extend(sector(offset) + sector(len(block)))
        offset += len(block)
    return b"".join([header, *data])


class Reader:
    def __init__(self, data, name):
        self.data = data
        self.name = name
        self.pos = 0

    def take(self, n):
        start = self.pos
        self.pos += n
        if self.pos > len(self.data):
            raise ValueError(f"{self.name} 截断 @{start}")
        return self.data[start : self.pos]

    def num(self, n=1):
        return int.from_bytes(self.take(n), "big")

    def sector(self):
        n = self.num(3)
        return self.num(4) if n == 0xFFFFFF else n

    def string(self, numeric=False):
        n = self.num()
        if numeric and n > 128:
            return str(self.num(n - 128))
        return crypt(self.take(n)).decode()

    def table(self, child=None, width=0, sep=""):
        result = {}
        while self.pos < len(self.data):
            offset = self.pos
            if child is None:
                result[offset] = self.string(True)
            else:
                try:
                    result[offset] = sep.join(
                        child[self.num(width)] for _ in range(self.num())
                    )
                except KeyError as e:
                    raise ValueError(f"{self.name} @{offset} 无效索引 {e}") from e
        return result

    def finish(self):
        if self.pos != len(self.data):
            raise ValueError(f"{self.name} 多余数据 @{self.pos}")


def load(path: Path):
    data = path.read_bytes()
    r = Reader(data, "header")
    if r.take(len(MAGIC)) != MAGIC:
        raise ValueError("需要 hkrpg ESFM 32")
    version = r.num()
    spans = [(r.sector(), r.sector()) for _ in SECTIONS]
    base = r.pos if spans[0][0] == 0 else 0
    blocks = []
    end = r.pos
    for name, (start, size) in zip(SECTIONS, spans):
        start += base
        if start < end or start + size > len(data):
            raise ValueError(f"{name} 范围错误 @{start}+{size}")
        end = start + size
        blocks.append(Reader(data[start:end], name))
    lang, s, w, f, k, music = blocks
    languages = tuple(lang.string() for _ in range(lang.num()))
    lang.finish()
    if not languages or len(set(languages)) != len(languages):
        raise ValueError("语言表为空或重复")
    result = Mapping(version, languages)
    files = f.table(w.table(s.table(), 2, "_"), 3, "\\")
    if k.num() != 12 or (len(k.data) - 1) % 12:
        raise ValueError("keys 记录宽度错误")
    for i in range(1, len(k.data), 12):
        offset = int.from_bytes(k.data[i : i + 3], "big")
        index = k.data[i + 3]
        if index >= len(languages) or offset not in files:
            raise ValueError(f"keys @{i} 无效语言或路径索引 {index}/{offset}")
        result.add(
            int.from_bytes(k.data[i + 4 : i + 12], "big"),
            languages[index],
            files[offset],
        )
    if music.data:
        result.root = music.take(music.num()).decode()
        for _ in range(music.num(2)):
            key = music.num(4)
            if key in result.music:
                raise ValueError(f"music 重复键 {key}")
            result.music[key] = music.string()
        music.finish()
    return result
