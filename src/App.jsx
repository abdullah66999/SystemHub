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
  Maximize2,
  Minimize2,
  X,
  ShieldCheck,
  ShieldAlert,
  Shield,
  Network,
  HardDrive,
  Sparkles,
} from 'lucide-react';
import { OverviewPanel } from './components/OverviewPanel.jsx';
import { GamingPanel } from './components/GamingPanel.jsx';
import { NetworkPanel } from './components/NetworkPanel.jsx';
import { DiskPanel } from './components/DiskPanel.jsx';
import { AntivirusPanel } from './components/AntivirusPanel.jsx';
import { ProcessesPanel } from './components/ProcessesPanel.jsx';
import { StartupPanel } from './components/StartupPanel.jsx';
import { TweaksPanel } from './components/TweaksPanel.jsx';
import { AppsPanel } from './components/AppsPanel.jsx';
import { SettingsModal } from './components/SettingsModal.jsx';
import { AiDrawer } from './components/AiDrawer.jsx';

const NAV_ITEMS = [
  { id: 'overview', label: 'Мониторинг и ОЗУ', icon: Activity },
  { id: 'gaming', label: 'Игры и FPS', icon: Gamepad2 },
  { id: 'network', label: 'Пинг и сеть', icon: Network },
  { id: 'disk', label: 'Диск и чистка', icon: HardDrive },
  { id: 'antivirus', label: 'Антивирус и ИИ', icon: Shield },
  { id: 'processes', label: 'Процессы', icon: ListTree },
  { id: 'startup', label: 'Автозагрузка', icon: Power },
  { id: 'tweaks', label: 'Твики и Анти-ИИ', icon: Sliders },
  { id: 'apps', label: 'Встроенные программы', icon: PackageMinus },
];

export default function App() {
  const [tab, setTab] = useState('overview');
  const [metrics, setMetrics] = useState(null);
  const [gaming, setGaming] = useState(null);
  const [thieves, setThieves] = useState([]);
  const [baseline, setBaseline] = useState(null);

  const [pingResults, setPingResults] = useState([]);
  const [pinging, setPinging] = useState(false);
  const [cleaningCache, setCleaningCache] = useState(false);

  const [processes, setProcesses] = useState([]);
  const [startup, setStartup] = useState([]);
  const [pendingStartup, setPendingStartup] = useState({});
  const [refreshingStartup, setRefreshingStartup] = useState(false);
  const [tweaks, setTweaks] = useState([]);
  const [pendingTweaks, setPendingTweaks] = useState({});
  const [apps, setApps] = useState([]);
  const [appsLoaded, setAppsLoaded] = useState(false);
  const [refreshingApps, setRefreshingApps] = useState(false);
  const [removingApps, setRemovingApps] = useState(false);
  const [programs, setPrograms] = useState([]);
  const [programsLoaded, setProgramsLoaded] = useState(false);
  const [loadingPrograms, setLoadingPrograms] = useState(false);
  const [wingetCatalog, setWingetCatalog] = useState({ available: true, items: [] });
  const [installingWingetId, setInstallingWingetId] = useState(null);

  const [networkInfo, setNetworkInfo] = useState(null);
  const [networkProcesses, setNetworkProcesses] = useState([]);
  const [dnsResults, setDnsResults] = useState([]);
  const [benchmarkingDns, setBenchmarkingDns] = useState(false);
  const [livePing, setLivePing] = useState([]);
  const [livePingActive, setLivePingActive] = useState(false);
  const [livePingHost, setLivePingHost] = useState('162.254.198.1');
  const [traceroute, setTraceroute] = useState(null);
  const [tracerouting, setTracerouting] = useState(false);
  const [bufferbloat, setBufferbloat] = useState(null);
  const [bufferbloating, setBufferbloating] = useState(false);

  const [junkItems, setJunkItems] = useState([]);
  const [scanningJunk, setScanningJunk] = useState(false);
  const [cleaningJunk, setCleaningJunk] = useState(false);
  const [diskAnalysis, setDiskAnalysis] = useState(null);
  const [analyzingDisk, setAnalyzingDisk] = useState(false);
  const [largeFiles, setLargeFiles] = useState(null);
  const [scanningLargeFiles, setScanningLargeFiles] = useState(false);

  const [avStatus, setAvStatus] = useState(null);
  const [avScanResult, setAvScanResult] = useState(null);
  const [avQuarantine, setAvQuarantine] = useState([]);
  const [avAlerts, setAvAlerts] = useState([]);
  const [avExclusions, setAvExclusions] = useState([]);
  const [avHistory, setAvHistory] = useState([]);
  const [avFirewall, setAvFirewall] = useState(null);
  const [avFirewallLoading, setAvFirewallLoading] = useState(false);
  const [avUrlResult, setAvUrlResult] = useState(null);
  const [avUrlLoading, setAvUrlLoading] = useState(false);
  const [avSystemAudit, setAvSystemAudit] = useState(null);
  const [avAuditLoading, setAvAuditLoading] = useState(false);
  const [avScanMode, setAvScanMode] = useState(null);
  const [avProgress, setAvProgress] = useState(null);
  const [avUpdatingRules, setAvUpdatingRules] = useState(false);
  const [avAiVerdicts, setAvAiVerdicts] = useState({});
  const [avAiLoadingTarget, setAvAiLoadingTarget] = useState(null);

  const [aiOpen, setAiOpen] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiMessages, setAiMessages] = useState([]);
  const [aiExplain, setAiExplain] = useState(null);
  const [isMaximized, setIsMaximized] = useState(false);
  const [cs2Status, setCs2Status] = useState(null);
  const [cs2Busy, setCs2Busy] = useState(false);

  const [config, setConfig] = useState({
    pollIntervalSec: 2,
    autoCleanRam: false,
    autoCleanThresholdPct: 80,
    gameAutoBoost: false,
    gameAutoCleanRam: true,
    autoStandbyIslc: true,
    gameFocusBg: false,
    gameAntiStutter: true,
    gamingHudOverlay: false,
    thermalAlerts: true,
    manualTimer05ms: false,
    wifiAntiScanOnGame: true,
    antivirusGuard: false,
    avDownloadGuard: false,
    avClipperGuard: false,
    customServers: [],
    aiProvider: 'auto',
    aiBaseUrl: '',
    geminiApiKey: '',
    geminiRelayUrl: 'https://systemhub-gemini-relay.vercel.app',
    geminiProxyUrl: '',
    geminiModel: 'gemini-3.1-flash-lite-preview',
  });
  const [appSettings, setAppSettings] = useState({ autoLaunch: false, startMinimized: false });
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [busyAction, setBusyAction] = useState(null);
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);
  const configRevRef = useRef(0);
  const lastConfigEditAtRef = useRef(0);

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
    toastTimerRef.current = setTimeout(() => setToast(null), 4000);
  }, []);

  useEffect(() => {
    const api = window.systemHub;
    if (!api) return;

    const u1 = api.onMetrics((data) => {
      if (data.metrics) setMetrics(data.metrics);
      if (data.gaming) setGaming(data.gaming);
      if (data.thieves) setThieves(data.thieves);
      if (data.baseline !== undefined) setBaseline(data.baseline);
      if (data.processes) setProcesses(data.processes);
      if (data.networkProcs) setNetworkProcesses(data.networkProcs);
    });
    const u1c = api.onConfig?.((msg) => {
      const cfg = msg?.config;
      if (!cfg) return;
      if (typeof msg.clientRev === 'number') {
        if (msg.clientRev < configRevRef.current) return;
        setConfig((p) => ({ ...p, ...cfg }));
        return;
      }
      // Фоновое обновление (первый запуск или add/remove customServers) не затирает свежий клик пользователя
      if (Date.now() - lastConfigEditAtRef.current < 1500) {
        if (cfg.customServers) {
          setConfig((p) => ({ ...p, customServers: cfg.customServers }));
        }
        return;
      }
      setConfig((p) => ({ ...p, ...cfg }));
    });
    const u2 = api.onStartupList((items) => {
      setStartup(items || []);
      setRefreshingStartup(false);
    });
    const u3 = api.onTweaksList((items) => {
      setTweaks(items || []);
    });
    const u4 = api.onAppsList((items) => {
      setApps(items || []);
      setAppsLoaded(true);
      setRefreshingApps(false);
      setRemovingApps(false);
    });
    const u5 = api.onToast((m) => m?.body && showToast(m.body));
    const u6 = api.onActionResult((res) => {
      setBusyAction(null);
      if (res?.action === 'apply_tweak') {
        setPendingTweaks((prev) => {
          if (res?.id && res.id in prev) {
            const next = { ...prev };
            delete next[res.id];
            return next;
          }
          return {};
        });
      }
      if (res?.action === 'toggle_startup') {
        setPendingStartup((prev) => {
          if (res?.id && res.id in prev) {
            const next = { ...prev };
            delete next[res.id];
            return next;
          }
          return {};
        });
      }
      if (res?.action === 'revert_all_tweaks') setPendingTweaks({});
      if (res?.action === 'clean_game_caches') setCleaningCache(false);
      if (res?.action === 'refresh_startup') setRefreshingStartup(false);
      if (res?.action === 'refresh_apps') setRefreshingApps(false);
      if (res?.action === 'remove_apps') setRemovingApps(false);
      if (res?.action === 'scan_junk') setScanningJunk(false);
      if (res?.action === 'clean_junk') setCleaningJunk(false);
      if (res?.action === 'analyze_disk') setAnalyzingDisk(false);
      if (res?.action === 'find_large_files') setScanningLargeFiles(false);
      if (res?.action === 'recycle_file' && res?.ok && res?.path) {
        setLargeFiles((prev) => prev ? { ...prev, files: (prev.files || []).filter((f) => f.path !== res.path) } : prev);
      }
      if (res?.action === 'list_programs') setLoadingPrograms(false);
      if (res?.action === 'install_winget') setInstallingWingetId(null);
      if (res?.action === 'ping_servers') setPinging(false);
      if (res?.action === 'benchmark_dns') setBenchmarkingDns(false);
      if (res?.action === 'run_traceroute') setTracerouting(false);
      if (res?.action === 'run_bufferbloat') setBufferbloating(false);
      if (res?.action === 'ai_diagnose' || res?.action === 'ai_chat' || res?.action === 'ai_explain') setAiLoading(false);
      if (res?.action === 'av_scan_system' || res?.action === 'av_scan_path') {
        setAvScanMode(null);
        setAvProgress(null);
      }
      if (res?.action === 'av_update_rules') setAvUpdatingRules(false);
      if (res?.action === 'av_scan_url') setAvUrlLoading(false);
      if (res?.action === 'av_firewall_list' || res?.action === 'av_firewall_block' || res?.action === 'av_firewall_unblock') setAvFirewallLoading(false);
      if (res?.action === 'av_system_audit' || res?.action === 'av_fix_proxy' || res?.action === 'av_clean_hosts') setAvAuditLoading(false);
      if (res?.action === 'cs2_tuner_status' || res?.action === 'cs2_apply_preset' || res?.action === 'cs2_restore_backup') {
        setCs2Busy(false);
        if (res?.status) setCs2Status(res.status);
      }
      if (res?.ok === false && res?.error) showToast(res.error);
    });
    const u7 = api.onAppSettings((s) => s && setAppSettings((p) => ({ ...p, ...s })));
    const uMax = api.onWindowMaximized?.((val) => setIsMaximized(Boolean(val)));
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
    const u13 = api.onBufferbloat?.((result) => {
      setBufferbloat(result || null);
      setBufferbloating(false);
    });
    const u14 = api.onJunkScan?.((items) => {
      setJunkItems(items || []);
      setScanningJunk(false);
    });
    const u15 = api.onDiskAnalysis?.((result) => {
      setDiskAnalysis(result || null);
      setAnalyzingDisk(false);
    });
    const uLarge = api.onLargeFiles?.((result) => {
      setLargeFiles(result || null);
      setScanningLargeFiles(false);
    });
    const uProgs = api.onProgramsList?.((data) => {
      setPrograms(data?.items || []);
      if (data?.winget) setWingetCatalog(data.winget);
      setProgramsLoaded(true);
      setLoadingPrograms(false);
    });
    const u17 = api.onAiResponse?.((res) => {
      setAiLoading(false);
      setAiMessages((prev) => [...prev, { role: 'ai', data: res?.ok ? res.data : null, error: res?.ok ? null : res?.error }]);
    });
    const u18 = api.onAiExplain?.((res) => {
      setAiLoading(false);
      if (res?.ok && res?.data) {
        setAiExplain({ name: res.name, ...res.data });
      } else {
        setAiMessages((prev) => [...prev, { role: 'ai', error: res?.error || 'Не удалось получить ответ от ИИ' }]);
      }
    });
    const u19 = api.onAvStatus?.((st) => setAvStatus(st || null));
    const u20 = api.onAvScanResult?.((res) => {
      setAvScanMode(null);
      setAvProgress(null);
      if (res?.ok) setAvScanResult(res);
    });
    const u21 = api.onAvQuarantine?.((items) => setAvQuarantine(items || []));
    const u22 = api.onAvAlert?.((items) => {
      if (items?.length) {
        setAvAlerts((prev) => [...items, ...prev].slice(0, 10));
      }
    });
    const u23 = api.onAvAiResult?.((res) => {
      setAvAiLoadingTarget(null);
      if (res?.ok && res?.data && res?.target) {
        setAvAiVerdicts((prev) => ({ ...prev, [res.target]: res.data }));
      } else if (res?.error) {
        showToast(res.error);
      }
    });
    const u24 = api.onAvProgress?.((p) => {
      if (p?.phase) setAvProgress({ phase: p.phase, percent: p.percent ?? 0 });
    });
    const u25 = api.onAvExclusions?.((items) => setAvExclusions(items || []));
    const u26 = api.onAvHistory?.((items) => setAvHistory(items || []));
    const u27 = api.onAvFirewall?.((data) => {
      setAvFirewall(data || null);
      setAvFirewallLoading(false);
    });
    const u28 = api.onAvUrlResult?.((res) => {
      setAvUrlLoading(false);
      if (res?.ok) setAvUrlResult(res);
    });
    const u29 = api.onAvSystemAudit?.((data) => {
      setAvSystemAudit(data || null);
      setAvAuditLoading(false);
    });

    api.requestAll();
    api.requestAppSettings();

    return () => {
      [u1, u1c, u2, u3, u4, u5, u6, u7, uMax, u8, u9, u10, u11, u12, u13, u14, u15, uLarge, uProgs, u17, u18, u19, u20, u21, u22, u23, u24, u25, u26, u27, u28, u29].forEach((fn) => fn?.());
    };
  }, [showToast]);

  const isAdmin = Boolean(metrics?.isAdmin);

  const handleUpdateConfig = useCallback((patch) => {
    const rev = ++configRevRef.current;
    lastConfigEditAtRef.current = Date.now();
    setConfig((p) => ({ ...p, ...patch }));
    window.systemHub?.setConfig(patch, rev);
  }, []);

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

  const handleApplyTweak = useCallback(
    (id, enabled, needsAdminLock) => {
      if (needsAdminLock) {
        showToast('Нужны права администратора — нажмите «Режим Админа» в шапке окна');
        return;
      }
      setPendingTweaks((prev) => ({ ...prev, [id]: enabled }));
      window.systemHub?.applyTweak(id, enabled);
    },
    [showToast]
  );

  const handleToggleStartup = useCallback(
    (id, enabled, needsAdminLock) => {
      if (needsAdminLock) {
        showToast('Для системных пунктов и планировщика нажмите «Режим Админа» вверху');
        return;
      }
      setPendingStartup((prev) => ({ ...prev, [id]: enabled }));
      window.systemHub?.toggleStartup(id, enabled);
    },
    [showToast]
  );

  const handleDiagnoseAi = useCallback((focus = 'general') => {
    setAiOpen(true);
    setAiExplain(null);
    setAiLoading(true);
    window.systemHub?.aiDiagnose?.(focus);
  }, []);

  const handleSendAiChat = useCallback(
    (text) => {
      setAiMessages((prev) => [...prev, { role: 'user', text }]);
      setAiLoading(true);
      const history = aiMessages
        .filter((m) => m.text || m.data?.summary)
        .slice(-6)
        .map((m) => ({ role: m.role, text: m.text || m.data?.summary || '' }));
      window.systemHub?.aiChat?.(text, history);
    },
    [aiMessages]
  );

  const handleAskAiExplain = useCallback((kind, name, detail) => {
    setAiOpen(true);
    setAiExplain(null);
    setAiLoading(true);
    window.systemHub?.aiExplain?.(kind, name, detail);
  }, []);

  const handleRunAiAction = useCallback(
    (act) => {
      const api = window.systemHub;
      if (!api || !act) return;
      if (act.actionType === 'apply_tweak' && act.param) {
        setPendingTweaks((prev) => ({ ...prev, [act.param]: true }));
        api.applyTweak(act.param, true);
      } else if (act.actionType === 'turbo_network') {
        setBusyAction('turbo_network');
        api.turboNetworkBoost?.();
      } else if (act.actionType === 'clean_ram') {
        setBusyAction('clean_ram');
        api.cleanRam?.();
      } else if (act.actionType === 'purge_standby') {
        setBusyAction('purge_standby');
        api.purgeStandby?.();
      } else if (act.actionType === 'flush_network') {
        setBusyAction('flush_network');
        api.flushNetwork?.();
      } else if (act.actionType === 'set_dns' && act.param) {
        api.setDnsPreset?.(act.param);
      } else if (act.actionType === 'kill_process' && act.param) {
        api.killProcess?.(act.param);
      } else if (act.actionType === 'fix_gpu_crash') {
        api.fixGpuCrash?.();
      } else if (act.actionType === 'reset_network_deep') {
        api.resetNetworkDeep?.();
      } else if (act.actionType === 'repair_system_files') {
        showToast('Запущена проверка системных файлов (DISM + SFC) — это займёт 1–3 минуты…');
        api.repairSystemFiles?.();
      } else if (act.actionType === 'clean_crash_dumps') {
        api.cleanCrashDumps?.();
      }
    },
    [showToast]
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
    if (!document.startViewTransition || document.hidden) {
      setTab(next);
      return;
    }
    document.startViewTransition(() => {
      flushSync(() => setTab(next));
    });
  };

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
            type="button"
            onClick={() => setAiOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold text-[#007AFF] ios-spring cursor-pointer"
            title="Открыть ИИ-помощник"
          >
            <Sparkles className="w-3.5 h-3.5" />
            ИИ-помощник
          </button>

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
            title="Свернуть"
            className="w-8 h-8 rounded-full hover:bg-[var(--glass-subtle)] flex items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] ios-spring cursor-pointer"
          >
            <Minus className="w-4 h-4" />
          </button>

          <button
            onClick={() => window.systemHub?.toggleMaximizeWindow?.()}
            aria-label={isMaximized ? 'Восстановить окно' : 'Развернуть на весь экран'}
            title={isMaximized ? 'Восстановить окно' : 'На весь экран'}
            className="w-8 h-8 rounded-full hover:bg-[var(--glass-subtle)] flex items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] ios-spring cursor-pointer"
          >
            {isMaximized ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          </button>

          <button
            onClick={() => window.systemHub?.hideToTray()}
            aria-label="Скрыть в трей"
            title="Скрыть в трей"
            className="w-8 h-8 rounded-full hover:bg-[#FF3B30]/15 flex items-center justify-center text-[var(--text-secondary)] hover:text-[#FF3B30] ios-spring cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </header>

      {toast && (
        <div className="fixed top-16 left-1/2 -translate-x-1/2 z-50 liquid-glass-strong px-4 py-2 rounded-full text-[13px] font-medium stagger-reveal max-w-[85vw] text-center">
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
                  <span className="truncate flex-1">{item.label}</span>
                  {item.id === 'antivirus' && avAlerts.length > 0 && (
                    <span className="w-2 h-2 rounded-full bg-[#FF3B30] shrink-0" />
                  )}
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
              <div className="flex items-center justify-between">
                <span className="text-[var(--text-secondary)]">Standby</span>
                <span className="font-semibold tabular-nums">{metrics.standbyRamMb ?? 0} МБ</span>
              </div>
            </div>
          )}
        </aside>

        <main className="flex-1 min-w-0 soft-scroll" style={{ viewTransitionName: 'panel-body' }}>
          {tab === 'overview' && (
            <OverviewPanel
              metrics={metrics}
              gaming={gaming}
              processes={processes}
              config={config}
              baseline={baseline}
              isAdmin={isAdmin}
              busyAction={busyAction}
              onCleanRam={() => {
                setBusyAction('clean_ram');
                window.systemHub?.cleanRam();
              }}
              onCleanRamHeavy={(killNames, purgeStandby) => {
                setBusyAction('clean_ram_heavy');
                window.systemHub?.cleanRamHeavy?.(killNames, purgeStandby);
              }}
              onPurgeStandby={() => {
                setBusyAction('purge_standby');
                window.systemHub?.purgeStandby?.();
              }}
              onCleanTemp={() => {
                setBusyAction('clean_temp');
                window.systemHub?.cleanTemp();
              }}
              onGameBoost={() => {
                setBusyAction('game_boost');
                window.systemHub?.gameBoost();
              }}
              onRestorePoint={() => {
                setBusyAction('restore_point');
                window.systemHub?.createRestorePoint();
              }}
              onSaveBaseline={() => window.systemHub?.saveBaseline?.()}
              onUpdateConfig={handleUpdateConfig}
              onOpenAiDiag={() => handleDiagnoseAi('general')}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'gaming' && (
            <GamingPanel
              gaming={gaming}
              config={config}
              tweaks={tweaks}
              thieves={thieves}
              isAdmin={isAdmin}
              pendingTweaks={pendingTweaks}
              pingResults={pingResults}
              pinging={pinging}
              cleaningCache={cleaningCache}
              onUpdateConfig={handleUpdateConfig}
              onApplyTweak={handleApplyTweak}
              onPingServers={() => {
                setPinging(true);
                window.systemHub?.pingServers?.();
              }}
              onCleanCaches={() => {
                setCleaningCache(true);
                window.systemHub?.cleanGameCaches?.();
              }}
              onApplyBorderless={() => window.systemHub?.applyBorderless?.()}
              cs2Status={cs2Status}
              cs2Busy={cs2Busy}
              onRefreshCs2Status={() => window.systemHub?.cs2TunerStatus?.()}
              onApplyCs2Preset={() => {
                setCs2Busy(true);
                window.systemHub?.cs2ApplyPreset?.();
              }}
              onRestoreCs2Backup={() => {
                setCs2Busy(true);
                window.systemHub?.cs2RestoreBackup?.();
              }}
              onCopyText={(txt, msg) => {
                navigator.clipboard?.writeText?.(txt);
                showToast(msg || 'Скопировано в буфер обмена');
              }}
              onKillProcess={(name) => window.systemHub?.killProcess(name)}
              onOpenAiDiag={() => handleDiagnoseAi('fps')}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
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
              bufferbloat={bufferbloat}
              bufferbloating={bufferbloating}
              tweaks={tweaks}
              pendingTweaks={pendingTweaks}
              config={config}
              isAdmin={isAdmin}
              busyAction={busyAction}
              onRefreshNetwork={() => {
                setBusyAction('refresh_network');
                window.systemHub?.refreshNetwork?.();
              }}
              onTurboBoost={() => {
                setBusyAction('turbo_network');
                window.systemHub?.turboNetworkBoost?.();
              }}
              onFlushNetwork={() => {
                setBusyAction('flush_network');
                window.systemHub?.flushNetwork?.();
              }}
              onPingServers={() => {
                setPinging(true);
                window.systemHub?.pingServers?.();
              }}
              onAddCustomServer={(name, host) => window.systemHub?.addCustomServer?.(name, host)}
              onRemoveCustomServer={(id) => window.systemHub?.removeCustomServer?.(id)}
              onBenchmarkDns={() => {
                setBenchmarkingDns(true);
                window.systemHub?.benchmarkDns?.();
              }}
              onSetDnsPreset={(presetId) => window.systemHub?.setDnsPreset?.(presetId)}
              onSetWifiAutoconfig={(enabled) => {
                setBusyAction('set_wifi_autoconfig');
                window.systemHub?.setWifiAutoconfig?.(enabled);
              }}
              onToggleLivePing={handleToggleLivePing}
              onSelectLiveHost={handleSelectLiveHost}
              onRunTraceroute={(host) => {
                setTracerouting(true);
                window.systemHub?.runTraceroute?.(host);
              }}
              onRunBufferbloat={(host) => {
                setBufferbloating(true);
                window.systemHub?.runBufferbloat?.(host);
              }}
              onApplyTweak={handleApplyTweak}
              onUpdateConfig={handleUpdateConfig}
              onKillProcess={(name) => window.systemHub?.killProcess(name)}
              onOpenAiDiag={() => handleDiagnoseAi('network')}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'disk' && (
            <DiskPanel
              metrics={metrics}
              junkItems={junkItems}
              diskAnalysis={diskAnalysis}
              largeFiles={largeFiles}
              scanningJunk={scanningJunk}
              cleaningJunk={cleaningJunk}
              analyzingDisk={analyzingDisk}
              scanningLargeFiles={scanningLargeFiles}
              isAdmin={isAdmin}
              onScanJunk={() => {
                setScanningJunk(true);
                window.systemHub?.scanJunk?.();
              }}
              onCleanJunk={(ids) => {
                setCleaningJunk(true);
                window.systemHub?.cleanJunk?.(ids);
              }}
              onAnalyzeDisk={(drive) => {
                setAnalyzingDisk(true);
                window.systemHub?.analyzeDisk?.(drive);
              }}
              onFindLargeFiles={(drive) => {
                setScanningLargeFiles(true);
                window.systemHub?.findLargeFiles?.(drive, 300);
              }}
              onRecycleFile={(filePath) => window.systemHub?.recycleFile?.(filePath)}
              onShowInFolder={(filePath) => window.systemHub?.showInFolder?.(filePath)}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'antivirus' && (
            <AntivirusPanel
              avStatus={avStatus}
              avScanResult={avScanResult}
              avQuarantine={avQuarantine}
              avAlerts={avAlerts}
              avExclusions={avExclusions}
              avHistory={avHistory}
              avFirewall={avFirewall}
              avFirewallLoading={avFirewallLoading}
              avUrlResult={avUrlResult}
              avUrlLoading={avUrlLoading}
              avSystemAudit={avSystemAudit}
              avAuditLoading={avAuditLoading}
              avAiVerdicts={avAiVerdicts}
              avAiLoadingTarget={avAiLoadingTarget}
              scanningMode={avScanMode}
              avProgress={avProgress}
              updatingRules={avUpdatingRules}
              config={config}
              isAdmin={isAdmin}
              onScanSystem={(mode) => {
                setAvScanMode(mode);
                setAvProgress({ phase: 'Запуск проверки…', percent: 5 });
                window.systemHub?.avScanSystem?.(mode);
              }}
              onScanPath={(targetPath) => {
                setAvScanMode('path');
                setAvProgress({ phase: 'Анализ выбранного объекта…', percent: 15 });
                window.systemHub?.avScanPath?.(targetPath);
              }}
              onUpdateRules={() => {
                setAvUpdatingRules(true);
                window.systemHub?.avUpdateRules?.();
              }}
              onPickFile={async () => {
                const picked = await window.systemHub?.pickAvTarget?.('file');
                if (picked) {
                  setAvScanMode('path');
                  setAvProgress({ phase: 'Проверка файла…', percent: 20 });
                  window.systemHub?.avScanPath?.(picked);
                }
              }}
              onPickFolder={async () => {
                const picked = await window.systemHub?.pickAvTarget?.('folder');
                if (picked) {
                  setAvScanMode('path');
                  setAvProgress({ phase: 'Сканирование папки…', percent: 15 });
                  window.systemHub?.avScanPath?.(picked);
                }
              }}
              onQuarantine={(p, reason) => window.systemHub?.avQuarantine?.(p, reason)}
              onRestore={(id) => window.systemHub?.avRestore?.(id)}
              onDeleteQuarantine={(id) => window.systemHub?.avDeleteQuarantine?.(id)}
              onAskAi={(finding) => {
                const key = finding.path || finding.url || finding.name;
                setAvAiLoadingTarget(key);
                window.systemHub?.avAiAnalyze?.(finding);
              }}
              onScanUrl={(url) => {
                setAvUrlLoading(true);
                window.systemHub?.avScanUrl?.(url);
              }}
              onRefreshFirewall={() => {
                setAvFirewallLoading(true);
                window.systemHub?.avFirewallList?.();
              }}
              onBlockFirewall={(exePath, label) => {
                setAvFirewallLoading(true);
                window.systemHub?.avFirewallBlock?.(exePath, label);
              }}
              onBlockFirewallPickExe={async () => {
                const picked = await window.systemHub?.pickAvTarget?.('exe');
                if (picked) {
                  setAvFirewallLoading(true);
                  window.systemHub?.avFirewallBlock?.(picked, '');
                }
              }}
              onUnblockFirewall={(ruleName) => {
                setAvFirewallLoading(true);
                window.systemHub?.avFirewallUnblock?.(ruleName);
              }}
              onAddExclusion={(p) => window.systemHub?.avExclusionAdd?.(p)}
              onPickExclusion={async (kind) => {
                const picked = await window.systemHub?.pickAvTarget?.(kind);
                if (picked) window.systemHub?.avExclusionAdd?.(picked);
              }}
              onRemoveExclusion={(p) => window.systemHub?.avExclusionRemove?.(p)}
              onClearHistory={() => window.systemHub?.avHistoryClear?.()}
              onRunSystemAudit={() => {
                setAvAuditLoading(true);
                window.systemHub?.avSystemAudit?.();
              }}
              onFixProxy={() => {
                setAvAuditLoading(true);
                window.systemHub?.avFixProxy?.();
              }}
              onCleanHosts={() => {
                setAvAuditLoading(true);
                window.systemHub?.avCleanHosts?.();
              }}
              onUpdateConfig={handleUpdateConfig}
              onDismissAlerts={() => setAvAlerts([])}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'processes' && (
            <ProcessesPanel
              processes={processes}
              onKillProcess={(name) => window.systemHub?.killProcess(name)}
              onAskAi={handleAskAiExplain}
            />
          )}

          {tab === 'startup' && (
            <StartupPanel
              items={startup}
              pendingStartup={pendingStartup}
              isAdmin={isAdmin}
              refreshing={refreshingStartup}
              onRefresh={() => {
                setRefreshingStartup(true);
                window.systemHub?.refreshStartup();
              }}
              onToggle={handleToggleStartup}
              onDelete={(id) => window.systemHub?.deleteStartup(id)}
              onAskAi={handleAskAiExplain}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'tweaks' && (
            <TweaksPanel
              tweaks={tweaks}
              isAdmin={isAdmin}
              pendingTweaks={pendingTweaks}
              onApplyTweak={handleApplyTweak}
              onRevertAll={() => window.systemHub?.revertAllTweaks()}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}

          {tab === 'apps' && (
            <AppsPanel
              apps={apps}
              loaded={appsLoaded}
              refreshing={refreshingApps}
              removing={removingApps}
              programs={programs}
              programsLoaded={programsLoaded}
              loadingPrograms={loadingPrograms}
              wingetCatalog={wingetCatalog}
              installingWingetId={installingWingetId}
              isAdmin={isAdmin}
              onRefresh={() => {
                setRefreshingApps(true);
                window.systemHub?.refreshApps();
              }}
              onRemoveApps={(ids) => {
                setRemovingApps(true);
                window.systemHub?.removeApps(ids);
              }}
              onRefreshPrograms={() => {
                setLoadingPrograms(true);
                window.systemHub?.listPrograms?.();
              }}
              onUninstallProgram={(prog) => window.systemHub?.uninstallProgram?.(prog)}
              onInstallWinget={(pkgId) => {
                setInstallingWingetId(pkgId);
                window.systemHub?.installWinget?.(pkgId);
              }}
              onRelaunchAdmin={() => window.systemHub?.relaunchAdmin()}
            />
          )}
        </main>
      </div>

      <AiDrawer
        open={aiOpen}
        onClose={() => setAiOpen(false)}
        aiLoading={aiLoading}
        aiMessages={aiMessages}
        aiExplain={aiExplain}
        onDiagnose={handleDiagnoseAi}
        onSendChat={handleSendAiChat}
        onRunAction={handleRunAiAction}
      />

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        themeMode={themeMode}
        systemPrefersDark={systemPrefersDark}
        onThemeChange={handleThemeChange}
        config={config}
        appSettings={appSettings}
        onUpdateConfig={handleUpdateConfig}
        onSetAppSettings={(patch) => {
          setAppSettings((p) => ({ ...p, ...patch }));
          window.systemHub?.setAppSettings(patch);
        }}
      />
    </div>
  );
}
