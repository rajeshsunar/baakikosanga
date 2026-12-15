/* Baaki Ko Sanga service worker (Phase 8).
 *
 * - App files (/_next/static, icons, fonts): cache-first — they never change
 *   under the same URL.
 * - Pages: network-first; offline → the last copy of that page (or the
 *   dashboard), so the installed app still opens.
 * - API reads (GET to the backend, signed in): network-first; offline → the
 *   last copy, marked with X-Baaki-Cached-At so the app can say
 *   "last updated 10:42".
 * - Never cached: anything that isn't GET (saves must be live — a cached
 *   "saved" would be a lie), the assistant, PDFs, exports, and responses the
 *   server marks no-store.
 *
 * The page clears the "api" cache when the signed-in user changes or signs
 * out, so one person's records never show for another on a shared phone.
 */

const VERSION = "v1";
const STATIC = `static-${VERSION}`;
const PAGES = `pages-${VERSION}`;
const RSC = `rsc-${VERSION}`;
const API = "api"; // not versioned: the page clears it by name
const API_ORIGIN = new URL(self.location.href).searchParams.get("api") || "";

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keep = new Set([STATIC, PAGES, RSC, API]);
      for (const name of await caches.keys()) if (!keep.has(name)) await caches.delete(name);
      await self.clients.claim();
    })(),
  );
});

function neverCache(url) {
  return /\/assistant\/|\/pdf(\?|$)|\/transactions\/export/.test(url.pathname);
}

function cacheable(response) {
  return response.ok && !/no-store/i.test(response.headers.get("Cache-Control") || "");
}

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (cacheable(response)) (await caches.open(STATIC)).put(request, response.clone());
  return response;
}

async function pageNetworkFirst(request, isPage) {
  const cache = await caches.open(isPage ? PAGES : RSC);
  try {
    const response = await fetch(request);
    // Pages are kept even when marked no-store (Next marks pages that read the
    // query string that way): they hold no user data — the app loads that
    // from the API, whose no-store answers are never kept.
    if (response.ok && response.type === "basic") await cache.put(request.url, response.clone());
    return response;
  } catch (error) {
    // Next marks pages "Vary: RSC, …"; our copies are already split by kind, so ignore Vary.
    // Pages fall back to the same page (any query), then the dashboard; React
    // data requests (?_rsc=…) only to their exact copy — never to an HTML page.
    const options = { ignoreVary: true };
    const cached = isPage
      ? (await cache.match(request.url, options)) ||
        (await cache.match(request.url, { ...options, ignoreSearch: true })) ||
        (await cache.match(new URL("/dashboard", self.location.origin).href, options))
      : await cache.match(request.url, options);
    if (cached) return cached;
    throw error;
  }
}

async function apiNetworkFirst(request) {
  const cache = await caches.open(API);
  try {
    const response = await fetch(request);
    if (cacheable(response)) {
      const headers = new Headers(response.headers);
      headers.set("X-Baaki-Cached-At", String(Date.now()));
      const body = await response.clone().arrayBuffer();
      await cache.put(request.url, new Response(body, { status: response.status, headers }));
    }
    return response;
  } catch (error) {
    const cached = await cache.match(request.url, { ignoreVary: true });
    if (!cached) throw error;
    // A fresh Response (not the cached CORS one) so the page can read our header.
    const headers = new Headers(cached.headers);
    headers.set("X-Baaki-From-Cache", "1");
    return new Response(await cached.arrayBuffer(), { status: 200, headers });
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return; // saves always go to the network
  const url = new URL(request.url);

  if (API_ORIGIN && url.origin === API_ORIGIN) {
    if (neverCache(url) || !request.headers.get("Authorization")) return;
    event.respondWith(apiNetworkFirst(request));
    return;
  }
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/icons/") || /\.(woff2?|ttf|png|svg|ico)$/.test(url.pathname)) {
    event.respondWith(cacheFirst(request));
    return;
  }
  if (request.mode === "navigate") event.respondWith(pageNetworkFirst(request, true));
  else if (request.headers.get("RSC") === "1") event.respondWith(pageNetworkFirst(request, false));
});
