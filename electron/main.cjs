const fs = require('fs');
const path = require('path');
const { spawn, execFileSync } = require('child_process');
const {
  app,
  BrowserWindow,
  Tray,
  Menu,
  ipcMain,
  nativeImage,
  protocol,
  dialog,
  shell,
} = require('electron');

function isCurrentProcessAdmin() {
  try {
    execFileSync('net.exe', ['session'], { windowsHide: true, stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
}

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'app',
    privileges: {
      standard: true,
      secure: true,
      supportFetchAPI: true,
      corsEnabled: true,
    },
  },
]);

app.commandLine.appendSwitch('js-flags', '--max-old-space-size=64');
app.commandLine.appendSwitch('disk-cache-size', '5242880');
app.commandLine.appendSwitch('disable-features', 'Spellcheck,Translate,BackForwardCache,MediaRouter,CalculateNativeWinOcclusion');
app.commandLine.appendSwitch('disable-background-timer-throttling', 'false');

function resolvePythonExecutable() {
  const localAppData = process.env.LOCALAPPDATA || '';
  const candidates = [
    path.join(localAppData, 'Python', 'pythoncore-3.14-64', 'python.exe'),
    path.join(localAppData, 'Programs', 'Python', 'Python314', 'python.exe'),
    path.join(localAppData, 'Programs', 'Python', 'Python313', 'python.exe'),
    path.join(localAppData, 'Programs', 'Python', 'Python312', 'python.exe'),
  ];
  for (const p of candidates) {
    if (p && fs.existsSync(p)) return p;
  }
  return 'python';
}

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.ico': 'image/x-icon',
  '.json': 'application/json; charset=utf-8',
  '.woff2': 'font/woff2',
};

const isRelaunch = process.argv.includes('--relaunch');
let gotLock = false;

let mainWindow = null;
let hudWindow = null;
let tray = null;
let daemonProc = null;
let isQuitting = false;
let latestMetrics = null;
let latestConfig = null;
let latestStartup = null;
let latestTweaks = null;
let latestNetworkInfo = null;
let latestPing = null;
let latestDnsBenchmark = null;
let latestTraceroute = null;
let latestBufferbloat = null;
let latestJunkScan = null;
let latestDiskAnalysis = null;
let latestAvStatus = null;
let latestAvQuarantine = null;
let latestAvExclusions = null;
let latestAvHistory = null;
let latestAvFirewall = null;
let latestAvSystemAudit = null;

const ROOT_DIR = path.resolve(__dirname, '..');
const APP_DIR = app.isPackaged ? app.getAppPath() : ROOT_DIR;
const DIST_DIR = path.join(APP_DIR, 'dist');
const ASSETS_DIR = app.isPackaged
  ? path.join(process.resourcesPath, 'assets')
  : path.join(ROOT_DIR, 'public', 'assets');

const HAS_PORTABLE_CONFIG = !app.isPackaged && fs.existsSync(path.join(ROOT_DIR, 'systemhub-config.json'));
const DATA_DIR = HAS_PORTABLE_CONFIG ? ROOT_DIR : app.getPath('userData');
fs.mkdirSync(DATA_DIR, { recursive: true });

const DAEMON_SCRIPT = path.join(ROOT_DIR, 'backend', 'daemon.py');
const PACKAGED_DAEMON_EXE = path.join(process.resourcesPath || ROOT_DIR, 'backend', 'systemhub-daemon.exe');
const APP_SETTINGS_PATH = path.join(DATA_DIR, 'systemhub-app.json');
const APP_ICO_PATH = path.join(ASSETS_DIR, 'app_icon.ico');
const APP_PNG_PATH = path.join(ASSETS_DIR, 'app_icon.png');
const APP_TRAY_PATH = path.join(ASSETS_DIR, 'tray_icon.png');

app.setAppUserModelId('com.fozzi.systemhub');

function loadAppSettings() {
  const defaults = { autoLaunch: false, startMinimized: false };
  try {
    if (fs.existsSync(APP_SETTINGS_PATH)) {
      return { ...defaults, ...JSON.parse(fs.readFileSync(APP_SETTINGS_PATH, 'utf-8')) };
    }
  } catch {}
  return defaults;
}

let appSettings = loadAppSettings();

function saveAppSettings(patch) {
  appSettings = { ...appSettings, ...patch };
  try {
    fs.writeFileSync(APP_SETTINGS_PATH, JSON.stringify(appSettings, null, 2), 'utf-8');
  } catch {}

  try {
    const args = app.isPackaged ? [] : [ROOT_DIR];
    if (appSettings.startMinimized) args.push('--minimized');
    app.setLoginItemSettings({
      openAtLogin: Boolean(appSettings.autoLaunch),
      path: process.execPath,
      args,
    });
  } catch {}

  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('app:settings', appSettings);
  }
}

function sendCachedSnapshot(targetWin) {
  if (!targetWin || targetWin.isDestroyed()) return;
  const wc = targetWin.webContents;
  if (latestConfig) wc.send('daemon:config', latestConfig);
  if (latestMetrics) wc.send('daemon:metrics', latestMetrics);
  if (latestStartup) wc.send('daemon:startup', latestStartup);
  if (latestTweaks) wc.send('daemon:tweaks', latestTweaks);
  if (latestNetworkInfo) wc.send('daemon:network-info', latestNetworkInfo);
  if (latestPing) wc.send('daemon:ping', latestPing);
  if (latestDnsBenchmark) wc.send('daemon:dns-benchmark', latestDnsBenchmark);
  if (latestTraceroute) wc.send('daemon:traceroute', latestTraceroute);
  if (latestBufferbloat) wc.send('daemon:bufferbloat', latestBufferbloat);
  if (latestJunkScan) wc.send('daemon:junk-scan', latestJunkScan);
  if (latestDiskAnalysis) wc.send('daemon:disk-analysis', latestDiskAnalysis);
  if (latestAvStatus) wc.send('daemon:av-status', latestAvStatus);
  if (latestAvQuarantine) wc.send('daemon:av-quarantine', latestAvQuarantine);
  if (latestAvExclusions) wc.send('daemon:av-exclusions', latestAvExclusions);
  if (latestAvHistory) wc.send('daemon:av-history', latestAvHistory);
  if (latestAvFirewall) wc.send('daemon:av-firewall', latestAvFirewall);
  if (latestAvSystemAudit) wc.send('daemon:av-system-audit', latestAvSystemAudit);
  wc.send('app:settings', appSettings);
}

function showWindow() {
  if (!mainWindow || mainWindow.isDestroyed()) {
    createWindow(false);
    return;
  }
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
  sendDaemonCommand({ action: 'set_ui_visible', visible: true });
}

function syncHudWindow(cfg) {
  const want = Boolean(cfg?.gamingHudOverlay);
  if (!want) {
    if (hudWindow && !hudWindow.isDestroyed()) {
      const hw = hudWindow;
      hudWindow = null;
      hw.destroy();
    }
    return;
  }
  if (hudWindow && !hudWindow.isDestroyed()) return;
  hudWindow = new BrowserWindow({
    width: 356,
    height: 48,
    x: 18,
    y: 18,
    frame: false,
    transparent: true,
    resizable: false,
    minimizable: false,
    maximizable: false,
    skipTaskbar: true,
    alwaysOnTop: true,
    hasShadow: false,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  hudWindow.setAlwaysOnTop(true, 'screen-saver');
  const devUrl = process.env.VITE_DEV_URL;
  hudWindow.loadURL(devUrl ? `${devUrl}#hud` : 'app://systemhub/index.html#hud');
  hudWindow.webContents.once('did-finish-load', () => {
    if (!hudWindow || hudWindow.isDestroyed()) return;
    if (latestMetrics) hudWindow.webContents.send('hud:update', latestMetrics);
    hudWindow.showInactive();
  });
  hudWindow.on('closed', () => {
    hudWindow = null;
  });
}

function hideWindowToTray() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  sendDaemonCommand({ action: 'stop_live_ping' });
  sendDaemonCommand({ action: 'set_ui_visible', visible: false });
  const win = mainWindow;
  mainWindow = null;
  win.destroy();
}

function sendDaemonCommand(cmd) {
  if (!daemonProc || !daemonProc.stdin || daemonProc.killed) return;
  try {
    daemonProc.stdin.write(JSON.stringify(cmd) + '\n');
  } catch {}
}

function updateTrayFromMetrics(msg) {
  if (!tray || !msg?.metrics) return;
  const m = msg.metrics;
  try {
    tray.setToolTip(`SystemHub\nCPU: ${m.cpuPercent}% · RAM: ${m.ramUsedGb}/${m.ramTotalGb} ГБ (${m.ramPercent}%)`);
  } catch {}
}

function startPythonDaemon() {
  const usePackagedExe = app.isPackaged && fs.existsSync(PACKAGED_DAEMON_EXE);
  const bin = usePackagedExe ? PACKAGED_DAEMON_EXE : resolvePythonExecutable();
  const spawnArgs = usePackagedExe ? [] : [DAEMON_SCRIPT];
  const cwd = usePackagedExe ? path.dirname(PACKAGED_DAEMON_EXE) : ROOT_DIR;

  daemonProc = spawn(bin, spawnArgs, {
    cwd,
    windowsHide: true,
    stdio: ['pipe', 'pipe', 'pipe'],
    env: {
      ...process.env,
      PYTHONIOENCODING: 'utf-8',
      PYTHONUTF8: '1',
      SYSTEMHUB_DATA_DIR: DATA_DIR,
    },
  });

  daemonProc.stderr.setEncoding('utf-8');
  daemonProc.stderr.on('data', (err) => {
    console.error('[SystemHub daemon]', err.trim());
  });

  let stdoutBuf = '';
  daemonProc.stdout.setEncoding('utf-8');
  daemonProc.stdout.on('data', (chunk) => {
    stdoutBuf += chunk;
    const lines = stdoutBuf.split('\n');
    stdoutBuf = lines.pop() || '';
    for (const raw of lines) {
      const line = raw.trim();
      if (!line) continue;
      try {
        const msg = JSON.parse(line);
        if (msg.type === 'metrics') {
          latestMetrics = msg;
          if (mainWindow && !mainWindow.isDestroyed()) {
            mainWindow.webContents.send('daemon:metrics', msg);
          }
          if (hudWindow && !hudWindow.isDestroyed()) {
            hudWindow.webContents.send('hud:update', msg);
          }
          updateTrayFromMetrics(msg);
        } else if (msg.type === 'config_updated') {
          latestConfig = msg;
          syncHudWindow(msg.config);
          if (mainWindow && !mainWindow.isDestroyed()) {
            mainWindow.webContents.send('daemon:config', msg);
          }
        } else if (msg.type === 'startup_list') {
          latestStartup = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:startup', latestStartup);
        } else if (msg.type === 'tweaks_list') {
          latestTweaks = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:tweaks', latestTweaks);
        } else if (msg.type === 'apps_list') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:apps', msg.items || []);
        } else if (msg.type === 'programs_list') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:programs', msg);
        } else if (msg.type === 'large_files') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:large-files', msg);
        } else if (msg.type === 'ping_result') {
          latestPing = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:ping', latestPing);
        } else if (msg.type === 'network_info') {
          latestNetworkInfo = msg;
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:network-info', msg);
        } else if (msg.type === 'dns_benchmark') {
          latestDnsBenchmark = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:dns-benchmark', latestDnsBenchmark);
        } else if (msg.type === 'live_ping_tick') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:live-ping', msg);
        } else if (msg.type === 'traceroute_result') {
          latestTraceroute = msg;
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:traceroute', msg);
        } else if (msg.type === 'bufferbloat_result') {
          latestBufferbloat = msg;
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:bufferbloat', msg);
        } else if (msg.type === 'junk_scan') {
          latestJunkScan = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:junk-scan', latestJunkScan);
        } else if (msg.type === 'disk_analysis') {
          latestDiskAnalysis = msg;
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:disk-analysis', msg);
        } else if (msg.type === 'ai_test_result') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:ai-test', msg);
        } else if (msg.type === 'ai_response') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:ai-response', msg);
        } else if (msg.type === 'ai_explain_result') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:ai-explain', msg);
        } else if (msg.type === 'av_status') {
          latestAvStatus = msg;
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-status', msg);
        } else if (msg.type === 'av_scan_result') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-scan', msg);
        } else if (msg.type === 'av_scan_progress') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-progress', msg);
        } else if (msg.type === 'av_quarantine') {
          latestAvQuarantine = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-quarantine', latestAvQuarantine);
        } else if (msg.type === 'av_ai_result') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-ai', msg);
        } else if (msg.type === 'av_alert') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-alert', msg.items || []);
        } else if (msg.type === 'av_exclusions') {
          latestAvExclusions = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-exclusions', latestAvExclusions);
        } else if (msg.type === 'av_history') {
          latestAvHistory = msg.items || [];
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-history', latestAvHistory);
        } else if (msg.type === 'av_firewall') {
          latestAvFirewall = msg;
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-firewall', msg);
        } else if (msg.type === 'av_url_result') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-url-result', msg);
        } else if (msg.type === 'av_system_audit') {
          latestAvSystemAudit = msg;
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:av-system-audit', msg);
        } else if (msg.type === 'action_result') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:action-result', msg);
        } else if (msg.type === 'toast') {
          if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('daemon:toast', msg);
        } else if (msg.type === 'error') {
          console.error('[SystemHub daemon error]', msg.message);
          if (mainWindow && !mainWindow.isDestroyed() && msg.message) {
            mainWindow.webContents.send('daemon:toast', { body: `Ошибка: ${msg.message}` });
          }
        }
      } catch {}
    }
  });

  daemonProc.on('exit', () => {
    if (!isQuitting) setTimeout(startPythonDaemon, 2000);
  });
}

function createTray() {
  try {
    const rawPath = fs.existsSync(APP_TRAY_PATH)
      ? APP_TRAY_PATH
      : fs.existsSync(APP_PNG_PATH)
      ? APP_PNG_PATH
      : APP_ICO_PATH;
    const icon = nativeImage.createFromPath(rawPath).resize({ width: 32, height: 32 });
    tray = new Tray(icon);
    tray.setToolTip('SystemHub');
    tray.setContextMenu(
      Menu.buildFromTemplate([
        { label: 'Открыть SystemHub', click: () => showWindow() },
        { type: 'separator' },
        { label: 'Очистить ОЗУ', click: () => sendDaemonCommand({ action: 'clean_ram' }) },
        { label: 'Очистить Temp', click: () => sendDaemonCommand({ action: 'clean_temp' }) },
        { type: 'separator' },
        {
          label: 'Выход',
          click: () => {
            isQuitting = true;
            app.quit();
          },
        },
      ])
    );
    tray.on('click', () => {
      if (mainWindow && !mainWindow.isDestroyed() && mainWindow.isVisible() && mainWindow.isFocused()) {
        hideWindowToTray();
      } else {
        showWindow();
      }
    });
  } catch {}
}

function registerAppProtocol() {
  protocol.handle('app', (request) => {
    const url = new URL(request.url);
    let relPath = decodeURIComponent(url.pathname).replace(/^\/+/, '');
    if (!relPath) relPath = 'index.html';

    if (relPath.endsWith('input-switch-polyfill.css')) {
      return new Response('/* bundled */', {
        status: 200,
        headers: { 'content-type': 'text/css; charset=utf-8' },
      });
    }

    const fullPath = path.normalize(path.join(DIST_DIR, relPath));
    if (!fullPath.startsWith(DIST_DIR) || !fs.existsSync(fullPath)) {
      return new Response('Not Found', { status: 404 });
    }
    const ext = path.extname(fullPath).toLowerCase();
    return new Response(fs.readFileSync(fullPath), {
      status: 200,
      headers: { 'content-type': MIME_TYPES[ext] || 'application/octet-stream' },
    });
  });
}

function createWindow(startHiddenOverride = null) {
  const startHidden = startHiddenOverride !== null ? startHiddenOverride : process.argv.includes('--minimized');
  if (startHidden) {
    sendDaemonCommand({ action: 'set_ui_visible', visible: false });
    return;
  }

  sendDaemonCommand({ action: 'set_ui_visible', visible: true });

  mainWindow = new BrowserWindow({
    width: 1180,
    height: 750,
    minWidth: 960,
    minHeight: 620,
    title: 'SystemHub',
    frame: false,
    transparent: false,
    backgroundColor: '#e9edf5',
    center: true,
    resizable: true,
    maximizable: true,
    show: true,
    icon: fs.existsSync(APP_ICO_PATH) ? APP_ICO_PATH : APP_PNG_PATH,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  const devUrl = process.env.VITE_DEV_URL;
  if (devUrl) mainWindow.loadURL(devUrl);
  else mainWindow.loadURL('app://systemhub/index.html');

  mainWindow.webContents.once('did-finish-load', () => {
    sendCachedSnapshot(mainWindow);
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send('window:maximized', mainWindow.isMaximized());
      mainWindow.focus();
    }
  });

  mainWindow.on('maximize', () => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('window:maximized', true);
  });
  mainWindow.on('unmaximize', () => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('window:maximized', false);
  });

  mainWindow.on('minimize', () => {
    sendDaemonCommand({ action: 'set_ui_visible', visible: false });
  });
  mainWindow.on('restore', () => {
    sendDaemonCommand({ action: 'set_ui_visible', visible: true });
  });

  mainWindow.on('close', (e) => {
    if (!isQuitting) {
      e.preventDefault();
      hideWindowToTray();
    }
  });
}

ipcMain.on('daemon:command', (_, cmd) => {
  if (cmd?.action === 'get_all') {
    sendCachedSnapshot(mainWindow);
  }
  sendDaemonCommand(cmd);
});

ipcMain.on('app:get-settings', () => {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('app:settings', appSettings);
  }
});

ipcMain.on('app:set-settings', (_, patch) => {
  if (patch && typeof patch === 'object') saveAppSettings(patch);
});

ipcMain.on('fs:show-in-folder', (_, targetPath) => {
  try {
    if (targetPath && fs.existsSync(String(targetPath))) {
      shell.showItemInFolder(String(targetPath));
    }
  } catch {}
});

ipcMain.handle('av:pick-target', async (_, kind) => {
  const properties = kind === 'folder' ? ['openDirectory'] : ['openFile'];
  const opts = {
    title:
      kind === 'folder'
        ? 'Выберите папку'
        : kind === 'exe'
        ? 'Выберите программу (.exe) для блокировки в фаерволе'
        : 'Выберите файл для проверки или исключения',
    properties,
  };
  if (kind === 'exe') {
    opts.filters = [{ name: 'Программы (*.exe)', extensions: ['exe'] }];
  }
  const res = await dialog.showOpenDialog(mainWindow || undefined, opts);
  if (res.canceled || !res.filePaths?.length) return null;
  return res.filePaths[0];
});

let relaunchInProgress = false;

ipcMain.on('app:relaunch-admin', () => {
  if (relaunchInProgress) return;
  relaunchInProgress = true;

  const exe = process.execPath.replace(/'/g, "''");
  const argPart = app.isPackaged
    ? `-ArgumentList '--relaunch'`
    : `-ArgumentList '${ROOT_DIR.replace(/'/g, "''")}','--relaunch'`;
  const psCmd = `Start-Process -FilePath '${exe}' ${argPart} -Verb RunAs`;

  try {
    app.releaseSingleInstanceLock();
  } catch {}

  const child = spawn('powershell', ['-NoProfile', '-WindowStyle', 'Hidden', '-Command', psCmd], {
    stdio: 'ignore',
    windowsHide: true,
  });

  child.on('exit', (code) => {
    relaunchInProgress = false;
    if (code === 0) {
      isQuitting = true;
      if (tray) {
        try { tray.destroy(); } catch {}
      }
      sendDaemonCommand({ action: 'quit' });
      if (daemonProc && !daemonProc.killed) {
        try { daemonProc.kill(); } catch {}
      }
      app.exit(0);
    } else {
      // Пользователь отменил UAC — остаёмся работать и возвращаем блокировку
      try {
        gotLock = app.requestSingleInstanceLock();
      } catch {}
      if (mainWindow && !mainWindow.isDestroyed()) {
        mainWindow.webContents.send('daemon:toast', { body: 'Запуск от имени администратора отменён' });
      }
    }
  });

  child.on('error', () => {
    relaunchInProgress = false;
    try {
      gotLock = app.requestSingleInstanceLock();
    } catch {}
  });
});

ipcMain.on('window:minimize', () => mainWindow?.minimize());
ipcMain.on('window:toggle-maximize', () => {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (mainWindow.isMaximized()) mainWindow.unmaximize();
  else mainWindow.maximize();
});
ipcMain.on('window:hide', () => hideWindowToTray());

app.on('second-instance', () => showWindow());

function bootApp() {
  app.whenReady().then(() => {
    registerAppProtocol();
    startPythonDaemon();
    createTray();
    createWindow();
  });
}

function startWithLock() {
  gotLock = app.requestSingleInstanceLock();
  if (gotLock) {
    bootApp();
    return;
  }

  // Если пользователь сам нажал «Запуск от имени администратора», когда обычная копия сидела в трее —
  // админская копия заменяет не-админскую вместо тихого закрытия.
  if (isCurrentProcessAdmin()) {
    try {
      const stopCmd =
        `$me = ${process.pid}; ` +
        `Get-Process -Name 'SystemHub','systemhub-daemon' -ErrorAction SilentlyContinue | ` +
        `Where-Object { $_.Id -ne $me } | Stop-Process -Force -ErrorAction SilentlyContinue`;
      execFileSync('powershell', ['-NoProfile', '-WindowStyle', 'Hidden', '-Command', stopCmd], {
        windowsHide: true,
        stdio: 'ignore',
      });
    } catch {}
    setTimeout(() => {
      gotLock = app.requestSingleInstanceLock();
      if (gotLock) bootApp();
      else app.quit();
    }, 550);
    return;
  }

  app.quit();
}

if (isRelaunch) {
  // После UAC даём старому экземпляру 800 мс на полное закрытие и освобождение сокета Chromium
  setTimeout(startWithLock, 800);
} else {
  startWithLock();
}

app.on('before-quit', () => {
  isQuitting = true;
  if (hudWindow && !hudWindow.isDestroyed()) {
    try { hudWindow.destroy(); } catch {}
  }
  if (tray) {
    try { tray.destroy(); } catch {}
  }
  sendDaemonCommand({ action: 'quit' });
  if (daemonProc && !daemonProc.killed) {
    try { daemonProc.kill(); } catch {}
  }
  setTimeout(() => app.exit(0), 400);
});

app.on('window-all-closed', () => {});
