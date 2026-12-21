/** User Library, Favorites, Cross-Device History, Bookmarks, Devices, and Creator Support Impact view. */

import { api } from "./api.js";
import { formatHkd, pickLang, t } from "./i18n.js";
import { clearOfflineChapters, listOfflineChapters } from "./offline.js";
import { openChapterReader } from "./reader.js";
import { showToast, state } from "./store.js";

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export async function renderLibraryView(container, { onOpenSeries, onOpenAuth, onRefreshUser }) {
  const loc = state.locale;
  if (!state.user) {
    container.innerHTML = `
      <div class="panel-card" style="text-align:center;padding:36px 16px;">
        <h2>📚 ${escapeHtml(t(loc, "library_title"))}</h2>
        <p style="color:var(--text-muted);">${
          loc === "en"
            ? "Sign in to sync your legal bookshelf, favorites, reading progress, and Creator Support Impact across up to 3 devices."
            : "登入後即可在最多 3 部裝置間同步你的正版書櫃、收藏作品、閱讀進度及創作者支持紀錄。"
        }</p>
        <button type="button" class="primary-btn" id="btn-lib-login">${escapeHtml(t(loc, "auth_btn"))}</button>
      </div>
    `;
    container.querySelector("#btn-lib-login")?.addEventListener("click", onOpenAuth);
    return;
  }

  let lib;
  let devInfo;
  try {
    [lib, devInfo] = await Promise.all([api.library(), api.devices()]);
  } catch (err) {
    container.innerHTML = `<div class="panel-card">${escapeHtml(err.message)}</div>`;
    return;
  }

  const impact = lib.creator_support_impact || {};
  const favorites = lib.favorites || [];
  const purchasedVols = lib.purchased_volumes || [];
  const purchasedChs = lib.purchased_chapters || [];
  const history = lib.history || [];
  const bookmarks = lib.bookmarks || [];
  const devices = devInfo.devices || [];
  const offlineChapters = listOfflineChapters();

  container.innerHTML = `
    <div class="section-block">
      <div class="section-header">
        <h2>📚 ${escapeHtml(t(loc, "library_title"))}</h2>
        <span class="badge badge-license">${escapeHtml(loc === "en" ? impact.badge_en : impact.badge_zh_hk)}</span>
      </div>

      <div class="impact-card">
        <strong style="font-size:1rem;">💖 ${escapeHtml(loc === "en" ? impact.badge_en : impact.badge_zh_hk)}</strong>
        <p style="margin:6px 0 0;font-size:0.88rem;">
          ${escapeHtml(loc === "en" ? impact.message_en : impact.message_zh_hk)}
        </p>
        <div style="display:flex;flex-wrap:wrap;gap:14px;margin-top:10px;font-size:0.82rem;color:var(--text-muted);">
          <span>${loc === "en" ? "Total Legal Spend" : "累計正版支持"}: <strong>${formatHkd(impact.total_spent_hkd_cents)}</strong></span>
          <span>${loc === "en" ? "Creator Royalty Share" : "創作者版稅貢獻"}: <strong style="color:var(--cyan);">${formatHkd(impact.creator_share_hkd_cents)}</strong></span>
          <span>${loc === "en" ? "Unlocked Chapters" : "已解鎖章節"}: <strong>${impact.chapters_unlocked_count || 0}</strong></span>
          <span>${loc === "en" ? "Owned Volumes" : "已購單行本"}: <strong>${impact.volumes_purchased_count || 0}</strong></span>
        </div>
      </div>

      <div class="panel-card">
        <h3>❤️ ${escapeHtml(t(loc, "tab_favorites"))} (${favorites.length})</h3>
        ${
          favorites.length === 0
            ? `<p style="color:var(--text-muted);font-size:0.86rem;">${loc === "en" ? "No favorites yet." : "暫未收藏任何作品。"}</p>`
            : `<div class="series-grid">
                ${favorites
                  .map(
                    (f) => `
                    <div class="series-card" data-open-slug="${escapeHtml(f.slug)}">
                      <div class="cover-wrap">
                        <img class="series-cover" src="${escapeHtml(state.mtrSafeMode ? f.cover_safe_url : f.cover_url)}" alt="${escapeHtml(pickLang(f, "title", loc))}" />
                      </div>
                      <div class="series-meta">
                        <h4 class="series-title">${escapeHtml(pickLang(f, "title", loc))}</h4>
                        <div class="series-ja">${escapeHtml(f.title_ja || "")}</div>
                      </div>
                    </div>
                  `
                  )
                  .join("")}
              </div>`
        }
      </div>

      <div class="panel-card">
        <h3>📖 ${escapeHtml(t(loc, "tab_history"))} (${history.length})</h3>
        ${
          history.length === 0
            ? `<p style="color:var(--text-muted);font-size:0.86rem;">${loc === "en" ? "No reading history yet." : "暫無閱讀紀錄。"}</p>`
            : `<div class="chapter-list">
                ${history
                  .map(
                    (h) => `
                    <div class="chapter-row">
                      <div>
                        <div class="chapter-title">${escapeHtml(pickLang(h, "series_title", loc))} · ${escapeHtml(pickLang(h, "chapter_title", loc))}</div>
                        <div class="chapter-sub">P.${h.last_page} / ${h.total_pages} ${h.completed ? "✅" : ""}</div>
                      </div>
                      <button type="button" class="primary-btn compact-btn" data-resume-ch="${h.chapter_id}" data-resume-page="${h.last_page}">
                        ${escapeHtml(t(loc, "resume_reading"))}
                      </button>
                    </div>
                  `
                  )
                  .join("")}
              </div>`
        }
      </div>

      <div class="panel-card">
        <h3>🛒 ${escapeHtml(t(loc, "tab_purchased"))} (${purchasedVols.length + purchasedChs.length})</h3>
        ${
          purchasedVols.length + purchasedChs.length === 0
            ? `<p style="color:var(--text-muted);font-size:0.86rem;">${loc === "en" ? "No purchased volumes or chapters yet." : "暫未購買單行本或章節。"}</p>`
            : `<div class="chapter-list">
                ${purchasedVols
                  .map(
                    (v) => `
                    <div class="chapter-row" data-open-slug="${escapeHtml(v.series_slug)}" style="cursor:pointer;">
                      <div>
                        <div class="chapter-title">📘 ${escapeHtml(pickLang(v, "title", loc))}</div>
                        <div class="chapter-sub">${escapeHtml(v.isbn_hk)} · ${escapeHtml(v.source)}</div>
                      </div>
                      <span class="badge badge-free">${escapeHtml(t(loc, "unlocked"))}</span>
                    </div>
                  `
                  )
                  .join("")}
                ${purchasedChs
                  .map(
                    (c) => `
                    <div class="chapter-row">
                      <div>
                        <div class="chapter-title">${escapeHtml(pickLang(c, "series_title", loc))} · ${escapeHtml(pickLang(c, "title", loc))}</div>
                        <div class="chapter-sub">${escapeHtml(c.source)}</div>
                      </div>
                      <button type="button" class="secondary-btn compact-btn" data-resume-ch="${c.chapter_id}" data-resume-page="1">
                        ${escapeHtml(t(loc, "read_now"))}
                      </button>
                    </div>
                  `
                  )
                  .join("")}
              </div>`
        }
      </div>

      <div class="panel-card">
        <h3>🔖 ${escapeHtml(t(loc, "tab_bookmarks"))} (${bookmarks.length})</h3>
        ${
          bookmarks.length === 0
            ? `<p style="color:var(--text-muted);font-size:0.86rem;">${loc === "en" ? "No bookmarks yet." : "暫無書籤。"}</p>`
            : `<div class="chapter-list">
                ${bookmarks
                  .map(
                    (b) => `
                    <div class="chapter-row">
                      <div>
                        <div class="chapter-title">${escapeHtml(pickLang(b, "series_title", loc))} · P.${b.page_number}</div>
                        <div class="chapter-sub">${escapeHtml(b.note || pickLang(b, "chapter_title", loc))}</div>
                      </div>
                      <div class="chapter-actions">
                        <button type="button" class="secondary-btn compact-btn" data-resume-ch="${b.chapter_id}" data-resume-page="${b.page_number}">${escapeHtml(t(loc, "read_now"))}</button>
                        <button type="button" class="secondary-btn compact-btn" data-del-bm="${b.id}">✕</button>
                      </div>
                    </div>
                  `
                  )
                  .join("")}
              </div>`
        }
      </div>

      <div class="panel-card">
        <div class="section-header" style="margin-bottom:8px;">
          <h3>📥 PWA ${loc === "en" ? "Offline Saved Chapters" : "離線緩存章節"} (${offlineChapters.length})</h3>
          ${
            offlineChapters.length > 0
              ? `<button type="button" class="secondary-btn compact-btn" id="btn-clear-offline">${loc === "en" ? "Clear" : "清除緩存"}</button>`
              : ""
          }
        </div>
        ${
          offlineChapters.length === 0
            ? `<p style="color:var(--text-muted);font-size:0.86rem;">${loc === "en" ? "Tap 'Save Offline' inside the reader for MTR commuting." : "在閱讀器內點擊「離線緩存」，即可在港鐵車廂離線重溫。"}</p>`
            : `<div class="chapter-list">
                ${offlineChapters
                  .map(
                    (oc) => `
                    <div class="chapter-row">
                      <div>
                        <div class="chapter-title">${escapeHtml(pickLang(oc, "series_title", loc))} · ${escapeHtml(pickLang(oc, "title", loc))}</div>
                        <div class="chapter-sub">${escapeHtml(oc.saved_at)}</div>
                      </div>
                      <button type="button" class="secondary-btn compact-btn" data-resume-ch="${oc.id}" data-resume-page="1">${escapeHtml(t(loc, "read_now"))}</button>
                    </div>
                  `
                  )
                  .join("")}
              </div>`
        }
      </div>

      <div class="panel-card">
        <h3>📱 ${escapeHtml(t(loc, "tab_devices"))} (${devices.length} / ${devInfo.max_devices || 3})</h3>
        <div class="chapter-list">
          ${devices
            .map(
              (d) => `
              <div class="chapter-row">
                <div>
                  <div class="chapter-title">${escapeHtml(d.device_name)} ${d.is_current ? `<span class="badge badge-license">${loc === "en" ? "Current" : "目前裝置"}</span>` : ""}</div>
                  <div class="chapter-sub">${escapeHtml(d.last_seen_at)}</div>
                </div>
                ${
                  !d.is_current
                    ? `<button type="button" class="secondary-btn compact-btn" data-revoke-dev="${d.id}">${escapeHtml(t(loc, "revoke_device"))}</button>`
                    : ""
                }
              </div>
            `
            )
            .join("")}
        </div>
      </div>
    </div>
  `;

  container.querySelectorAll("[data-open-slug]").forEach((el) => {
    el.addEventListener("click", () => onOpenSeries(el.getAttribute("data-open-slug")));
  });

  container.querySelectorAll("[data-resume-ch]").forEach((el) => {
    el.addEventListener("click", () => {
      const chId = Number(el.getAttribute("data-resume-ch"));
      const pg = Number(el.getAttribute("data-resume-page") || "1");
      openChapterReader(chId, { startPage: pg });
    });
  });

  container.querySelectorAll("[data-del-bm]").forEach((el) => {
    el.addEventListener("click", async () => {
      try {
        await api.deleteBookmark(Number(el.getAttribute("data-del-bm")));
        renderLibraryView(container, { onOpenSeries, onOpenAuth, onRefreshUser });
      } catch (err) {
        showToast(err.message, { isError: true });
      }
    });
  });

  container.querySelectorAll("[data-revoke-dev]").forEach((el) => {
    el.addEventListener("click", async () => {
      try {
        await api.revokeDevice(Number(el.getAttribute("data-revoke-dev")));
        await onRefreshUser();
        showToast(loc === "en" ? "Device revoked." : "已移除該裝置。");
        renderLibraryView(container, { onOpenSeries, onOpenAuth, onRefreshUser });
      } catch (err) {
        showToast(err.message, { isError: true });
      }
    });
  });

  container.querySelector("#btn-clear-offline")?.addEventListener("click", () => {
    clearOfflineChapters();
    renderLibraryView(container, { onOpenSeries, onOpenAuth, onRefreshUser });
  });
}
