const { contextBridge } = require('electron');

// Surface minimale exposée au renderer (aucun accès Node direct).
// TODO (futur) : stockage sécurisé du jeton via safeStorage du processus principal.
contextBridge.exposeInMainWorld('restaurantDesktop', {
  platform: process.platform,
  versions: {
    electron: process.versions.electron,
    chrome: process.versions.chrome,
  },
});
