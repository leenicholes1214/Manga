"""Deterministic 4x4 tile scrambler/unscrambler using Mulberry32 + Fisher-Yates.

Uses pure 32-bit unsigned integer arithmetic so Python (backend) and JavaScript
(HTML5 <canvas> reader in frontend/js/scramble.js) produce identical permutations.
"""

from __future__ import annotations

from PIL import Image


def mulberry32_next(state: int) -> tuple[int, int]:
    """Advance Mulberry32 state by one step; returns (new_state, u32_value)."""
    state = (state + 0x6D2B79F5) & 0xFFFFFFFF
    t = state
    t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
    t = (t ^ ((t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF)) & 0xFFFFFFFF
    val = (t ^ (t >> 14)) & 0xFFFFFFFF
    return state, val


def generate_tile_permutation(seed: int, grid: int = 4) -> list[int]:
    """Return a deterministic permutation of 0..(grid*grid - 1) via Fisher-Yates."""
    if grid < 1:
        raise ValueError("grid must be >= 1")
    n = grid * grid
    perm = list(range(n))
    state = seed & 0xFFFFFFFF
    for i in range(n - 1, 0, -1):
        state, val = mulberry32_next(state)
        j = val % (i + 1)
        perm[i], perm[j] = perm[j], perm[i]
    return perm


def scramble_image(image: Image.Image, seed: int, grid: int = 4) -> Image.Image:
    """Scramble an image into a grid x grid tile permutation.

    Handles both exact multiples of `grid` and arbitrary non-divisible dimensions
    losslessly by preserving right/bottom remainder strips untouched.
    """
    if grid < 1:
        raise ValueError("grid must be >= 1")
    width, height = image.size
    tile_w = width // grid
    tile_h = height // grid
    if tile_w == 0 or tile_h == 0:
        return image.copy()

    perm = generate_tile_permutation(seed, grid=grid)
    out = image.copy()

    for dst_idx, src_idx in enumerate(perm):
        src_row, src_col = divmod(src_idx, grid)
        dst_row, dst_col = divmod(dst_idx, grid)
        tile = image.crop(
            (
                src_col * tile_w,
                src_row * tile_h,
                (src_col + 1) * tile_w,
                (src_row + 1) * tile_h,
            )
        )
        out.paste(tile, (dst_col * tile_w, dst_row * tile_h))

    return out


def unscramble_image(image: Image.Image, seed: int, grid: int = 4) -> Image.Image:
    """Exact inverse of `scramble_image` for any dimensions."""
    if grid < 1:
        raise ValueError("grid must be >= 1")
    width, height = image.size
    tile_w = width // grid
    tile_h = height // grid
    if tile_w == 0 or tile_h == 0:
        return image.copy()

    perm = generate_tile_permutation(seed, grid=grid)
    out = image.copy()

    for dst_idx, src_idx in enumerate(perm):
        src_row, src_col = divmod(src_idx, grid)
        dst_row, dst_col = divmod(dst_idx, grid)
        tile = image.crop(
            (
                dst_col * tile_w,
                dst_row * tile_h,
                (dst_col + 1) * tile_w,
                (dst_row + 1) * tile_h,
            )
        )
        out.paste(tile, (src_col * tile_w, src_row * tile_h))

    return out
