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
    <meta name="description" content="Nishka One — Simply Seamless. Nishka Jewellery's performance, sales & operations platform." />
    <meta name="theme-color" content="#8B1A3A" />

    <!-- Favicon & app icons (Nishka emblem) -->
    <link rel="icon" type="image/png" href="/nishka-social.png" />
    <link rel="shortcut icon" href="/favicon.ico" />
    <link rel="apple-touch-icon" href="/nishka-icon-512.png" />

    <!-- Open Graph — WhatsApp / Facebook / LinkedIn link previews -->
    <meta property="og:type" content="website" />
    <meta property="og:site_name" content="Nishka One" />
    <meta property="og:title" content="Nishka One" />
    <meta property="og:description" content="Simply Seamless — Nishka Jewellery performance & sales platform." />
    <meta property="og:image" content="${PREVIEW_IMAGE}" />
    <meta property="og:image:type" content="image/png" />
    <meta property="og:image:width" content="1024" />
    <meta property="og:image:height" content="1024" />
    <meta property="og:image:alt" content="Nishka One" />
    <meta property="og:url" content="${SITE_URL}/" />

    <!-- Twitter card -->
    <meta name="twitter:card" content="summary" />
    <meta name="twitter:title" content="Nishka One" />
    <meta name="twitter:description" content="Simply Seamless — Nishka Jewellery performance & sales platform." />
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
