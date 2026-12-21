"""Subtle forensic user watermarker using pure Pillow alpha compositing."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES: tuple[tuple[str, int], ...] = (
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 4),
    ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
)


@lru_cache(maxsize=32)
def _load_watermark_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path_str, index in FONT_CANDIDATES:
        if Path(path_str).is_file():
            try:
                return ImageFont.truetype(path_str, size=size, index=index)
            except OSError:
                continue
    return ImageFont.load_default()


def apply_watermark(
    image: Image.Image,
    text: str,
    *,
    opacity: int = 34,
    angle: float = -28.0,
    font_size: int = 22,
) -> Image.Image:
    """Apply a subtle staggered diagonal + corner forensic watermark via alpha compositing.

    Preserves the original image mode and dimensions.
    """
    if not text or not text.strip():
        return image.copy()

    clean_text = text.strip()
    clamped_opacity = max(1, min(255, int(opacity)))
    orig_mode = image.mode
    width, height = image.size

    # 1. Build compact dual-tone stamp and rotate it (fast even on 1792x1280 spreads)
    font = _load_watermark_font(font_size)
    bbox = font.getbbox(clean_text)
    tw = max(1, int(bbox[2] - bbox[0]))
    th = max(1, int(bbox[3] - bbox[1]))
    pad = 12
    stamp = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(stamp)

    halo_alpha = max(10, clamped_opacity // 2)
    tx = pad - int(bbox[0])
    ty = pad - int(bbox[1])
    sdraw.text((tx + 1, ty + 1), clean_text, font=font, fill=(255, 255, 255, halo_alpha))
    sdraw.text((tx, ty), clean_text, font=font, fill=(45, 52, 68, clamped_opacity))

    rotated_stamp = stamp.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    sw, sh = rotated_stamp.size

    # 2. Staggered diagonal tiling across full overlay
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    step_x = max(sw + 140, 360)
    step_y = max(sh + 140, 240)

    row_idx = 0
    y = -sh // 2
    while y < height + sh:
        x_offset = (step_x // 2) if (row_idx % 2 == 1) else 0
        x = -sw // 2 + x_offset
        while x < width + sw:
            overlay.alpha_composite(rotated_stamp, (x, y))
            x += step_x
        y += step_y
        row_idx += 1

    # 3. Discreet bottom-right forensic tag for clear audit attribution
    corner_font = _load_watermark_font(max(12, min(16, font_size - 6)))
    cbbox = corner_font.getbbox(clean_text)
    cw = max(1, int(cbbox[2] - cbbox[0]))
    ch = max(1, int(cbbox[3] - cbbox[1]))
    cx = max(8, width - cw - 16) - int(cbbox[0])
    cy = max(8, height - ch - 12) - int(cbbox[1])
    cdraw = ImageDraw.Draw(overlay)
    corner_alpha = min(255, max(56, clamped_opacity * 2))
    cdraw.text((cx + 1, cy + 1), clean_text, font=corner_font, fill=(255, 255, 255, corner_alpha // 2))
    cdraw.text((cx, cy), clean_text, font=corner_font, fill=(38, 45, 60, corner_alpha))

    # 4. Composite onto original image and restore mode
    composited = Image.alpha_composite(image.convert("RGBA"), overlay)
    if orig_mode == "RGBA":
        return composited
    return composited.convert(orig_mode)
