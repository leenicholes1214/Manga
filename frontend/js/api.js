/** API client for 漫港 MangaHK (supports both HttpOnly cookie and Bearer token). */

const TOKEN_KEY = "mangahk_token";

export function getStoredToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

export class ApiError extends Error {
  constructor(status, detail) {
    const msg =
      (detail && (detail.message_zh_hk || detail.message)) ||
      (typeof detail === "string" ? detail : `HTTP ${status}`);
    super(msg);
    this.status = status;
    this.detail = detail || {};
    this.code = (detail && detail.code) || `HTTP_${status}`;
  }
}

export async function apiRequest(path, options = {}) {
  const headers = {
    Accept: "application/json",
    ...(options.headers || {}),
  };
  const token = getStoredToken();
  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }
  let body = options.body;
  if (body && typeof body === "object" && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }

  const resp = await fetch(path, {
    method: options.method || "GET",
    headers,
    body,
    credentials: "include",
  });

  if (options.rawResponse) {
    if (!resp.ok) {
      let detail = {};
      try {
        const parsed = await resp.json();
        detail = parsed.detail || parsed;
      } catch {
        // ignore
      }
      throw new ApiError(resp.status, detail);
    }
    return resp;
  }

  let data = null;
  try {
    data = await resp.json();
  } catch {
    data = null;
  }
  if (!resp.ok) {
    const detail = data && data.detail ? data.detail : data || { message: resp.statusText };
    throw new ApiError(resp.status, detail);
  }
  return data;
}

export const api = {
  health: () => apiRequest("/api/health"),
  register: (payload) => apiRequest("/api/auth/register", { method: "POST", body: payload }),
  login: (payload) => apiRequest("/api/auth/login", { method: "POST", body: payload }),
  logout: () => apiRequest("/api/auth/logout", { method: "POST" }),
  me: () => apiRequest("/api/auth/me"),
  verifyAdult: (payload) => apiRequest("/api/auth/verify-adult", { method: "POST", body: payload }),
  devices: () => apiRequest("/api/auth/devices"),
  revokeDevice: (deviceId) => apiRequest(`/api/auth/devices/${deviceId}`, { method: "DELETE" }),

  catalogHome: () => apiRequest("/api/catalog/home"),
  catalogSeries: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== "") {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest(`/api/catalog/series${suffix}`);
  },
  seriesDetail: (slug) => apiRequest(`/api/catalog/series/${encodeURIComponent(slug)}`),

  chapterManifest: (chapterId, { coiaoAck = false } = {}) =>
    apiRequest(`/api/reader/chapters/${chapterId}/manifest${coiaoAck ? "?coiao_ack=1" : ""}`),
  fetchSignedPageBlob: async (signedUrl) => {
    const resp = await apiRequest(signedUrl, { rawResponse: true, headers: { Accept: "image/png,image/*" } });
    return resp.blob();
  },

  library: () => apiRequest("/api/library"),
  addFavorite: (seriesId) => apiRequest(`/api/library/favorites/${seriesId}`, { method: "POST" }),
  removeFavorite: (seriesId) => apiRequest(`/api/library/favorites/${seriesId}`, { method: "DELETE" }),
  updateProgress: (chapterId, last_page, total_pages) =>
    apiRequest(`/api/library/progress/${chapterId}`, {
      method: "PUT",
      body: { last_page, total_pages },
    }),
  createBookmark: (chapter_id, page_number, note = "") =>
    apiRequest("/api/library/bookmarks", {
      method: "POST",
      body: { chapter_id, page_number, note },
    }),
  deleteBookmark: (bookmarkId) => apiRequest(`/api/library/bookmarks/${bookmarkId}`, { method: "DELETE" }),

  rateSeries: (seriesId, score) =>
    apiRequest(`/api/community/series/${seriesId}/ratings`, {
      method: "POST",
      body: { score },
    }),
  listComments: (chapterId) => apiRequest(`/api/community/chapters/${chapterId}/comments`),
  postComment: (chapterId, body, is_spoiler = false) =>
    apiRequest(`/api/community/chapters/${chapterId}/comments`, {
      method: "POST",
      body: { body, is_spoiler },
    }),

  packages: () => apiRequest("/api/commerce/packages"),
  wallet: () => apiRequest("/api/commerce/wallet"),
  checkout: (payload) => apiRequest("/api/commerce/checkout", { method: "POST", body: payload }),
  unlock: (payload) => apiRequest("/api/commerce/unlock", { method: "POST", body: payload }),
  cancelSubscription: () => apiRequest("/api/commerce/subscription/cancel", { method: "POST" }),
  orders: () => apiRequest("/api/commerce/orders"),
};
