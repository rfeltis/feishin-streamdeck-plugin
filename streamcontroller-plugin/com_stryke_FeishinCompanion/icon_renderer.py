import math
from typing import Optional, Tuple
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

KEY_SIZE = 144

BG_DARK = (16, 17, 24, 255)
BG_ACTIVE = (42, 34, 86, 255)
TEXT_PRIMARY = (245, 245, 250, 255)
TEXT_MUTED = (165, 168, 185, 255)
ACCENT_PURPLE = (132, 114, 255, 255)
HEART_RED = (255, 77, 109, 255)
STAR_GOLD = (247, 183, 49, 255)


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/noto/NotoSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/noto/NotoSans-Regular.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _truncate(text: str, max_chars: int) -> str:
    if not text:
        return ""
    return text if len(text) <= max_chars else text[: max_chars - 1].rstrip() + "…"


def _base_canvas(bg: Tuple[int, int, int, int] = BG_DARK, artwork: Optional[Image.Image] = None, dim: float = 0.35) -> Image.Image:
    if artwork is not None:
        img = artwork.convert("RGBA").resize((KEY_SIZE, KEY_SIZE), Image.Resampling.LANCZOS)
        if dim < 1.0:
            img = ImageEnhance.Brightness(img).enhance(dim)
        return img
    return Image.new("RGBA", (KEY_SIZE, KEY_SIZE), bg)


def render_now_playing(
    title: str,
    artist: str,
    is_playing: bool,
    progress: float,
    artwork: Optional[Image.Image] = None,
    connected: bool = True,
) -> Image.Image:
    canvas = _base_canvas(BG_DARK, artwork=artwork, dim=0.62 if artwork else 1.0)
    draw = ImageDraw.Draw(canvas, "RGBA")

    # Bottom gradient scrim for legible text
    for y in range(60, KEY_SIZE):
        alpha = int(((y - 60) / (KEY_SIZE - 60)) * 220)
        draw.line([(0, y), (KEY_SIZE, y)], fill=(10, 10, 16, alpha))

    # Small status badge top-right
    badge_color = (34, 197, 94, 230) if (connected and is_playing) else (245, 158, 11, 220) if connected else (239, 68, 68, 220)
    draw.ellipse([KEY_SIZE - 22, 10, KEY_SIZE - 10, 22], fill=badge_color)

    font_title = _load_font(17, bold=True)
    font_artist = _load_font(13, bold=False)

    t_text = _truncate(title or ("Feishin" if connected else "Offline"), 13)
    a_text = _truncate(artist or ("Nothing playing" if connected else "Disconnected"), 16)

    draw.text((10, 86), t_text, font=font_title, fill=TEXT_PRIMARY)
    draw.text((10, 107), a_text, font=font_artist, fill=TEXT_MUTED)

    # Progress bar along bottom
    bar_x0, bar_y0, bar_x1, bar_y1 = 10, 128, KEY_SIZE - 10, 134
    draw.rounded_rectangle([bar_x0, bar_y0, bar_x1, bar_y1], radius=3, fill=(255, 255, 255, 65))
    clamped = max(0.0, min(1.0, progress))
    fill_w = int((bar_x1 - bar_x0) * clamped)
    if fill_w > 3:
        draw.rounded_rectangle([bar_x0, bar_y0, bar_x0 + fill_w, bar_y1], radius=3, fill=ACCENT_PURPLE)

    return canvas


def render_play_pause(is_playing: bool, artwork: Optional[Image.Image] = None) -> Image.Image:
    canvas = _base_canvas(BG_DARK, artwork=artwork, dim=0.38 if artwork else 1.0)
    draw = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = KEY_SIZE // 2, KEY_SIZE // 2

    draw.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=(255, 255, 255, 235))
    if is_playing:
        draw.rounded_rectangle([cx - 14, cy - 18, cx - 4, cy + 18], radius=3, fill=BG_DARK)
        draw.rounded_rectangle([cx + 4, cy - 18, cx + 14, cy + 18], radius=3, fill=BG_DARK)
    else:
        draw.polygon([(cx - 11, cy - 19), (cx - 11, cy + 19), (cx + 21, cy)], fill=BG_DARK)
    return canvas


def render_skip(direction: str) -> Image.Image:
    canvas = _base_canvas(BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = KEY_SIZE // 2, KEY_SIZE // 2
    if direction == "next":
        draw.polygon([(cx - 26, cy - 22), (cx - 26, cy + 22), (cx + 6, cy)], fill=TEXT_PRIMARY)
        draw.rounded_rectangle([cx + 12, cy - 22, cx + 24, cy + 22], radius=3, fill=TEXT_PRIMARY)
    else:
        draw.rounded_rectangle([cx - 24, cy - 22, cx - 12, cy + 22], radius=3, fill=TEXT_PRIMARY)
        draw.polygon([(cx + 26, cy - 22), (cx + 26, cy + 22), (cx - 6, cy)], fill=TEXT_PRIMARY)
    return canvas


def render_favorite(is_favorite: bool) -> Image.Image:
    canvas = _base_canvas((48, 16, 28, 255) if is_favorite else BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = KEY_SIZE // 2, KEY_SIZE // 2

    pts = []
    for deg in range(0, 360, 5):
        t = math.radians(deg)
        x = 16 * (math.sin(t) ** 3)
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * 2.1, cy + y * 2.1))

    if is_favorite:
        draw.polygon(pts, fill=HEART_RED)
    else:
        draw.line(pts + [pts[0]], fill=TEXT_MUTED, width=5)
    return canvas


def render_shuffle(enabled: bool) -> Image.Image:
    canvas = _base_canvas(BG_ACTIVE if enabled else BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    color = ACCENT_PURPLE if enabled else TEXT_MUTED

    draw.line([(32, 48), (58, 48), (86, 92), (108, 92)], fill=color, width=7, joint="curve")
    draw.line([(32, 92), (58, 92), (86, 48), (108, 48)], fill=color, width=7, joint="curve")
    draw.polygon([(102, 38), (118, 48), (102, 58)], fill=color)
    draw.polygon([(102, 82), (118, 92), (102, 102)], fill=color)
    return canvas


def render_repeat(mode: str) -> Image.Image:
    active = mode in ("all", "one")
    canvas = _base_canvas(BG_ACTIVE if active else BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    color = ACCENT_PURPLE if active else TEXT_MUTED

    draw.rounded_rectangle([32, 44, 112, 98], radius=18, outline=color, width=7)
    draw.polygon([(104, 34), (120, 44), (104, 54)], fill=color)
    draw.polygon([(40, 88), (24, 98), (40, 108)], fill=color)

    if mode == "one":
        font = _load_font(26, bold=True)
        draw.text((64, 55), "1", font=font, fill=TEXT_PRIMARY)
    return canvas


def render_volume(volume: int, muted: bool, mode: str = "mute") -> Image.Image:
    canvas = _base_canvas((48, 18, 26, 255) if muted else BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    color = HEART_RED if muted else TEXT_PRIMARY

    # Speaker body
    draw.polygon([(34, 52), (54, 52), (74, 34), (74, 92), (54, 74), (34, 74)], fill=color)
    if muted:
        draw.line([(86, 48), (110, 76)], fill=HEART_RED, width=7)
        draw.line([(110, 48), (86, 76)], fill=HEART_RED, width=7)
    else:
        draw.arc([76, 44, 98, 82], start=-50, end=50, fill=color, width=6)
        if volume >= 50:
            draw.arc([84, 34, 114, 92], start=-50, end=50, fill=color, width=6)

    font = _load_font(20, bold=True)
    label = "MUTE" if muted else f"{int(volume)}%"
    if mode == "up":
        label = f"+ {int(volume)}%"
    elif mode == "down":
        label = f"- {int(volume)}%"
    draw.text((KEY_SIZE // 2, 112), label, font=font, fill=TEXT_PRIMARY, anchor="mm")
    return canvas


def render_rating(rating: int) -> Image.Image:
    canvas = _base_canvas((46, 38, 16, 255) if rating > 0 else BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = KEY_SIZE // 2, 56

    pts = []
    for i in range(10):
        r = 34 if i % 2 == 0 else 15
        angle = math.radians(-90 + i * 36)
        pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))

    if rating > 0:
        draw.polygon(pts, fill=STAR_GOLD)
    else:
        draw.line(pts + [pts[0]], fill=TEXT_MUTED, width=4)

    font = _load_font(22, bold=True)
    label = f"{rating} / 5" if rating > 0 else "Rate"
    draw.text((KEY_SIZE // 2, 114), label, font=font, fill=TEXT_PRIMARY, anchor="mm")
    return canvas


def render_launch(connected: bool, launching: bool) -> Image.Image:
    if connected:
        bg = (18, 46, 30, 255)
        color = (34, 197, 94, 255)
        label = "Running"
    elif launching:
        bg = (48, 38, 16, 255)
        color = (245, 158, 11, 255)
        label = "Starting..."
    else:
        bg = BG_ACTIVE
        color = TEXT_PRIMARY
        label = "Start"

    canvas = _base_canvas(bg)
    draw = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = KEY_SIZE // 2, 56
    r = 28
    draw.arc([cx - r, cy - r, cx + r, cy + r], start=-55, end=235, fill=color, width=7)
    draw.line([(cx, cy - r - 6), (cx, cy - 2)], fill=color, width=7)

    font = _load_font(20, bold=True)
    draw.text((KEY_SIZE // 2, 114), label, font=font, fill=TEXT_PRIMARY, anchor="mm")
    return canvas


def render_album_slot(
    title: str,
    artist: str,
    cover: Optional[Image.Image] = None,
    slot_num: int = 1,
    queued_flash: bool = False,
    flash_text: str = "Playing!",
    flash_color: tuple = (22, 163, 74, 235),
    empty_msg: Optional[str] = None,
) -> Image.Image:
    if empty_msg:
        canvas = _base_canvas(BG_DARK)
        draw = ImageDraw.Draw(canvas, "RGBA")
        font_small = _load_font(15, bold=True)
        font_sub = _load_font(13, bold=False)
        draw.text((KEY_SIZE // 2, 58), _truncate(empty_msg, 14), font=font_small, fill=TEXT_MUTED, anchor="mm")
        draw.text((KEY_SIZE // 2, 84), f"Slot {slot_num}", font=font_sub, fill=(110, 112, 130, 255), anchor="mm")
        return canvas

    canvas = _base_canvas(BG_DARK, artwork=cover, dim=0.92 if cover else 1.0)
    draw = ImageDraw.Draw(canvas, "RGBA")

    # Bottom gradient scrim for legible album title & artist
    for y in range(74, KEY_SIZE):
        alpha = int(((y - 74) / (KEY_SIZE - 74)) * 235)
        draw.line([(0, y), (KEY_SIZE, y)], fill=(8, 8, 14, alpha))

    font_title = _load_font(16, bold=True)
    font_artist = _load_font(12, bold=False)
    draw.text((8, 96), _truncate(title, 14), font=font_title, fill=TEXT_PRIMARY)
    draw.text((8, 118), _truncate(artist, 18), font=font_artist, fill=TEXT_MUTED)

    if queued_flash:
        draw.rounded_rectangle([14, 14, KEY_SIZE - 14, 48], radius=12, fill=flash_color)
        font_badge = _load_font(16, bold=True)
        draw.text((KEY_SIZE // 2, 31), flash_text, font=font_badge, fill=(255, 255, 255, 255), anchor="mm")

    return canvas


def render_browser_dial(title: str, subtitle: str, highlight: bool = True) -> Image.Image:
    canvas = _base_canvas(BG_ACTIVE if highlight else BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rounded_rectangle([8, 8, KEY_SIZE - 8, KEY_SIZE - 8], radius=18, outline=ACCENT_PURPLE, width=3)

    font_top = _load_font(14, bold=False)
    font_main = _load_font(19, bold=True)

    # Split multi-word title cleanly onto two lines if needed
    words = title.split(" ")
    if len(words) == 2:
        draw.text((KEY_SIZE // 2, 46), words[0], font=font_main, fill=TEXT_PRIMARY, anchor="mm")
        draw.text((KEY_SIZE // 2, 70), words[1], font=font_main, fill=TEXT_PRIMARY, anchor="mm")
    else:
        draw.text((KEY_SIZE // 2, 58), _truncate(title, 12), font=font_main, fill=TEXT_PRIMARY, anchor="mm")

    draw.text((KEY_SIZE // 2, 108), _truncate(subtitle, 16), font=font_top, fill=TEXT_MUTED, anchor="mm")
    return canvas


def render_plugin_icon() -> Image.Image:
    canvas = Image.new("RGBA", (256, 256), (24, 20, 48, 255))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rounded_rectangle([12, 12, 244, 244], radius=48, fill=(88, 72, 224, 255))
    draw.ellipse([54, 54, 202, 202], outline=(255, 255, 255, 90), width=12)
    draw.polygon([(104, 84), (104, 172), (176, 128)], fill=(255, 255, 255, 255))
    return canvas
