"""Draw the app icon (pink->orange gradient, white sound bars) as PNGs, no dependencies."""
import struct, zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent


def png(path, size):
    pink, orange = (255, 61, 139), (255, 154, 61)
    bars = [(0.22, 0.42), (0.36, 0.28), (0.50, 0.16), (0.64, 0.30), (0.78, 0.44)]  # x centre, top
    bw = size * 0.075
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            t = (x + y) / (2 * size)
            c = [int(pink[i] + (orange[i] - pink[i]) * t) for i in range(3)]
            for cx, top in bars:
                if abs(x - cx * size) < bw / 2 and top * size < y < (1 - top) * size:
                    c = [255, 255, 255]
            row += bytes(c)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


for s in (192, 512):
    png(OUT / f"icon-{s}.png", s)
print("ok")
