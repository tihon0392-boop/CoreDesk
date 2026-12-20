import ctypes
import struct
from pathlib import Path
from PySide6.QtCore import Qt, QBuffer, QIODevice, QRectF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QBrush, QLinearGradient

def render_app_pixmap(size: int = 256, accent_hex: str = "#3b82f6") -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)

    pad = size * 0.06
    rect = QRectF(pad, pad, size - pad * 2, size - pad * 2)
    radius = size * 0.22

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#262629"))
    grad.setColorAt(1.0, QColor("#141416"))
    p.setBrush(QBrush(grad))
    p.setPen(QPen(QColor("#3f3f46"), max(1.5, size * 0.016)))
    p.drawRoundedRect(rect, radius, radius)

    accent = QColor(accent_hex)
    bar_h = size * 0.12
    top_bar = QRectF(size * 0.22, size * 0.24, size * 0.56, bar_h)
    p.setBrush(accent)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(top_bar, bar_h * 0.45, bar_h * 0.45)

    p.setBrush(QColor("#e4e4e7"))
    left_pane = QRectF(size * 0.22, size * 0.42, size * 0.25, size * 0.34)
    p.drawRoundedRect(left_pane, size * 0.05, size * 0.05)

    p.setBrush(QColor("#71717a"))
    right_pane = QRectF(size * 0.53, size * 0.42, size * 0.25, size * 0.34)
    p.drawRoundedRect(right_pane, size * 0.05, size * 0.05)

    p.end()
    return pix

def create_app_icon(accent_hex: str = "#3b82f6") -> QIcon:
    icon = QIcon()
    for sz in (16, 20, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_app_pixmap(sz, accent_hex))
    return icon

def ensure_ico_file(ico_path: Path, accent_hex: str = "#3b82f6"):
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    sizes = [16, 32, 48, 64, 256]
    png_blobs: list[tuple[int, bytes]] = []

    for sz in sizes:
        pix = render_app_pixmap(sz, accent_hex)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        pix.save(buf, "PNG")
        png_blobs.append((sz, bytes(buf.data())))

    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = bytearray()
    body = bytearray()

    for sz, blob in png_blobs:
        w = 0 if sz >= 256 else sz
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(blob), offset)
        body += blob
        offset += len(blob)

    ico_path.write_bytes(header + bytes(entries) + bytes(body))

def apply_windows_titlebar_theme(hwnd: int, caption_hex: str, is_light: bool):
    if not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(0 if is_light else 1)
        for attr in (20, 19):
            dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark_val), ctypes.sizeof(dark_val))

        clean = caption_hex.lstrip("#")
        if len(clean) == 6:
            r, g, b = clean[0:2], clean[2:4], clean[4:6]
            colorref = ctypes.c_int(int(f"{b}{g}{r}", 16))
            dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(colorref), ctypes.sizeof(colorref))
    except Exception:
        pass
