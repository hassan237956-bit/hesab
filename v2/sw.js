/* Keeps «حساب‌کتاب ۲» working without the internet. scripts/build.mjs fills in the version, the fingerprint of the page
   and the other files. The page is kept only when its fingerprint is exactly the one this copy was made for, so a half
   downloaded or changed file never takes the place of a working one. Nothing of other addresses is touched, and no
   data of the person passes through here. */
'use strict';
const VERSION = "3.23";
const FINGERPRINT = "6e9d2161f59bd1bad388cbb33aaa92136180d9c91024d89fd82004ba98c7b454";
const FILES = ["manifest.webmanifest","icon-180.png","icon-192.png","icon-512.png","icon-maskable-512.png"];
const PREFIX = 'hesab2-';
const CACHE = PREFIX + FINGERPRINT.slice(0, 20);
const PAGE = new URL('index.html', self.registration.scope).href;

const hex = buffer => Array.from(new Uint8Array(buffer), b => b.toString(16).padStart(2, '0')).join('');

async function fill() {
  const cache = await caches.open(CACHE);
  if (!(await cache.match(PAGE))) {
    const response = await fetch(PAGE + '?v=' + FINGERPRINT.slice(0, 20), { cache: 'no-store', credentials: 'omit' });
    if (!response.ok) throw new Error('page ' + response.status);
    const bytes = await response.arrayBuffer();
    if (hex(await crypto.subtle.digest('SHA-256', bytes)) !== FINGERPRINT) throw new Error('not the page of this version');
    await cache.put(PAGE, new Response(bytes, { headers: { 'content-type': 'text/html; charset=utf-8' } }));
  }
  for (const file of FILES) {
    const address = new URL(file, self.registration.scope).href;
    if (!(await cache.match(address))) {
      const response = await fetch(address, { cache: 'no-store', credentials: 'omit' });
      if (!response.ok) throw new Error(file + ' ' + response.status);
      await cache.put(address, response);
    }
  }
}

self.addEventListener('install', event => { event.waitUntil(fill()); });

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    /* only this program's own earlier copies are removed */
    for (const name of await caches.keys()) if (name.startsWith(PREFIX) && name !== CACHE) await caches.delete(name);
    await self.clients.claim();
  })());
});

self.addEventListener('message', event => {
  const answer = text => { if (event.ports[0]) event.ports[0].postMessage(text); };
  if (event.data === 'skip') self.skipWaiting();
  else if (event.data === 'version') answer(VERSION);
  else if (event.data === 'ensure') event.waitUntil(fill().then(() => answer('ready'), () => answer('failed')));
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const address = new URL(request.url), scope = new URL(self.registration.scope);
  if (address.origin !== scope.origin || !address.pathname.startsWith(scope.pathname)) return;
  const rest = address.pathname.slice(scope.pathname.length);
  const isPage = request.mode === 'navigate' && (rest === '' || rest === 'index.html');
  if (!isPage && !FILES.includes(rest)) return;
  const wanted = isPage ? PAGE : new URL(rest, scope).href;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const kept = await cache.match(wanted);
    if (kept) return kept;
    /* the browser dropped the copy: serve from the network now, and keep a checked copy again */
    event.waitUntil(fill().catch(() => undefined));
    return fetch(request);
  })());
});
