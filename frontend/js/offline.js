/** Offline PWA manager: Service Worker registration and offline chapter metadata cache. */

const OFFLINE_INDEX_KEY = "mangahk_offline_chapters";

export async function registerServiceWorker() {
  if (!("serviceWorker" in navigator)) return null;
  try {
    const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
    return reg;
  } catch {
    return null;
  }
}

export function listOfflineChapters() {
  try {
    const raw = localStorage.getItem(OFFLINE_INDEX_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveOfflineChapterMeta(chapterInfo) {
  const items = listOfflineChapters().filter((c) => c.id !== chapterInfo.id);
  items.unshift({
    id: chapterInfo.id,
    series_slug: chapterInfo.series_slug,
    series_title_zh_hk: chapterInfo.series_title_zh_hk,
    series_title_en: chapterInfo.series_title_en,
    chapter_number: chapterInfo.chapter_number,
    title_zh_hk: chapterInfo.title_zh_hk,
    title_en: chapterInfo.title_en,
    saved_at: new Date().toISOString(),
  });
  try {
    localStorage.setItem(OFFLINE_INDEX_KEY, JSON.stringify(items.slice(0, 30)));
  } catch {
    // ignore
  }
  return items;
}

export function clearOfflineChapters() {
  try {
    localStorage.removeItem(OFFLINE_INDEX_KEY);
  } catch {
    // ignore
  }
  if (navigator.serviceWorker && navigator.serviceWorker.controller) {
    navigator.serviceWorker.controller.postMessage({ type: "CLEAR_OFFLINE_CACHE" });
  }
}
