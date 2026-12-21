const SHELL_CACHE = "mangahk-shell-v1";
const OFFLINE_CACHE = "mangahk-offline-v1";

const APP_SHELL_URLS = [
  "/",
  "/manifest.webmanifest",
  "/css/styles.css",
  "/js/app.js",
  "/js/api.js",
  "/js/i18n.js",
  "/js/store.js",
  "/js/scramble.js",
  "/js/reader.js",
  "/js/checkout.js",
  "/js/library.js",
  "/js/offline.js",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      .then((cache) => cache.addAll(APP_SHELL_URLS).catch(() => undefined))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((k) => k !== SHELL_CACHE && k !== OFFLINE_CACHE)
            .map((k) => caches.delete(k))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // Never intercept or cache live DRM signed pages via default fetch handler
  if (url.pathname.startsWith("/api/reader/pages/")) {
    return;
  }

  // Network-first for API requests (fallback to offline cache if available)
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(
      fetch(req).catch(() => caches.match(req))
    );
    return;
  }

  // Cache-first with network fallback for app shell assets
  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((resp) => {
        if (resp && resp.ok && url.origin === self.location.origin) {
          const copy = resp.clone();
          caches.open(SHELL_CACHE).then((c) => c.put(req, copy)).catch(() => undefined);
        }
        return resp;
      });
    })
  );
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type === "CLEAR_OFFLINE_CACHE") {
    event.waitUntil(caches.delete(OFFLINE_CACHE));
  }
});
