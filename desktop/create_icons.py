"""Regenerate macOS and Windows icons from assets/icon.png on macOS."""
from pathlib import Path
import struct
import subprocess
import tempfile
import math
import zlib

ASSETS = Path(__file__).resolve().parent / "assets"


def resize(source, destination, size):
    subprocess.run([
        "sips", "-z", str(size), str(size), str(source),
        "--out", str(destination),
    ], check=True, stdout=subprocess.DEVNULL)


def read_pixels(path):
    """Read an 8-bit RGB or RGBA PNG written by sips."""
    data = path.read_bytes()
    position = 8
    compressed = bytearray()
    while position < len(data):
        length = struct.unpack_from(">I", data, position)[0]
        kind = data[position + 4:position + 8]
        chunk = data[position + 8:position + 8 + length]
        if kind == b"IHDR":
            width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            compressed.extend(chunk)
        position += length + 12
    if depth != 8 or color not in (2, 6) or interlace:
        raise ValueError("Expected a non-interlaced 8-bit RGB or RGBA PNG")
    channels = 3 if color == 2 else 4
    raw = zlib.decompress(compressed)
    stride = width * channels
    previous = bytearray(stride)
    rows = []
    for y in range(height):
        start = y * (stride + 1)
        filtering = raw[start]
        row = bytearray(raw[start + 1:start + 1 + stride])
        for x in range(stride):
            left = row[x - channels] if x >= channels else 0
            above = previous[x]
            corner = previous[x - channels] if x >= channels else 0
            if filtering == 1:
                predictor = left
            elif filtering == 2:
                predictor = above
            elif filtering == 3:
                predictor = (left + above) // 2
            elif filtering == 4:
                p = left + above - corner
                distances = (abs(p - left), abs(p - above), abs(p - corner))
                predictor = (left, above, corner)[distances.index(min(distances))]
            elif filtering == 0:
                predictor = 0
            else:
                raise ValueError("Unsupported PNG filter")
            row[x] = (row[x] + predictor) & 255
        rows.append(row)
        previous = row
    return width, height, channels, rows


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def round_icon(root):
    # Leave a transparent margin and use a smoothly antialiased rounded square.
    scaled = root / "scaled.png"
    resize(ASSETS / "icon.png", scaled, 864)
    width, height, channels, rows = read_pixels(scaled)
    canvas, margin, radius = 1024, 80, 190
    output = bytearray()
    for y in range(canvas):
        output.append(0)
        for x in range(canvas):
            if not (margin <= x < margin + width and margin <= y < margin + height):
                output.extend((0, 0, 0, 0))
                continue
            sx, sy = x - margin, y - margin
            dx = max(radius - (sx + 0.5), 0, sx + 0.5 - (width - radius))
            dy = max(radius - (sy + 0.5), 0, sy + 0.5 - (height - radius))
            coverage = max(0, min(1, radius + 0.5 - math.hypot(dx, dy)))
            pixel = rows[sy][sx * channels:(sx + 1) * channels]
            alpha = pixel[3] if channels == 4 else 255
            output.extend((*pixel[:3], round(alpha * coverage)))
    header = struct.pack(">IIBBBBB", canvas, canvas, 8, 6, 0, 0, 0)
    result = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
              + png_chunk(b"IDAT", zlib.compress(output, 9)) + png_chunk(b"IEND", b""))
    path = ASSETS / "icon-rounded.png"
    path.write_bytes(result)
    return path


def main():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        rounded = round_icon(root)
        images = {}
        for size in (16, 32, 48, 64, 128, 256, 512, 1024):
            image = root / f"{size}.png"
            if size == 1024:
                image.write_bytes(rounded.read_bytes())
            else:
                resize(rounded, image, size)
            images[size] = image.read_bytes()
        chunks = []
        for code, size in ((b"icp4", 16), (b"icp5", 32), (b"icp6", 64),
                           (b"ic07", 128), (b"ic08", 256), (b"ic09", 512),
                           (b"ic10", 1024), (b"ic11", 32), (b"ic12", 64),
                           (b"ic13", 256), (b"ic14", 512)):
            data = images[size]
            chunks.append(code + struct.pack(">I", len(data) + 8) + data)
        payload = b"".join(chunks)
        (ASSETS / "icon.icns").write_bytes(b"icns" + struct.pack(">I", len(payload) + 8) + payload)

        sizes = (16, 32, 48, 64, 128, 256)
        offset = 6 + 16 * len(sizes)
        entries = []
        for size in sizes:
            data = images[size]
            entries.append(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0,
                                       1, 32, len(data), offset))
            offset += len(data)
        (ASSETS / "icon.ico").write_bytes(
            struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(entries)
            + b"".join(images[size] for size in sizes)
        )


if __name__ == "__main__":
    main()
