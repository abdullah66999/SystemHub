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
  refreshNetwork: () => ipcRenderer.send('daemon:command', { action: 'refresh_network' }),
  benchmarkDns: () => ipcRenderer.send('daemon:command', { action: 'benchmark_dns' }),
  setDnsPreset: (presetId) => ipcRenderer.send('daemon:command', { action: 'set_dns_preset', presetId }),
  setWifiAutoconfig: (enabled) => ipcRenderer.send('daemon:command', { action: 'set_wifi_autoconfig', enabled }),
  flushNetwork: () => ipcRenderer.send('daemon:command', { action: 'flush_network' }),
  runTraceroute: (host) => ipcRenderer.send('daemon:command', { action: 'run_traceroute', host }),
  turboNetworkBoost: () => ipcRenderer.send('daemon:command', { action: 'turbo_network_boost' }),
  startLivePing: (host) => ipcRenderer.send('daemon:command', { action: 'start_live_ping', host }),
  stopLivePing: () => ipcRenderer.send('daemon:command', { action: 'stop_live_ping' }),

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
  onNetworkInfo: (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on('daemon:network-info', h);
    return () => ipcRenderer.removeListener('daemon:network-info', h);
  },
  onDnsBenchmark: (cb) => {
    const h = (_, items) => cb(items);
    ipcRenderer.on('daemon:dns-benchmark', h);
    return () => ipcRenderer.removeListener('daemon:dns-benchmark', h);
  },
  onLivePing: (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on('daemon:live-ping', h);
    return () => ipcRenderer.removeListener('daemon:live-ping', h);
  },
  onTraceroute: (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on('daemon:traceroute', h);
    return () => ipcRenderer.removeListener('daemon:traceroute', h);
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
