"""Create a lightweight PNG application icon using only the standard library."""

from pathlib import Path
import math
import struct
import zlib

SIZE = 64


def distance_to_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    ratio = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + ratio * dx), py - (ay + ratio * dy))


def chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


rows = []
segments = [((13, 47), (25, 35)), ((25, 35), (36, 40)), ((36, 40), (51, 20))]
for y in range(SIZE):
    row = bytearray([0])
    for x in range(SIZE):
        corner_x = max(3 - x, 0, x - 60)
        corner_y = max(3 - y, 0, y - 60)
        inside = corner_x * corner_x + corner_y * corner_y <= 144
        color = [23, 107, 58, 255] if inside else [0, 0, 0, 0]
        if inside and min(distance_to_segment(x, y, *a, *b) for a, b in segments) <= 2.7:
            color = [255, 255, 255, 255]
        for cx, cy, radius, fill in (
            (13, 47, 5, [255, 209, 102, 255]),
            (25, 35, 4, [255, 255, 255, 255]),
            (36, 40, 4, [255, 255, 255, 255]),
            (51, 20, 5, [255, 209, 102, 255]),
        ):
            if inside and math.hypot(x - cx, y - cy) <= radius:
                color = fill
        row.extend(color)
    rows.append(bytes(row))

png = b"\x89PNG\r\n\x1a\n"
png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
png += chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
png += chunk(b"IEND", b"")
output = Path(__file__).resolve().parents[1] / "shelter_accessibility" / "icon.png"
output.write_bytes(png)
print(f"Created {output} ({len(png)} bytes)")
