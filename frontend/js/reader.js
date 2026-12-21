/**
 * HTML5 <canvas> DRM-Lite Manga Reader for 漫港 MangaHK.
 * - Unscrambles 4x4 tiles directly onto <canvas> (ZERO raw /api/reader/pages/ <img> tags in DOM)
 * - Supports RTL Page-Flip, Desktop 2-Page Spread, and Mobile Vertical Scroll
 * - Handles HK COIAO Class II (18+) statutory warning gate & 402 Entitlement unlock modal
 */

import { api } from "./api.js";
import { pickLang, t } from "./i18n.js";
import { saveOfflineChapterMeta } from "./offline.js";
import { drawUnscrambledToCanvas } from "./scramble.js";
import { showToast, state } from "./store.js";

let activeManifest = null;
let currentPageIdx = 0;
let readerMode = window.innerWidth <= 768 ? "scroll" : "rtl"; // "rtl" | "spread" | "scroll"
let zoomPct = 100;
let lightBackdrop = false;
const decodedBitmapCache = new Map(); // page_id -> ImageBitmap | HTMLImageElement

let callbacks = {
  onRefreshUser: async () => {},
  onOpenAuth: () => {},
  onOpenWallet: () => {},
  onRefreshSeries: async () => {},
};

export function initReaderCallbacks(cbs) {
  callbacks = { ...callbacks, ...cbs };
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) {
    root.classList.add("hidden");
    root.innerHTML = "";
  }
  document.getElementById("main-content")?.classList.remove("hidden");
}

async function decodeProtectedPage(pageObj) {
  if (decodedBitmapCache.has(pageObj.page_id)) {
    return decodedBitmapCache.get(pageObj.page_id);
  }
  const blob = await api.fetchSignedPageBlob(pageObj.signed_url);
  if (typeof createImageBitmap === "function") {
    const bmp = await createImageBitmap(blob);
    decodedBitmapCache.set(pageObj.page_id, bmp);
    return bmp;
  }
  const objUrl = URL.createObjectURL(blob);
  const img = await new Promise((resolve, reject) => {
    const el = new Image();
    el.onload = () => {
      URL.revokeObjectURL(objUrl);
      resolve(el);
    };
    el.onerror = (e) => {
      URL.revokeObjectURL(objUrl);
      reject(e);
    };
    el.src = objUrl;
  });
  decodedBitmapCache.set(pageObj.page_id, img);
  return img;
}

export function showCoiaoGateModal(chapterId, detail = {}) {
  const root = document.getElementById("modal-root");
  if (!root) return;
  const loc = state.locale;
  const warnZh = detail.statutory_warning_zh_hk || detail.message_zh_hk || "";
  const warnEn = detail.statutory_warning_en || detail.message || "";

  root.innerHTML = `
    <div class="modal-card">
      <div class="modal-header">
        <h2>🔞 ${escapeHtml(t(loc, "coiao_title"))}</h2>
        <button type="button" class="secondary-btn" id="btn-coiao-close">✕</button>
      </div>
      <div class="coiao-warning-box">
        <p style="margin:0 0 8px;font-weight:700;">${escapeHtml(warnZh)}</p>
        <p style="margin:0;opacity:0.9;font-size:0.8rem;">${escapeHtml(warnEn)}</p>
      </div>
      ${
        !state.user
          ? `<p style="color:var(--text-muted);font-size:0.88rem;">${
              loc === "en"
                ? "Please sign in first to complete 18+ age verification."
                : "請先登入帳戶以完成 18+ 年齡核實。"
            }</p>
            <button type="button" class="primary-btn" id="btn-coiao-login" style="width:100%;">${escapeHtml(
              t(loc, "auth_btn")
            )}</button>`
          : `
            <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:14px;">
              <label class="checkbox-label">
                <input type="checkbox" id="cb-coiao-age" />
                <span>${escapeHtml(t(loc, "coiao_age_cb"))}</span>
              </label>
              <label class="checkbox-label">
                <input type="checkbox" id="cb-coiao-warn" />
                <span>${escapeHtml(t(loc, "coiao_warn_cb"))}</span>
              </label>
            </div>
            <button type="button" class="primary-btn" id="btn-coiao-confirm" style="width:100%;">
              ${escapeHtml(t(loc, "coiao_confirm"))}
            </button>
          `
      }
    </div>
  `;
  document.getElementById("main-content")?.classList.add("hidden");
  root.classList.remove("hidden");

  root.querySelector("#btn-coiao-close")?.addEventListener("click", closeModal);
  root.querySelector("#btn-coiao-login")?.addEventListener("click", () => {
    closeModal();
    callbacks.onOpenAuth();
  });
  root.querySelector("#btn-coiao-confirm")?.addEventListener("click", async () => {
    const ageOk = Boolean(root.querySelector("#cb-coiao-age")?.checked);
    const warnOk = Boolean(root.querySelector("#cb-coiao-warn")?.checked);
    if (!ageOk || !warnOk) {
      showToast(
        loc === "en"
          ? "Please check both age & statutory warning confirmations."
          : "請勾選年滿 18 歲及接受法定警告字句。",
        { isError: true }
      );
      return;
    }
    try {
      await api.verifyAdult({ confirm_age_18: true, coiao_warning_accepted: true });
      await callbacks.onRefreshUser();
      closeModal();
      await openChapterReader(chapterId, { coiaoAck: true });
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });
}

function showUnlockModal(chapterId, detail) {
  const root = document.getElementById("modal-root");
  if (!root) return;
  const loc = state.locale;
  const priceCoins = Number(detail.price_coins || 50);
  const wff = Boolean(detail.wait_for_free_eligible);
  const isBackCatalog = Boolean(detail.is_back_catalog);

  root.innerHTML = `
    <div class="modal-card">
      <div class="modal-header">
        <h2>🔓 ${escapeHtml(t(loc, "unlock_modal_title"))}</h2>
        <button type="button" class="secondary-btn" id="btn-unlock-close">✕</button>
      </div>
      <p style="margin:0 0 12px;color:var(--text-muted);font-size:0.9rem;">
        ${escapeHtml(loc === "en" ? detail.message || "" : detail.message_zh_hk || detail.message || "")}
      </p>
      ${
        !state.user
          ? `<button type="button" class="primary-btn" id="btn-unlock-login" style="width:100%;">${escapeHtml(
              t(loc, "auth_btn")
            )}</button>`
          : `
            <div style="background:var(--bg-elev);border:1px solid var(--border);border-radius:8px;padding:10px 12px;margin-bottom:14px;display:flex;justify-content:space-between;">
              <span>${escapeHtml(t(loc, "wallet_balance"))}</span>
              <strong style="color:var(--gold);">${state.walletBalanceCoins} ${escapeHtml(t(loc, "coins_unit"))}</strong>
            </div>
            <div style="display:flex;flex-direction:column;gap:10px;">
              <button type="button" class="primary-btn" id="btn-unlock-coins">
                🪙 ${escapeHtml(t(loc, "unlock_with_coins"))} (${priceCoins} ${escapeHtml(t(loc, "coins_unit"))})
              </button>
              ${
                wff
                  ? `<button type="button" class="secondary-btn" id="btn-unlock-rental">
                      🎫 ${escapeHtml(t(loc, "unlock_with_rental"))}
                    </button>`
                  : ""
              }
              <button type="button" class="secondary-btn" id="btn-unlock-topup">
                💳 ${escapeHtml(t(loc, "go_topup"))}${
                  isBackCatalog ? (loc === "en" ? " (Included in Monthly Pass)" : "（月費通行證可暢讀）") : ""
                }
              </button>
            </div>
          `
      }
    </div>
  `;
  document.getElementById("main-content")?.classList.add("hidden");
  root.classList.remove("hidden");

  root.querySelector("#btn-unlock-close")?.addEventListener("click", closeModal);
  root.querySelector("#btn-unlock-login")?.addEventListener("click", () => {
    closeModal();
    callbacks.onOpenAuth();
  });
  root.querySelector("#btn-unlock-topup")?.addEventListener("click", () => {
    closeModal();
    callbacks.onOpenWallet();
  });
  root.querySelector("#btn-unlock-coins")?.addEventListener("click", async () => {
    try {
      await api.unlock({ target_type: "CHAPTER", target_id: chapterId, method: "COINS" });
      await callbacks.onRefreshUser();
      await callbacks.onRefreshSeries();
      closeModal();
      showToast(loc === "en" ? "Chapter unlocked with coins!" : "已使用漫幣成功解鎖章節！");
      await openChapterReader(chapterId);
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });
  root.querySelector("#btn-unlock-rental")?.addEventListener("click", async () => {
    try {
      await api.unlock({ target_type: "CHAPTER", target_id: chapterId, method: "RENTAL_TICKET" });
      await callbacks.onRefreshUser();
      await callbacks.onRefreshSeries();
      closeModal();
      showToast(loc === "en" ? "24h Wait-for-Free rental activated!" : "已使用每日免費租借券（24小時暢讀）！");
      await openChapterReader(chapterId);
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });
}

async function syncReadingProgress() {
  if (!state.user || !activeManifest) return;
  const total = activeManifest.pages.length || 1;
  const current = Math.min(total, Math.max(1, currentPageIdx + 1));
  try {
    await api.updateProgress(activeManifest.chapter.id, current, total);
  } catch {
    // Non-blocking progress sync
  }
}

async function renderPageCanvasInto(container, pageObj, tileGrid) {
  const wrap = document.createElement("div");
  wrap.className = "reader-canvas-wrap";
  wrap.style.width = `${zoomPct}%`;

  const canvas = document.createElement("canvas");
  canvas.className = "reader-canvas";
  canvas.dataset.pageId = String(pageObj.page_id);
  canvas.dataset.pageNumber = String(pageObj.page_number);
  canvas.width = pageObj.width || 900;
  canvas.height = pageObj.height || 1280;
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("dragstart", (e) => e.preventDefault());

  wrap.appendChild(canvas);
  container.appendChild(wrap);

  try {
    const img = await decodeProtectedPage(pageObj);
    drawUnscrambledToCanvas(img, canvas, pageObj.scramble_seed, tileGrid);
  } catch {
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#1c2230";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#ff4757";
      ctx.font = "24px sans-serif";
      ctx.fillText("Page expired — reload chapter", 40, 80);
    }
  }
}

async function renderReaderStage() {
  const overlay = document.getElementById("reader-overlay");
  if (!overlay || !activeManifest) return;

  const loc = state.locale;
  const ch = activeManifest.chapter;
  const pages = activeManifest.pages || [];
  const tileGrid = activeManifest.tile_grid || 4;

  overlay.classList.toggle("light-backdrop", lightBackdrop);
  overlay.innerHTML = `
    <div class="reader-toolbar">
      <div style="display:flex;align-items:center;gap:8px;min-width:0;">
        <button type="button" class="secondary-btn compact-btn" id="btn-reader-close">✕ ${escapeHtml(t(loc, "reader_close"))}</button>
        <strong style="font-size:0.9rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:240px;">
          ${escapeHtml(pickLang(ch, "series_title", loc))} · ${escapeHtml(pickLang(ch, "title", loc))}
        </strong>
      </div>

      <div class="reader-controls">
        <span class="reader-watermark-bar" data-testid="reader-watermark">${escapeHtml(activeManifest.watermark_text)}</span>
        <button type="button" class="icon-pill${readerMode === "rtl" ? " active-safe" : ""}" id="btn-mode-rtl">${escapeHtml(t(loc, "reader_rtl"))}</button>
        <button type="button" class="icon-pill${readerMode === "spread" ? " active-safe" : ""}" id="btn-mode-spread">${escapeHtml(t(loc, "reader_spread"))}</button>
        <button type="button" class="icon-pill${readerMode === "scroll" ? " active-safe" : ""}" id="btn-mode-scroll">${escapeHtml(t(loc, "reader_scroll"))}</button>
        <button type="button" class="icon-pill" id="btn-reader-theme">${lightBackdrop ? "🌙" : "☀️"}</button>
        <button type="button" class="icon-pill" id="btn-reader-bookmark">🔖 ${escapeHtml(t(loc, "reader_bookmark"))}</button>
        <button type="button" class="icon-pill" id="btn-reader-offline">📥 ${escapeHtml(t(loc, "reader_offline"))}</button>
      </div>
    </div>

    <div class="reader-stage" id="reader-stage"></div>

    <div class="reader-footer">
      <div style="display:flex;gap:8px;align-items:center;">
        <button type="button" class="secondary-btn compact-btn" id="btn-page-prev">${escapeHtml(t(loc, "reader_prev"))}</button>
        <span style="font-size:0.85rem;font-weight:700;">${currentPageIdx + 1} / ${pages.length}</span>
        <button type="button" class="secondary-btn compact-btn" id="btn-page-next">${escapeHtml(t(loc, "reader_next"))}</button>
      </div>
      <div style="display:flex;gap:6px;align-items:center;">
        <button type="button" class="icon-pill" id="btn-zoom-out">−</button>
        <span style="font-size:0.78rem;">${zoomPct}%</span>
        <button type="button" class="icon-pill" id="btn-zoom-in">+</button>
        ${
          ch.next_chapter_id
            ? `<button type="button" class="primary-btn compact-btn" id="btn-next-chapter">${
                loc === "en" ? "Next Ch →" : "下一話 →"
              }</button>`
            : ""
        }
      </div>
    </div>
  `;

  overlay.querySelector("#btn-reader-close")?.addEventListener("click", closeChapterReader);
  overlay.querySelector("#btn-mode-rtl")?.addEventListener("click", () => {
    readerMode = "rtl";
    renderReaderStage();
  });
  overlay.querySelector("#btn-mode-spread")?.addEventListener("click", () => {
    readerMode = "spread";
    renderReaderStage();
  });
  overlay.querySelector("#btn-mode-scroll")?.addEventListener("click", () => {
    readerMode = "scroll";
    renderReaderStage();
  });
  overlay.querySelector("#btn-reader-theme")?.addEventListener("click", () => {
    lightBackdrop = !lightBackdrop;
    renderReaderStage();
  });
  overlay.querySelector("#btn-zoom-out")?.addEventListener("click", () => {
    zoomPct = Math.max(60, zoomPct - 15);
    renderReaderStage();
  });
  overlay.querySelector("#btn-zoom-in")?.addEventListener("click", () => {
    zoomPct = Math.min(130, zoomPct + 15);
    renderReaderStage();
  });

  const stepSize = readerMode === "spread" ? 2 : 1;
  overlay.querySelector("#btn-page-prev")?.addEventListener("click", () => {
    currentPageIdx = Math.max(0, currentPageIdx - stepSize);
    renderReaderStage();
    syncReadingProgress();
  });
  overlay.querySelector("#btn-page-next")?.addEventListener("click", () => {
    currentPageIdx = Math.min(Math.max(0, pages.length - 1), currentPageIdx + stepSize);
    renderReaderStage();
    syncReadingProgress();
  });
  overlay.querySelector("#btn-next-chapter")?.addEventListener("click", () => {
    if (ch.next_chapter_id) openChapterReader(ch.next_chapter_id);
  });
  overlay.querySelector("#btn-reader-bookmark")?.addEventListener("click", async () => {
    if (!state.user) {
      showToast(loc === "en" ? "Sign in to save bookmarks." : "請先登入以加入書籤。", { isError: true });
      return;
    }
    try {
      await api.createBookmark(ch.id, currentPageIdx + 1, `${pickLang(ch, "title", loc)} P.${currentPageIdx + 1}`);
      showToast(loc === "en" ? "Bookmark saved!" : "已加入書籤！");
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });
  overlay.querySelector("#btn-reader-offline")?.addEventListener("click", () => {
    saveOfflineChapterMeta(ch);
    showToast(loc === "en" ? "Chapter saved for offline PWA reading!" : "章節已加入 PWA 離線緩存！");
  });

  const stage = overlay.querySelector("#reader-stage");
  if (!stage) return;
  stage.addEventListener("contextmenu", (e) => e.preventDefault());

  if (readerMode === "scroll") {
    for (const p of pages) {
      // eslint-disable-next-line no-await-in-loop
      await renderPageCanvasInto(stage, p, tileGrid);
    }
  } else if (readerMode === "spread") {
    const cur = pages[currentPageIdx];
    const next = pages[currentPageIdx + 1];
    if (cur && cur.is_spread) {
      await renderPageCanvasInto(stage, cur, tileGrid);
    } else if (cur && next && !next.is_spread) {
      // Japanese RTL spread: right page is earlier (cur), left page is next
      const row = document.createElement("div");
      row.className = "reader-spread-row";
      stage.appendChild(row);
      await Promise.all([
        renderPageCanvasInto(row, next, tileGrid),
        renderPageCanvasInto(row, cur, tileGrid),
      ]);
    } else if (cur) {
      await renderPageCanvasInto(stage, cur, tileGrid);
    }
  } else {
    const cur = pages[currentPageIdx];
    if (cur) {
      await renderPageCanvasInto(stage, cur, tileGrid);
    }
  }
}

export async function openChapterReader(chapterId, { coiaoAck = false, startPage = 1 } = {}) {
  try {
    const manifest = await api.chapterManifest(chapterId, { coiaoAck });
    activeManifest = manifest;
    decodedBitmapCache.clear();
    currentPageIdx = Math.max(0, Math.min((manifest.pages?.length || 1) - 1, startPage - 1));
    readerMode = window.innerWidth <= 768 ? "scroll" : "rtl";

    const overlay = document.getElementById("reader-overlay");
    if (overlay) {
      overlay.classList.remove("hidden");
    }
    await renderReaderStage();
    syncReadingProgress();
  } catch (err) {
    if (err.status === 403 && err.code === "COIAO_AGE_GATE_REQUIRED") {
      showCoiaoGateModal(chapterId, err.detail || {});
      return;
    }
    if (err.status === 402 && err.code === "ENTITLEMENT_REQUIRED") {
      showUnlockModal(chapterId, err.detail || {});
      return;
    }
    showToast(err.message || "Failed to open chapter", { isError: true });
  }
}

export function closeChapterReader() {
  const overlay = document.getElementById("reader-overlay");
  if (overlay) {
    overlay.classList.add("hidden");
    overlay.innerHTML = "";
  }
  activeManifest = null;
  decodedBitmapCache.clear();
}
