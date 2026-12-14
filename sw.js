// Fate Builder service worker: makes the apps installable and lets them open offline.
// Pages and files from this site: try the network first, fall back to the saved copy.
// The sign-in library and fonts: use the saved copy, refresh it in the background.
// Supabase (logins and data) is never cached.
const CACHE = 'fate-builder-v11';
const SHELL = [
  './', './index.html', './gm.html', './config.js',
  './assets/golden-4df.b64', './manifest.webmanifest', './gm.webmanifest',
  './icons/player-192.png', './icons/player-512.png', './icons/player-32.png', './icons/player-apple-180.png',
  './icons/gm-192.png', './icons/gm-512.png', './icons/gm-32.png', './icons/gm-apple-180.png'
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin === location.origin) {
    e.respondWith(
      fetch(req)
        .then(res => {
          if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
          return res;
        })
        .catch(() => caches.match(req, { ignoreSearch: true })
          .then(hit => hit || (req.mode === 'navigate' ? caches.match(url.pathname.endsWith('gm.html') ? './gm.html' : './index.html') : undefined)))
    );
    return;
  }

  if (['cdn.jsdelivr.net', 'fonts.googleapis.com', 'fonts.gstatic.com'].includes(url.hostname)) {
    e.respondWith(
      caches.match(req).then(hit => {
        const net = fetch(req).then(res => {
          if (res.ok || res.type === 'opaque') { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
          return res;
        }).catch(() => hit);
        return hit || net;
      })
    );
  }
});
