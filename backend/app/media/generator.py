"""Deterministic pure-Pillow procedural HK manga cover & RTL page generator."""

from __future__ import annotations

import hashlib
import math
import random
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from backend.app.db.connection import db_session, utc_now_iso
from backend.app.db.seed import seed_database

COVER_SIZE = (640, 920)
SINGLE_PAGE_SIZE = (896, 1280)
SPREAD_PAGE_SIZE = (1792, 1280)
DEFAULT_PAGES_PER_CHAPTER = 6

FONT_PATHS: dict[str, tuple[tuple[str, int], ...]] = {
    "sans_bold": (
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 4),
        ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    ),
    "sans_regular": (
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 4),
        ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
    ),
    "serif_bold": (
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 4),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 4),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 0),
    ),
    "serif_regular": (
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 4),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 4),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", 0),
    ),
}

SERIES_THEMES: dict[str, dict[str, Any]] = {
    "neon-kowloon-blade": {
        "motif": "harbour_blade",
        "bg_top": (18, 22, 52),
        "bg_bottom": (132, 24, 58),
        "accent": (255, 78, 120),
        "accent_2": (68, 232, 255),
        "neon_signs": ("維港", "九龍", "劍道", "漫港", "正版"),
        "sfx": ("閃──!!", "轟!!", "錚──!", "疾風!!"),
        "dialogues": (
            ("九龍嘅霓虹，唔會熄滅！", "拔刀吧，維港光刃！"),
            ("前面就係旺角天橋⋯⋯", "數碼幻影追上嚟喇！"),
            ("師父留低嘅劍式，我記得！", "呢一斬，守護香港記憶！"),
            ("睇清楚喇——正版授權之光！", "天星渡輪見證今夜決戰！"),
        ),
    },
    "tramway-sakura-diary": {
        "motif": "tramway_sakura",
        "bg_top": (42, 92, 118),
        "bg_bottom": (238, 156, 134),
        "accent": (255, 214, 152),
        "accent_2": (255, 178, 198),
        "neon_signs": ("叮叮", "冰室", "奶茶", "灣仔", "書店"),
        "sfx": ("叮叮──♪", "嘩──", "暖呼呼", "沙沙…"),
        "dialogues": (
            ("早安，灣仔嘅叮叮車！", "今日上層車頭仲有位呀！"),
            ("老細，唔該一杯熱奶茶！", "新鮮出爐菠蘿油最正！"),
            ("京都嘅櫻花同香港海風⋯⋯", "全部都要畫落速寫本度！"),
            ("黃昏嘅維園好溫柔呀。", "多謝你陪我搭呢程電車。"),
        ),
    },
    "harbour-phantom-casebook": {
        "motif": "mtr_phantom",
        "bg_top": (15, 28, 38),
        "bg_bottom": (34, 88, 96),
        "accent": (90, 228, 218),
        "accent_2": (232, 192, 96),
        "neon_signs": ("港鐵", "尾班車", "中環", "太平山", "怪談"),
        "sfx": ("轟隆隆…", "滴答…", "喀嚓!", "嘶──"),
        "dialogues": (
            ("尾班車已經過咗零時⋯⋯", "點解呢個月台仲著緊燈？"),
            ("霧鎖太平山，鐘聲停咗。", "所有線索都指向維港！"),
            ("唔好回頭，聽清楚腳步聲。", "真相就藏喺舊戲院膠片裡。"),
            ("霧島偵探，你睇到未？", "海霧之中⋯⋯第七艘船出現喇！"),
        ),
    },
    "midnight-shinjuku-noir": {
        "motif": "shinjuku_noir",
        "bg_top": (16, 12, 24),
        "bg_bottom": (72, 18, 48),
        "accent": (235, 62, 128),
        "accent_2": (186, 196, 214),
        "neon_signs": ("新宿", "上環", "暗巷", "深夜", "暗影"),
        "sfx": ("沙沙沙…", "砰──!!", "靜默…", "嚓!!"),
        "dialogues": (
            ("暴雨沖唔走新宿嘅舊帳。", "上環古董店仲留住密碼。"),
            ("呢場交易，無人可以全身而退。", "霓虹倒影下面全係雙面證人。"),
            ("天台風好大，封信你睇過未？", "黎明之前，一切必須了斷。"),
            ("黑白之間，只有真相唔會講大話。", "香港第二類分級正版示範作。"),
        ),
    },
}

DEFAULT_THEME = SERIES_THEMES["neon-kowloon-blade"]


@lru_cache(maxsize=64)
def _load_font(style: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = FONT_PATHS.get(style, FONT_PATHS["sans_regular"])
    for path_str, index in candidates:
        if Path(path_str).is_file():
            try:
                return ImageFont.truetype(path_str, size=size, index=index)
            except OSError:
                continue
    return ImageFont.load_default()


def _tile_exponentially(tile: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Fast pure-Pillow tiling via exponential doubling."""
    canvas = tile.copy()
    while canvas.width < target_w:
        new_w = min(canvas.width * 2, target_w)
        nxt = Image.new(canvas.mode, (new_w, canvas.height))
        nxt.paste(canvas, (0, 0))
        nxt.paste(canvas, (canvas.width, 0))
        canvas = nxt
    while canvas.height < target_h:
        new_h = min(canvas.height * 2, target_h)
        nxt = Image.new(canvas.mode, (canvas.width, new_h))
        nxt.paste(canvas, (0, 0))
        nxt.paste(canvas, (0, canvas.height))
        canvas = nxt
    return canvas.crop((0, 0, target_w, target_h))


@lru_cache(maxsize=8)
def _get_screentone_sheet(kind: str) -> Image.Image:
    """Pre-bake 1792x1280 halftone/hatch screentone sheets once per process."""
    w, h = SPREAD_PAGE_SIZE
    if kind == "dots_light":
        tile = Image.new("RGB", (8, 8), (246, 246, 248))
        d = ImageDraw.Draw(tile)
        d.ellipse((2, 2, 5, 5), fill=(210, 212, 218))
        return _tile_exponentially(tile, w, h)
    if kind == "dots_med":
        tile = Image.new("RGB", (8, 8), (235, 236, 240))
        d = ImageDraw.Draw(tile)
        d.ellipse((1, 1, 6, 6), fill=(158, 162, 170))
        return _tile_exponentially(tile, w, h)
    if kind == "dots_dark":
        tile = Image.new("RGB", (6, 6), (205, 208, 214))
        d = ImageDraw.Draw(tile)
        d.ellipse((1, 1, 5, 5), fill=(88, 92, 102))
        return _tile_exponentially(tile, w, h)
    # hatch_diag
    tile = Image.new("RGB", (12, 12), (232, 234, 238))
    d = ImageDraw.Draw(tile)
    d.line((0, 11, 11, 0), fill=(120, 124, 134), width=2)
    return _tile_exponentially(tile, w, h)


def _deterministic_seed(key: str) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16)


def compute_scramble_seed(slug: str, chapter_number: int, page_number: int) -> int:
    """Deterministic positive 31-bit scramble seed safe for SQLite, Python, and JS."""
    raw = _deterministic_seed(f"{slug}:ch{chapter_number}:p{page_number}")
    return (raw & 0x7FFFFFFF) or 1


def _draw_vertical_gradient(
    img: Image.Image,
    top_rgb: tuple[int, int, int],
    bottom_rgb: tuple[int, int, int],
) -> None:
    w, h = img.size
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_rgb[0] + (bottom_rgb[0] - top_rgb[0]) * t)
        g = int(top_rgb[1] + (bottom_rgb[1] - top_rgb[1]) * t)
        b = int(top_rgb[2] + (bottom_rgb[2] - top_rgb[2]) * t)
        draw.line((0, y, w, y), fill=(r, g, b))


def _draw_harbour_skyline(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    rng: random.Random,
    *,
    silhouette_color: tuple[int, int, int] = (24, 26, 34),
    window_color: tuple[int, int, int] = (240, 242, 246),
) -> None:
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = y1 - y0
    horizon_y = y0 + int(h * 0.78)

    # Skyscrapers
    cx = x0 + 6
    while cx < x1 - 12:
        bw = rng.randint(max(22, w // 14), max(38, w // 7))
        bh = rng.randint(int(h * 0.22), int(h * 0.62))
        bx1 = min(x1 - 4, cx + bw)
        by0 = max(y0 + 10, horizon_y - bh)
        draw.rectangle((cx, by0, bx1, horizon_y), fill=silhouette_color)
        # Occasional stepped spire (IFC / BOC vibe)
        if rng.random() > 0.55 and (bx1 - cx) >= 24:
            mid = (cx + bx1) // 2
            draw.polygon([(cx + 4, by0), (mid, max(y0 + 6, by0 - 26)), (bx1 - 4, by0)], fill=silhouette_color)
        # Lit windows
        wy = by0 + 10
        while wy < horizon_y - 10:
            wx = cx + 6
            while wx < bx1 - 8:
                if rng.random() > 0.45:
                    draw.rectangle((wx, wy, wx + 4, wy + 5), fill=window_color)
                wx += 10
            wy += 14
        cx += bw + rng.randint(4, 10)

    # Harbour water reflections
    draw.rectangle((x0, horizon_y, x1, y1), fill=(48, 52, 62))
    for row in range(horizon_y + 8, y1 - 6, 10):
        seg_x = x0 + rng.randint(8, 36)
        while seg_x < x1 - 24:
            seg_len = rng.randint(18, 60)
            draw.line((seg_x, row, min(x1 - 8, seg_x + seg_len), row), fill=(215, 220, 228), width=2)
            seg_x += seg_len + rng.randint(14, 38)


def _draw_neon_sign(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    *,
    border_color: tuple[int, int, int] = (20, 20, 24),
    fill_color: tuple[int, int, int] = (252, 252, 252),
    text_color: tuple[int, int, int] = (18, 18, 22),
    font_size: int = 24,
) -> None:
    font = _load_font("sans_bold", font_size)
    bbox = font.getbbox(text)
    tw = int(bbox[2] - bbox[0])
    th = int(bbox[3] - bbox[1])
    pad_x, pad_y = 12, 8
    rect = (x, y, x + tw + pad_x * 2, y + th + pad_y * 2)
    draw.rounded_rectangle(rect, radius=6, fill=fill_color, outline=border_color, width=3)
    draw.rounded_rectangle(
        (rect[0] + 4, rect[1] + 4, rect[2] - 4, rect[3] - 4),
        radius=4,
        outline=border_color,
        width=1,
    )
    draw.text((x + pad_x - bbox[0], y + pad_y - bbox[1]), text, font=font, fill=text_color)


def _draw_speed_lines(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    rng: random.Random,
    *,
    count: int = 38,
    color: tuple[int, int, int] = (24, 24, 28),
) -> None:
    x0, y0, x1, y1 = box
    cx = (x0 + x1) // 2 + rng.randint(-40, 40)
    cy = (y0 + y1) // 2 + rng.randint(-30, 30)
    max_r = int(math.hypot(x1 - x0, y1 - y0) * 0.65)
    min_r = max(48, min(x1 - x0, y1 - y0) // 4)
    for _ in range(count):
        ang = rng.uniform(0, math.tau)
        r0 = rng.randint(min_r, min_r + 60)
        r1 = max_r
        px0 = int(cx + math.cos(ang) * r0)
        py0 = int(cy + math.sin(ang) * r0)
        px1 = int(cx + math.cos(ang) * r1)
        py1 = int(cy + math.sin(ang) * r1)
        draw.line((px0, py0, px1, py1), fill=color, width=rng.choice((1, 2, 3)))


def _draw_character_silhouette(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    rng: random.Random,
    *,
    facing_left: bool = True,
) -> None:
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = y1 - y0
    cx = x0 + int(w * (0.58 if facing_left else 0.42))
    head_r = max(24, min(w, h) // 7)
    head_cy = y0 + int(h * 0.44)

    # Shoulders / coat silhouette
    shoulder_poly = [
        (cx - head_r * 2.2, y1),
        (cx - head_r * 1.5, head_cy + head_r + 14),
        (cx + head_r * 1.5, head_cy + head_r + 14),
        (cx + head_r * 2.3, y1),
    ]
    draw.polygon(shoulder_poly, fill=(22, 24, 30), outline=(250, 250, 250))

    # Flowing scarf / collar accent
    scarf_dir = -1 if facing_left else 1
    draw.polygon(
        [
            (cx - head_r, head_cy + head_r + 4),
            (cx + head_r, head_cy + head_r + 4),
            (cx + scarf_dir * head_r * 2.4, head_cy + head_r + 36),
            (cx + scarf_dir * head_r * 1.7, head_cy + head_r + 54),
        ],
        fill=(70, 74, 86),
        outline=(20, 20, 24),
    )

    # Head & manga hair spikes
    draw.ellipse(
        (cx - head_r, head_cy - head_r, cx + head_r, head_cy + head_r),
        fill=(248, 248, 250),
        outline=(20, 20, 24),
        width=3,
    )
    hair_pts = [
        (cx - head_r - 6, head_cy - 2),
        (cx - head_r, head_cy - head_r - 8),
        (cx - head_r // 3, head_cy - head_r - 16),
        (cx + head_r // 3, head_cy - head_r - 12),
        (cx + head_r + 4, head_cy - head_r // 2),
        (cx + head_r + 8, head_cy + 4),
        (cx + head_r // 2, head_cy - head_r // 3),
        (cx - head_r // 4, head_cy - head_r // 4),
    ]
    draw.polygon(hair_pts, fill=(20, 22, 28))

    # Expressive manga eyes
    eye_shift = -6 if facing_left else 6
    eye_y = head_cy + 2
    for ex in (cx - head_r // 3 + eye_shift, cx + head_r // 3 + eye_shift):
        draw.rectangle((ex - 5, eye_y - 3, ex + 5, eye_y + 4), fill=(18, 20, 26))
        draw.rectangle((ex - 2, eye_y - 2, ex + 1, eye_y), fill=(255, 255, 255))
    # Subtle mouth
    draw.line((cx - 5 + eye_shift, head_cy + head_r // 2, cx + 6 + eye_shift, head_cy + head_r // 2), fill=(24, 24, 28), width=2)


def _draw_tram_or_tunnel(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    motif: str,
) -> None:
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = y1 - y0
    cx = (x0 + x1) // 2
    vy = y0 + int(h * 0.42)

    if motif == "tramway_sakura":
        # Double-decker HK tram ("叮叮")
        tw = min(w - 60, 220)
        th = min(h - 60, 260)
        tx0 = cx - tw // 2
        ty0 = y1 - th - 16
        tx1 = tx0 + tw
        ty1 = y1 - 16
        draw.rounded_rectangle((tx0, ty0, tx1, ty1), radius=14, fill=(245, 245, 248), outline=(22, 22, 26), width=4)
        mid_y = ty0 + th // 2
        draw.line((tx0, mid_y, tx1, mid_y), fill=(22, 22, 26), width=4)
        # Upper & lower deck windows
        for wy in (ty0 + 18, mid_y + 18):
            draw.rectangle((tx0 + 16, wy, tx1 - 16, wy + th // 3 - 8), fill=(195, 202, 212), outline=(22, 22, 26), width=2)
        # Headlight & destination board
        draw.ellipse((cx - 12, ty1 - 30, cx + 12, ty1 - 6), fill=(255, 255, 255), outline=(22, 22, 26), width=3)
        draw.line((cx, ty0 - 24, cx, ty0), fill=(22, 22, 26), width=3)
        # Sakura petals
        for dx, dy in ((-110, -40), (95, -60), (-80, 45), (120, 25)):
            px, py = cx + dx, vy + dy
            draw.ellipse((px - 7, py - 4, px + 7, py + 4), fill=(255, 255, 255), outline=(40, 40, 46), width=1)
    else:
        # MTR tunnel vanishing perspective + glowing train headlights
        for scale in (0.46, 0.34, 0.22):
            rx = int(w * scale)
            ry = int(h * scale)
            draw.arc((cx - rx, vy - ry, cx + rx, vy + ry), start=180, end=360, fill=(26, 28, 34), width=3)
        # Rails
        draw.line((cx - 18, vy + 24, x0 + 30, y1), fill=(22, 24, 30), width=4)
        draw.line((cx + 18, vy + 24, x1 - 30, y1), fill=(22, 24, 30), width=4)
        # Train front silhouette
        tr_w = max(72, w // 4)
        tr_h = max(84, h // 3)
        draw.rounded_rectangle(
            (cx - tr_w // 2, vy - tr_h // 3, cx + tr_w // 2, vy + tr_h * 2 // 3),
            radius=12,
            fill=(26, 28, 36),
            outline=(250, 250, 252),
            width=3,
        )
        # Twin headlights
        draw.ellipse((cx - tr_w // 3, vy + tr_h // 4, cx - tr_w // 3 + 16, vy + tr_h // 4 + 16), fill=(255, 255, 255))
        draw.ellipse((cx + tr_w // 3 - 16, vy + tr_h // 4, cx + tr_w // 3, vy + tr_h // 4 + 16), fill=(255, 255, 255))


def _draw_speech_bubble(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    *,
    spiky: bool = False,
) -> None:
    x0, y0, x1, y1 = box
    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2
    rx = max(30, (x1 - x0) // 2)
    ry = max(24, (y1 - y0) // 2)

    if spiky:
        pts: list[tuple[float, float]] = []
        spikes = 16
        for i in range(spikes * 2):
            ang = (i / (spikes * 2)) * math.tau
            rad_x = rx * (1.08 if i % 2 == 0 else 0.84)
            rad_y = ry * (1.08 if i % 2 == 0 else 0.84)
            pts.append((cx + math.cos(ang) * rad_x, cy + math.sin(ang) * rad_y))
        draw.polygon(pts, fill=(255, 255, 255), outline=(18, 18, 22))
    else:
        draw.ellipse((x0, y0, x1, y1), fill=(255, 255, 255), outline=(18, 18, 22), width=3)
        # Speech tail
        draw.polygon(
            [(cx - 10, y1 - 4), (cx + 12, y1 - 4), (cx - 18, y1 + 18)],
            fill=(255, 255, 255),
            outline=(18, 18, 22),
        )
        draw.line((cx - 8, y1 - 4, cx + 10, y1 - 4), fill=(255, 255, 255), width=4)

    font = _load_font("sans_bold" if spiky else "sans_regular", 20 if spiky else 19)
    # Wrap Chinese text cleanly into 1-2 lines
    max_chars = max(5, (x1 - x0 - 36) // 20)
    lines = [text[i : i + max_chars] for i in range(0, len(text), max_chars)][:3]
    line_h = 26
    total_h = len(lines) * line_h
    start_y = cy - total_h // 2
    for idx, line in enumerate(lines):
        bbox = font.getbbox(line)
        lw = int(bbox[2] - bbox[0])
        draw.text((cx - lw // 2 - bbox[0], start_y + idx * line_h - bbox[1]), line, font=font, fill=(16, 16, 20))


def _draw_narration_box(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
) -> None:
    font = _load_font("serif_regular", 18)
    bbox = font.getbbox(text)
    tw = int(bbox[2] - bbox[0])
    th = int(bbox[3] - bbox[1])
    pad_x, pad_y = 14, 10
    draw.rectangle((x, y, x + tw + pad_x * 2, y + th + pad_y * 2), fill=(255, 255, 255), outline=(18, 18, 22), width=3)
    draw.text((x + pad_x - bbox[0], y + pad_y - bbox[1]), text, font=font, fill=(18, 18, 22))


def _render_panel(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    *,
    theme: dict[str, Any],
    panel_kind: str,
    rng: random.Random,
    dialogue: str | None = None,
    sfx: str | None = None,
    narration: str | None = None,
    spiky_bubble: bool = False,
) -> None:
    x0, y0, x1, y1 = box
    pw, ph = x1 - x0, y1 - y0
    if pw < 40 or ph < 40:
        return

    # 1. Paste pre-baked halftone screentone into panel
    tone_kind = rng.choice(("dots_light", "dots_med", "dots_dark", "hatch_diag"))
    sheet = _get_screentone_sheet(tone_kind)
    crop_x = rng.randint(0, max(0, sheet.width - pw))
    crop_y = rng.randint(0, max(0, sheet.height - ph))
    panel_img = sheet.crop((crop_x, crop_y, crop_x + pw, crop_y + ph)).copy()
    pdraw = ImageDraw.Draw(panel_img)
    local_box = (0, 0, pw, ph)

    # 2. Render scene motif
    if panel_kind == "skyline":
        _draw_harbour_skyline(pdraw, local_box, rng)
        sign_text = rng.choice(theme["neon_signs"])
        _draw_neon_sign(pdraw, max(12, pw - 140), 16, sign_text)
    elif panel_kind == "action":
        _draw_speed_lines(pdraw, local_box, rng, count=42)
        # Dramatic slash arc
        pdraw.polygon(
            [(int(pw * 0.12), int(ph * 0.78)), (int(pw * 0.52), int(ph * 0.42)), (int(pw * 0.90), int(ph * 0.16)), (int(pw * 0.58), int(ph * 0.50))],
            fill=(255, 255, 255),
            outline=(18, 18, 22),
        )
        _draw_character_silhouette(pdraw, local_box, rng, facing_left=rng.choice((True, False)))
    elif panel_kind == "transit":
        _draw_tram_or_tunnel(pdraw, local_box, theme["motif"])
        sign_text = rng.choice(theme["neon_signs"])
        _draw_neon_sign(pdraw, 14, 14, sign_text, font_size=20)
    else:
        # Character close-up / noir rain
        if theme["motif"] == "shinjuku_noir":
            for _ in range(45):
                rx = rng.randint(0, pw)
                ry = rng.randint(0, ph)
                pdraw.line((rx, ry, rx - 14, ry + 42), fill=(72, 76, 86), width=1)
        _draw_character_silhouette(pdraw, local_box, rng, facing_left=rng.choice((True, False)))

    # 3. Dialogue bubble
    if dialogue:
        bw = min(pw - 32, max(180, int(pw * 0.54)))
        bh = min(ph - 48, 108)
        bx0 = 14 if rng.random() > 0.5 else max(14, pw - bw - 14)
        by0 = 14
        _draw_speech_bubble(pdraw, (bx0, by0, bx0 + bw, by0 + bh), dialogue, spiky=spiky_bubble)

    # 4. Narration caption
    if narration:
        _draw_narration_box(pdraw, 14, max(14, ph - 58), narration)

    # 5. Stroked manga SFX
    if sfx:
        sfx_font = _load_font("sans_bold", min(64, max(36, pw // 11)))
        sbbox = sfx_font.getbbox(sfx)
        sw = int(sbbox[2] - sbbox[0])
        sx = max(16, min(pw - sw - 16, rng.randint(16, max(17, pw - sw - 16))))
        sy = max(16, ph - int(sbbox[3] - sbbox[1]) - 28)
        pdraw.text(
            (sx, sy),
            sfx,
            font=sfx_font,
            fill=(18, 18, 22),
            stroke_width=5,
            stroke_fill=(255, 255, 255),
        )

    # 6. Crisp black ink panel border
    pdraw.rectangle((0, 0, pw - 1, ph - 1), outline=(14, 14, 18), width=4)
    canvas.paste(panel_img, (x0, y0))


def render_series_cover(
    *,
    slug: str,
    title_zh_hk: str,
    title_en: str,
    title_ja: str,
    author_zh_hk: str,
    coiao_class: str,
    license_id: str,
) -> Image.Image:
    """Render a deterministic 640x920 tankōbon-style manga cover."""
    theme = SERIES_THEMES.get(slug, DEFAULT_THEME)
    rng = random.Random(_deterministic_seed(f"cover:{slug}"))

    img = Image.new("RGB", COVER_SIZE, theme["bg_top"])
    _draw_vertical_gradient(img, theme["bg_top"], theme["bg_bottom"])
    draw = ImageDraw.Draw(img)
    w, h = COVER_SIZE

    # Subtle halftone dot texture band
    for y in range(60, h - 80, 18):
        for x in range(20, w - 20, 18):
            if (x + y) % 36 == 0:
                draw.ellipse((x, y, x + 3, y + 3), fill=(255, 255, 255))

    # Central HK artwork frame
    art_box = (44, 210, w - 44, h - 220)
    draw.rectangle((art_box[0] - 6, art_box[1] - 6, art_box[2] + 6, art_box[3] + 6), fill=(250, 250, 252))
    draw.rectangle(art_box, fill=(236, 238, 244))
    _draw_harbour_skyline(draw, art_box, rng, silhouette_color=(20, 24, 38), window_color=theme["accent_2"])
    _draw_character_silhouette(draw, (art_box[0] + 40, art_box[1] + 50, art_box[2] - 40, art_box[3]), rng, facing_left=True)
    _draw_neon_sign(draw, art_box[2] - 135, art_box[1] + 20, theme["neon_signs"][0], border_color=theme["accent"], font_size=26)
    draw.rectangle(art_box, outline=(18, 20, 26), width=4)

    # Top bar: Official License 正版授權 & COIAO badge
    badge_font = _load_font("sans_bold", 20)
    draw.rounded_rectangle((36, 32, 232, 74), radius=8, fill=theme["accent"])
    draw.text((52, 40), "漫港 正版授權", font=badge_font, fill=(255, 255, 255))

    coiao_label = {
        "CLASS_I": "第I類 普遍適宜",
        "CLASS_15": "15+ 青少年",
        "CLASS_II_18": "第II類 18+",
    }.get(coiao_class, coiao_class)
    coiao_fill = (212, 38, 64) if coiao_class == "CLASS_II_18" else (30, 36, 54)
    draw.rounded_rectangle((w - 208, 32, w - 36, 74), radius=8, fill=coiao_fill, outline=(255, 255, 255), width=2)
    draw.text((w - 194, 41), coiao_label, font=_load_font("sans_bold", 18), fill=(255, 255, 255))

    # Main zh-HK title
    title_font = _load_font("sans_bold", 54)
    draw.text(
        (40, 102),
        title_zh_hk,
        font=title_font,
        fill=(255, 255, 255),
        stroke_width=4,
        stroke_fill=(14, 16, 26),
    )

    # Japanese & English titles + Author + License ID footer
    ja_font = _load_font("serif_bold", 24)
    en_font = _load_font("sans_bold", 22)
    meta_font = _load_font("sans_regular", 18)

    draw.text((44, h - 196), title_ja, font=ja_font, fill=theme["accent"])
    draw.text((44, h - 156), title_en, font=en_font, fill=(255, 255, 255))
    draw.text((44, h - 114), f"作者：{author_zh_hk}", font=meta_font, fill=(235, 238, 245))
    draw.text((44, h - 76), f"授權編號：{license_id} · HK/MO", font=meta_font, fill=(215, 222, 232))

    return img


def render_safe_cover(cover_img: Image.Image) -> Image.Image:
    """Generate a blurred cover variant for MTR Safe Mode commuting privacy."""
    blurred = cover_img.filter(ImageFilter.GaussianBlur(radius=18))
    draw = ImageDraw.Draw(blurred)
    w, h = blurred.size
    font = _load_font("sans_bold", 28)
    label = "MTR 安全模式 · 漫港"
    bbox = font.getbbox(label)
    tw = int(bbox[2] - bbox[0])
    th = int(bbox[3] - bbox[1])
    box = ((w - tw) // 2 - 24, (h - th) // 2 - 16, (w + tw) // 2 + 24, (h + th) // 2 + 16)
    draw.rounded_rectangle(box, radius=12, fill=(22, 26, 36), outline=(255, 255, 255), width=2)
    draw.text(((w - tw) // 2 - bbox[0], (h - th) // 2 - bbox[1]), label, font=font, fill=(255, 255, 255))
    return blurred


def render_manga_page(
    *,
    slug: str,
    series_title_zh_hk: str,
    chapter_number: int,
    chapter_title_zh_hk: str,
    page_number: int,
    is_spread: bool,
) -> Image.Image:
    """Render a deterministic RTL manga page (896x1280) or double-page spread (1792x1280)."""
    theme = SERIES_THEMES.get(slug, DEFAULT_THEME)
    rng = random.Random(_deterministic_seed(f"{slug}:ch{chapter_number}:p{page_number}"))
    size = SPREAD_PAGE_SIZE if is_spread else SINGLE_PAGE_SIZE
    w, h = size

    canvas = Image.new("RGB", size, (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    margin_x = 36
    margin_top = 42
    margin_bottom = 52
    gutter = 18

    dialogues_pair = theme["dialogues"][(chapter_number + page_number) % len(theme["dialogues"])]
    sfx_main = theme["sfx"][(chapter_number * 3 + page_number) % len(theme["sfx"])]

    if is_spread:
        # Panoramic centerpiece spanning across x = 896 center fold + 2 flanking RTL panels
        top_y0 = margin_top
        top_y1 = int(h * 0.68)
        bot_y0 = top_y1 + gutter
        bot_y1 = h - margin_bottom

        _render_panel(
            canvas,
            (margin_x, top_y0, w - margin_x, top_y1),
            theme=theme,
            panel_kind="action",
            rng=rng,
            dialogue=dialogues_pair[0],
            sfx=sfx_main,
            narration=f"【跨頁高潮】{chapter_title_zh_hk}",
            spiky_bubble=True,
        )
        # Bottom-right (read first in RTL) & bottom-left panels
        mid_x = w // 2
        _render_panel(
            canvas,
            (mid_x + gutter // 2, bot_y0, w - margin_x, bot_y1),
            theme=theme,
            panel_kind="skyline",
            rng=rng,
            dialogue=dialogues_pair[1],
        )
        _render_panel(
            canvas,
            (margin_x, bot_y0, mid_x - gutter // 2, bot_y1),
            theme=theme,
            panel_kind="transit",
            rng=rng,
            narration=f"{series_title_zh_hk} · 第{chapter_number}話",
        )
        # Subtle center-fold binding shadow line at x = 896
        for dx in range(-6, 7):
            shade = 235 + abs(dx) * 3
            draw.line((mid_x + dx, margin_top, mid_x + dx, h - margin_bottom), fill=(shade, shade, shade), width=1)
    else:
        # 4-panel RTL single-page layout (varying by page_number for visual rhythm)
        inner_w = w - margin_x * 2
        inner_h = h - margin_top - margin_bottom
        row1_h = int(inner_h * 0.34)
        row2_h = int(inner_h * 0.34)
        row1_y0 = margin_top
        row1_y1 = row1_y0 + row1_h
        row2_y0 = row1_y1 + gutter
        row2_y1 = row2_y0 + row2_h
        row3_y0 = row2_y1 + gutter
        row3_y1 = h - margin_bottom

        if page_number == 1:
            # Chapter opener banner + 3 RTL panels
            _render_panel(
                canvas,
                (margin_x, row1_y0, w - margin_x, row1_y1),
                theme=theme,
                panel_kind="skyline",
                rng=rng,
                narration=f"{series_title_zh_hk} · {chapter_title_zh_hk}",
                sfx=sfx_main,
            )
            split_x = margin_x + int(inner_w * 0.46)
            _render_panel(
                canvas,
                (split_x + gutter // 2, row2_y0, w - margin_x, row2_y1),
                theme=theme,
                panel_kind="closeup",
                rng=rng,
                dialogue=dialogues_pair[0],
            )
            _render_panel(
                canvas,
                (margin_x, row2_y0, split_x - gutter // 2, row2_y1),
                theme=theme,
                panel_kind="transit",
                rng=rng,
                dialogue=dialogues_pair[1],
            )
            _render_panel(
                canvas,
                (margin_x, row3_y0, w - margin_x, row3_y1),
                theme=theme,
                panel_kind="action",
                rng=rng,
                spiky_bubble=True,
                dialogue=dialogues_pair[0],
            )
        else:
            split_top = margin_x + int(inner_w * (0.52 if page_number % 2 == 0 else 0.44))
            _render_panel(
                canvas,
                (split_top + gutter // 2, row1_y0, w - margin_x, row1_y1),
                theme=theme,
                panel_kind="transit",
                rng=rng,
                dialogue=dialogues_pair[0],
            )
            _render_panel(
                canvas,
                (margin_x, row1_y0, split_top - gutter // 2, row1_y1),
                theme=theme,
                panel_kind="closeup",
                rng=rng,
                dialogue=dialogues_pair[1],
            )
            _render_panel(
                canvas,
                (margin_x, row2_y0, w - margin_x, row2_y1),
                theme=theme,
                panel_kind="action",
                rng=rng,
                sfx=sfx_main,
                spiky_bubble=(page_number % 2 == 1),
            )
            _render_panel(
                canvas,
                (margin_x, row3_y0, w - margin_x, row3_y1),
                theme=theme,
                panel_kind="skyline",
                rng=rng,
                narration=f"第{chapter_number}話 · 漫港正版連載",
            )

    # Bottom tankōbon folio & official license stamp
    folio_font = _load_font("sans_regular", 15)
    folio = f"漫港 MangaHK · 正版授權 · {series_title_zh_hk} · Ch.{chapter_number} · P.{page_number:02d}"
    fbbox = folio_font.getbbox(folio)
    fw = int(fbbox[2] - fbbox[0])
    draw.text(((w - fw) // 2, h - 34), folio, font=folio_font, fill=(96, 100, 112))

    return canvas


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_all_sample_media(
    conn: sqlite3.Connection,
    media_dir: Path,
    *,
    force: bool = False,
    pages_per_chapter: int = DEFAULT_PAGES_PER_CHAPTER,
) -> dict[str, int]:
    """Generate deterministic covers and RTL manga pages into private `media_dir` and sync `pages` table."""
    media_dir = Path(media_dir)
    covers_dir = media_dir / "covers"
    covers_dir.mkdir(parents=True, exist_ok=True)
    now_iso = utc_now_iso()

    series_rows = conn.execute(
        """
        SELECT id, slug, title_zh_hk, title_en, title_ja, author_zh_hk,
               coiao_class, license_id, cover_path, cover_safe_path
        FROM series
        ORDER BY id ASC
        """
    ).fetchall()

    covers_generated = 0
    pages_generated = 0
    spreads_generated = 0

    for srow in series_rows:
        slug = srow["slug"]
        cover_rel = f"covers/{slug}.png"
        safe_rel = f"covers/{slug}_safe.png"
        cover_abs = media_dir / cover_rel
        safe_abs = media_dir / safe_rel

        if force or not cover_abs.is_file() or not safe_abs.is_file():
            cover_img = render_series_cover(
                slug=slug,
                title_zh_hk=srow["title_zh_hk"],
                title_en=srow["title_en"],
                title_ja=srow["title_ja"],
                author_zh_hk=srow["author_zh_hk"],
                coiao_class=srow["coiao_class"],
                license_id=srow["license_id"],
            )
            cover_abs.parent.mkdir(parents=True, exist_ok=True)
            cover_img.save(cover_abs, format="PNG", compress_level=4)
            safe_img = render_safe_cover(cover_img)
            safe_img.save(safe_abs, format="PNG", compress_level=4)
            covers_generated += 1

        conn.execute(
            "UPDATE series SET cover_path = ?, cover_safe_path = ? WHERE id = ?",
            (cover_rel, safe_rel, int(srow["id"])),
        )

        chapter_rows = conn.execute(
            """
            SELECT id, chapter_number, title_zh_hk
            FROM chapters
            WHERE series_id = ?
            ORDER BY chapter_number ASC
            """,
            (int(srow["id"]),),
        ).fetchall()

        for crow in chapter_rows:
            chapter_id = int(crow["id"])
            ch_num = int(crow["chapter_number"])
            spread_page_num = min(pages_per_chapter, 4 if ch_num <= 2 else 5)

            for page_num in range(1, pages_per_chapter + 1):
                is_spread = page_num == spread_page_num
                suffix = "_spread" if is_spread else ""
                rel_path = f"pages/{slug}/ch_{ch_num:03d}/p_{page_num:03d}{suffix}.png"
                abs_path = media_dir / rel_path
                abs_path.parent.mkdir(parents=True, exist_ok=True)

                width, height = SPREAD_PAGE_SIZE if is_spread else SINGLE_PAGE_SIZE
                if force or not abs_path.is_file():
                    page_img = render_manga_page(
                        slug=slug,
                        series_title_zh_hk=srow["title_zh_hk"],
                        chapter_number=ch_num,
                        chapter_title_zh_hk=crow["title_zh_hk"],
                        page_number=page_num,
                        is_spread=is_spread,
                    )
                    page_img.save(abs_path, format="PNG", compress_level=4)
                    pages_generated += 1

                if is_spread:
                    spreads_generated += 1

                scramble_seed = compute_scramble_seed(slug, ch_num, page_num)
                sha256_hex = _file_sha256(abs_path)

                conn.execute(
                    """
                    INSERT INTO pages (
                        chapter_id, page_number, file_path, width, height,
                        is_spread, scramble_seed, sha256, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chapter_id, page_number) DO UPDATE SET
                        file_path = excluded.file_path,
                        width = excluded.width,
                        height = excluded.height,
                        is_spread = excluded.is_spread,
                        scramble_seed = excluded.scramble_seed,
                        sha256 = excluded.sha256
                    """,
                    (
                        chapter_id,
                        page_num,
                        rel_path,
                        width,
                        height,
                        1 if is_spread else 0,
                        scramble_seed,
                        sha256_hex,
                        now_iso,
                    ),
                )

            conn.execute(
                "UPDATE chapters SET page_count = ? WHERE id = ?",
                (pages_per_chapter, chapter_id),
            )

    return {
        "series": len(series_rows),
        "covers_generated": covers_generated,
        "pages_generated": pages_generated,
        "spreads_total": spreads_generated,
    }


def bootstrap_sample_library(
    *,
    db_path: Path | None = None,
    media_dir: Path | None = None,
    force: bool = False,
    pages_per_chapter: int = DEFAULT_PAGES_PER_CHAPTER,
) -> dict[str, Any]:
    """Initialize DB, seed catalog/users, and generate all sample manga covers & pages."""
    from backend.app.config import load_settings

    settings = load_settings()
    resolved_db = Path(db_path) if db_path is not None else settings.db_path
    resolved_media = Path(media_dir) if media_dir is not None else settings.media_dir
    resolved_media.mkdir(parents=True, exist_ok=True)

    seed_stats = seed_database(resolved_db)
    with db_session(resolved_db) as conn:
        media_stats = generate_all_sample_media(
            conn,
            resolved_media,
            force=force,
            pages_per_chapter=pages_per_chapter,
        )

    return {
        "db_path": str(resolved_db),
        "media_dir": str(resolved_media),
        "seed": seed_stats,
        "media": media_stats,
    }
