/** Wallet, Coin Packs, Monthly Pass, and Simulated HK Checkout view. */

import { api } from "./api.js";
import { formatHkd, pickLang, t } from "./i18n.js";
import { showToast, state } from "./store.js";

let selectedPackId = "pack_hk68";
let selectedMethod = "fps";
let lastReceipt = null;

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export async function renderWalletView(container, { onRefreshUser, onOpenAuth }) {
  const loc = state.locale;
  if (!state.packagesData) {
    state.packagesData = await api.packages();
  }
  const pkgs = state.packagesData;
  const packs = pkgs.coin_packs || [];
  const passPlan = pkgs.monthly_pass;
  const methods = pkgs.payment_methods || [];

  let walletData = null;
  let ordersData = null;
  if (state.user) {
    try {
      [walletData, ordersData] = await Promise.all([api.wallet(), api.orders()]);
      state.walletBalanceCoins = Number(walletData.balance_coins || 0);
      state.subscription = walletData.subscription || null;
    } catch {
      // ignore
    }
  }

  const chosenPack = packs.find((p) => p.id === selectedPackId) || packs[0];

  container.innerHTML = `
    <div class="section-block">
      <div class="section-header">
        <h2>💰 ${escapeHtml(t(loc, "wallet_title"))}</h2>
        ${
          state.user
            ? `<span class="badge badge-license">${escapeHtml(t(loc, "wallet_balance"))}: <strong>${state.walletBalanceCoins} ${escapeHtml(t(loc, "coins_unit"))}</strong></span>`
            : `<button type="button" class="primary-btn compact-btn" id="btn-wallet-login">${escapeHtml(t(loc, "auth_btn"))}</button>`
        }
      </div>

      ${
        lastReceipt
          ? `
            <div class="qr-receipt-box" data-testid="checkout-receipt">
              <strong>✅ ${escapeHtml(t(loc, "checkout_success"))}</strong>
              <div style="font-size:0.86rem;margin-top:6px;">
                ${escapeHtml(pickLang(lastReceipt.order, "item_title", loc))} · ${formatHkd(lastReceipt.order.amount_hkd_cents)} ·
                <code>${escapeHtml(lastReceipt.order.order_no)}</code>
              </div>
              <div style="font-size:0.82rem;color:var(--text-muted);margin-top:4px;">
                ${escapeHtml(
                  loc === "en"
                    ? lastReceipt.payment_instructions.display_en || ""
                    : lastReceipt.payment_instructions.display_zh_hk || ""
                )}
              </div>
              ${
                lastReceipt.payment_instructions.qr_payload
                  ? `<div class="qr-code-visual">QR: ${escapeHtml(lastReceipt.payment_instructions.qr_payload)}</div>`
                  : ""
              }
            </div>
          `
          : ""
      }

      <div class="panel-card" style="margin-top:16px;">
        <h3>🪙 ${escapeHtml(t(loc, "coin_packs_title"))}</h3>
        <div class="packs-grid">
          ${packs
            .map(
              (p) => `
              <div class="pack-card${p.id === chosenPack.id ? " selected" : ""}${p.popular ? " popular" : ""}" data-pack-id="${escapeHtml(p.id)}" style="cursor:pointer;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <strong>${escapeHtml(pickLang(p, "name", loc))}</strong>
                  ${p.popular ? `<span class="badge badge-coiao-15">HOT</span>` : ""}
                </div>
                <div style="font-size:1.35rem;font-weight:800;color:var(--gold);">${formatHkd(p.price_hkd_cents)}</div>
                <div style="font-size:0.8rem;color:var(--text-muted);">
                  ${p.total_coins} ${escapeHtml(t(loc, "coins_unit"))}${p.bonus_coins ? ` (+${p.bonus_coins} bonus)` : ""}
                </div>
              </div>
            `
            )
            .join("")}
        </div>

        <h3 style="margin-top:14px;">💳 ${escapeHtml(t(loc, "select_payment"))}</h3>
        <div class="payment-methods-grid" role="radiogroup" aria-label="${escapeHtml(t(loc, "select_payment"))}">
          ${methods
            .map(
              (m) => `
              <div role="radio" tabindex="0" aria-checked="${selectedMethod === m.code ? "true" : "false"}" class="pm-btn${selectedMethod === m.code ? " active" : ""}" data-pm="${escapeHtml(m.code)}">
                <strong>${escapeHtml(loc === "en" ? m.name_en : m.name_zh_hk)}</strong>
                <span class="pm-badge">${escapeHtml(m.badge)}</span>
              </div>
            `
            )
            .join("")}
        </div>

        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:14px;">
          <button type="button" class="primary-btn" id="btn-checkout-coins">
            ${escapeHtml(t(loc, "confirm_pay"))} ${formatHkd(chosenPack.price_hkd_cents)} (${escapeHtml(pickLang(chosenPack, "name", loc))})
          </button>
        </div>
      </div>

      <div class="panel-card">
        <h3>✨ ${escapeHtml(t(loc, "monthly_pass_title"))}</h3>
        <p style="margin:0 0 10px;font-size:0.88rem;color:var(--text-muted);">
          ${escapeHtml(pickLang(passPlan, "description", loc))}
        </p>
        ${
          state.subscription
            ? `
              <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;background:rgba(46,204,113,0.12);border:1px solid var(--green);border-radius:8px;padding:12px;">
                <div>
                  <strong style="color:var(--green);">✅ ${escapeHtml(passPlan.name_zh_hk)} (${escapeHtml(state.subscription.status)})</strong>
                  <div style="font-size:0.8rem;color:var(--text-muted);">到期日 / Ends: ${escapeHtml(state.subscription.current_period_end)}</div>
                </div>
                ${
                  state.subscription.status === "ACTIVE"
                    ? `<button type="button" class="secondary-btn" id="btn-cancel-pass">${escapeHtml(t(loc, "cancel_pass"))}</button>`
                    : ""
                }
              </div>
            `
            : `
              <button type="button" class="primary-btn" id="btn-checkout-pass">
                ${escapeHtml(t(loc, "monthly_pass_title"))} · ${formatHkd(passPlan.price_hkd_cents)}/mo
              </button>
            `
        }
      </div>

      ${
        ordersData && ordersData.orders && ordersData.orders.length > 0
          ? `
            <div class="panel-card">
              <h3>🧾 ${escapeHtml(t(loc, "orders_title"))}</h3>
              <div class="chapter-list">
                ${ordersData.orders
                  .slice(0, 10)
                  .map(
                    (o) => `
                    <div class="chapter-row">
                      <div>
                        <div class="chapter-title">${escapeHtml(pickLang(o, "item_title", loc))}</div>
                        <div class="chapter-sub">${escapeHtml(o.order_no)} · ${escapeHtml(o.payment_method.toUpperCase())} · ${escapeHtml(o.status)}</div>
                      </div>
                      <strong style="color:var(--gold);">${formatHkd(o.amount_hkd_cents)}</strong>
                    </div>
                  `
                  )
                  .join("")}
              </div>
            </div>
          `
          : ""
      }
    </div>
  `;

  container.querySelector("#btn-wallet-login")?.addEventListener("click", onOpenAuth);

  container.querySelectorAll("[data-pack-id]").forEach((el) => {
    el.addEventListener("click", () => {
      selectedPackId = el.getAttribute("data-pack-id") || selectedPackId;
      renderWalletView(container, { onRefreshUser, onOpenAuth });
    });
  });

  container.querySelectorAll("[data-pm]").forEach((el) => {
    el.addEventListener("click", () => {
      selectedMethod = el.getAttribute("data-pm") || selectedMethod;
      renderWalletView(container, { onRefreshUser, onOpenAuth });
    });
  });

  container.querySelector("#btn-checkout-coins")?.addEventListener("click", async () => {
    if (!state.user) {
      onOpenAuth();
      return;
    }
    try {
      const res = await api.checkout({
        item_type: "COIN_PACK",
        item_id: chosenPack.id,
        payment_method: selectedMethod,
        idempotency_key: `web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      });
      lastReceipt = res;
      await onRefreshUser();
      showToast(t(loc, "checkout_success"));
      renderWalletView(container, { onRefreshUser, onOpenAuth });
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });

  container.querySelector("#btn-checkout-pass")?.addEventListener("click", async () => {
    if (!state.user) {
      onOpenAuth();
      return;
    }
    try {
      const res = await api.checkout({
        item_type: "MONTHLY_PASS",
        item_id: passPlan.id,
        payment_method: selectedMethod,
        idempotency_key: `pass-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      });
      lastReceipt = res;
      await onRefreshUser();
      showToast(t(loc, "checkout_success"));
      renderWalletView(container, { onRefreshUser, onOpenAuth });
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });

  container.querySelector("#btn-cancel-pass")?.addEventListener("click", async () => {
    try {
      await api.cancelSubscription();
      await onRefreshUser();
      showToast(loc === "en" ? "Subscription set to cancel at period end." : "已取消下期自動續費。");
      renderWalletView(container, { onRefreshUser, onOpenAuth });
    } catch (err) {
      showToast(err.message, { isError: true });
    }
  });
}
