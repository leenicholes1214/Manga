/**
 * Deterministic 4x4 tile unscrambler matching backend/app/media/scramble.py bit-for-bit.
 * Uses pure 32-bit unsigned integer arithmetic (Mulberry32 + Fisher-Yates).
 */

export function mulberry32Next(state) {
  const nextState = (state + 0x6d2b79f5) >>> 0;
  let t = nextState;
  t = Math.imul(t ^ (t >>> 15), t | 1) >>> 0;
  t = (t ^ ((t + (Math.imul(t ^ (t >>> 7), t | 61) >>> 0)) >>> 0)) >>> 0;
  const val = (t ^ (t >>> 14)) >>> 0;
  return [nextState, val];
}

export function generateTilePermutation(seed, grid = 4) {
  const n = grid * grid;
  const perm = Array.from({ length: n }, (_, i) => i);
  let state = seed >>> 0;
  for (let i = n - 1; i > 0; i -= 1) {
    const [nextState, val] = mulberry32Next(state);
    state = nextState;
    const j = val % (i + 1);
    const tmp = perm[i];
    perm[i] = perm[j];
    perm[j] = tmp;
  }
  return perm;
}

/**
 * Unscramble a scrambled image source (HTMLImageElement or ImageBitmap) onto an HTML5 <canvas>.
 */
export function drawUnscrambledToCanvas(sourceImg, canvas, seed, grid = 4) {
  const width = sourceImg.naturalWidth || sourceImg.width;
  const height = sourceImg.naturalHeight || sourceImg.height;
  canvas.width = width;
  canvas.height = height;

  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return;

  // Draw full image first so any non-divisible right/bottom remainder strips remain intact
  ctx.drawImage(sourceImg, 0, 0);

  const tileW = Math.floor(width / grid);
  const tileH = Math.floor(height / grid);
  if (tileW <= 0 || tileH <= 0) return;

  const perm = generateTilePermutation(seed, grid);
  for (let dstIdx = 0; dstIdx < perm.length; dstIdx += 1) {
    const srcIdx = perm[dstIdx];
    const srcRow = Math.floor(srcIdx / grid);
    const srcCol = srcIdx % grid;
    const dstRow = Math.floor(dstIdx / grid);
    const dstCol = dstIdx % grid;

    ctx.drawImage(
      sourceImg,
      dstCol * tileW,
      dstRow * tileH,
      tileW,
      tileH,
      srcCol * tileW,
      srcRow * tileH,
      tileW,
      tileH
    );
  }
}
