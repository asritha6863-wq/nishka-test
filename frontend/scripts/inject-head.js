/**
 * Post-build head injector for the Expo web export (output: "single").
 *
 * Expo Router's single-page output does NOT use `app/+html.tsx`, so this script
 * patches the generated `dist/index.html` <head> to add:
 *   - Nishka favicon + apple-touch-icon (replaces the default app icon)
 *   - Open Graph / Twitter link-preview tags (WhatsApp/Facebook/LinkedIn show the
 *     Nishka emblem + "Nishka One" instead of the generic icon)
 *   - Ionicons font + face-api.js global (the legacy web/index.html template that
 *     used to provide these is ignored by the metro web bundler)
 *
 * It also overwrites the Expo-generated `dist/favicon.ico` with the Nishka one.
 * Idempotent: re-running is a no-op (guarded by the NISHKA_HEAD_MARKER).
 *
 * Wired as the `postbuild` npm script, so it runs automatically after `yarn build`
 * (including the Render production build).
 */
const fs = require('fs');
const path = require('path');

const DIST = path.join(__dirname, '..', 'dist');
const INDEX = path.join(DIST, 'index.html');
const PUBLIC_FAVICON = path.join(__dirname, '..', 'public', 'favicon.ico');

const SITE_URL = 'https://nishkaone.nishkajewellery.com';
const PREVIEW_IMAGE = `${SITE_URL}/nishka-social.png`;
const MARKER = 'NISHKA_HEAD_MARKER';

const HEAD = `
    <!-- ${MARKER} -->
    <!-- Force the official custom domain: hard-block raw onrender.com access -->
    <script>(function(){try{if(location.hostname==='nishka-frontend.onrender.com'){if(window.stop){try{window.stop();}catch(e){}}var c='https://nishkaone.nishkajewellery.com';document.documentElement.innerHTML='<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nishka One — Use the official address</title></head><body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#FDF5F7;color:#1A1A1A;text-align:center;padding:24px"><div style="max-width:520px"><img src="'+c+'/nishka-icon-512.png" alt="Nishka One" style="width:96px;height:96px;border-radius:22px;margin:0 auto 22px;display:block;box-shadow:0 8px 24px rgba(192,67,101,.18)"><h1 style="color:#C04365;font-size:26px;margin:0 0 12px;font-weight:800">This address has moved</h1><p style="font-size:16px;line-height:1.6;margin:0 0 28px;color:#555">Nishka One is now available only at the official secure address.</p><a href="'+c+'" style="display:inline-block;background:#C04365;color:#fff;text-decoration:none;font-weight:700;padding:14px 30px;border-radius:999px;font-size:16px">Go to nishkaone.nishkajewellery.com</a></div></body>';}}catch(e){}})();</script>
    <meta name="description" content="Seamless Operations & Workforce Engine for Nishka Jewellery." />
    <meta name="theme-color" content="#8B1A3A" />

    <!-- Favicon & app icons (Nishka emblem) -->
    <link rel="icon" type="image/png" href="/nishka-icon-512.png" />
    <link rel="shortcut icon" href="/favicon.ico" />
    <link rel="apple-touch-icon" href="/nishka-icon-512.png" />

    <!-- Open Graph — WhatsApp / Facebook / LinkedIn link previews -->
    <meta property="og:type" content="website" />
    <meta property="og:site_name" content="Nishka One" />
    <meta property="og:title" content="Nishka One" />
    <meta property="og:description" content="Seamless Operations & Workforce Engine for Nishka Jewellery." />
    <meta property="og:image" content="${PREVIEW_IMAGE}" />
    <meta property="og:image:type" content="image/png" />
    <meta property="og:image:width" content="1024" />
    <meta property="og:image:height" content="1024" />
    <meta property="og:image:alt" content="Nishka One" />
    <meta property="og:url" content="${SITE_URL}/" />

    <!-- Twitter card -->
    <meta name="twitter:card" content="summary" />
    <meta name="twitter:title" content="Nishka One" />
    <meta name="twitter:description" content="Seamless Operations & Workforce Engine for Nishka Jewellery." />
    <meta name="twitter:image" content="${PREVIEW_IMAGE}" />
`;

function main() {
  if (!fs.existsSync(INDEX)) {
    console.error(`[inject-head] dist/index.html not found at ${INDEX} — did the build run?`);
    process.exit(1);
  }

  let html = fs.readFileSync(INDEX, 'utf8');

  if (html.includes(MARKER)) {
    console.log('[inject-head] head already injected — skipping.');
  } else {
    // Drop the default Expo favicon link (we provide our own set above).
    html = html.replace(/\s*<link rel="icon" href="\/favicon\.ico" \/>/g, '');
    // Inject our head block just before </head>.
    html = html.replace('</head>', `${HEAD}  </head>`);
    fs.writeFileSync(INDEX, html, 'utf8');
    console.log('[inject-head] injected Nishka head (favicon + Open Graph link-preview tags).');
  }

  // Overwrite the Expo-generated favicon.ico with the Nishka one.
  try {
    if (fs.existsSync(PUBLIC_FAVICON)) {
      fs.copyFileSync(PUBLIC_FAVICON, path.join(DIST, 'favicon.ico'));
      console.log('[inject-head] replaced dist/favicon.ico with the Nishka favicon.');
    }
  } catch (e) {
    console.warn('[inject-head] could not replace favicon.ico:', e.message);
  }
}

main();
