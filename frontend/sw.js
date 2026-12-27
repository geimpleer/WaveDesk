// WaveDesk v1.3.0 — Network-only pass-through Service Worker
// Explicitly never caches or intercepts /api/* or /api/keepalive SSE streams.

self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  let url;
  try {
    url = new URL(req.url);
  } catch (e) {
    return;
  }

  // Never intercept or cache API calls or SSE keepalive streams
  if (url.pathname.startsWith("/api/") || url.pathname === "/api/keepalive") {
    return;
  }
  const accept = req.headers.get("accept") || "";
  if (accept.includes("text/event-stream")) {
    return;
  }

  // Pure network pass-through (zero offline stale cache for local live desktop server)
  return;
});
