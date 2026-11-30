const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('systemHub', {
  requestAll: () => ipcRenderer.send('daemon:command', { action: 'get_all' }),
  cleanRam: () => ipcRenderer.send('daemon:command', { action: 'clean_ram' }),
  cleanTemp: () => ipcRenderer.send('daemon:command', { action: 'clean_temp' }),
  gameBoost: () => ipcRenderer.send('daemon:command', { action: 'game_boost' }),
  killProcess: (name) => ipcRenderer.send('daemon:command', { action: 'kill_process', name }),

  refreshStartup: () => ipcRenderer.send('daemon:command', { action: 'refresh_startup' }),
  toggleStartup: (id, enabled) => ipcRenderer.send('daemon:command', { action: 'toggle_startup', id, enabled }),
  deleteStartup: (id) => ipcRenderer.send('daemon:command', { action: 'delete_startup', id }),

  refreshTweaks: () => ipcRenderer.send('daemon:command', { action: 'refresh_tweaks' }),
  applyTweak: (id, enabled) => ipcRenderer.send('daemon:command', { action: 'apply_tweak', id, enabled }),
  revertAllTweaks: () => ipcRenderer.send('daemon:command', { action: 'revert_all_tweaks' }),
  createRestorePoint: () => ipcRenderer.send('daemon:command', { action: 'create_restore_point' }),
  pingServers: () => ipcRenderer.send('daemon:command', { action: 'ping_servers' }),
  cleanGameCaches: () => ipcRenderer.send('daemon:command', { action: 'clean_game_caches' }),

  refreshApps: () => ipcRenderer.send('daemon:command', { action: 'refresh_apps' }),
  removeApps: (packageIds) => ipcRenderer.send('daemon:command', { action: 'remove_apps', packageIds }),

  setConfig: (config) => ipcRenderer.send('daemon:command', { action: 'set_config', config }),

  requestAppSettings: () => ipcRenderer.send('app:get-settings'),
  setAppSettings: (patch) => ipcRenderer.send('app:set-settings', patch),
  relaunchAdmin: () => ipcRenderer.send('app:relaunch-admin'),

  minimizeWindow: () => ipcRenderer.send('window:minimize'),
  hideToTray: () => ipcRenderer.send('window:hide'),

  onMetrics: (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on('daemon:metrics', h);
    return () => ipcRenderer.removeListener('daemon:metrics', h);
  },
  onStartupList: (cb) => {
    const h = (_, items) => cb(items);
    ipcRenderer.on('daemon:startup', h);
    return () => ipcRenderer.removeListener('daemon:startup', h);
  },
  onTweaksList: (cb) => {
    const h = (_, items) => cb(items);
    ipcRenderer.on('daemon:tweaks', h);
    return () => ipcRenderer.removeListener('daemon:tweaks', h);
  },
  onAppsList: (cb) => {
    const h = (_, items) => cb(items);
    ipcRenderer.on('daemon:apps', h);
    return () => ipcRenderer.removeListener('daemon:apps', h);
  },
  onPingResult: (cb) => {
    const h = (_, items) => cb(items);
    ipcRenderer.on('daemon:ping', h);
    return () => ipcRenderer.removeListener('daemon:ping', h);
  },
  onActionResult: (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on('daemon:action-result', h);
    return () => ipcRenderer.removeListener('daemon:action-result', h);
  },
  onToast: (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on('daemon:toast', h);
    return () => ipcRenderer.removeListener('daemon:toast', h);
  },
  onAppSettings: (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on('app:settings', h);
    return () => ipcRenderer.removeListener('app:settings', h);
  },
});
