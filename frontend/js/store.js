/** Centralized frontend state store for 漫港 MangaHK. */

const LOCALE_KEY = "mangahk_locale";
const MTR_KEY = "mangahk_mtr_safe";

export const state = {
  locale: (() => {
    try {
      return localStorage.getItem(LOCALE_KEY) === "en" ? "en" : "zh-HK";
    } catch {
      return "zh-HK";
    }
  })(),
  mtrSafeMode: (() => {
    try {
      return localStorage.getItem(MTR_KEY) === "1";
    } catch {
      return false;
    }
  })(),
  view: "home", // "home" | "catalog" | "series" | "wallet" | "library"
  activeSeriesSlug: null,
  searchQuery: "",
  filters: {
    demographic: "",
    coiao_class: "",
    sort: "popular",
  },
  user: null,
  devices: [],
  walletBalanceCoins: 0,
  subscription: null,
  rentalTicketAvailable: false,
  homeData: null,
  catalogItems: [],
  seriesDetail: null,
  packagesData: null,
};

export function setLocale(nextLocale) {
  state.locale = nextLocale === "en" ? "en" : "zh-HK";
  document.documentElement.lang = state.locale;
  try {
    localStorage.setItem(LOCALE_KEY, state.locale);
  } catch {
    // ignore
  }
}

export function setMtrSafeMode(enabled) {
  state.mtrSafeMode = Boolean(enabled);
  const shell = document.getElementById("app-shell");
  if (shell) {
    shell.classList.toggle("mtr-safe", state.mtrSafeMode);
  }
  try {
    localStorage.setItem(MTR_KEY, state.mtrSafeMode ? "1" : "0");
  } catch {
    // ignore
  }
}

export function setAuthProfile(meData) {
  const shell = document.getElementById("app-shell");
  if (!meData || !meData.user) {
    state.user = null;
    state.devices = [];
    state.walletBalanceCoins = 0;
    state.subscription = null;
    state.rentalTicketAvailable = false;
    if (shell) shell.setAttribute("data-auth-state", "anonymous");
    return;
  }
  state.user = meData.user;
  state.devices = meData.devices || [];
  state.walletBalanceCoins = Number(meData.wallet_balance_coins || 0);
  state.subscription = meData.subscription || null;
  state.rentalTicketAvailable = Boolean(meData.rental_ticket_available);
  if (shell) shell.setAttribute("data-auth-state", "authenticated");
}

export function showToast(message, { isError = false } = {}) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = `toast-item${isError ? " error" : ""}`;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 3600);
}
