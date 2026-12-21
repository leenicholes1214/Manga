/** Main SPA entry point for 漫港 MangaHK (Storefront, Search, Series Detail, Comments, Auth, PWA). */

import { api, getStoredToken, setStoredToken } from "./api.js";
import { renderWalletView } from "./checkout.js";
import { formatHkd, pickLang, t } from "./i18n.js";
import { renderLibraryView } from "./library.js";
import { registerServiceWorker } from "./offline.js";
import { initReaderCallbacks, openChapterReader, showCoiaoGateModal } from "./reader.js";
import { setAuthProfile, setLocale, setMtrSafeMode, showToast, state } from "./store.js";

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function coiaoBadgeHtml(coiaoClass) {
  if (coiaoClass === "CLASS_II_18") {
    return `<span class="badge badge-coiao-18">18+ 第二類</span>`;
  }
  if (coiaoClass === "CLASS_15") {
    return `<span class="badge badge-coiao-15">15+</span>`;
  }
  return `<span class="badge">第一類 全年齡</span>`;
}

function seriesCardHtml(s) {
  const loc = state.locale;
  const coverSrc = state.mtrSafeMode ? s.cover_safe_url : s.cover_url;
  return `
    <article class="series-card" data-series-slug="${escapeHtml(s.slug)}">
      <div class="cover-wrap">
        <img class="series-cover" src="${escapeHtml(coverSrc)}" alt="${escapeHtml(pickLang(s, "title", loc))}" loading="lazy" />
        <div class="badge-row">
          <span class="badge badge-license">${escapeHtml(t(loc, "official_license"))}</span>
          ${coiaoBadgeHtml(s.coiao_class)}
        </div>
      </div>
      <div class="series-meta">
        <h3 class="series-title">${escapeHtml(pickLang(s, "title", loc))}</h3>
        <div class="series-ja">${escapeHtml(s.title_ja)}</div>
        <div class="series-sub">
          <span>${escapeHtml(pickLang(s, "author", loc))}</span>
          <span>⭐ ${Number(s.average_rating || 0).toFixed(1)}</span>
        </div>
      </div>
    </article>
  `;
}

function updateHeaderUI() {
  const loc = state.locale;
  const searchInput = document.getElementById("global-search-input");
  if (searchInput) {
    searchInput.placeholder = t(loc, "search_placeholder");
  }
  const mtrBtn = document.getElementById("btn-mtr-safe");
  const mtrLabel = document.getElementById("mtr-safe-label");
  if (mtrBtn) mtrBtn.classList.toggle("active-safe", state.mtrSafeMode);
  if (mtrLabel) mtrLabel.textContent = t(loc, "mtr_safe");

  const langBtn = document.getElementById("btn-lang-toggle");
  if (langBtn) langBtn.textContent = t(loc, "lang_toggle");

  const libBtn = document.getElementById("btn-nav-library");
  if (libBtn) libBtn.textContent = t(loc, "nav_library");

  const walletLabel = document.getElementById("header-wallet-label");
  if (walletLabel) {
    walletLabel.textContent = state.user
      ? `${state.walletBalanceCoins} ${t(loc, "coins_unit")}`
      : t(loc, "wallet_btn");
  }

  const authBtn = document.getElementById("btn-auth-trigger");
  if (authBtn) {
    authBtn.textContent = state.user ? `${state.user.display_name}` : t(loc, "auth_btn");
  }

  document.querySelectorAll(".bottom-nav-item").forEach((btn) => {
    const nav = btn.getAttribute("data-nav");
    btn.classList.toggle("active", nav === state.view);
    const lbl = btn.querySelector("[data-i18n]");
    if (lbl) lbl.textContent = t(loc, lbl.getAttribute("data-i18n"));
  });
}

async function refreshUserSession() {
  if (!getStoredToken()) {
    setAuthProfile(null);
    updateHeaderUI();
    return;
  }
  try {
    const me = await api.me();
    setAuthProfile(me);
  } catch {
    setStoredToken("");
    setAuthProfile(null);
  }
  updateHeaderUI();
}

function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) {
    root.classList.add("hidden");
    root.innerHTML = "";
  }
}

function openAuthModal(defaultTab = "login") {
  const root = document.getElementById("modal-root");
  if (!root) return;
  const loc = state.locale;

  if (state.user) {
    root.innerHTML = `
      <div class="modal-card">
        <div class="modal-header">
          <h2>👤 ${escapeHtml(state.user.display_name)}</h2>
          <button type="button" class="secondary-btn" id="btn-auth-close">✕</button>
        </div>
        <p style="margin:0 0 8px;color:var(--text-muted);font-size:0.88rem;">${escapeHtml(state.user.email)}</p>
        <p style="margin:0 0 14px;font-size:0.88rem;">
          ${escapeHtml(t(loc, "wallet_balance"))}: <strong style="color:var(--gold);">${state.walletBalanceCoins} ${escapeHtml(t(loc, "coins_unit"))}</strong>
        </p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;">
          <button type="button" class="secondary-btn" id="btn-go-library">${escapeHtml(t(loc, "nav_library"))}</button>
          <button type="button" class="secondary-btn" id="btn-go-wallet">${escapeHtml(t(loc, "nav_wallet"))}</button>
          <button type="button" class="primary-btn" id="btn-do-logout">${escapeHtml(t(loc, "logout_btn"))}</button>
        </div>
      </div>
    `;
    root.classList.remove("hidden");
    root.querySelector("#btn-auth-close")?.addEventListener("click", closeModal);
    root.querySelector("#btn-go-library")?.addEventListener("click", () => {
      closeModal();
      navigate("library");
    });
    root.querySelector("#btn-go-wallet")?.addEventListener("click", () => {
      closeModal();
      navigate("wallet");
    });
    root.querySelector("#btn-do-logout")?.addEventListener("click", async () => {
      try {
        await api.logout();
      } catch {
        // ignore
      }
      setStoredToken("");
      setAuthProfile(null);
      updateHeaderUI();
      closeModal();
      showToast(loc === "en" ? "Signed out." : "已登出帳戶。");
      renderCurrentView();
    });
    return;
  }

  let tab = defaultTab;

  function renderAuthForm() {
    root.innerHTML = `
      <div class="modal-card">
        <div class="modal-header">
          <h2>${escapeHtml(t(loc, "brand"))}</h2>
          <button type="button" class="secondary-btn" id="btn-auth-close">✕</button>
        </div>
        <div class="tab-row">
          <button type="button" class="tab-btn${tab === "login" ? " active" : ""}" id="tab-login">${escapeHtml(t(loc, "login_tab"))}</button>
          <button type="button" class="tab-btn${tab === "register" ? " active" : ""}" id="tab-register">${escapeHtml(t(loc, "register_tab"))}</button>
        </div>
        <form id="auth-form">
          <div class="form-field">
            <label for="auth-email">${escapeHtml(t(loc, "email_label"))}</label>
            <input id="auth-email" name="email" type="email" required placeholder="reader@mangahk.hk" />
          </div>
          <div class="form-field">
            <label for="auth-password">${escapeHtml(t(loc, "password_label"))}</label>
            <input id="auth-password" name="password" type="password" required minlength="8" placeholder="••••••••" />
          </div>
          ${
            tab === "register"
              ? `
                <div class="form-field">
                  <label for="auth-display-name">${escapeHtml(t(loc, "display_name_label"))}</label>
                  <input id="auth-display-name" name="display_name" type="text" required placeholder="${loc === "en" ? "Your Name" : "阿明"}" />
                </div>
              `
              : ""
          }
          <div class="form-field">
            <label for="auth-device">${escapeHtml(t(loc, "device_name_label"))}</label>
            <input id="auth-device" name="device_name" type="text" value="MangaHK Web" />
          </div>
          <button type="submit" class="primary-btn" style="width:100%;">
            ${escapeHtml(tab === "register" ? t(loc, "register_submit") : t(loc, "login_submit"))}
          </button>
        </form>
      </div>
    `;
    root.classList.remove("hidden");

    root.querySelector("#btn-auth-close")?.addEventListener("click", closeModal);
    root.querySelector("#tab-login")?.addEventListener("click", () => {
      tab = "login";
      renderAuthForm();
    });
    root.querySelector("#tab-register")?.addEventListener("click", () => {
      tab = "register";
      renderAuthForm();
    });
    root.querySelector("#auth-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const email = String(fd.get("email") || "").trim();
      const password = String(fd.get("password") || "");
      const device_name = String(fd.get("device_name") || "MangaHK Web").trim();
      try {
        let res;
        if (tab === "register") {
          const display_name = String(fd.get("display_name") || email.split("@")[0]).trim();
          res = await api.register({ email, password, display_name, device_name });
        } else {
          res = await api.login({ email, password, device_name });
        }
        if (res.token) setStoredToken(res.token);
        await refreshUserSession();
        closeModal();
        showToast(loc === "en" ? `Welcome, ${state.user?.display_name || ""}!` : `歡迎回來，${state.user?.display_name || ""}！`);
        renderCurrentView();
      } catch (err) {
        showToast(err.message, { isError: true });
      }
    });
  }

  renderAuthForm();
}

async function renderHomeView(container) {
  const loc = state.locale;
  if (!state.homeData) {
    state.homeData = await api.catalogHome();
  }
  const home = state.homeData;

  container.innerHTML = `
    <section class="hero-banner">
      <div class="hero-copy">
        <span class="hero-kicker">${escapeHtml(t(loc, "hero_kicker"))}</span>
        <h1>${escapeHtml(t(loc, "hero_title"))}</h1>
        <p>${escapeHtml(t(loc, "hero_desc"))}</p>
      </div>
      <div class="hero-actions">
        <button type="button" class="primary-btn" id="btn-hero-explore">${escapeHtml(t(loc, "hero_explore"))}</button>
        <button type="button" class="secondary-btn" id="btn-hero-wallet">${escapeHtml(t(loc, "hero_wallet"))}</button>
      </div>
    </section>

    <section class="section-block">
      <div class="section-header">
        <h2>🔥 ${escapeHtml(t(loc, "sec_trending"))}</h2>
      </div>
      <div class="series-grid">
        ${(home.trending || []).map(seriesCardHtml).join("")}
      </div>
    </section>

    <section class="section-block">
      <div class="section-header">
        <h2>✨ ${escapeHtml(t(loc, "sec_new"))}</h2>
      </div>
      <div class="series-grid">
        ${(home.new_releases || []).map(seriesCardHtml).join("")}
      </div>
    </section>

    <section class="section-block">
      <div class="section-header">
        <h2>🗓️ ${escapeHtml(t(loc, "sec_simulpub"))}</h2>
      </div>
      <div class="simulpub-list">
        ${(home.simulpub_schedule || [])
          .map(
            (s) => `
            <div class="simulpub-item" data-series-slug="${escapeHtml(s.slug)}">
              <div class="simulpub-day">
                <div>${escapeHtml(s.simulpub_day)}</div>
                <div style="font-size:0.7rem;">${escapeHtml(s.simulpub_time_hkt || "")}</div>
              </div>
              <div style="min-width:0;">
                <div style="font-weight:700;font-size:0.92rem;">${escapeHtml(pickLang(s, "title", loc))}</div>
                <div style="font-size:0.76rem;color:var(--text-muted);">${escapeHtml(s.title_ja)}</div>
              </div>
            </div>
          `
          )
          .join("")}
      </div>
    </section>

    <section class="section-block">
      <div class="section-header">
        <h2>🏆 ${escapeHtml(t(loc, "sec_picks"))}</h2>
      </div>
      <div class="series-grid">
        ${(home.editor_picks || []).map(seriesCardHtml).join("")}
      </div>
    </section>
  `;

  container.querySelector("#btn-hero-explore")?.addEventListener("click", () => navigate("catalog"));
  container.querySelector("#btn-hero-wallet")?.addEventListener("click", () => navigate("wallet"));
  container.querySelectorAll("[data-series-slug]").forEach((el) => {
    el.addEventListener("click", () => openSeriesDetail(el.getAttribute("data-series-slug")));
  });
}

async function renderCatalogView(container) {
  const loc = state.locale;
  const res = await api.catalogSeries({
    q: state.searchQuery,
    demographic: state.filters.demographic,
    coiao_class: state.filters.coiao_class,
    sort: state.filters.sort,
  });
  state.catalogItems = res.items || [];

  container.innerHTML = `
    <div class="section-block">
      <div class="section-header">
        <h2>🔎 ${escapeHtml(t(loc, "nav_catalog"))} (${res.total || 0})</h2>
      </div>
      <div class="filter-bar">
        <select id="filter-demo">
          <option value="">${escapeHtml(t(loc, "all_demographics"))}</option>
          <option value="SHONEN"${state.filters.demographic === "SHONEN" ? " selected" : ""}>SHONEN 少年</option>
          <option value="SEINEN"${state.filters.demographic === "SEINEN" ? " selected" : ""}>SEINEN 青年</option>
          <option value="SHOJO"${state.filters.demographic === "SHOJO" ? " selected" : ""}>SHOJO 少女</option>
        </select>
        <select id="filter-coiao">
          <option value="">${escapeHtml(t(loc, "all_coiao"))}</option>
          <option value="CLASS_I"${state.filters.coiao_class === "CLASS_I" ? " selected" : ""}>Class I 全年齡</option>
          <option value="CLASS_15"${state.filters.coiao_class === "CLASS_15" ? " selected" : ""}>15+</option>
          <option value="CLASS_II_18"${state.filters.coiao_class === "CLASS_II_18" ? " selected" : ""}>Class II 18+</option>
        </select>
        <select id="filter-sort">
          <option value="popular"${state.filters.sort === "popular" ? " selected" : ""}>${escapeHtml(t(loc, "sort_popular"))}</option>
          <option value="newest"${state.filters.sort === "newest" ? " selected" : ""}>${escapeHtml(t(loc, "sort_newest"))}</option>
          <option value="rating"${state.filters.sort === "rating" ? " selected" : ""}>${escapeHtml(t(loc, "sort_rating"))}</option>
        </select>
      </div>
      ${
        state.catalogItems.length === 0
          ? `<div class="panel-card" style="text-align:center;color:var(--text-muted);">${loc === "en" ? "No matching official manga found." : "找不到符合條件的正版漫畫。"}</div>`
          : `<div class="series-grid">${state.catalogItems.map(seriesCardHtml).join("")}</div>`
      }
    </div>
  `;

  container.querySelector("#filter-demo")?.addEventListener("change", (e) => {
    state.filters.demographic = e.target.value;
    renderCatalogView(container);
  });
  container.querySelector("#filter-coiao")?.addEventListener("change", (e) => {
    state.filters.coiao_class = e.target.value;
    renderCatalogView(container);
  });
  container.querySelector("#filter-sort")?.addEventListener("change", (e) => {
    state.filters.sort = e.target.value;
    renderCatalogView(container);
  });
  container.querySelectorAll("[data-series-slug]").forEach((el) => {
    el.addEventListener("click", () => openSeriesDetail(el.getAttribute("data-series-slug")));
  });
}

async function renderSeriesDetailView(container, slug) {
  const loc = state.locale;
  const detail = await api.seriesDetail(slug);
  state.seriesDetail = detail;

  const s = detail.series;
  const lic = detail.license_info;
  const vols = detail.volumes || [];
  const chs = detail.chapters || [];
  const ent = detail.user_entitlements || {};
  const rat = detail.rating_summary || {};
  const coverSrc = state.mtrSafeMode ? s.cover_safe_url : s.cover_url;

  const firstChId = chs[0]?.id;
  let comments = [];
  if (firstChId) {
    try {
      const cRes = await api.listComments(firstChId);
      comments = cRes.items || [];
    } catch {
      comments = [];
    }
  }

  container.innerHTML = `
    <div style="margin-bottom:12px;">
      <button type="button" class="secondary-btn compact-btn" id="btn-back-home">← ${escapeHtml(t(loc, "back_home"))}</button>
    </div>

    <section class="detail-hero">
      <div class="detail-cover-box">
        <img class="series-cover" src="${escapeHtml(coverSrc)}" alt="${escapeHtml(pickLang(s, "title", loc))}" />
      </div>
      <div class="detail-info">
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
          <span class="badge badge-license">✔ ${escapeHtml(t(loc, "official_license"))}</span>
          ${coiaoBadgeHtml(s.coiao_class)}
          <span class="badge">${escapeHtml(s.demographic)}</span>
          <span class="badge">${escapeHtml(s.status)}</span>
        </div>
        <h1>${escapeHtml(pickLang(s, "title", loc))}</h1>
        <div class="detail-ja-title">${escapeHtml(s.title_ja)} · ${escapeHtml(pickLang(s, "author", loc))}</div>
        <p style="margin:8px 0;font-size:0.9rem;color:var(--text-muted);">${escapeHtml(pickLang(s, "synopsis", loc))}</p>

        <div class="license-card">
          <div><strong>🛡️ ${escapeHtml(loc === "en" ? lic.badge_en : lic.badge_zh_hk)} · ${escapeHtml(loc === "en" ? lic.publisher_name_en : lic.publisher_name_zh_hk)}</strong> (${escapeHtml(lic.publisher_name_ja)})</div>
          <div style="margin-top:4px;color:var(--text-muted);">
            License ID: <code>${escapeHtml(lic.license_id)}</code> · Territory: <strong>${escapeHtml(lic.territory)}</strong> · Creator Revenue Share: <strong>${lic.creator_revenue_share_pct}%</strong>
          </div>
          <div style="margin-top:4px;font-size:0.76rem;color:var(--text-muted);">${escapeHtml(lic.copyright_notice)}</div>
        </div>

        <div class="detail-actions">
          <button type="button" class="secondary-btn" id="btn-toggle-fav">
            ${ent.is_favorite ? `❤️ ${escapeHtml(t(loc, "favorite_remove"))}` : `🤍 ${escapeHtml(t(loc, "favorite_add"))}`}
          </button>
          <div class="star-row" aria-label="評分">
            ${[1, 2, 3, 4, 5]
              .map(
                (n) =>
                  `<button type="button" class="star-btn${rat.user_rating >= n ? " active" : ""}" data-rate="${n}">★${n}</button>`
              )
              .join("")}
            <span style="font-size:0.8rem;color:var(--text-muted);margin-left:4px;">${Number(rat.average_rating || 0).toFixed(1)} (${rat.rating_count || 0})</span>
          </div>
        </div>
      </div>
    </section>

    <section class="panel-card">
      <h3>📘 ${escapeHtml(t(loc, "volumes_title"))}</h3>
      <div class="volume-list">
        ${vols
          .map(
            (v) => `
            <div class="volume-row">
              <div>
                <div class="chapter-title">${escapeHtml(pickLang(v, "title", loc))}</div>
                <div class="chapter-sub">ISBN ${escapeHtml(v.isbn_hk)} · ${v.price_coins} ${escapeHtml(t(loc, "coins_unit"))} / ${formatHkd(v.price_hkd_cents)}</div>
              </div>
              <div>
                ${
                  v.unlocked
                    ? `<span class="badge badge-free">✅ ${escapeHtml(t(loc, "unlocked"))}</span>`
                    : `<button type="button" class="secondary-btn compact-btn" data-buy-vol="${v.id}">${escapeHtml(t(loc, "buy_volume"))} (${formatHkd(v.price_hkd_cents)})</button>`
                }
              </div>
            </div>
          `
          )
          .join("")}
      </div>
    </section>

    <section class="panel-card">
      <h3>📑 ${escapeHtml(t(loc, "chapters_title"))}</h3>
      <div class="chapter-list">
        ${chs
          .map(
            (ch) => `
            <div class="chapter-row">
              <div class="chapter-main" data-open-ch="${ch.id}">
                <div class="chapter-title">
                  ${escapeHtml(pickLang(ch, "title", loc))}
                  ${
                    ch.is_free_preview
                      ? `<span class="badge badge-free" style="margin-left:6px;">${escapeHtml(t(loc, "free_preview"))}</span>`
                      : ch.unlocked
                      ? `<span class="badge badge-license" style="margin-left:6px;">${escapeHtml(t(loc, "unlocked"))}</span>`
                      : `<span class="badge" style="margin-left:6px;">🔒 ${ch.price_coins} ${escapeHtml(t(loc, "coins_unit"))}</span>`
                  }
                  ${ch.wait_for_free_eligible && !ch.unlocked ? `<span class="badge badge-coiao-15" style="margin-left:4px;">🎫 ${escapeHtml(t(loc, "wait_for_free"))}</span>` : ""}
                </div>
                <div class="chapter-sub">
                  ${escapeHtml(ch.title_ja)} · ${ch.page_count}P ${ch.is_back_catalog ? `· ${escapeHtml(t(loc, "back_catalog"))}` : ""}
                </div>
              </div>
              <div class="chapter-actions">
                <button type="button" class="${ch.unlocked ? "primary-btn" : "secondary-btn"} compact-btn" data-open-ch="${ch.id}">
                  ${escapeHtml(ch.unlocked ? t(loc, "read_now") : t(loc, "unlock_chapter"))}
                </button>
              </div>
            </div>
          `
          )
          .join("")}
      </div>
    </section>

    <section class="panel-card" id="comments-section">
      <h3>💬 ${escapeHtml(t(loc, "comments_title"))}</h3>
      <form class="comment-form" id="chapter-comment-form">
        <textarea name="body" placeholder="${escapeHtml(t(loc, "comment_placeholder"))}" required></textarea>
        <div class="comment-form-footer">
          <label class="checkbox-label">
            <input type="checkbox" name="is_spoiler" />
            <span>${escapeHtml(t(loc, "spoiler_label"))}</span>
          </label>
          <button type="submit" class="primary-btn compact-btn">${escapeHtml(t(loc, "post_comment"))}</button>
        </div>
      </form>
      <div id="comments-list">
        ${comments
          .map(
            (c) => `
            <div class="comment-item" data-comment-id="${c.id}">
              <div class="comment-head">
                <strong>${escapeHtml(c.author_display_name)}</strong>
                <span>${escapeHtml(c.created_at)}</span>
              </div>
              ${
                c.is_spoiler
                  ? `
                    <div class="spoiler-mask" data-spoiler-wrap="${c.id}">
                      <span>${escapeHtml(t(loc, "spoiler_hidden"))}</span>
                      <button type="button" class="secondary-btn compact-btn" data-reveal-spoiler="${c.id}" data-spoiler-text="${escapeHtml(c.body)}">
                        ${escapeHtml(t(loc, "reveal_spoiler"))}
                      </button>
                    </div>
                  `
                  : `<div style="font-size:0.9rem;">${escapeHtml(c.body)}</div>`
              }
            </div>
          `
          )
          .join("")}
      </div>
    </section>
  `;

  container.querySelector("#btn-back-home")?.addEventListener("click", () => navigate("home"));

  container.querySelector("#btn-toggle-fav")?.addEventListener("click", async (e) => {
    if (!state.user) {
      openAuthModal();
      return;
    }
    const btn = e.currentTarget;
    try {
      if (ent.is_favorite) {
        await api.removeFavorite(s.id);
        ent.is_favorite = false;
      } else {
        await api.addFavorite(s.id);
        ent.is_favorite = true;
      }
      if (btn) {
        btn.textContent = ent.is_favorite
          ? `❤️ ${t(loc, "favorite_remove")}`
          : `🤍 ${t(loc, "favorite_add")}`;
      }
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });

  container.querySelectorAll("[data-rate]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!state.user) {
        openAuthModal();
        return;
      }
      try {
        await api.rateSeries(s.id, Number(btn.getAttribute("data-rate")));
        showToast(loc === "en" ? "Rating saved!" : "評分已儲存！");
        renderSeriesDetailView(container, slug);
      } catch (err) {
        showToast(err.message, { isError: true });
      }
    });
  });

  container.querySelectorAll("[data-buy-vol]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!state.user) {
        openAuthModal();
        return;
      }
      const volId = Number(btn.getAttribute("data-buy-vol"));
      try {
        await api.checkout({
          item_type: "VOLUME",
          item_id: volId,
          payment_method: "fps",
          idempotency_key: `vol-${volId}-${Date.now()}`,
        });
        await refreshUserSession();
        showToast(loc === "en" ? "Volume purchased via FPS!" : "已透過轉數快成功購買整卷單行本！");
        renderSeriesDetailView(container, slug);
      } catch (err) {
        showToast(err.message, { isError: true });
      }
    });
  });

  container.querySelectorAll("[data-open-ch]").forEach((el) => {
    el.addEventListener("click", () => {
      const chId = Number(el.getAttribute("data-open-ch"));
      if (s.coiao_class === "CLASS_II_18" && !(state.user && state.user.is_adult_verified)) {
        showCoiaoGateModal(chId, {
          statutory_warning_zh_hk:
            "警告：本物品內容可能令人反感；不可將本物品派發、傳閱、出售、出租、交給或出借予年齡未滿18歲的人士，或將本物品向該等人士出示、播放或放映。（香港法例第390章《淫褻及不雅物品管制條例》第二類不雅物品）",
          statutory_warning_en:
            "WARNING: THIS ARTICLE CONTAINS MATERIAL WHICH MAY OFFEND AND MAY NOT BE DISTRIBUTED TO A PERSON UNDER THE AGE OF 18 YEARS. (HK Cap. 390 COIAO Class II)",
        });
        return;
      }
      openChapterReader(chId);
    });
  });

  container.querySelectorAll("[data-reveal-spoiler]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cid = btn.getAttribute("data-reveal-spoiler");
      const text = btn.getAttribute("data-spoiler-text") || "";
      const wrap = container.querySelector(`[data-spoiler-wrap="${cid}"]`);
      if (wrap) {
        const revealed = document.createElement("div");
        revealed.style.fontSize = "0.9rem";
        revealed.textContent = text;
        wrap.replaceWith(revealed);
      }
    });
  });

  container.querySelector("#chapter-comment-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.user) {
      openAuthModal();
      return;
    }
    if (!firstChId) return;
    const fd = new FormData(e.target);
    const body = String(fd.get("body") || "").trim();
    const is_spoiler = Boolean(fd.get("is_spoiler"));
    if (!body) return;
    const commentsList = container.querySelector("#comments-list");
    if (commentsList) {
      commentsList.innerHTML = `<div class="loading-state" style="padding:14px;">${loc === "en" ? "Posting comment..." : "正在發佈留言..."}</div>`;
    }
    try {
      await api.postComment(firstChId, body, is_spoiler);
      showToast(loc === "en" ? "Comment posted!" : "留言已發佈！");
      await renderSeriesDetailView(container, slug);
    } catch (err) {
      showToast(err.message, { isError: true });
      await renderSeriesDetailView(container, slug);
    }
  });
}

async function renderCurrentView() {
  const main = document.getElementById("main-content");
  if (!main) return;
  updateHeaderUI();

  try {
    if (state.view === "home") {
      await renderHomeView(main);
    } else if (state.view === "catalog") {
      await renderCatalogView(main);
    } else if (state.view === "series" && state.activeSeriesSlug) {
      await renderSeriesDetailView(main, state.activeSeriesSlug);
    } else if (state.view === "wallet") {
      await renderWalletView(main, {
        onRefreshUser: refreshUserSession,
        onOpenAuth: () => openAuthModal("login"),
      });
    } else if (state.view === "library") {
      await renderLibraryView(main, {
        onOpenSeries: openSeriesDetail,
        onOpenAuth: () => openAuthModal("login"),
        onRefreshUser: refreshUserSession,
      });
    } else {
      await renderHomeView(main);
    }
  } catch (err) {
    main.innerHTML = `<div class="panel-card">Error: ${escapeHtml(err.message)}</div>`;
  }
}

function navigate(nextView) {
  state.view = nextView;
  window.scrollTo({ top: 0, behavior: "instant" });
  renderCurrentView();
}

function openSeriesDetail(slug) {
  state.activeSeriesSlug = slug;
  state.view = "series";
  window.scrollTo({ top: 0, behavior: "instant" });
  renderCurrentView();
}

async function bootstrap() {
  setLocale(state.locale);
  setMtrSafeMode(state.mtrSafeMode);

  initReaderCallbacks({
    onRefreshUser: refreshUserSession,
    onOpenAuth: () => openAuthModal("login"),
    onOpenWallet: () => navigate("wallet"),
    onRefreshSeries: async () => {
      if (state.view === "series" && state.activeSeriesSlug) {
        await renderCurrentView();
      }
    },
  });

  document.getElementById("btn-brand-home")?.addEventListener("click", () => {
    state.searchQuery = "";
    const input = document.getElementById("global-search-input");
    if (input) input.value = "";
    navigate("home");
  });

  document.getElementById("btn-mtr-safe")?.addEventListener("click", () => {
    setMtrSafeMode(!state.mtrSafeMode);
    updateHeaderUI();
    renderCurrentView();
  });

  document.getElementById("btn-lang-toggle")?.addEventListener("click", () => {
    setLocale(state.locale === "zh-HK" ? "en" : "zh-HK");
    updateHeaderUI();
    renderCurrentView();
  });

  document.getElementById("btn-nav-library")?.addEventListener("click", () => navigate("library"));
  document.getElementById("btn-nav-wallet")?.addEventListener("click", () => navigate("wallet"));
  document.getElementById("btn-auth-trigger")?.addEventListener("click", () => openAuthModal("login"));

  document.querySelectorAll(".bottom-nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-nav");
      if (target) navigate(target);
    });
  });

  let searchTimer = null;
  document.getElementById("global-search-input")?.addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.view = "catalog";
      renderCurrentView();
    }, 180);
  });

  await registerServiceWorker();
  await refreshUserSession();
  await renderCurrentView();
}

bootstrap();
