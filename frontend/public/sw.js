/* Nishka One — web push service worker (pt.425). Shows the alert and opens the right screen on tap. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));

self.addEventListener('push', (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = { title: 'Nishka One', body: event.data ? event.data.text() : '' }; }
  const title = data.title || 'Nishka One';
  const options = {
    body: data.body || '',
    icon: '/nishka-icon-512.png',
    badge: '/nishka-icon-512.png',
    tag: data.tag || undefined,
    renotify: !!data.tag,
    data: { url: data.url || '/notifications' },
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/notifications';
  const target = new URL(url, self.location.origin).href;
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
    for (const c of list) {
      if ('focus' in c) { c.navigate ? c.navigate(target).then((w) => w && w.focus()) : c.focus(); return; }
    }
    return self.clients.openWindow(target);
  }));
});
