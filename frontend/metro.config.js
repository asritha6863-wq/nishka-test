// metro.config.js
const { getDefaultConfig } = require("expo/metro-config");
const path = require('path');
const config = getDefaultConfig(__dirname);

// Use a stable on-disk store (shared across web/android) when metro-cache is reachable.
// Some installs (e.g. Vercel) nest metro-cache under metro, so look there too,
// and fall back to Metro's default cache if it still cannot be found.
let FileStore = null;
try {
  ({ FileStore } = require('metro-cache'));
} catch (e) {
  try {
    const metroDir = path.dirname(require.resolve('metro/package.json'));
    ({ FileStore } = require(require.resolve('metro-cache', { paths: [metroDir] })));
  } catch (e2) {
    FileStore = null;
  }
}
if (FileStore) {
  const root = process.env.METRO_CACHE_ROOT || path.join(__dirname, '.metro-cache');
  config.cacheStores = [
    new FileStore({ root: path.join(root, 'cache') }),
  ];
}


// // Exclude unnecessary directories from file watching
// config.watchFolders = [__dirname];
// config.resolver.blacklistRE = /(.*)\/(__tests__|android|ios|build|dist|.git|node_modules\/.*\/android|node_modules\/.*\/ios|node_modules\/.*\/windows|node_modules\/.*\/macos)(\/.*)?$/;

// // Alternative: use a more aggressive exclusion pattern
// config.resolver.blacklistRE = /node_modules\/.*\/(android|ios|windows|macos|__tests__|\.git|.*\.android\.js|.*\.ios\.js)$/;

// Reduce the number of workers to decrease resource usage
config.maxWorkers = 2;

module.exports = config;
