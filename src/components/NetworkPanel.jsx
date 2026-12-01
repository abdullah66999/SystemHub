import React, { useMemo, useState } from 'react';
import {
  Wifi,
  Cable,
  Zap,
  Activity,
  RefreshCw,
  Sparkles,
  ShieldAlert,
  Route,
  Globe,
  Server,
  Radio,
  Play,
  Square,
  X,
  CheckCircle2,
  AlertTriangle,
  Sliders,
  Plus,
  Gauge,
  Lock,
  Loader2,
} from 'lucide-react';
import { AppleSwitch } from './AppleSwitch.jsx';
import { GlassTooltip } from './GlassTooltip.jsx';

const BASE_SERVERS = [
  { id: 'sto', name: 'Стокгольм · Valve', host: '162.254.198.1' },
  { id: 'waw', name: 'Варшава · Valve', host: '155.133.230.100' },
  { id: 'fra', name: 'Франкфурт · Valve', host: '185.25.182.1' },
  { id: 'msk', name: 'Москва · СНГ', host: '77.88.8.8' },
  { id: 'cf', name: 'Европа · Edge', host: '1.1.1.1' },
  { id: 'vie', name: 'Вена · Valve', host: '146.66.155.1' },
];

const DNS_PRESETS = [
  {
    id: 'auto',
    name: 'Авто (DHCP провайдера)',
    serversLabel: 'Настройки роутера',
    note: 'Стандартный DNS провайдера или домашнего роутера',
  },
  {
    id: 'cloudflare',
    name: 'Cloudflare Gaming',
    serversLabel: '1.1.1.1 · 1.0.0.1',
    note: 'Минимальное время отклика и быстрый поиск игровых узлов',
  },
  {
    id: 'yandex',
    name: 'Яндекс DNS (СНГ)',
    serversLabel: '77.88.8.8 · 77.88.8.1',
    note: 'Оптимальная маршрутизация внутри РФ и стран СНГ',
  },
  {
    id: 'google',
    name: 'Google Public DNS',
    serversLabel: '8.8.8.8 · 8.8.4.4',
    note: 'Стабильная глобальная сеть Anycast',
  },
  {
    id: 'quad9',
    name: 'Quad9 DNS',
    serversLabel: '9.9.9.9 · 149.112.112.112',
    note: 'Быстрые серверы и фильтр вредоносных узлов',
  },
  {
    id: 'adguard',
    name: 'AdGuard DNS',
    serversLabel: '94.140.14.14 · 94.140.15.15',
    note: 'Отсекает фоновые трекеры и рекламные домены',
  },
];

const ROLE_META = {
  vpn: {
    label: 'VPN / Прокси',
    cls: 'bg-[#AF52DE]/16 text-[#8944AB] dark:text-[#d8b4fe]',
  },
  heavy: {
    label: 'Загрузка / Торрент',
    cls: 'bg-[#FF3B30]/16 text-[#d12f26] dark:text-[#fca5a5]',
  },
  game: {
    label: 'Игра / Голос',
    cls: 'bg-[#34C759]/16 text-[#1e9e42] dark:text-[#4ade80]',
  },
  browser: {
    label: 'Браузер',
    cls: 'bg-[#007AFF]/14 text-[#0066d6] dark:text-[#60a5fa]',
  },
  app: {
    label: 'Фон / Сервис',
    cls: 'bg-[var(--glass-subtle)] text-[var(--text-secondary)]',
  },
};

function getPingColor(ms, ok = true) {
  if (!ok || ms === null || ms === undefined) return 'text-[#FF3B30]';
  if (ms <= 55) return 'text-[#1e9e42] dark:text-[#4ade80]';
  if (ms <= 105) return 'text-[#FF9500]';
  return 'text-[#FF3B30]';
}

export function NetworkPanel({
  networkInfo,
  networkProcs,
  pingResults,
  pinging,
  dnsBenchmark,
  benchmarkingDns,
  livePingHistory,
  livePingActive,
  livePingHost,
  traceroute,
  tracerouting,
  bufferbloat,
  bufferbloating,
  tweaks,
  pendingTweaks = {},
  config,
  isAdmin,
  busyAction,
  onRefreshNetwork,
  onTurboBoost,
  onFlushNetwork,
  onPingServers,
  onAddCustomServer,
  onRemoveCustomServer,
  onBenchmarkDns,
  onSetDnsPreset,
  onSetWifiAutoconfig,
  onToggleLivePing,
  onSelectLiveHost,
  onRunTraceroute,
  onRunBufferbloat,
  onApplyTweak,
  onUpdateConfig,
  onKillProcess,
  onOpenAiDiag,
  onRelaunchAdmin,
}) {
  const [traceHost, setTraceHost] = useState('162.254.198.1');
  const [customName, setCustomName] = useState('');
  const [customHost, setCustomHost] = useState('');

  const info = networkInfo?.info || networkInfo || {};
  const procs = (networkProcs && networkProcs.length > 0 ? networkProcs : networkInfo?.procs) || [];
  const customServers = config?.customServers || [];

  const allServers = useMemo(() => {
    const out = [...BASE_SERVERS];
    const seen = new Set(out.map((s) => s.host));
    for (const cs of customServers) {
      if (cs.host && !seen.has(cs.host)) {
        seen.add(cs.host);
        out.push(cs);
      }
    }
    return out;
  }, [customServers]);

  const networkTweaks = useMemo(
    () => (tweaks || []).filter((t) => t.category === 'network'),
    [tweaks]
  );

  const dnsBenchMap = useMemo(() => {
    const map = {};
    for (const item of dnsBenchmark || []) {
      map[item.id] = item;
    }
    return map;
  }, [dnsBenchmark]);

  const radarStats = useMemo(() => {
    const pts = livePingHistory || [];
    if (pts.length === 0) {
      return { curSrv: null, avgSrv: null, jitterSrv: 0, lossPct: 0, curGw: null, avgGw: null, maxGw: null, gwJitter: 0, verdict: null };
    }
    const srvOk = pts.filter((p) => p.ok && p.serverMs !== null).map((p) => p.serverMs);
    const gwOk = pts.filter((p) => p.gwOk && p.gatewayMs !== null).map((p) => p.gatewayMs);
    const last = pts[pts.length - 1];

    const avgSrv = srvOk.length ? Math.round(srvOk.reduce((a, b) => a + b, 0) / srvOk.length) : null;
    const jitterSrv = srvOk.length > 1 ? Math.max(...srvOk) - Math.min(...srvOk) : 0;
    const lossPct = Math.round(((pts.length - srvOk.length) / pts.length) * 100);
    const avgGw = gwOk.length ? Math.round(gwOk.reduce((a, b) => a + b, 0) / gwOk.length) : null;
    const maxGw = gwOk.length ? Math.max(...gwOk) : null;
    const gwJitter = gwOk.length > 1 ? maxGw - Math.min(...gwOk) : 0;

    let verdict = {
      tone: 'ok',
      text: `Канал до роутера ровный (${avgGw ?? '—'} мс), пинг до сервера стабильный.`,
    };
    if (lossPct >= 10) {
      verdict = { tone: 'danger', text: `Потеря пакетов ${lossPct}% — проверьте Wi-Fi сигнал или трассу до провайдера.` };
    } else if (maxGw !== null && (maxGw >= 15 || gwJitter >= 10)) {
      verdict = { tone: 'warn', text: `Скачки начинаются уже на пути к домашнему роутеру (до ${maxGw} мс) — виноват Wi-Fi или загрузка канала в квартире.` };
    } else if (avgGw !== null && avgGw <= 5 && jitterSrv >= 18) {
      verdict = { tone: 'info', text: `Ваш роутер отвечает идеально (${avgGw} мс) — нестабильность возникает дальше на узлах провайдера.` };
    }
    return { curSrv: last?.ok ? last.serverMs : null, avgSrv, jitterSrv, lossPct, curGw: last?.gwOk ? last.gatewayMs : null, avgGw, maxGw, gwJitter, verdict };
  }, [livePingHistory]);

  const radarChart = useMemo(() => {
    const pts = (livePingHistory || []).slice(-50);
    if (pts.length === 0) return null;
    const width = 560;
    const height = 112;
    const padX = 8;
    const padY = 10;

    const vals = [];
    for (const p of pts) {
      if (p.serverMs !== null && p.serverMs !== undefined) vals.push(p.serverMs);
      if (p.gatewayMs !== null && p.gatewayMs !== undefined) vals.push(p.gatewayMs);
    }
    const maxVal = Math.max(40, ...vals, 1) * 1.15;
    const stepX = pts.length > 1 ? (width - padX * 2) / (pts.length - 1) : 0;
    const toY = (ms) => height - padY - (Math.max(0, Math.min(maxVal, ms)) / maxVal) * (height - padY * 2);

    const srvSegments = [];
    const gwSegments = [];
    const lossMarkers = [];
    pts.forEach((p, idx) => {
      const x = pts.length === 1 ? width / 2 : padX + idx * stepX;
      if (p.ok && p.serverMs !== null && p.serverMs !== undefined) srvSegments.push(`${x.toFixed(1)},${toY(p.serverMs).toFixed(1)}`);
      else lossMarkers.push(x);
      if (p.gwOk && p.gatewayMs !== null && p.gatewayMs !== undefined) gwSegments.push(`${x.toFixed(1)},${toY(p.gatewayMs).toFixed(1)}`);
    });
    return { width, height, maxVal: Math.round(maxVal), srvLine: srvSegments.join(' '), gwLine: gwSegments.join(' '), lossMarkers };
  }, [livePingHistory]);

  const handleAddServer = (e) => {
    e.preventDefault();
    const h = customHost.trim();
    if (!h) return;
    onAddCustomServer(customName.trim() || h, h);
    setCustomName('');
    setCustomHost('');
  };

  const activeServerObj = allServers.find((s) => s.host === livePingHost) || allServers[0];
  const AdapterIcon = info.isWifi ? Wifi : Cable;

  return (
    <div className="flex flex-col gap-4 pb-4 stagger-reveal">
      {/* Верхняя панель быстрых действий */}
      <div className="liquid-glass rounded-[28px] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-2xl bg-[#007AFF]/14 text-[#007AFF] flex items-center justify-center shrink-0">
            <AdapterIcon className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-[15px] font-bold truncate">
                {info.connectionType || 'Сетевой адаптер'}
              </span>
              <GlassTooltip title="Ваш текущий интернет-канал" text="Показывает тип подключения (кабель или Wi-Fi диапазон), скорость линка до роутера и модель сетевой карты." compact />
              {info.linkSpeed && info.linkSpeed !== '—' && (
                <span className="px-2.5 py-0.5 rounded-full bg-[#34C759]/14 text-[#1e9e42] dark:text-[#4ade80] text-[11px] font-semibold">
                  {info.linkSpeed}
                </span>
              )}
            </div>
            <div className="text-[12px] text-[var(--text-secondary)] truncate">
              {info.adapterDesc || info.adapterName || 'Определение сетевой карты…'}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onOpenAiDiag}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold text-[#007AFF] ios-spring cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5" />
            Спросить у ИИ
          </button>

          <button
            type="button"
            disabled={busyAction === 'refresh_network'}
            onClick={onRefreshNetwork}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-[#007AFF] ${busyAction === 'refresh_network' ? 'animate-spin' : ''}`} />
            Обновить
          </button>

          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              disabled={busyAction === 'flush_network'}
              onClick={onFlushNetwork}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer disabled:opacity-60"
            >
              {busyAction === 'flush_network' ? (
                <Loader2 className="w-3.5 h-3.5 text-[#AF52DE] animate-spin" />
              ) : (
                <Sparkles className="w-3.5 h-3.5 text-[#AF52DE]" />
              )}
              <span>Сброс кэша</span>
            </button>
            <GlassTooltip title="Очистка сетевого стека" text="Сбрасывает старые таблицы DNS, ARP и кэш маршрутов Windows (ipconfig /flushdns + netsh destinationcache) без разрыва соединения." compact />
          </div>

          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              disabled={busyAction === 'turbo_network'}
              onClick={onTurboBoost}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#007AFF] text-white text-[12.5px] font-semibold shadow-sm ios-spring cursor-pointer disabled:opacity-60"
            >
              {busyAction === 'turbo_network' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5" />}
              <span>{busyAction === 'turbo_network' ? 'Применение…' : 'Турбо-сеть для игр'}</span>
            </button>
            <GlassTooltip title="Комплексный сетевой буст" text="Одним нажатием включает QoS DSCP 46 для UDP игр, отключает Nagle, сон сетевой карты, троттлинг Windows и обновляет кэш маршрутов." compact />
          </div>
        </div>
      </div>

      {/* Предупреждение о VPN/прокси конфликте */}
      {info.vpnActive && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12px]">
          <span className="inline-flex items-center gap-2 text-[#8944AB] dark:text-[#d8b4fe]">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>
              Обнаружен активный VPN / прокси ({(info.vpnNames || []).join(', ') || 'TUN-интерфейс'}): если включён системный VPN-туннель, трафик CS2 может идти через лишний узел и повышать пинг.
            </span>
          </span>
          <GlassTooltip title="Как это влияет на CS2?" text="Если прокси запущен только в режиме браузера/локального порта, он не мешает играм. А вот глобальный TUN/VPN режим заворачивает игровые UDP-пакеты через удалённый сервер." compact />
        </div>
      )}

      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            Смена DNS, политики QoS DSCP 46, отключение Nagle и энергосбережения карты требуют прав администратора
          </span>
          <button
            type="button"
            onClick={onRelaunchAdmin}
            className="px-3 py-1 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer shrink-0"
          >
            Запустить как Админ
          </button>
        </div>
      )}

      {/* Диагностика адаптера + Живой радар */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        <div className="lg:col-span-5 liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Globe className="w-4.5 h-4.5 text-[#007AFF]" />
              <span className="text-[15px] font-bold">Диагностика канала</span>
              <GlassTooltip title="Локальная сеть" text="Показывает ваш локальный адрес, адрес домашнего роутера (шлюза), активный DNS и параметры Wi-Fi." compact />
            </div>
            {info.isWifi && info.wifiSignalPct !== null && (
              <span
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${
                  info.wifiSignalPct >= 75 ? 'bg-[#34C759]/15 text-[#1e9e42] dark:text-[#4ade80]' : 'bg-[#FF9500]/15 text-[#FF9500]'
                }`}
              >
                Сигнал {info.wifiSignalPct}%
              </span>
            )}
          </div>

          <div className="grid grid-cols-2 gap-2 text-[12px]">
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-3 py-2.5">
              <div className="text-[11px] text-[var(--text-secondary)] flex items-center gap-1">
                <span>Локальный IP</span>
                <GlassTooltip title="Локальный IP ПК" text="Ваш адрес внутри домашней сети за роутером." compact />
              </div>
              <div className="font-semibold tabular-nums mt-0.5 truncate">{info.localIp || '—'}</div>
            </div>
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-3 py-2.5">
              <div className="text-[11px] text-[var(--text-secondary)] flex items-center gap-1">
                <span>Шлюз (Роутер)</span>
                <GlassTooltip title="Адрес роутера" text="Первый узел на выходе из квартиры. Живой радар проверяет пинг до него каждую секунду." compact />
              </div>
              <div className="font-semibold tabular-nums mt-0.5 truncate">{info.gatewayIp || '—'}</div>
            </div>
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-3 py-2.5">
              <div className="text-[11px] text-[var(--text-secondary)] flex items-center gap-1">
                <span>Активный DNS</span>
                <GlassTooltip title="DNS-серверы" text="Через эти серверы компьютер переводит доменные имена (Valve, Steam, Discord) в IP-адреса." compact />
              </div>
              <div className="font-semibold tabular-nums mt-0.5 truncate">
                {info.dnsServers && info.dnsServers.length > 0 ? info.dnsServers.join(', ') : 'Авто (DHCP)'}
              </div>
            </div>
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-3 py-2.5">
              <div className="text-[11px] text-[var(--text-secondary)] flex items-center gap-1">
                <span>{info.isWifi ? 'Сеть / Канал' : 'Размер MTU'}</span>
                <GlassTooltip title={info.isWifi ? 'Канал Wi-Fi' : 'MTU пакета'} text={info.isWifi ? 'Имя Wi-Fi сети и номер канала. Диапазон 5 ГГц намного стабильнее 2.4 ГГц.' : 'Максимальный размер одного сетевого пакета в байтах (стандарт 1500).'} compact />
              </div>
              <div className="font-semibold mt-0.5 truncate">
                {info.isWifi
                  ? `${info.wifiSsid || 'Wi-Fi'}${info.wifiChannel ? ` · кан. ${info.wifiChannel}` : ''}`
                  : `${info.mtu || 1500} байт`}
              </div>
            </div>
          </div>

          {info.isWifi ? (
            <div className="rounded-2xl bg-[var(--glass-subtle)] p-1.5 flex flex-col gap-1">
              <AppleSwitch
                checked={config.wifiAntiScanOnGame !== false}
                onChange={(v) => onUpdateConfig({ wifiAntiScanOnGame: v })}
                label={
                  <span className="inline-flex items-center gap-1.5">
                    <span>Блокировать поиск Wi-Fi в играх</span>
                    <GlassTooltip title="Анти-спайк Wi-Fi" text="Каждые 15-60 сек Windows ищет соседние Wi-Fi сети в фоне, вызывая скачки пинга +100 мс. Эта защита ставит поиск на паузу на время игры." compact />
                  </span>
                }
                sublabel={
                  config.gameAutoBoost
                    ? 'Сработает автоматически при запуске игры'
                    : 'Включите «Авто-буст» во вкладке «Игры и FPS»'
                }
              />
              <div className="px-3 pb-1.5 flex items-center justify-between gap-2 text-[11.5px]">
                <span className="text-[var(--text-secondary)]">
                  Фоновый автопоиск:{' '}
                  <strong className={info.wifiAutoConfigEnabled ? 'text-[#FF9500]' : 'text-[#34C759]'}>
                    {info.wifiAutoConfigEnabled ? 'Активен' : 'Отключён (Анти-спайк)'}
                  </strong>
                </span>
                <button
                  type="button"
                  disabled={busyAction === 'set_wifi_autoconfig'}
                  onClick={() => onSetWifiAutoconfig(!info.wifiAutoConfigEnabled)}
                  className="px-2.5 py-1 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11px] font-semibold ios-spring cursor-pointer shrink-0 disabled:opacity-50"
                >
                  {info.wifiAutoConfigEnabled ? 'Пауза поиска' : 'Включить обратно'}
                </button>
              </div>
            </div>
          ) : (
            <div className="rounded-2xl bg-[#34C759]/10 px-3.5 py-2.5 text-[12px] text-[var(--text-secondary)] flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-[#34C759] shrink-0" />
              Подключение по кабелю Ethernet даёт минимальный локальный джиттер без радиопомех.
            </div>
          )}
        </div>

        {/* Живой радар пинга (Сервер vs Роутер) */}
        <div className="lg:col-span-7 liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Radio className={`w-4.5 h-4.5 ${livePingActive ? 'text-[#34C759] animate-pulse' : 'text-[#007AFF]'}`} />
              <span className="text-[15px] font-bold">Живой радар (Сервер vs Роутер)</span>
              <GlassTooltip
                title="Зачем сравнивать сервер и роутер?"
                text="Если во время лага подскакивает и оранжевая линия роутера — проблема внутри квартиры (Wi-Fi, стены, торрент). Если роутер держит 1-3 мс, а синяя линия сервера скачет — узкое место у провайдера."
              />
            </div>

            <button
              type="button"
              onClick={() => onToggleLivePing(activeServerObj.host)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-[12.5px] font-semibold ios-spring cursor-pointer ${
                livePingActive
                  ? 'bg-[#FF3B30]/15 text-[#d12f26] dark:text-[#fca5a5]'
                  : 'bg-[var(--text-primary)] text-[var(--bg-base)]'
              }`}
            >
              {livePingActive ? (
                <>
                  <Square className="w-3 h-3 fill-current" />
                  Остановить
                </>
              ) : (
                <>
                  <Play className="w-3 h-3 fill-current" />
                  Запустить 1с радар
                </>
              )}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {allServers.map((s) => {
              const selected = s.host === activeServerObj.host;
              return (
                <button
                  key={s.id || s.host}
                  type="button"
                  onClick={() => onSelectLiveHost(s.host)}
                  className={`px-2.5 py-1 rounded-full text-[11.5px] font-medium ios-spring cursor-pointer ${
                    selected
                      ? 'bg-[#007AFF] text-white font-semibold'
                      : 'liquid-pill text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  {s.name}
                </button>
              );
            })}
          </div>

          <div className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-3 flex flex-col gap-2">
            {!radarChart ? (
              <div className="py-7 text-center text-[12.5px] text-[var(--text-secondary)]">
                Нажмите «Запустить 1с радар», чтобы в реальном времени отследить задержку до роутера и игрового сервера
              </div>
            ) : (
              <>
                <svg viewBox={`0 0 ${radarChart.width} ${radarChart.height}`} className="w-full h-28 overflow-visible" role="img" aria-label="График пинга">
                  <line x1="8" y1={radarChart.height / 2} x2={radarChart.width - 8} y2={radarChart.height / 2} stroke="currentColor" strokeOpacity="0.1" strokeDasharray="4 4" />
                  {radarChart.lossMarkers.map((x, idx) => (
                    <line key={idx} x1={x} y1="8" x2={x} y2={radarChart.height - 8} stroke="#FF3B30" strokeOpacity="0.55" strokeWidth="2" />
                  ))}
                  {radarChart.gwLine && (
                    <polyline fill="none" stroke="#FF9500" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" points={radarChart.gwLine} />
                  )}
                  {radarChart.srvLine && (
                    <polyline fill="none" stroke="#007AFF" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" points={radarChart.srvLine} />
                  )}
                </svg>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px] pt-1 border-t border-[var(--glass-border-outer)]">
                  <div className="flex items-center gap-4">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#007AFF]" />
                      Сервер:{' '}
                      <strong className={`tabular-nums ${getPingColor(radarStats.curSrv, radarStats.curSrv !== null)}`}>
                        {radarStats.curSrv !== null ? `${radarStats.curSrv} мс` : 'потеря'}
                      </strong>
                      {radarStats.avgSrv !== null && (
                        <span className="text-[var(--text-secondary)]">(сред. {radarStats.avgSrv}, ±{radarStats.jitterSrv} мс)</span>
                      )}
                    </span>

                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#FF9500]" />
                      Роутер:{' '}
                      <strong className="tabular-nums">{radarStats.curGw !== null ? `${radarStats.curGw} мс` : '—'}</strong>
                    </span>
                  </div>

                  <span className="text-[var(--text-tertiary)] tabular-nums">
                    Потери: {radarStats.lossPct}% · Шкала до {radarChart.maxVal} мс
                  </span>
                </div>
              </>
            )}
          </div>

          {radarStats.verdict && (
            <div
              className={`rounded-2xl px-3.5 py-2 text-[12px] flex items-center gap-2 ${
                radarStats.verdict.tone === 'ok'
                  ? 'bg-[#34C759]/12 text-[#1e9e42] dark:text-[#4ade80]'
                  : radarStats.verdict.tone === 'info'
                  ? 'bg-[#007AFF]/12 text-[#0066d6] dark:text-[#60a5fa]'
                  : 'bg-[#FF9500]/14 text-[#c76a00] dark:text-[#fbbf24]'
              }`}
            >
              <Activity className="w-4 h-4 shrink-0" />
              <span>{radarStats.verdict.text}</span>
            </div>
          )}
        </div>
      </div>

      {/* DNS Бенчмарк + Профили DNS + Свои серверы и регионы CS2 */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        <div className="lg:col-span-7 liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <Server className="w-4.5 h-4.5 text-[#007AFF]" />
              <span className="text-[15px] font-bold">Быстрый игровой DNS</span>
              <GlassTooltip
                title="Влияние DNS на поиск матчей и вход"
                text="Замеряет реальное время ответа DNS (порт 53 UDP). Быстрый DNS ускоряет поиск матчей CS2, работу Steam и голосовых серверов, а переключение работает в 1 клик."
              />
            </div>

            <button
              type="button"
              disabled={benchmarkingDns}
              onClick={onBenchmarkDns}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${benchmarkingDns ? 'animate-spin' : ''}`} />
              {benchmarkingDns ? 'Тест DNS…' : 'Тест скорости DNS'}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {DNS_PRESETS.map((preset) => {
              const bench = dnsBenchMap[preset.id] || (preset.id === 'auto' ? dnsBenchMap.router : null);
              const checked = (info.dnsPresetId || 'auto') === preset.id;
              return (
                <label
                  key={preset.id}
                  className={`choice-card rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex items-start gap-2.5 cursor-pointer hover:bg-[var(--glass-hover)] ${
                    !isAdmin && preset.id !== info.dnsPresetId ? 'opacity-85' : ''
                  }`}
                >
                  <input
                    type="radio"
                    name="dns-preset"
                    value={preset.id}
                    checked={checked}
                    onChange={() => onSetDnsPreset(preset.id)}
                    className="mt-1 accent-[#007AFF] cursor-pointer shrink-0"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="text-[13px] font-semibold truncate">{preset.name}</span>
                      {bench && (
                        <span className={`text-[11px] font-bold tabular-nums shrink-0 ${getPingColor(bench.dnsMs, bench.ok)}`}>
                          {bench.ok ? `${bench.dnsMs} мс` : 'таймаут'}
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-[var(--text-secondary)] truncate">{preset.serversLabel}</div>
                    <div className="text-[10.5px] text-[var(--text-tertiary)] leading-snug mt-0.5">{preset.note}</div>
                  </div>
                </label>
              );
            })}
          </div>
        </div>

        {/* Регионы CS2 + Свои серверы */}
        <div className="lg:col-span-5 liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Wifi className="w-4.5 h-4.5 text-[#34C759]" />
              <span className="text-[15px] font-bold">Регионы CS2 и свои IP</span>
              <GlassTooltip title="Замер и свои серверы" text="Добавьте свой IP (например любимый паблик или FACEIT-узел), чтобы измерять до него пинг, джиттер и трассировку." compact />
            </div>

            <button
              type="button"
              disabled={pinging}
              onClick={onPingServers}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-[#007AFF] ${pinging ? 'animate-spin' : ''}`} />
              {pinging ? 'Замер…' : 'Замерить все'}
            </button>
          </div>

          <form onSubmit={handleAddServer} className="flex items-center gap-1.5">
            <input
              type="text"
              value={customName}
              onChange={(e) => setCustomName(e.target.value)}
              placeholder="Название (напр. Паблик)"
              className="w-32 px-2.5 py-1.5 rounded-xl liquid-pill bg-transparent text-[11.5px] outline-none"
            />
            <input
              type="text"
              value={customHost}
              onChange={(e) => setCustomHost(e.target.value)}
              placeholder="IP или домен"
              className="flex-1 min-w-0 px-2.5 py-1.5 rounded-xl liquid-pill bg-transparent text-[11.5px] outline-none"
            />
            <button
              type="submit"
              disabled={!customHost.trim()}
              title="Добавить свой сервер"
              className="px-2.5 py-1.5 rounded-xl bg-[#007AFF] text-white text-[11.5px] font-semibold inline-flex items-center gap-1 ios-spring cursor-pointer disabled:opacity-45 shrink-0"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </form>

          {pingResults.length === 0 ? (
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-8 text-center text-[12.5px] text-[var(--text-secondary)]">
              Нажмите «Замерить все», чтобы увидеть задержку, джиттер и потери по всем узлам
            </div>
          ) : (
            <div className="max-h-60 overflow-y-auto soft-scroll grid grid-cols-1 gap-1.5 pr-1">
              {pingResults.map((r) => (
                <div key={r.id || r.host} className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[13px] font-semibold truncate">{r.name}</div>
                    <div className="text-[11px] text-[var(--text-secondary)]">
                      {r.ok ? `±${r.jitterMs} мс джиттер · потери ${r.lossPct}%` : 'Таймаут ICMP'}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className={`text-[13.5px] font-bold tabular-nums ${getPingColor(r.avgMs, r.ok)}`}>
                      {r.ok && r.avgMs !== null ? `${r.avgMs} мс` : '—'}
                    </span>
                    {r.custom && (
                      <button
                        type="button"
                        onClick={() => onRemoveCustomServer(r.id || r.host)}
                        title="Удалить свой сервер"
                        className="w-6 h-6 rounded-full hover:bg-[#FF3B30]/15 text-[var(--text-tertiary)] hover:text-[#FF3B30] flex items-center justify-center cursor-pointer"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Тест Bufferbloat (пинг под нагрузкой) */}
      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Gauge className="w-4.5 h-4.5 text-[#FF9500]" />
            <span className="text-[15px] font-bold">Тест Bufferbloat (просадка пинга под нагрузкой)</span>
            <GlassTooltip
              title="Что такое Bufferbloat?"
              text="Имитирует 4-секундную загрузку канала (без сохранения на диск) и проверяет, насколько вырастет пинг. Помогает понять, портится ли пинг в CS2, когда дома кто-то смотрит 4K-видео или качает файл."
            />
          </div>

          <button
            type="button"
            disabled={bufferbloating}
            onClick={() => onRunBufferbloat('1.1.1.1')}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${bufferbloating ? 'animate-spin' : ''}`} />
            {bufferbloating ? 'Тестирование (~5 сек)…' : 'Проверить Bufferbloat'}
          </button>
        </div>

        {!bufferbloat ? (
          <div className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-4 text-[12.5px] text-[var(--text-secondary)]">
            Нажмите «Проверить Bufferbloat», чтобы измерить разницу пинга в покое и под полной загрузкой интернета.
          </div>
        ) : bufferbloat.ok === false ? (
          <div className="rounded-2xl bg-[#FF3B30]/12 px-4 py-3 text-[12.5px] text-[#FF3B30]">
            {bufferbloat.error}
          </div>
        ) : (
          <div className="rounded-2xl bg-[var(--glass-subtle)] p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <div
                className={`w-12 h-12 rounded-2xl flex items-center justify-center text-[18px] font-extrabold shrink-0 ${
                  bufferbloat.grade.startsWith('A')
                    ? 'bg-[#34C759]/18 text-[#1e9e42] dark:text-[#4ade80]'
                    : bufferbloat.grade === 'B'
                    ? 'bg-[#007AFF]/18 text-[#007AFF]'
                    : 'bg-[#FF9500]/18 text-[#c76a00] dark:text-[#fbbf24]'
                }`}
              >
                {bufferbloat.grade}
              </div>
              <div className="flex flex-col gap-0.5">
                <div className="text-[13.5px] font-bold">
                  В покое {bufferbloat.idleAvgMs} мс → Под нагрузкой {bufferbloat.loadedAvgMs} мс (+{bufferbloat.deltaMs} мс)
                </div>
                <div className="text-[12px] text-[var(--text-secondary)]">{bufferbloat.verdict}</div>
              </div>
            </div>
            <div className="text-[11.5px] text-[var(--text-tertiary)] tabular-nums shrink-0">
              Нагрузка: ~{bufferbloat.loadMbps} Мбит/с · Потери: {bufferbloat.lossPct}%
            </div>
          </div>
        )}
      </div>

      {/* Сетевые твики Windows с бэкапом */}
      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sliders className="w-4.5 h-4.5 text-[#007AFF]" />
            <span className="text-[15px] font-bold">Сетевой стек Windows и адаптера (с откатом)</span>
            <GlassTooltip
              title="Тонкая настройка сетевого адаптера"
              text="Убирает склейку пакетов, энергосбережение карты и ограничения сокетов Windows. Перед любым изменением сохраняется бэкап."
            />
          </div>
          <span className="text-[11.5px] text-[var(--text-secondary)]">
            {networkTweaks.filter((t) => t.enabled).length} из {networkTweaks.length} активно
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {networkTweaks.map((t) => {
            const needsAdminLock = t.requiresAdmin && !isAdmin;
            const isBusy = Object.prototype.hasOwnProperty.call(pendingTweaks, t.id);
            const displayChecked = isBusy ? Boolean(pendingTweaks[t.id]) : Boolean(t.enabled);
            return (
              <div key={t.id} className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-3 flex items-center justify-between gap-3">
                <div className="min-w-0 flex flex-col gap-0.5">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[13.5px] font-semibold truncate">{t.title}</span>
                    <GlassTooltip title={t.title} text={t.tip} />
                  </div>
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className={`text-[10.5px] font-semibold ${t.risk === 'safe' ? 'text-[#1e9e42] dark:text-[#4ade80]' : 'text-[#c76a00] dark:text-[#fbbf24]'}`}>
                      {t.risk === 'safe' ? 'Безопасно' : 'Умеренно'}
                    </span>
                    {needsAdminLock && (
                      <span className="inline-flex items-center gap-0.5 text-[10.5px] text-[#FF9500]">
                        <Lock className="w-2.5 h-2.5" /> Нужен Админ
                      </span>
                    )}
                    {t.hasBackup && <span className="text-[10.5px] text-[#007AFF]">· Есть бэкап</span>}
                    {isBusy && <span className="text-[10.5px] text-[#007AFF] font-medium">Применение…</span>}
                  </div>
                </div>
                <input
                  type="checkbox"
                  role="switch"
                  aria-label={t.title}
                  checked={displayChecked}
                  disabled={isBusy}
                  onChange={(e) => onApplyTweak(t.id, e.target.checked, needsAdminLock)}
                  className={isBusy ? 'opacity-65 cursor-wait' : needsAdminLock ? 'opacity-65 cursor-pointer' : 'cursor-pointer'}
                  {...{ switch: '' }}
                />
              </div>
            );
          })}
        </div>
      </div>

      {/* Трассировка маршрута + Активные сетевые процессы */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        <div className="lg:col-span-6 liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <Route className="w-4.5 h-4.5 text-[#AF52DE]" />
              <span className="text-[15px] font-bold">Трассировка маршрута и CGNAT</span>
              <GlassTooltip
                title="Почему у соседа на том же провайдере другой пинг?"
                text="Ищет двойной NAT у провайдера (CGNAT 100.64.x.x) и узел, на котором происходит резкий скачок пинга. При CGNAT перезапуск роутера на 30 секунд иногда выдаёт более свободный шлюз BRAS."
              />
            </div>

            <div className="flex items-center gap-2">
              <select
                value={traceHost}
                onChange={(e) => setTraceHost(e.target.value)}
                aria-label="Сервер для трассировки"
                className="px-2.5 py-1.5 rounded-full liquid-pill text-[12px] text-[var(--text-primary)] bg-transparent cursor-pointer outline-none"
              >
                {allServers.map((s) => (
                  <option key={s.id || s.host} value={s.host} className="text-black bg-white">
                    {s.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={tracerouting}
                onClick={() => onRunTraceroute(traceHost)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${tracerouting ? 'animate-spin' : ''}`} />
                {tracerouting ? 'Трасса…' : 'Проверить'}
              </button>
            </div>
          </div>

          {!traceroute ? (
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-8 text-center text-[12.5px] text-[var(--text-secondary)]">
              Нажмите «Проверить», чтобы разложить путь пакетов по узлам и проверить наличие CGNAT у провайдера
            </div>
          ) : traceroute.ok === false ? (
            <div className="rounded-2xl bg-[#FF3B30]/12 px-4 py-3 text-[12.5px] text-[#FF3B30]">
              {traceroute.error || 'Не удалось выполнить трассировку'}
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {traceroute.notes && traceroute.notes.length > 0 && (
                <div className="flex flex-col gap-1.5">
                  {traceroute.notes.map((n, i) => (
                    <div
                      key={i}
                      className={`rounded-2xl px-3 py-2 text-[11.5px] flex items-start gap-2 ${
                        n.includes('CGNAT') || n.includes('повышенная')
                          ? 'bg-[#FF9500]/14 text-[#c76a00] dark:text-[#fbbf24]'
                          : 'bg-[var(--glass-subtle)] text-[var(--text-secondary)]'
                      }`}
                    >
                      {n.includes('CGNAT') ? <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" /> : <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[#34C759]" />}
                      <span>{n}</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="max-h-56 overflow-y-auto soft-scroll flex flex-col gap-1 pr-1">
                {(traceroute.hops || []).map((h) => (
                  <div key={h.hop} className="rounded-xl bg-[var(--glass-subtle)] px-3 py-1.5 flex items-center justify-between gap-2 text-[12px]">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="w-5 text-[11px] font-bold text-[var(--text-tertiary)] tabular-nums shrink-0">#{h.hop}</span>
                      <span className="font-mono text-[11.5px] truncate">{h.ip}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold truncate ${h.zone === 'cgnat' ? 'bg-[#FF9500]/16 text-[#FF9500]' : 'bg-[var(--glass-subtle)] text-[var(--text-secondary)]'}`}>
                        {h.zoneLabel}
                      </span>
                    </div>
                    <span className={`font-bold tabular-nums shrink-0 ${getPingColor(h.ms, h.ms !== null)}`}>
                      {h.ms !== null ? `${h.ms} мс` : '*'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="lg:col-span-6 liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3">
          <div className="flex flex-col gap-3 flex-1 min-h-0">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Activity className="w-4.5 h-4.5 text-[#007AFF]" />
                <span className="text-[15px] font-bold">Активные сетевые процессы</span>
                <GlassTooltip
                  title="Кто может создавать скрытые скачки пинга"
                  text="Показывает процессы с открытыми TCP/UDP сокетами прямо сейчас. Торренты, облачные диски, лаунчеры и VPN-прокси часто забивают канал во время матча."
                />
              </div>
              <span className="text-[11.5px] text-[var(--text-secondary)]">Топ {procs.length}</span>
            </div>

            {procs.length === 0 ? (
              <div className="flex-1 rounded-2xl bg-[var(--glass-subtle)] px-4 py-8 flex items-center justify-center text-center text-[12.5px] text-[var(--text-secondary)]">
                Сейчас нет сторонних программ с активными сетевыми соединениями
              </div>
            ) : (
              <div className="flex-1 min-h-0 max-h-[340px] overflow-y-auto soft-scroll flex flex-col gap-1.5 pr-1">
                {procs.map((p) => {
                  const meta = ROLE_META[p.role] || ROLE_META.app;
                  return (
                    <div key={p.name} className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2 flex items-center justify-between gap-2">
                      <div className="min-w-0 flex items-center gap-2">
                        <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-semibold shrink-0 ${meta.cls}`}>
                          {meta.label}
                        </span>
                        <div className="min-w-0">
                          <div className="text-[13px] font-semibold truncate">{p.name}</div>
                          <div className="text-[11px] text-[var(--text-secondary)] tabular-nums">
                            Сокеты: {p.sockets}{p.udpSockets > 0 ? ` (UDP: ${p.udpSockets})` : ''} · {p.ramMb} МБ
                          </div>
                        </div>
                      </div>

                      {p.role !== 'game' && (
                        <button
                          type="button"
                          onClick={() => onKillProcess(p.name)}
                          title={`Завершить ${p.name}`}
                          className="w-7 h-7 rounded-full hover:bg-[#FF3B30]/15 text-[var(--text-secondary)] hover:text-[#FF3B30] flex items-center justify-center ios-spring cursor-pointer shrink-0"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex items-center justify-between gap-2 text-[11.5px] text-[var(--text-secondary)]">
            <span>
              {procs.some((p) => p.role === 'heavy')
                ? 'Внимание: обнаружены программы загрузки / торренты'
                : 'Тяжёлые торрент-загрузки в фоне не обнаружены'}
            </span>
            <span className="tabular-nums font-semibold text-[var(--text-primary)]">
              Сокетов: {procs.reduce((s, p) => s + (p.sockets || 0), 0)}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
