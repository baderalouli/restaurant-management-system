#!/usr/bin/env node
/**
 * Vérifie la configuration d'empaquetage Electron (statique, sans dépendance).
 * Ne prouve PAS que l'installateur Windows fonctionne : electron-builder
 * doit être exécuté sur Windows (ou un hôte adapté) pour produire le .exe.
 *
 * Usage : node scripts/verify_electron_config.mjs
 *         (depuis apps/desktop : npm run verify:electron)
 * Prérequis : le frontend doit être construit (npm run build) pour dist/.
 */
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const desktop = join(root, 'apps', 'desktop');

let failures = 0;
function check(label, ok, hint = '') {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}${!ok && hint ? ` — ${hint}` : ''}`);
  if (!ok) failures += 1;
}

const pkgPath = join(desktop, 'package.json');
check('apps/desktop/package.json exists', existsSync(pkgPath));
const pkg = JSON.parse(readFileSync(pkgPath, 'utf8'));
const build = pkg.build ?? {};

check('package.json main points to electron/main.cjs', pkg.main === 'electron/main.cjs', `main=${pkg.main}`);
check('build.appId is set', typeof build.appId === 'string' && build.appId.includes('.'), `appId=${build.appId}`);
check('build.productName is set', typeof build.productName === 'string' && build.productName.length > 0);

const winTarget = build.win?.target;
const winTargets = Array.isArray(winTarget) ? winTarget : [winTarget];
check('build.win.target includes nsis', winTargets.includes('nsis'), `target=${JSON.stringify(winTarget)}`);

const files = Array.isArray(build.files) ? build.files : [];
check('build.files includes dist', files.some((f) => String(f).includes('dist')), JSON.stringify(files));
check('build.files includes electron', files.some((f) => String(f).includes('electron')), JSON.stringify(files));
check('build.files includes package.json', files.some((f) => String(f).includes('package.json')), JSON.stringify(files));

check('nsis.createDesktopShortcut is true', build.nsis?.createDesktopShortcut === true);
check('nsis.createStartMenuShortcut is true', build.nsis?.createStartMenuShortcut === true);
check('nsis.oneClick is false (assisted installer)', build.nsis?.oneClick === false);

const mainPath = join(desktop, 'electron', 'main.cjs');
check('electron/main.cjs exists', existsSync(mainPath));
const mainSrc = existsSync(mainPath) ? readFileSync(mainPath, 'utf8') : '';
check('main.cjs contextIsolation: true', /contextIsolation:\s*true/.test(mainSrc));
check('main.cjs nodeIntegration: false', /nodeIntegration:\s*false/.test(mainSrc));
check('main.cjs sandbox: true', /sandbox:\s*true/.test(mainSrc));
check('main.cjs loads dist/index.html in production', mainSrc.includes('dist') && mainSrc.includes('index.html'));

const preloadPath = join(desktop, 'electron', 'preload.cjs');
check('electron/preload.cjs exists', existsSync(preloadPath));
const preloadSrc = existsSync(preloadPath) ? readFileSync(preloadPath, 'utf8') : '';
check('preload uses contextBridge', preloadSrc.includes('contextBridge.exposeInMainWorld'));
check(
  'preload is minimal (no ipcRenderer/fs/child_process exposed)',
  !/ipcRenderer|require\(['"](?:node:)?(?:fs|child_process|os|path)['"]\)/.test(preloadSrc),
);

check(
  'dist/index.html exists (built frontend)',
  existsSync(join(desktop, 'dist', 'index.html')),
  'run `npm run build` in apps/desktop first',
);

console.log('');
if (failures > 0) {
  console.log(`Electron config verification FAILED (${failures} check(s)).`);
  process.exit(1);
}
console.log('Electron config verification passed (static checks only — the Windows NSIS installer itself was not built or tested here).');
