// Page: network first, so a new deploy shows at once; the last copy is used offline.
// three.js (pinned version), fonts and icons: cache first.
const CACHE = 'canyon-v1';
const T = 'https://cdn.jsdelivr.net/npm/three@0.170.0/';
const P = T + 'examples/jsm/';
const LIBS = [T + 'build/three.module.min.js',
  ...['EffectComposer', 'RenderPass', 'UnrealBloomPass', 'OutputPass', 'Pass', 'ShaderPass', 'MaskPass'].map((n) => P + 'postprocessing/' + n + '.js'),
  ...['CopyShader', 'LuminosityHighPassShader', 'OutputShader'].map((n) => P + 'shaders/' + n + '.js'),
  P + 'utils/BufferGeometryUtils.js'];
const HOSTS = ['cdn.jsdelivr.net', 'fonts.googleapis.com', 'fonts.gstatic.com'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(['/', '/manifest.webmanifest', '/icons/icon-192.png', ...LIBS])).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const req = e.request, url = new URL(req.url), own = url.origin === location.origin;
  if (req.method !== 'GET' || !(own || HOSTS.includes(url.hostname))) return;
  const keep = (key) => (res) => {
    if (res.ok || res.type === 'opaque') { const copy = res.clone(); e.waitUntil(caches.open(CACHE).then((c) => c.put(key, copy))); }
    return res;
  };
  if (req.mode === 'navigate') {
    if (url.pathname !== '/') return;
    e.respondWith(fetch(req).then(keep('/')).catch(() => caches.match('/')));
  } else {
    e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then(keep(req))));
  }
});
