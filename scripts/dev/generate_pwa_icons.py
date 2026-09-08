"""TOPRAK PWA ikonlarını üretir (saf Python, PIL gerektirmez)."""

import os
import struct
import zlib


def make_png(path, size):
    """Basit yeşil degradeli ikon + içte beyaz yaprak benzeri desen."""
    rows = []
    cx = cy = size / 2
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            t = (x / size + y / size) / 2
            r = int(110 + 45 * (1 - t))
            g = int(170 + 55 * (1 - t))
            b = int(50 + 20 * t)
            a = 255
            dist = ((x - cx + size * 0.15) ** 2 + (y - cy - size * 0.1) ** 2) ** 0.5
            d2 = ((x - cx - size * 0.1) ** 2 + (y - cy) ** 2) ** 0.5
            if dist < size * 0.12 or (d2 < size * 0.18 and y > cy):
                r, g, b = 251, 250, 245
            row += struct.pack("4B", r, g, b, a)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return c

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(raw, 9)
    png = sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    print(f"OK: {path} ({size}x{size})")


base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # proje koku
os.makedirs(os.path.join(base, "mobile", "icons"), exist_ok=True)
make_png(os.path.join(base, "mobile", "icons", "icon-192.png"), 192)
make_png(os.path.join(base, "mobile", "icons", "icon-512.png"), 512)
