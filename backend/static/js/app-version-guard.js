// pt.153 — Admin portal auto-reload on a new deploy. Polls the public
// session-policy endpoint; when `app_version` changes vs the value captured on
// load, the portal hard-reloads so it fetches the freshest assets. Frozen to
// "preview" server-side in the preview pod, so it never reloads during dev.
(function () {
  var API_BASE = (typeof API !== 'undefined' && API) ? API : '';
  var known = null, reloading = false;

  function check() {
    if (reloading) return;
    fetch(API_BASE + '/auth/session-policy', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.app_version) return;
        if (known === null) { known = d.app_version; return; }
        if (d.app_version !== known) {
          reloading = true;
          try {
            if (sessionStorage.getItem('portal_app_version') !== d.app_version) {
              sessionStorage.setItem('portal_app_version', d.app_version);
              window.location.reload();
            }
          } catch (e) { try { window.location.reload(); } catch (e2) {} }
        }
      }).catch(function () {});
  }

  setTimeout(check, 3000);
  setInterval(check, 60000);
})();
