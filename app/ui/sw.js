/* Service worker пульта Бастет (релиз 1).

   Задача: приложение на телефоне открывается мгновенно и переживает
   кратковременную потерю связи с компьютером. Данные не кэшируем —
   они живут на ПК владельца; кэшируется только «оболочка» интерфейса.

   Регистрация выполняется только в защищённом контексте (HTTPS) и
   только на телефоне: на 127.0.0.1 компьютера SW не нужен, а на
   http:// без secure context он и не зарегистрируется. */

const CACHE = "bastet-shell-v1";
const SHELL = [
  "/",
  "/app.css",
  "/app.js",
  "/design/tokens.css",
  "/manifest.webmanifest",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // Данные и поток событий всегда из сети — кэш только для интерфейса.
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/core/")) return;

  event.respondWith(
    fetch(request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy)).catch(() => {});
        return response;
      })
      .catch(() => caches.match(request).then((hit) => hit || caches.match("/")))
  );
});
