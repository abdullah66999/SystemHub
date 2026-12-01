import React, { useState, useEffect, useRef, useCallback } from 'react';
import { flushSync } from 'react-dom';
import {
  Activity,
  Gamepad2,
  ListTree,
  Power,
  Sliders,
  PackageMinus,
  Settings,
  Minus,
  X,
  ShieldCheck,
  ShieldAlert,
  Network,
} from 'lucide-react';
import { OverviewPanel } from './components/OverviewPanel.jsx';
import { GamingPanel } from './components/GamingPanel.jsx';
import { ProcessesPanel } from './components/ProcessesPanel.jsx';
import { StartupPanel } from './components/StartupPanel.jsx';
import { TweaksPanel } from './components/TweaksPanel.jsx';
import { AppsPanel } from './components/AppsPanel.jsx';
import { SettingsModal } from './components/SettingsModal.jsx';
import { NetworkPanel } from './components/NetworkPanel.jsx';

const NAV_ITEMS = [
  { id: 'overview', label: 'Мониторинг и ОЗУ', icon: Activity },
  { id: 'gaming', label: 'Игры и FPS', icon: Gamepad2 },
  { id: 'network', label: 'Пинг и сеть', icon: Network },
  { id: 'processes', label: 'Процессы', icon: ListTree },
  { id: 'startup', label: 'Автозагрузка', icon: Power },
  { id: 'tweaks', label: 'Твики Windows', icon: Sliders },
  { id: 'apps', label: 'Встроенные программы', icon: PackageMinus },
];

export default function App() {
  const [tab, setTab] = useState('overview');
  const [metrics, setMetrics] = useState(null);
  const [gaming, setGaming] = useState(null);
  const [pingResults, setPingResults] = useState([]);
  const [pinging, setPinging] = useState(false);
  const [processes, setProcesses] = useState([]);
  const [startup, setStartup] = useState([]);
  const [tweaks, setTweaks] = useState([]);
  const [apps, setApps] = useState([]);
  const [appsLoaded, setAppsLoaded] = useState(false);
  const [networkInfo, setNetworkInfo] = useState(null);
  const [networkProcesses, setNetworkProcesses] = useState([]);
  const [dnsResults, setDnsResults] = useState([]);
  const [benchmarkingDns, setBenchmarkingDns] = useState(false);
  const [livePing, setLivePing] = useState([]);
  const [livePingActive, setLivePingActive] = useState(false);
  const [livePingHost, setLivePingHost] = useState('162.254.198.1');
  const [traceroute, setTraceroute] = useState(null);
  const [tracerouting, setTracerouting] = useState(false);
  const [config, setConfig] = useState({
    pollIntervalSec: 2,
    autoCleanRam: false,
    autoCleanThresholdPct: 80,
    gameAutoBoost: false,
    gameAutoCleanRam: true,
    manualTimer05ms: false,
    wifiAntiScanOnGame: true,
  });
  const [appSettings, setAppSettings] = useState({ autoLaunch: false, startMinimized: false });
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [busyAction, setBusyAction] = useState(null);
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  const [themeMode, setThemeMode] = useState(() => {
    try {
      const stored = localStorage.getItem('systemhub-color-scheme');
      return stored === 'light' || stored === 'dark' ? stored : 'system';
    } catch {
      return 'system';
    }
  });
  const [systemPrefersDark, setSystemPrefersDark] = useState(
    () => window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
  );

  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (e) => setSystemPrefersDark(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const handleThemeChange = useCallback((mode) => {
    setThemeMode(mode);
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = mode === 'system' ? 'light dark' : mode;
    try {
      if (mode === 'system') localStorage.removeItem('systemhub-color-scheme');
      else localStorage.setItem('systemhub-color-scheme', mode);
    } catch {}
  }, []);

  const showToast = useCallback((text) => {
    setToast(text);
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => setToast(null), 2800);
  }, []);

  useEffect(() => {
    const api = window.systemHub;
    if (!api) return;

    const u1 = api.onMetrics((data) => {
      if (data.metrics) setMetrics(data.metrics);
      if (data.gaming) setGaming(data.gaming);
      if (data.processes) setProcesses(data.processes);
      if (data.networkProcs) setNetworkProcesses(data.networkProcs);
      if (data.config) setConfig((p) => ({ ...p, ...data.config }));
    });
    const u2 = api.onStartupList((items) => setStartup(items || []));
    const u3 = api.onTweaksList((items) => setTweaks(items || []));
    const u4 = api.onAppsList((items) => {
      setApps(items || []);
      setAppsLoaded(true);
    });
    const u5 = api.onToast((m) => m?.body && showToast(m.body));
    const u6 = api.onActionResult((res) => {
      setBusyAction(null);
      if (res?.ok === false && res?.error) showToast(res.error);
    });
    const u7 = api.onAppSettings((s) => s && setAppSettings((p) => ({ ...p, ...s })));
    const u8 = api.onPingResult?.((items) => {
      setPingResults(items || []);
      setPinging(false);
    });
    const u9 = api.onNetworkInfo?.((data) => {
      setNetworkInfo(data?.info || null);
      setNetworkProcesses(data?.procs || []);
    });
    const u10 = api.onDnsBenchmark?.((items) => {
      setDnsResults(items || []);
      setBenchmarkingDns(false);
    });
    const u11 = api.onLivePing?.((sample) => {
      setLivePing((items) => [...items.slice(-49), sample]);
    });
    const u12 = api.onTraceroute?.((result) => {
      setTraceroute(result || null);
      setTracerouting(false);
    });

    api.requestAll();
    api.requestAppSettings();

    return () => {
      u1?.();
      u2?.();
      u3?.();
      u4?.();
      u5?.();
      u6?.();
      u7?.();
      u8?.();
      u9?.();
      u10?.();
      u11?.();
      u12?.();
    };
  }, [showToast]);

  const handleToggleLivePing = useCallback(
    (host) => {
      if (livePingActive) {
        window.systemHub?.stopLivePing?.();
        setLivePingActive(false);
      } else {
        setLivePing([]);
        setLivePingHost(host);
        setLivePingActive(true);
        window.systemHub?.startLivePing?.(host);
      }
    },
    [livePingActive]
  );

  const handleSelectLiveHost = useCallback(
    (host) => {
      setLivePingHost(host);
      if (livePingActive) {
        setLivePing([]);
        window.systemHub?.startLivePing?.(host);
      }
    },
    [livePingActive]
  );

  const switchTab = (next) => {
    if (next === tab) return;
    if (tab === 'network' && livePingActive) {
      window.systemHub?.stopLivePing?.();
      setLivePingActive(false);
    }
    if (next === 'network' && !networkInfo) {
      window.systemHub?.refreshNetwork?.();
    }
    if (!document.startViewTransition) {
      setTab(next);
      return;
    }
    document.startViewTransition(() => {
      flushSync(() => setTab(next));
    });
  };

  const isAdmin = Boolean(metrics?.isAdmin);

  return (
    <div className="app-shell">
      <div className="mirror-sheen-layer" aria-hidden="true" />

      <header className="titlebar-drag relative z-20 h-14 px-5 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3 titlebar-no-drag pl-1 select-none">
          <span className="text-[19.5px] leading-none tracking-[-0.03em] text-[var(--text-primary)]">
            <span className="font-semibold">System</span>
            <span className="font-normal opacity-60">Hub</span>
          </span>
          {metrics && (
            isAdmin ? (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#34C759]/14 text-[#1e9e42] dark:text-[#4ade80] text-[11.5px] font-semibold">
                <ShieldCheck className="w-3.5 h-3.5" />
                Админ
              </span>
            ) : (
              <button
                type="button"
                onClick={() => window.systemHub?.relaunchAdmin()}
                title="Перезапустить от имени администратора для полного доступа"
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-medium text-[#FF9500] ios-spring cursor-pointer"
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                Режим Админа
              </button>
            )
          )}
        </div>

        <div className="flex items-center gap-1.5 titlebar-no-drag">
          <button
            onClick={() => setSettingsOpen(true)}
            aria-label="Настройки"
            title="Настройки"
            className="w-8 h-8 rounded-full liquid-pill hover:bg-[var(--glass-hover)] flex items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] ios-spring cursor-pointer"
          >
            <Settings className="w-3.5 h-3.5" />
          </button>

          <div className="w-px h-4 bg-[var(--glass-border-outer)] mx-1" />

          <button
            onClick={() => window.systemHub?.minimizeWindow()}
            aria-label="Свернуть"
            className="w-8 h-8 rounded-full hover:bg-[var(--glass-subtle)] flex items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] ios-spring cursor-pointer"
          >
            <Minus className="w-4 h-4" />
          </button>

          <button
            onClick={() => window.systemHub?.hideToTray()}
            aria-label="Скрыть в трей"
            className="w-8 h-8 rounded-full hover:bg-[#FF3B30]/15 flex items-center justify-center text-[var(--text-secondary)] hover:text-[#FF3B30] ios-spring cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </header>

      {toast && (
        <div className="fixed top-16 left-1/2 -translate-x-1/2 z-50 liquid-glass-strong px-4 py-2 rounded-full text-[13px] font-medium stagger-reveal">
          {toast}
        </div>
      )}

      <div className="relative z-10 flex-1 flex min-h-0 px-4 pb-4 gap-4">
        <aside className="w-56 liquid-glass rounded-[28px] p-3 flex flex-col justify-between gap-3 shrink-0">
          <nav className="flex flex-col gap-1" aria-label="Разделы SystemHub">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => switchTab(item.id)}
                  className={`w-full px-3.5 py-2.5 rounded-2xl flex items-center gap-2.5 text-[13px] font-medium ios-spring cursor-pointer text-left ${
                    active
                      ? 'liquid-glass-strong text-[var(--text-primary)] font-semibold'
                      : 'text-[var(--text-secondary)] hover:bg-[var(--glass-subtle)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#007AFF]' : ''}`} />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}
          </nav>

          {metrics && (
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-3 flex flex-col gap-1.5 text-[11.5px]">
              <div className="flex items-center justify-between">
                <span className="text-[var(--text-secondary)]">CPU</span>
                <span className="font-semibold tabular-nums">{metrics.cpuPercent}%</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[var(--text-secondary)]">RAM</span>
                <span className="font-semibold tabular-nums">
                  {metrics.ramUsedGb} / {metrics.ramTotalGb} ГБ
                </span>
              </div>
            </div>
          )}
        </aside>

        <main className="flex-1 min-w-0 soft-scroll pr-1" style={{ viewTransitionName: 'panel-body' }}>
          {tab === 'overview' && (
            <OverviewPanel
              metrics={metrics}
              config={config}
              busyAction={busyAction}
              onCleanRam={() => {
                setBusyAction('clean_ram');
                window.systemHub?.cleanRam();
              }}
              onCleanTemp={() => window.systemHub?.cleanTemp()}
              onGameBoost={() => window.systemHub?.gameBoost()}
              onRestorePoint={() => {
                setBusyAction('restore_point');
                window.systemHub?.createRestorePoint();
              }}
              onUpdateConfig={(patch) => {
                setConfig((p) => ({ ...p, ...patch }));
                window.systemHub?.setConfig(patch);
              }}
            />
          )}

          {tab === 'gaming' && (
            <GamingPanel
              gaming={gaming}
              config={config}
              tweaks={tweaks}
              isAdmin={isAdmin}
              pingResults={pingResults}
              pinging={pinging}
              onUpdateConfig={(patch) => {
                setConfig((p) => ({ ...p, ...patch }));
                window.systemHub?.setConfig(patch);
              }}
              onApplyTweak={(id, val) => window.systemHub?.applyTweak(id, val)}
              onPingServers={() => {
                setPinging(true);
                window.systemHub?.pingServers?.();
              }}
              onCleanCaches={() => window.systemHub?.cleanGameCaches?.()}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'processes' && (
            <ProcessesPanel
              processes={processes}
              onKillProcess={(name) => window.systemHub?.killProcess(name)}
            />
          )}

          {tab === 'startup' && (
            <StartupPanel
              items={startup}
              isAdmin={isAdmin}
              onRefresh={() => window.systemHub?.refreshStartup()}
              onToggle={(id, val) => window.systemHub?.toggleStartup(id, val)}
              onDelete={(id) => window.systemHub?.deleteStartup(id)}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'tweaks' && (
            <TweaksPanel
              tweaks={tweaks}
              isAdmin={isAdmin}
              onApplyTweak={(id, val) => window.systemHub?.applyTweak(id, val)}
              onRevertAll={() => window.systemHub?.revertAllTweaks()}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'apps' && (
            <AppsPanel
              apps={apps}
              loaded={appsLoaded}
              onRefresh={() => window.systemHub?.refreshApps()}
              onRemoveApps={(ids) => window.systemHub?.removeApps(ids)}
            />
          )}

          {tab === 'network' && (
            <NetworkPanel
              networkInfo={networkInfo}
              networkProcs={networkProcesses}
              pingResults={pingResults}
              pinging={pinging}
              dnsBenchmark={dnsResults}
              benchmarkingDns={benchmarkingDns}
              livePingHistory={livePing}
              livePingActive={livePingActive}
              livePingHost={livePingHost}
              traceroute={traceroute}
              tracerouting={tracerouting}
              tweaks={tweaks}
              config={config}
              isAdmin={isAdmin}
              busyAction={busyAction}
              onRefreshNetwork={() => window.systemHub?.refreshNetwork?.()}
              onTurboBoost={() => {
                setBusyAction('turbo_network');
                window.systemHub?.turboNetworkBoost?.();
              }}
              onFlushNetwork={() => window.systemHub?.flushNetwork?.()}
              onPingServers={() => {
                setPinging(true);
                window.systemHub?.pingServers?.();
              }}
              onBenchmarkDns={() => {
                setBenchmarkingDns(true);
                window.systemHub?.benchmarkDns?.();
              }}
              onSetDnsPreset={(presetId) => window.systemHub?.setDnsPreset?.(presetId)}
              onSetWifiAutoconfig={(enabled) => window.systemHub?.setWifiAutoconfig?.(enabled)}
              onToggleLivePing={handleToggleLivePing}
              onSelectLiveHost={handleSelectLiveHost}
              onRunTraceroute={(host) => {
                setTracerouting(true);
                window.systemHub?.runTraceroute?.(host);
              }}
              onApplyTweak={(id, val) => window.systemHub?.applyTweak(id, val)}
              onUpdateConfig={(patch) => {
                setConfig((p) => ({ ...p, ...patch }));
                window.systemHub?.setConfig(patch);
              }}
              onKillProcess={(name) => window.systemHub?.killProcess(name)}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}
        </main>
      </div>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        themeMode={themeMode}
        systemPrefersDark={systemPrefersDark}
        onThemeChange={handleThemeChange}
        config={config}
        appSettings={appSettings}
        onUpdateConfig={(patch) => {
          setConfig((p) => ({ ...p, ...patch }));
          window.systemHub?.setConfig(patch);
        }}
        onSetAppSettings={(patch) => {
          setAppSettings((p) => ({ ...p, ...patch }));
          window.systemHub?.setAppSettings(patch);
        }}
      />
    </div>
  );
}
