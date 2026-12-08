import base64
import struct
import zlib

MAX_IMAGE_BYTES = 4_000_000


def sniff_image(data: bytes) -> str:
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("photo is over 4 mb")
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "image/gif"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError("use a jpeg, png, gif, or webp photo")


def data_url(data: bytes, mime: str) -> str:
    encoded = base64.standard_b64encode(data).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _chunk(tag: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + tag
        + payload
        + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    )


def control_png(seed: bytes) -> bytes:
    """a flat frame the validator expects a miner to fail.

    the color comes from the proof photo, so it is not a single file
    a miner can special-case by name. the generator is in this repo,
    so the gate catches an always-pass answer. it is not a hidden audit.
    """
    size = 32
    red = 180 + ((seed[0] if seed else 0) % 40)
    green = 180 + ((seed[1] if len(seed) > 1 else 0) % 40)
    blue = 176 + ((seed[2] if len(seed) > 2 else 0) % 40)
    raw = bytearray()
    for _y in range(size):
        raw.append(0)
        for _x in range(size):
            raw.extend((red, green, blue))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _chunk(b"IEND", b"")
    )


def sample_png(size: int = 64) -> bytes:
    """a small generated png so the demo has a file to upload.

    it is not a photo of a goal. it only proves the page and the parser.
    """
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            stripe = 18 <= y <= 28 or 40 <= x <= 48
            if stripe:
                raw.extend((28, 74, 58))
            else:
                raw.extend((232, 224, 208))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _chunk(b"IEND", b"")
    )
