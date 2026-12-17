"""DetProf Relay — stdlib PNG-писатель для превью сессии (волна 3).

Только стандартная библиотека (I-1): zlib + struct. Превью сессии — цветные
листы RGB 8 бит без альфы. Текстовые шаблоны RELAY.md/JOURNAL.md живут в
detprof/relay.py (seed_session): там же RELAY_SECTIONS, которые сверяет check.
"""
from __future__ import annotations

import struct
import sys
import tempfile
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(tag: bytes, data: bytes) -> bytes:
    """Чанк PNG: длина, тег, данные, CRC32(тег+данные)."""
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def solid_rows(width: int, height: int, rgb: tuple) -> list:
    """Однотонные строки RGB: height строк по width пикселей."""
    row = bytes(rgb) * width
    return [row] * height


def encode_png(width: int, height: int, rows: list) -> bytes:
    """PNG-байты из строк RGB; каждая строка — width*3 байт, фильтр 0."""
    if len(rows) != height or any(len(r) != width * 3 for r in rows):
        raise ValueError("размер строк не совпадает с width/height")
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (PNG_SIGNATURE + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def write_png(path, width: int, height: int, rows: list) -> None:
    """Записать PNG на диск. Режим «x»: существующий файл не перезаписываем."""
    data = encode_png(width, height, rows)
    with open(path, "xb") as fh:
        fh.write(data)


def selftest() -> int:
    """Контрольные значения: сигнатура, размер IHDR, CRC IEND; число пройденных."""
    results = []
    data = encode_png(2, 2, solid_rows(2, 2, (255, 0, 0)))
    results.append(data.startswith(PNG_SIGNATURE))
    results.append(struct.unpack(">II", data[16:24]) == (2, 2))
    results.append(data.endswith(b"IEND\xaeB`\x82"))
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "p.png"
        write_png(target, 2, 2, solid_rows(2, 2, (0, 255, 0)))
        results.append(target.read_bytes()[:8] == PNG_SIGNATURE)
        try:
            write_png(target, 2, 2, solid_rows(2, 2, (0, 0, 0)))
            results.append(False)
        except FileExistsError:
            results.append(True)
    return sum(1 for r in results if r), len(results)


if __name__ == "__main__":
    ok, total = selftest()
    print(f"контрольные значения png: {ok}/{total}")
    sys.exit(0 if ok == total else 20)
