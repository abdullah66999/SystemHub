const { contextBridge, ipcRenderer, webUtils } = require('electron');

function makeListener(channel) {
  return (cb) => {
    const h = (_, data) => cb(data);
    ipcRenderer.on(channel, h);
    return () => ipcRenderer.removeListener(channel, h);
  };
}

contextBridge.exposeInMainWorld('systemHub', {
  requestAll: () => ipcRenderer.send('daemon:command', { action: 'get_all' }),
  cleanRam: () => ipcRenderer.send('daemon:command', { action: 'clean_ram' }),
  cleanRamHeavy: (killNames, purgeStandby = true) => ipcRenderer.send('daemon:command', { action: 'clean_ram_heavy', killNames, purgeStandby }),
  purgeStandby: () => ipcRenderer.send('daemon:command', { action: 'purge_standby' }),
  cleanTemp: () => ipcRenderer.send('daemon:command', { action: 'clean_temp' }),
  gameBoost: () => ipcRenderer.send('daemon:command', { action: 'game_boost' }),
  saveBaseline: () => ipcRenderer.send('daemon:command', { action: 'save_baseline' }),
  killProcess: (name) => ipcRenderer.send('daemon:command', { action: 'kill_process', name }),

  refreshStartup: () => ipcRenderer.send('daemon:command', { action: 'refresh_startup' }),
  toggleStartup: (id, enabled) => ipcRenderer.send('daemon:command', { action: 'toggle_startup', id, enabled }),
  deleteStartup: (id) => ipcRenderer.send('daemon:command', { action: 'delete_startup', id }),

  refreshTweaks: () => ipcRenderer.send('daemon:command', { action: 'refresh_tweaks' }),
  applyTweak: (id, enabled) => ipcRenderer.send('daemon:command', { action: 'apply_tweak', id, enabled }),
  revertAllTweaks: () => ipcRenderer.send('daemon:command', { action: 'revert_all_tweaks' }),
  createRestorePoint: () => ipcRenderer.send('daemon:command', { action: 'create_restore_point' }),

  pingServers: () => ipcRenderer.send('daemon:command', { action: 'ping_servers' }),
  addCustomServer: (name, host) => ipcRenderer.send('daemon:command', { action: 'add_custom_server', name, host }),
  removeCustomServer: (id) => ipcRenderer.send('daemon:command', { action: 'remove_custom_server', id }),
  cleanGameCaches: () => ipcRenderer.send('daemon:command', { action: 'clean_game_caches' }),
  refreshNetwork: () => ipcRenderer.send('daemon:command', { action: 'refresh_network' }),
  benchmarkDns: () => ipcRenderer.send('daemon:command', { action: 'benchmark_dns' }),
  setDnsPreset: (presetId) => ipcRenderer.send('daemon:command', { action: 'set_dns_preset', presetId }),
  setWifiAutoconfig: (enabled) => ipcRenderer.send('daemon:command', { action: 'set_wifi_autoconfig', enabled }),
  flushNetwork: () => ipcRenderer.send('daemon:command', { action: 'flush_network' }),
  runTraceroute: (host) => ipcRenderer.send('daemon:command', { action: 'run_traceroute', host }),
  runBufferbloat: (host) => ipcRenderer.send('daemon:command', { action: 'run_bufferbloat', host }),
  turboNetworkBoost: () => ipcRenderer.send('daemon:command', { action: 'turbo_network_boost' }),
  startLivePing: (host) => ipcRenderer.send('daemon:command', { action: 'start_live_ping', host }),
  stopLivePing: () => ipcRenderer.send('daemon:command', { action: 'stop_live_ping' }),

  scanJunk: () => ipcRenderer.send('daemon:command', { action: 'scan_junk' }),
  cleanJunk: (catIds) => ipcRenderer.send('daemon:command', { action: 'clean_junk', catIds }),
  analyzeDisk: (drive) => ipcRenderer.send('daemon:command', { action: 'analyze_disk', drive }),

  aiTest: (params) => ipcRenderer.send('daemon:command', { action: 'ai_test', ...params }),
  aiDiagnose: (focus) => ipcRenderer.send('daemon:command', { action: 'ai_diagnose', focus }),
  aiChat: (message, history) => ipcRenderer.send('daemon:command', { action: 'ai_chat', message, history }),
  aiExplain: (kind, name, detail) => ipcRenderer.send('daemon:command', { action: 'ai_explain', kind, name, detail }),

  avStatus: () => ipcRenderer.send('daemon:command', { action: 'av_status' }),
  avScanSystem: (mode = 'quick') => ipcRenderer.send('daemon:command', { action: 'av_scan_system', mode }),
  avScanPath: (path) => ipcRenderer.send('daemon:command', { action: 'av_scan_path', path }),
  avUpdateRules: () => ipcRenderer.send('daemon:command', { action: 'av_update_rules' }),
  avQuarantine: (path, reason) => ipcRenderer.send('daemon:command', { action: 'av_quarantine', path, reason }),
  avRestore: (id) => ipcRenderer.send('daemon:command', { action: 'av_restore', id }),
  avDeleteQuarantine: (id) => ipcRenderer.send('daemon:command', { action: 'av_delete_quarantine', id }),
  avAiAnalyze: (finding) => ipcRenderer.send('daemon:command', { action: 'av_ai_analyze', finding }),
  avScanUrl: (url) => ipcRenderer.send('daemon:command', { action: 'av_scan_url', url }),
  avFirewallList: () => ipcRenderer.send('daemon:command', { action: 'av_firewall_list' }),
  avFirewallBlock: (path, label) => ipcRenderer.send('daemon:command', { action: 'av_firewall_block', path, label }),
  avFirewallUnblock: (ruleName) => ipcRenderer.send('daemon:command', { action: 'av_firewall_unblock', ruleName }),
  avExclusionAdd: (path) => ipcRenderer.send('daemon:command', { action: 'av_exclusion_add', path }),
  avExclusionRemove: (path) => ipcRenderer.send('daemon:command', { action: 'av_exclusion_remove', path }),
  avHistoryClear: () => ipcRenderer.send('daemon:command', { action: 'av_history_clear' }),
  avSystemAudit: () => ipcRenderer.send('daemon:command', { action: 'av_system_audit' }),
  avFixProxy: () => ipcRenderer.send('daemon:command', { action: 'av_fix_proxy' }),
  avCleanHosts: () => ipcRenderer.send('daemon:command', { action: 'av_clean_hosts' }),
  pickAvTarget: (kind) => ipcRenderer.invoke('av:pick-target', kind),
  getDroppedFilePath: (file) => {
    try { return webUtils.getPathForFile(file); } catch { return ''; }
  },

  refreshApps: () => ipcRenderer.send('daemon:command', { action: 'refresh_apps' }),
  removeApps: (packageIds) => ipcRenderer.send('daemon:command', { action: 'remove_apps', packageIds }),

  setConfig: (config, clientRev) => ipcRenderer.send('daemon:command', { action: 'set_config', config, clientRev }),

  requestAppSettings: () => ipcRenderer.send('app:get-settings'),
  setAppSettings: (patch) => ipcRenderer.send('app:set-settings', patch),
  relaunchAdmin: () => ipcRenderer.send('app:relaunch-admin'),

  minimizeWindow: () => ipcRenderer.send('window:minimize'),
  hideToTray: () => ipcRenderer.send('window:hide'),

  onMetrics: makeListener('daemon:metrics'),
  onConfig: makeListener('daemon:config'),
  onStartupList: makeListener('daemon:startup'),
  onTweaksList: makeListener('daemon:tweaks'),
  onAppsList: makeListener('daemon:apps'),
  onPingResult: makeListener('daemon:ping'),
  onNetworkInfo: makeListener('daemon:network-info'),
  onDnsBenchmark: makeListener('daemon:dns-benchmark'),
  onLivePing: makeListener('daemon:live-ping'),
  onTraceroute: makeListener('daemon:traceroute'),
  onBufferbloat: makeListener('daemon:bufferbloat'),
  onJunkScan: makeListener('daemon:junk-scan'),
  onDiskAnalysis: makeListener('daemon:disk-analysis'),
  onAiTest: makeListener('daemon:ai-test'),
  onAiResponse: makeListener('daemon:ai-response'),
  onAiExplain: makeListener('daemon:ai-explain'),
  onAvStatus: makeListener('daemon:av-status'),
  onAvScanResult: makeListener('daemon:av-scan'),
  onAvProgress: makeListener('daemon:av-progress'),
  onAvQuarantine: makeListener('daemon:av-quarantine'),
  onAvAiResult: makeListener('daemon:av-ai'),
  onAvAlert: makeListener('daemon:av-alert'),
  onAvExclusions: makeListener('daemon:av-exclusions'),
  onAvHistory: makeListener('daemon:av-history'),
  onAvFirewall: makeListener('daemon:av-firewall'),
  onAvUrlResult: makeListener('daemon:av-url-result'),
  onAvSystemAudit: makeListener('daemon:av-system-audit'),
  onActionResult: makeListener('daemon:action-result'),
  onToast: makeListener('daemon:toast'),
  onAppSettings: makeListener('app:settings'),
});
