#!/usr/bin/env python3
"""Generate Bastet PWA icons (own asset, no third-party artwork).

Pure stdlib: a tiny PNG writer (zlib + struct) plus per-pixel drawing.
Colors come from replica/design/tokens.css so the icon stays in the design
system (dark surface + amber accent).

Usage:  python tools/make_icons.py
Writes: app/ui/icons/icon-192.png
        app/ui/icons/icon-512.png
        app/ui/icons/icon-maskable-512.png
        app/ui/icons/apple-touch-icon-180.png
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

# --- palette (replica/design/tokens.css) ------------------------------------
BG = (0x14, 0x16, 0x1A)
SURFACE = (0x1C, 0x1F, 0x24)
ACCENT = (0xB9, 0x7A, 0x1E)
ACCENT_STRONG = (0xD9, 0x9A, 0x2B)
TEXT = (0xF2, 0xF4, 0xF7)

OUT_DIR = Path(__file__).resolve().parent.parent / "app" / "ui" / "icons"


def write_png(path: Path, width: int, height: int, rows: list[list[tuple]]) -> None:
    raw = bytearray()
    for row in rows:
        raw.append(0)  # filter type 0 (None)
        for px in row:
            raw.extend(px)

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def lerp(a: int, b: int, t: float) -> int:
    return int(round(a + (b - a) * max(0.0, min(1.0, t))))


def mix(c1: tuple, c2: tuple, t: float) -> tuple:
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


def in_triangle(px: float, py: float, a: tuple, b: tuple, c: tuple) -> bool:
    def sign(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])

    d1 = sign((px, py), a, b)
    d2 = sign((px, py), b, c)
    d3 = sign((px, py), c, a)
    has_neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    has_pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (has_neg and has_pos)


def in_ellipse(px: float, py: float, cx: float, cy: float, rx: float, ry: float) -> bool:
    return ((px - cx) / rx) ** 2 + ((py - cy) / ry) ** 2 <= 1.0


def draw_icon(size: int, padding: float = 0.0, squircle: bool = True) -> list[list[tuple]]:
    """Rounded accent tile with a dark cat head (Bastet) and light eyes."""
    n = float(size)
    inset = n * padding
    s = n - 2 * inset
    cx = inset + s / 2
    cy = inset + s * 0.54
    r = s * 0.26
    ear_h = r * 1.18
    ear_w = r * 0.52
    corner = s * 0.225

    left_ear_a = (cx - r * 0.78, cy - r * 0.62 - ear_h)
    left_ear_b = (cx - r * 1.02, cy - r * 0.02)
    left_ear_c = (cx - r * 0.78 + ear_w * 2, cy - r * 0.02 - ear_h * 0.62)
    right_ear_a = (cx + r * 0.78, cy - r * 0.62 - ear_h)
    right_ear_b = (cx + r * 1.02, cy - r * 0.02)
    right_ear_c = (cx + r * 0.78 - ear_w * 2, cy - r * 0.02 - ear_h * 0.62)

    rows: list[list[tuple]] = []
    for y in range(size):
        row: list[tuple] = []
        for x in range(size):
            fx, fy = x + 0.5, y + 0.5
            # --- tile background -------------------------------------------
            if squircle:
                dx = max(inset + corner - fx, 0.0, fx - (inset + s - corner))
                dy = max(inset + corner - fy, 0.0, fy - (inset + s - corner))
                inside = (dx * dx + dy * dy) <= corner * corner
            else:
                inside = True
            if not inside:
                row.append((0, 0, 0, 0))
                continue
            gx = (fx - inset - s * 0.35) / (s * 1.25)
            gy = (fy - inset - s * 0.35) / (s * 1.25)
            dist = math.sqrt(gx * gx + gy * gy)
            bg = mix(ACCENT_STRONG, ACCENT, min(1.0, dist * 1.15))
            px = bg

            # --- cat head --------------------------------------------------
            head = in_ellipse(fx, fy, cx, cy, r * 0.98, r * 0.92)
            ear_l = in_triangle(fx, fy, left_ear_a, left_ear_b, left_ear_c)
            ear_r = in_triangle(fx, fy, right_ear_a, right_ear_b, right_ear_c)
            if head or ear_l or ear_r:
                px = SURFACE
            # --- eyes ------------------------------------------------------
            if in_ellipse(fx, fy, cx - r * 0.40, cy - r * 0.10, r * 0.155, r * 0.21) or \
               in_ellipse(fx, fy, cx + r * 0.40, cy - r * 0.10, r * 0.155, r * 0.21):
                px = TEXT
            # --- nose ------------------------------------------------------
            if in_triangle(fx, fy,
                           (cx - r * 0.11, cy + r * 0.20),
                           (cx + r * 0.11, cy + r * 0.20),
                           (cx, cy + r * 0.38)):
                px = ACCENT_STRONG
            row.append((px[0], px[1], px[2], 255))
        rows.append(row)
    return rows


def main() -> None:
    jobs = [
        ("icon-192.png", 192, 0.0, True),
        ("icon-512.png", 512, 0.0, True),
        ("icon-maskable-512.png", 512, 0.12, True),
        ("apple-touch-icon-180.png", 180, 0.0, False),
    ]
    for name, size, pad, squircle in jobs:
        path = OUT_DIR / name
        write_png(path, size, size, draw_icon(size, pad, squircle))
        print(f"{path} ({size}x{size}, {path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
