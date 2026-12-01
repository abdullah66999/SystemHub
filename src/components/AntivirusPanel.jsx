import React, { useState, useEffect, useRef } from 'react';
import {
  Shield,
  ShieldCheck,
  ShieldAlert,
  ShieldBan,
  Search,
  Upload,
  FolderOpen,
  FileCheck2,
  Sparkles,
  Trash2,
  RotateCcw,
  Lock,
  Unlock,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  Loader2,
  Download,
  Link2,
  Globe,
  ClipboardCheck,
  History,
  ListChecks,
  Plus,
  Wrench,
  Flame,
  Cpu,
} from 'lucide-react';
import { GlassTooltip } from './GlassTooltip.jsx';

const SUBTABS = [
  { id: 'scanner', label: 'Сканер и щиты', icon: Shield },
  { id: 'firewall', label: 'Фаервол', icon: ShieldBan },
  { id: 'url_audit', label: 'Ссылки и аудит', icon: Link2 },
  { id: 'journal', label: 'Исключения и журнал', icon: ListChecks },
];

function levelMeta(level) {
  if (level === 'danger') {
    return {
      label: 'Угроза',
      badge: 'bg-[#FF3B30]/15 text-[#FF3B30]',
      border: 'border border-[#FF3B30]/25',
    };
  }
  if (level === 'suspicious') {
    return {
      label: 'Подозрительно',
      badge: 'bg-[#FF9500]/15 text-[#c76a00] dark:text-[#fbbf24]',
      border: 'border border-[#FF9500]/25',
    };
  }
  return {
    label: 'Безопасно',
    badge: 'bg-[#34C759]/15 text-[#1e9e42] dark:text-[#4ade80]',
    border: 'border border-[#34C759]/20',
  };
}

export function AntivirusPanel({
  avStatus,
  avScanResult,
  avQuarantine,
  avAlerts,
  avExclusions = [],
  avHistory = [],
  avFirewall,
  avFirewallLoading,
  avUrlResult,
  avUrlLoading,
  avSystemAudit,
  avAuditLoading,
  avAiVerdicts,
  avAiLoadingTarget,
  scanningMode,
  avProgress,
  updatingRules,
  config,
  isAdmin,
  onScanSystem,
  onScanPath,
  onUpdateRules,
  onPickFile,
  onPickFolder,
  onQuarantine,
  onRestore,
  onDeleteQuarantine,
  onAskAi,
  onScanUrl,
  onRefreshFirewall,
  onBlockFirewall,
  onBlockFirewallPickExe,
  onUnblockFirewall,
  onAddExclusion,
  onPickExclusion,
  onRemoveExclusion,
  onClearHistory,
  onRunSystemAudit,
  onFixProxy,
  onCleanHosts,
  onUpdateConfig,
  onDismissAlerts,
  onRelaunchAdmin,
}) {
  const [subTab, setSubTab] = useState('scanner');
  const [dragActive, setDragActive] = useState(false);
  const [urlInput, setUrlInput] = useState('');
  const fwLoadedRef = useRef(false);
  const auditLoadedRef = useRef(false);

  // Автозагрузка данных при первом открытии подвкладок «Фаервол» и «Ссылки и аудит»
  useEffect(() => {
    if (subTab === 'firewall' && !fwLoadedRef.current) {
      fwLoadedRef.current = true;
      onRefreshFirewall?.();
    }
    if (subTab === 'url_audit' && !auditLoadedRef.current) {
      auditLoadedRef.current = true;
      onRunSystemAudit?.();
    }
  }, [subTab, onRefreshFirewall, onRunSystemAudit]);

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    const droppedPath = window.systemHub?.getDroppedFilePath?.(file) || file.path || '';
    if (droppedPath) {
      onScanPath(droppedPath);
    }
  };

  const handleUrlSubmit = (e) => {
    e.preventDefault();
    const cleaned = urlInput.trim();
    if (!cleaned || avUrlLoading) return;
    onScanUrl?.(cleaned);
  };

  const isScanning = Boolean(scanningMode);
  const findings = avScanResult?.findings || [];
  const rulesCount = avStatus?.yaraRulesCount || 5085;
  const threatsTotal = (avScanResult?.threatsCount || 0) + avAlerts.length;
  const blockedRules = avFirewall?.blockedRules || [];
  const activeNetApps = avFirewall?.activeApps || [];

  const activeShieldsCount = [
    Boolean(config?.antivirusGuard),
    Boolean(config?.avDownloadGuard),
    Boolean(config?.avClipperGuard),
  ].filter(Boolean).length;

  return (
    <div className="flex flex-col gap-3.5 pb-4 stagger-reveal">
      {/* Верхняя навигация подвкладок в стиле iOS Segmented Control */}
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="inline-flex items-center gap-1 p-1 rounded-2xl liquid-glass flex-wrap">
          {SUBTABS.map((t) => {
            const Icon = t.icon;
            const active = subTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setSubTab(t.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-[12.5px] font-medium ios-spring cursor-pointer ${
                  active
                    ? 'liquid-glass-strong text-[var(--text-primary)] font-semibold'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${active ? 'text-[#007AFF]' : ''}`} />
                <span>{t.label}</span>
                {t.id === 'firewall' && blockedRules.length > 0 && (
                  <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-[#FF3B30]/15 text-[#FF3B30] tabular-nums">
                    {blockedRules.length}
                  </span>
                )}
                {t.id === 'journal' && avExclusions.length > 0 && (
                  <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-[#007AFF]/14 text-[#007AFF] tabular-nums">
                    {avExclusions.length}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2 text-[11.5px]">
          <span
            className={`px-2.5 py-1 rounded-full font-semibold tabular-nums ${
              activeShieldsCount > 0
                ? 'bg-[#34C759]/14 text-[#1e9e42] dark:text-[#4ade80]'
                : 'bg-[var(--glass-subtle)] text-[var(--text-secondary)]'
            }`}
          >
            Щитов: {activeShieldsCount}/3
          </span>
          <span className="px-2.5 py-1 rounded-full bg-[var(--glass-subtle)] text-[var(--text-secondary)] font-semibold tabular-nums">
            YARA-X · {rulesCount}
          </span>
        </div>
      </div>

      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            <span>Сканер, Загрузки, Анти-клиппер и Ссылки работают и так, но для Фаервола, правки hosts и карантина системных процессов нужен Режим Админа</span>
          </span>
          <button
            type="button"
            onClick={onRelaunchAdmin}
            className="px-3 py-1 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer shrink-0"
          >
            Режим Админа
          </button>
        </div>
      )}

      {/* Срочные предупреждения от всех живых щитов (видны на любой подвкладке) */}
      {avAlerts.length > 0 && (
        <div className="liquid-glass rounded-[26px] p-4 border border-[#FF3B30]/35 flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2 text-[14px] font-bold text-[#FF3B30]">
              <AlertTriangle className="w-4 h-4" />
              Сработала живая защита ({avAlerts.length})
            </span>
            <button
              type="button"
              onClick={onDismissAlerts}
              className="px-2.5 py-1 rounded-full liquid-pill text-[11px] font-semibold cursor-pointer"
            >
              Скрыть
            </button>
          </div>
          {avAlerts.map((item, i) => (
            <FindingRow
              key={`alert-${item.path || i}`}
              item={item}
              verdict={avAiVerdicts[item.path || item.name]}
              aiLoading={avAiLoadingTarget === (item.path || item.name)}
              onAskAi={onAskAi}
              onQuarantine={onQuarantine}
              onAddExclusion={onAddExclusion}
            />
          ))}
        </div>
      )}

      {/* =====================================================================
          ПОДВКЛАДКА 1: СКАНЕР И ЖИВЫЕ ЩИТЫ
         ===================================================================== */}
      {subTab === 'scanner' && (
        <>
          <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3.5">
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <div className="flex flex-col gap-1.5 min-w-0">
                <div className="inline-flex items-center gap-2 text-[16px] font-bold">
                  <Shield className="w-5 h-5 text-[#007AFF] shrink-0" />
                  <span>Антивирус и живые щиты</span>
                  <GlassTooltip
                    title="Полная опенсорс-защита без подписок"
                    text="Замена отключённому Defender: YARA-X + встроенная база YARA-Forge (5000+ правил), PE-анализ, проверка внутри .zip, Щит Загрузок, Анти-клиппер, Фаервол, URLhaus и вердикт ИИ."
                  />
                </div>

                <div className="flex flex-wrap items-center gap-2 text-[12px] text-[var(--text-secondary)]">
                  <button
                    type="button"
                    disabled={updatingRules || isScanning}
                    onClick={onUpdateRules}
                    className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer disabled:opacity-50"
                    title="Обновить встроенную базу YARA-Forge Core с GitHub"
                  >
                    {updatingRules ? <Loader2 className="w-3 h-3 animate-spin" /> : <Download className="w-3 h-3" />}
                    {updatingRules
                      ? 'Обновление…'
                      : avStatus?.yaraForgeUpdated && avStatus.yaraForgeUpdated !== 'встроена'
                      ? `Обновить базу (${avStatus.yaraForgeUpdated})`
                      : 'Обновить базу (встроена)'}
                  </button>
                  <span>· Бесплатно и локально без подписок</span>
                </div>
              </div>

              <div className="flex items-center gap-2 flex-wrap">
                <button
                  type="button"
                  disabled={isScanning}
                  onClick={() => onScanSystem('quick')}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12.5px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
                >
                  {scanningMode === 'quick' ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Search className="w-3.5 h-3.5" />
                  )}
                  {scanningMode === 'quick' ? 'Проверка…' : 'Быстрая проверка ПК'}
                </button>

                <button
                  type="button"
                  disabled={isScanning}
                  onClick={() => onScanSystem('deep')}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12.5px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
                >
                  <RefreshCw className={`w-3.5 h-3.5 text-[#007AFF] ${scanningMode === 'deep' ? 'animate-spin' : ''}`} />
                  {scanningMode === 'deep' ? 'Глубокий скан…' : 'Глубокий скан (+Загрузки)'}
                </button>
              </div>
            </div>

            {isScanning && (
              <div className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[12px] font-medium">
                  <span className="inline-flex items-center gap-1.5 text-[var(--text-primary)]">
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-[#007AFF]" />
                    <span>{avProgress?.phase || 'Сканирование системы…'}</span>
                  </span>
                  <span className="tabular-nums text-[var(--text-secondary)] font-semibold">
                    {avProgress?.percent ?? 15}%
                  </span>
                </div>
                <div className="w-full h-1.5 rounded-full bg-[var(--glass-hover)] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#007AFF] transition-all duration-300"
                    style={{ width: `${Math.min(100, avProgress?.percent ?? 15)}%` }}
                  />
                </div>
              </div>
            )}

            {/* 3 компактных щита реального времени */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
              <ShieldCard
                icon={Cpu}
                iconColor="text-[#007AFF]"
                title="Сторож процессов"
                sublabel="Новые запуски из Temp/AppData и маскировка"
                tooltip="Раз в 8 секунд проверяет новые процессы из временных папок и подмену имён системных служб Windows."
                checked={Boolean(config?.antivirusGuard)}
                onChange={(v) => onUpdateConfig({ antivirusGuard: v })}
              />
              <ShieldCard
                icon={Download}
                iconColor="text-[#34C759]"
                title="Щит Загрузок"
                sublabel="Автоскан .exe / .bat / .zip до запуска"
                tooltip="Следит за папками «Загрузки» и «Рабочий стол». Как только скачался новый файл или архив — мгновенно проверяет его через YARA-X и MalwareBazaar."
                checked={Boolean(config?.avDownloadGuard)}
                onChange={(v) => onUpdateConfig({ avDownloadGuard: v })}
              />
              <ShieldCard
                icon={ClipboardCheck}
                iconColor="text-[#AF52DE]"
                title="Анти-клиппер"
                sublabel="Ловит подмену криптокошельков в буфере"
                tooltip="Отслеживает буфер обмена через лёгкий WinAPI. Если скрытый вирус мгновенно подменил скопированный BTC/ETH/TRC20/TON кошелёк — сразу бьёт тревогу."
                checked={Boolean(config?.avClipperGuard)}
                onChange={(v) => onUpdateConfig({ avClipperGuard: v })}
              />
            </div>
          </div>

          {/* 2 колонки: Drag&Drop проверка (.exe/.zip/папка) + Карантин */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3.5">
              <div className="flex flex-col gap-0.5">
                <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                  <FileCheck2 className="w-4 h-4 text-[#007AFF]" />
                  <span>Проверка файла, .zip или папки</span>
                  <GlassTooltip
                    title="Проверка до запуска (включая .zip)"
                    text="Перетащите .exe, .bat, .ps1, .zip архив (сканируем содержимое прямо в памяти без распаковки!) или целую папку."
                  />
                </div>
                <span className="text-[12px] text-[var(--text-secondary)]">
                  Сканирует подпись, YARA-X, энтропию, содержимое .zip и базу SHA-256
                </span>
              </div>

              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
                className={`rounded-2xl border-2 border-dashed px-4 py-6 flex flex-col items-center justify-center gap-2 text-center transition-all ${
                  dragActive
                    ? 'border-[#007AFF] bg-[#007AFF]/10 scale-[0.99]'
                    : 'border-[var(--glass-border-outer)] bg-[var(--glass-subtle)]'
                }`}
              >
                {scanningMode === 'path' ? (
                  <Loader2 className="w-6 h-6 text-[#007AFF] animate-spin" />
                ) : (
                  <Upload className={`w-6 h-6 ${dragActive ? 'text-[#007AFF]' : 'text-[var(--text-secondary)]'}`} />
                )}
                <span className="text-[12.5px] font-semibold">
                  {scanningMode === 'path'
                    ? 'Проверяем объект…'
                    : dragActive
                    ? 'Отпустите для сканирования'
                    : 'Перетащите .exe / .zip / скрипт / папку сюда'}
                </span>
                <span className="text-[11px] text-[var(--text-secondary)]">
                  Безопасный разбор .zip в памяти + YARA-Forge + вердикт ИИ
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={isScanning}
                  onClick={onPickFile}
                  className="px-3 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold inline-flex items-center justify-center gap-1.5 ios-spring cursor-pointer disabled:opacity-50"
                >
                  <FileCheck2 className="w-3.5 h-3.5 text-[#007AFF]" />
                  Выбрать файл / .zip
                </button>
                <button
                  type="button"
                  disabled={isScanning}
                  onClick={onPickFolder}
                  className="px-3 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold inline-flex items-center justify-center gap-1.5 ios-spring cursor-pointer disabled:opacity-50"
                >
                  <FolderOpen className="w-3.5 h-3.5 text-[#AF52DE]" />
                  Выбрать папку
                </button>
              </div>
            </div>

            {/* Карантин */}
            <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex flex-col gap-0.5">
                  <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                    <Lock className="w-4 h-4 text-[#AF52DE]" />
                    <span>Карантин и статус</span>
                    <GlassTooltip
                      title="Безопасный изолятор"
                      text="Опасные файлы переименовываются и убираются в защищённую папку, где не могут запуститься. Можно вернуть в 1 клик."
                    />
                  </div>
                  <span className="text-[12px] text-[var(--text-secondary)]">
                    Изолировано: {avQuarantine.length} · Угроз в отчёте: {threatsTotal}
                  </span>
                </div>
                {avScanResult?.timestamp && (
                  <span className="text-[11px] px-2.5 py-1 rounded-full bg-[var(--glass-subtle)] text-[var(--text-secondary)] tabular-nums">
                    Скан {avScanResult.timestamp} ({avScanResult.durationSec}с)
                  </span>
                )}
              </div>

              <div className="rounded-2xl bg-[var(--glass-subtle)] p-2 flex flex-col gap-1.5 min-h-[160px] max-h-[195px] overflow-y-auto soft-scroll">
                {avQuarantine.length === 0 ? (
                  <div className="flex-1 flex flex-col items-center justify-center gap-1.5 py-6 text-center text-[var(--text-secondary)]">
                    <CheckCircle2 className="w-5 h-5 text-[#34C759]" />
                    <span className="text-[12.5px] font-semibold">Карантин пуст</span>
                    <span className="text-[11px] opacity-80">Подозрительные файлы сюда ещё не отправлялись</span>
                  </div>
                ) : (
                  avQuarantine.map((item) => (
                    <div
                      key={item.id}
                      className="rounded-xl bg-[var(--glass-hover)]/40 px-3 py-2 flex items-center justify-between gap-2"
                    >
                      <div className="flex flex-col min-w-0">
                        <span className="text-[12.5px] font-semibold truncate">{item.name}</span>
                        <span className="text-[10.5px] text-[var(--text-secondary)] truncate" title={item.originalPath}>
                          {item.date} · {item.reason}
                        </span>
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => onRestore(item.id)}
                          title="Восстановить на прежнее место"
                          className="w-7 h-7 rounded-lg liquid-pill hover:bg-[var(--glass-hover)] flex items-center justify-center text-[#007AFF] cursor-pointer"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => onDeleteQuarantine(item.id)}
                          title="Удалить навсегда"
                          className="w-7 h-7 rounded-lg liquid-pill hover:bg-[#FF3B30]/15 flex items-center justify-center text-[#FF3B30] cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Результаты сканирования */}
          {avScanResult && (
            <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="inline-flex items-center gap-2 text-[15px] font-bold">
                  <ShieldCheck className="w-4 h-4 text-[#007AFF]" />
                  <span>
                    Результаты проверки ({avScanResult.scannedObjects ?? avScanResult.scannedFiles ?? 0} объектов)
                  </span>
                </div>
                <div className="flex items-center gap-2 text-[12px]">
                  <span className="px-2.5 py-0.5 rounded-full bg-[#FF3B30]/15 text-[#FF3B30] font-semibold">
                    Угроз: {avScanResult.threatsCount || 0}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full bg-[#FF9500]/15 text-[#c76a00] dark:text-[#fbbf24] font-semibold">
                    Подозрительных: {avScanResult.suspiciousCount || 0}
                  </span>
                </div>
              </div>

              {findings.length === 0 ? (
                <div className="rounded-2xl bg-[#34C759]/10 px-4 py-4 flex items-center gap-3 text-[13px]">
                  <CheckCircle2 className="w-5 h-5 text-[#34C759] shrink-0" />
                  <div>
                    <div className="font-semibold text-[#1e9e42] dark:text-[#4ade80]">Система чистая!</div>
                    <div className="text-[12px] text-[var(--text-secondary)]">
                      Признаков майнеров, стилеров, скрытых дропперов, LOLBins, IFEO-перехватов и подмены hosts не найдено.
                    </div>
                  </div>
                </div>
              ) : (
                <div className="flex flex-col gap-2.5">
                  {findings.map((item, idx) => (
                    <FindingRow
                      key={`${item.path || item.name}-${idx}`}
                      item={item}
                      verdict={avAiVerdicts[item.path || item.name]}
                      aiLoading={avAiLoadingTarget === (item.path || item.name)}
                      onAskAi={onAskAi}
                      onQuarantine={onQuarantine}
                      onAddExclusion={onAddExclusion}
                    />
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}

      {/* =====================================================================
          ПОДВКЛАДКА 2: МИНИ-ФАЕРВОЛ (БЛОКИРОВКА ВЫХОДА ПРОГРАММ В ИНТЕРНЕТ)
         ===================================================================== */}
      {subTab === 'firewall' && (
        <div className="flex flex-col gap-3.5">
          <div className="liquid-glass rounded-[28px] p-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-col gap-0.5 min-w-0">
              <div className="inline-flex items-center gap-2 text-[15.5px] font-bold">
                <ShieldBan className="w-4.5 h-4.5 text-[#FF3B30]" />
                <span>Мини-фаервол Windows</span>
                <GlassTooltip
                  title="Контроль выхода программ в сеть"
                  text="Создаёт штатные правила блокировки (вход + выход) в брандмауэре Windows. Удобно, чтобы отрезать телеметрию, крякнутый софт или подозрительные процессы от интернета в 1 клик."
                />
              </div>
              <span className="text-[12px] text-[var(--text-secondary)]">
                Активных в сети: {activeNetApps.length} · Заблокировано правил: {blockedRules.length}
              </span>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <button
                type="button"
                disabled={avFirewallLoading}
                onClick={onRefreshFirewall}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 text-[#007AFF] ${avFirewallLoading ? 'animate-spin' : ''}`} />
                Обновить
              </button>
              <button
                type="button"
                disabled={avFirewallLoading}
                onClick={onBlockFirewallPickExe}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-50"
              >
                <Plus className="w-3.5 h-3.5" />
                Заблокировать .exe вручную
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
            {/* Активные программы в сети */}
            <div className="lg:col-span-7 liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14.5px] font-bold">Программы с выходом в сеть сейчас</span>
                <span className="text-[11.5px] text-[var(--text-secondary)]">Неподписанные сверху</span>
              </div>

              {avFirewallLoading && activeNetApps.length === 0 ? (
                <div className="rounded-2xl bg-[var(--glass-subtle)] py-10 flex items-center justify-center gap-2 text-[12.5px] text-[var(--text-secondary)]">
                  <Loader2 className="w-4 h-4 animate-spin text-[#007AFF]" />
                  Сканируем активные подключения…
                </div>
              ) : activeNetApps.length === 0 ? (
                <div className="rounded-2xl bg-[var(--glass-subtle)] py-10 text-center text-[12.5px] text-[var(--text-secondary)]">
                  Активных сторонних подключений не найдено
                </div>
              ) : (
                <div className="flex flex-col gap-1.5 max-h-[390px] overflow-y-auto soft-scroll">
                  {activeNetApps.map((app) => (
                    <div
                      key={app.path}
                      className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex items-center justify-between gap-2.5"
                    >
                      <div className="min-w-0 flex flex-col gap-0.5">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-[13px] font-semibold truncate">{app.displayName}</span>
                          {app.signed ? (
                            <span className="px-1.5 py-0.2 rounded-full text-[10px] font-semibold bg-[#34C759]/12 text-[#1e9e42] dark:text-[#4ade80]">
                              Подписан
                            </span>
                          ) : (
                            <span className="px-1.5 py-0.2 rounded-full text-[10px] font-semibold bg-[#FF9500]/15 text-[#c76a00] dark:text-[#fbbf24]">
                              Без подписи
                            </span>
                          )}
                          {app.suspiciousPorts?.length > 0 && (
                            <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-[#FF3B30]/15 text-[#FF3B30]">
                              Порты {app.suspiciousPorts.join(', ')}
                            </span>
                          )}
                        </div>
                        <span className="text-[11px] text-[var(--text-secondary)] truncate" title={app.path}>
                          Сокетов: {app.sockets} · узлов: {app.remoteCount} · {app.ramMb} МБ
                          {app.sampleRemotes?.length ? ` · ${app.sampleRemotes[0]}` : ''}
                        </span>
                      </div>

                      {app.blocked && app.ruleName ? (
                        <button
                          type="button"
                          disabled={avFirewallLoading}
                          onClick={() => onUnblockFirewall?.(app.ruleName)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full bg-[#34C759]/14 hover:bg-[#34C759]/22 text-[#1e9e42] dark:text-[#4ade80] text-[11px] font-semibold ios-spring cursor-pointer shrink-0 disabled:opacity-50"
                        >
                          <Unlock className="w-3 h-3" />
                          Разблокировать
                        </button>
                      ) : !app.protected ? (
                        <button
                          type="button"
                          disabled={avFirewallLoading}
                          onClick={() => onBlockFirewall?.(app.path, app.displayName)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full bg-[#FF3B30]/14 hover:bg-[#FF3B30]/22 text-[#FF3B30] text-[11px] font-semibold ios-spring cursor-pointer shrink-0 disabled:opacity-50"
                        >
                          <ShieldBan className="w-3 h-3" />
                          Заблокировать
                        </button>
                      ) : (
                        <span className="text-[10.5px] text-[var(--text-tertiary)] shrink-0">Система</span>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Заблокированные в фаерволе */}
            <div className="lg:col-span-5 liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14.5px] font-bold">Заблокировано SystemHub</span>
                <span className="text-[11.5px] text-[var(--text-secondary)] tabular-nums">{blockedRules.length}</span>
              </div>

              {blockedRules.length === 0 ? (
                <div className="flex-1 rounded-2xl bg-[var(--glass-subtle)] px-4 py-10 flex flex-col items-center justify-center text-center gap-1.5 text-[var(--text-secondary)]">
                  <ShieldCheck className="w-5 h-5 text-[#34C759]" />
                  <span className="text-[12.5px] font-semibold">Список блокировок пуст</span>
                  <span className="text-[11px] opacity-80">
                    Заблокируйте любую программу слева или выберите .exe вручную — она потеряет доступ в сеть
                  </span>
                </div>
              ) : (
                <div className="flex flex-col gap-1.5 max-h-[390px] overflow-y-auto soft-scroll">
                  {blockedRules.map((rule) => (
                    <div
                      key={rule.ruleName}
                      className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0 flex flex-col gap-0.5">
                        <span className="text-[13px] font-semibold truncate">{rule.displayName}</span>
                        <span className="text-[10.5px] text-[var(--text-secondary)] truncate" title={rule.path}>
                          {rule.path || 'Правило брандмауэра'}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={avFirewallLoading}
                        onClick={() => onUnblockFirewall?.(rule.ruleName)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11px] font-semibold text-[#007AFF] ios-spring cursor-pointer shrink-0 disabled:opacity-50"
                      >
                        <Unlock className="w-3 h-3" />
                        Снять
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          ПОДВКЛАДКА 3: СКАНЕР ССЫЛОК (URLHAUS) + АУДИТ ПРОКСИ / HOSTS / БРАУЗЕРОВ
         ===================================================================== */}
      {subTab === 'url_audit' && (
        <div className="flex flex-col gap-3.5">
          {/* Сканер ссылок */}
          <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
            <div className="flex flex-col gap-0.5">
              <div className="inline-flex items-center gap-2 text-[15.5px] font-bold">
                <Link2 className="w-4.5 h-4.5 text-[#007AFF]" />
                <span>Проверка подозрительной ссылки</span>
                <GlassTooltip
                  title="Анти-фишинг + abuse.ch URLhaus"
                  text="Безопасно проверяет любую ссылку перед переходом: раскрывает сокращалки (HEAD), ищет подмену брендов (Steam, Discord, банки), опасные .exe-дропперы и сверяет с бесплатной базой URLhaus."
                />
              </div>
              <span className="text-[12px] text-[var(--text-secondary)]">
                Вставьте ссылку из чата, почты или ТГ — проверим на фишинг и вирусы без перехода по ней
              </span>
            </div>

            <form onSubmit={handleUrlSubmit} className="flex items-center gap-2">
              <input
                type="text"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="https://example.com или подозрительная ссылка…"
                className="flex-1 min-w-0 px-4 py-2.5 rounded-2xl bg-[var(--glass-subtle)] border border-[var(--glass-border-outer)] text-[13px] outline-none focus:border-[#007AFF] transition-colors"
              />
              <button
                type="submit"
                disabled={!urlInput.trim() || avUrlLoading}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-2xl bg-[var(--text-primary)] text-[var(--bg-base)] text-[12.5px] font-semibold ios-spring cursor-pointer disabled:opacity-50 shrink-0"
              >
                {avUrlLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
                {avUrlLoading ? 'Проверка…' : 'Проверить'}
              </button>
            </form>

            {avUrlResult && (
              <UrlResultCard
                res={avUrlResult}
                verdict={avAiVerdicts[avUrlResult.finalUrl || avUrlResult.url || avUrlResult.host]}
                aiLoading={avAiLoadingTarget === (avUrlResult.finalUrl || avUrlResult.url || avUrlResult.host)}
                onAskAi={onAskAi}
              />
            )}
          </div>

          {/* Аудит системного щита: Прокси, hosts, расширения браузеров */}
          <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3.5">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Globe className="w-4.5 h-4.5 text-[#AF52DE]" />
                <span className="text-[15.5px] font-bold">Аудит перехватов: Прокси, hosts и браузеры</span>
              </div>
              <button
                type="button"
                disabled={avAuditLoading}
                onClick={onRunSystemAudit}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 text-[#007AFF] ${avAuditLoading ? 'animate-spin' : ''}`} />
                Перепроверить
              </button>
            </div>

            {avAuditLoading && !avSystemAudit ? (
              <div className="rounded-2xl bg-[var(--glass-subtle)] py-8 flex items-center justify-center gap-2 text-[12.5px] text-[var(--text-secondary)]">
                <Loader2 className="w-4 h-4 animate-spin text-[#007AFF]" />
                Проверяем прокси, hosts и расширения браузеров…
              </div>
            ) : avSystemAudit ? (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {/* 1. Прокси Windows */}
                <div className="rounded-2xl bg-[var(--glass-subtle)] p-4 flex flex-col justify-between gap-2.5">
                  <div className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[13.5px] font-bold">Прокси / PAC Windows</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold ${levelMeta(avSystemAudit.proxy?.level).badge}`}>
                        {levelMeta(avSystemAudit.proxy?.level).label}
                      </span>
                    </div>
                    <p className="text-[12px] text-[var(--text-secondary)] leading-snug">
                      {avSystemAudit.proxy?.note}
                    </p>
                  </div>
                  {(avSystemAudit.proxy?.enabled || avSystemAudit.proxy?.pacUrl) && (
                    <button
                      type="button"
                      disabled={avAuditLoading}
                      onClick={onFixProxy}
                      className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer"
                    >
                      <Wrench className="w-3 h-3" />
                      Сбросить прокси в 1 клик
                    </button>
                  )}
                </div>

                {/* 2. Файл hosts */}
                <div className="rounded-2xl bg-[var(--glass-subtle)] p-4 flex flex-col justify-between gap-2.5">
                  <div className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[13.5px] font-bold">Файл hosts</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold ${levelMeta(avSystemAudit.hosts?.level).badge}`}>
                        {levelMeta(avSystemAudit.hosts?.level).label}
                      </span>
                    </div>
                    <p className="text-[12px] text-[var(--text-secondary)] leading-snug">
                      Пользовательских записей: <strong>{avSystemAudit.hosts?.customCount ?? 0}</strong> · блокировок защиты:{' '}
                      <strong>{avSystemAudit.hosts?.suspiciousCount ?? 0}</strong>
                    </p>
                    {(avSystemAudit.hosts?.entries || []).slice(0, 3).map((e, i) => (
                      <div key={i} className="text-[11px] font-mono truncate text-[var(--text-secondary)]">
                        {e.ip} → {e.domain}
                      </div>
                    ))}
                  </div>
                  {(avSystemAudit.hosts?.suspiciousCount ?? 0) > 0 && (
                    <button
                      type="button"
                      disabled={avAuditLoading}
                      onClick={onCleanHosts}
                      className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-full bg-[#FF3B30]/14 hover:bg-[#FF3B30]/22 text-[#FF3B30] text-[11.5px] font-semibold ios-spring cursor-pointer"
                    >
                      <Wrench className="w-3 h-3" />
                      Очистить блокировки
                    </button>
                  )}
                </div>

                {/* 3. Расширения браузеров */}
                <div className="rounded-2xl bg-[var(--glass-subtle)] p-4 flex flex-col justify-between gap-2">
                  <div className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[13.5px] font-bold">Расширения браузеров</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold ${levelMeta(avSystemAudit.browsers?.level).badge}`}>
                        {avSystemAudit.browsers?.risky?.length || 0} прав
                      </span>
                    </div>
                    <p className="text-[12px] text-[var(--text-secondary)] leading-snug">
                      Проверено: <strong>{avSystemAudit.browsers?.totalScanned ?? 0}</strong> (Chrome, Edge, Яндекс, Brave, Opera)
                    </p>
                  </div>
                  {(avSystemAudit.browsers?.risky || []).length === 0 ? (
                    <span className="text-[11.5px] text-[#1e9e42] dark:text-[#4ade80] font-medium">
                      Расширений с опасными правами не найдено
                    </span>
                  ) : (
                    <div className="flex flex-col gap-1 max-h-[115px] overflow-y-auto soft-scroll">
                      {avSystemAudit.browsers.risky.slice(0, 5).map((ext) => (
                        <div key={`${ext.browser}-${ext.id}`} className="text-[11px] leading-tight">
                          <span className="font-semibold">{ext.name}</span>{' '}
                          <span className="text-[var(--text-tertiary)]">({ext.browser})</span>
                          <div className="text-[10.5px] text-[var(--text-secondary)] truncate">{ext.reasons[0]}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* =====================================================================
          ПОДВКЛАДКА 4: БЕЛЫЙ СПИСОК (ИСКЛЮЧЕНИЯ) И ЖУРНАЛ БЕЗОПАСНОСТИ
         ===================================================================== */}
      {subTab === 'journal' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
          {/* Белый список */}
          <div className="lg:col-span-5 liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
            <div className="flex items-start justify-between gap-2">
              <div className="flex flex-col gap-0.5">
                <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                  <ListChecks className="w-4 h-4 text-[#34C759]" />
                  <span>Белый список</span>
                  <GlassTooltip
                    title="Исключения антивируса"
                    text="Доверенные файлы и папки (например, моды, кряки или свои скрипты), которые сканер и живые щиты будут пропускать без ложных тревог."
                  />
                </div>
                <span className="text-[12px] text-[var(--text-secondary)]">
                  Исключений: {avExclusions.length}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => onPickExclusion?.('file')}
                className="px-3 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold inline-flex items-center justify-center gap-1.5 ios-spring cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5 text-[#007AFF]" />
                Добавить файл
              </button>
              <button
                type="button"
                onClick={() => onPickExclusion?.('folder')}
                className="px-3 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold inline-flex items-center justify-center gap-1.5 ios-spring cursor-pointer"
              >
                <FolderOpen className="w-3.5 h-3.5 text-[#AF52DE]" />
                Добавить папку
              </button>
            </div>

            <div className="rounded-2xl bg-[var(--glass-subtle)] p-2 flex flex-col gap-1.5 min-h-[210px] max-h-[340px] overflow-y-auto soft-scroll">
              {avExclusions.length === 0 ? (
                <div className="flex-1 flex flex-col items-center justify-center text-center gap-1 py-8 text-[var(--text-secondary)]">
                  <ShieldCheck className="w-5 h-5 text-[#34C759]" />
                  <span className="text-[12.5px] font-semibold">Исключений пока нет</span>
                  <span className="text-[11px] opacity-80">Добавьте доверенный файл или папку выше</span>
                </div>
              ) : (
                avExclusions.map((ex) => (
                  <div
                    key={ex.path}
                    className="rounded-xl bg-[var(--glass-hover)]/45 px-3 py-2 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0 flex flex-col">
                      <span className="text-[12.5px] font-semibold truncate">
                        {ex.isDir ? '📁 ' : '📄 '}
                        {ex.name}
                      </span>
                      <span className="text-[10.5px] text-[var(--text-secondary)] truncate" title={ex.path}>
                        {ex.path}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => onRemoveExclusion?.(ex.path)}
                      title="Удалить из исключений"
                      className="w-7 h-7 rounded-lg liquid-pill hover:bg-[#FF3B30]/15 text-[var(--text-secondary)] hover:text-[#FF3B30] flex items-center justify-center cursor-pointer shrink-0"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Журнал безопасности */}
          <div className="lg:col-span-7 liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                <History className="w-4 h-4 text-[#007AFF]" />
                <span>Журнал проверок и срабатываний</span>
              </div>
              {avHistory.length > 0 && (
                <button
                  type="button"
                  onClick={onClearHistory}
                  className="px-2.5 py-1 rounded-full liquid-pill hover:bg-[#FF3B30]/15 hover:text-[#FF3B30] text-[11.5px] font-semibold ios-spring cursor-pointer"
                >
                  Очистить
                </button>
              )}
            </div>

            <div className="rounded-2xl bg-[var(--glass-subtle)] p-2 flex flex-col gap-1.5 min-h-[250px] max-h-[390px] overflow-y-auto soft-scroll">
              {avHistory.length === 0 ? (
                <div className="flex-1 flex flex-col items-center justify-center text-center gap-1 py-10 text-[var(--text-secondary)]">
                  <History className="w-5 h-5 opacity-70" />
                  <span className="text-[12.5px] font-semibold">Журнал пока пуст</span>
                  <span className="text-[11px] opacity-80">
                    Здесь сохраняются сканы, проверки ссылок, блокировки фаервола и срабатывания щитов
                  </span>
                </div>
              ) : (
                avHistory.map((ev) => {
                  const meta = levelMeta(ev.level);
                  return (
                    <div
                      key={ev.id}
                      className="rounded-xl bg-[var(--glass-hover)]/35 px-3 py-2 flex items-start justify-between gap-2.5"
                    >
                      <div className="min-w-0 flex flex-col gap-0.5">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className={`px-1.5 py-0.2 rounded-full text-[9.5px] font-bold ${meta.badge}`}>
                            {meta.label}
                          </span>
                          <span className="text-[12.5px] font-semibold truncate">{ev.title}</span>
                        </div>
                        {ev.detail && (
                          <span className="text-[11px] text-[var(--text-secondary)] truncate" title={ev.detail}>
                            {ev.detail}
                          </span>
                        )}
                      </div>
                      <span className="text-[10.5px] text-[var(--text-tertiary)] tabular-nums shrink-0 pt-0.5">
                        {ev.date}
                      </span>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function ShieldCard({ icon: Icon, iconColor, title, sublabel, tooltip, checked, onChange }) {
  return (
    <div className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-3 flex items-center justify-between gap-2.5">
      <div className="min-w-0 flex flex-col gap-0.5">
        <div className="inline-flex items-center gap-1.5">
          <Icon className={`w-3.5 h-3.5 shrink-0 ${iconColor}`} />
          <span className="text-[13px] font-semibold truncate">{title}</span>
          <GlassTooltip title={title} text={tooltip} compact />
        </div>
        <span className="text-[11px] text-[var(--text-secondary)] leading-tight">{sublabel}</span>
      </div>
      <input
        type="checkbox"
        role="switch"
        aria-label={title}
        checked={Boolean(checked)}
        onChange={(e) => onChange(e.target.checked)}
        className="cursor-pointer shrink-0"
        {...{ switch: '' }}
      />
    </div>
  );
}

function UrlResultCard({ res, verdict, aiLoading, onAskAi }) {
  const meta = levelMeta(res.level);
  const verdictMeta =
    verdict?.verdict === 'danger'
      ? { cls: 'bg-[#FF3B30]/12 border-[#FF3B30]/30 text-[#FF3B30]', label: 'ИИ: Опасная ссылка' }
      : verdict?.verdict === 'suspicious'
      ? { cls: 'bg-[#FF9500]/12 border-[#FF9500]/30 text-[#c76a00] dark:text-[#fbbf24]', label: 'ИИ: Будьте осторожны' }
      : { cls: 'bg-[#34C759]/12 border-[#34C759]/30 text-[#1e9e42] dark:text-[#4ade80]', label: 'ИИ: Выглядит безопасно' };

  return (
    <div className={`rounded-2xl bg-[var(--glass-subtle)] p-3.5 flex flex-col gap-2 ${meta.border}`}>
      <div className="flex items-start justify-between gap-2 flex-wrap">
        <div className="min-w-0 flex flex-col gap-0.5">
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold ${meta.badge}`}>
              {meta.label} · {res.riskScore}%
            </span>
            <span className="text-[13.5px] font-bold truncate">{res.host}</span>
            {res.resolvedIp && (
              <span className="text-[11px] font-mono text-[var(--text-secondary)]">IP: {res.resolvedIp}</span>
            )}
            {res.urlhausChecked && (
              <span className="text-[10.5px] px-2 py-0.5 rounded-full bg-[#007AFF]/12 text-[#007AFF] font-semibold">
                URLhaus ✓
              </span>
            )}
          </div>
          {res.finalUrl && res.finalUrl !== res.url && (
            <span className="text-[11px] text-[var(--text-secondary)] truncate">
              Итоговый редирект: {res.finalUrl}
            </span>
          )}
        </div>

        <button
          type="button"
          disabled={aiLoading}
          onClick={() => onAskAi?.({ ...res, path: res.finalUrl || res.url })}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer disabled:opacity-50 shrink-0"
        >
          {aiLoading ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
          {aiLoading ? 'Анализ…' : 'Вердикт ИИ'}
        </button>
      </div>

      <ul className="flex flex-col gap-0.5 text-[12px] text-[var(--text-primary)] pl-1">
        {(res.reasons || []).map((r, i) => (
          <li key={i} className="leading-snug">
            • {r}
          </li>
        ))}
      </ul>

      {verdict && (
        <div className={`rounded-xl border px-3 py-2.5 text-[12px] flex flex-col gap-1 ${verdictMeta.cls}`}>
          <div className="font-bold flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5" />
            <span>{verdictMeta.label}</span>
          </div>
          <p className="text-[var(--text-primary)] leading-snug">{verdict.explanation}</p>
          {verdict.recommendation && (
            <p className="text-[11.5px] text-[var(--text-secondary)] font-medium">
              Совет: {verdict.recommendation}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function FindingRow({ item, verdict, aiLoading, onAskAi, onQuarantine, onAddExclusion }) {
  const meta = levelMeta(item.level);
  const verdictMeta =
    verdict?.verdict === 'danger'
      ? { cls: 'bg-[#FF3B30]/12 border-[#FF3B30]/30 text-[#FF3B30]', label: 'ИИ: Опасный файл' }
      : verdict?.verdict === 'suspicious'
      ? { cls: 'bg-[#FF9500]/12 border-[#FF9500]/30 text-[#c76a00] dark:text-[#fbbf24]', label: 'ИИ: Требует внимания' }
      : { cls: 'bg-[#34C759]/12 border-[#34C759]/30 text-[#1e9e42] dark:text-[#4ade80]', label: 'ИИ: Выглядит безопасно' };

  return (
    <div className={`rounded-2xl bg-[var(--glass-subtle)] p-3.5 flex flex-col gap-2 ${meta.border}`}>
      <div className="flex items-start justify-between gap-2.5 flex-wrap">
        <div className="flex flex-col gap-0.5 min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold ${meta.badge}`}>
              {meta.label} · {item.riskScore ?? 0}%
            </span>
            <span className="text-[13.5px] font-bold truncate">{item.name}</span>
            {item.signed && (
              <span className="px-2 py-0.5 rounded-full text-[10.5px] font-medium bg-[#34C759]/12 text-[#1e9e42] dark:text-[#4ade80]">
                Подписан
              </span>
            )}
            {item.isRunning && (
              <span className="px-2 py-0.5 rounded-full text-[10.5px] font-medium bg-[#007AFF]/12 text-[#007AFF]">
                Запущен
              </span>
            )}
          </div>
          {item.path && (
            <span className="text-[11px] text-[var(--text-secondary)] truncate" title={item.path}>
              {item.path}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
          <button
            type="button"
            disabled={aiLoading}
            onClick={() => onAskAi(item)}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer disabled:opacity-50"
          >
            {aiLoading ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
            {aiLoading ? 'Анализ…' : 'Вердикт ИИ'}
          </button>

          {item.path && item.kind !== 'task' && item.kind !== 'registry' && item.kind !== 'hosts' && (
            <button
              type="button"
              onClick={() => onAddExclusion?.(item.path)}
              title="Добавить в белый список (больше не показывать)"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[var(--text-secondary)] ios-spring cursor-pointer"
            >
              <ListChecks className="w-3 h-3" />
              Доверять
            </button>
          )}

          {item.canQuarantine !== false && item.path && item.level !== 'safe' && (
            <button
              type="button"
              onClick={() => onQuarantine(item.path, (item.reasons || [])[0] || 'Угроза')}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full bg-[#FF3B30]/15 hover:bg-[#FF3B30]/25 text-[#FF3B30] text-[11.5px] font-semibold ios-spring cursor-pointer"
            >
              <Lock className="w-3 h-3" />
              В карантин
            </button>
          )}
        </div>
      </div>

      {item.reasons && item.reasons.length > 0 && (
        <ul className="flex flex-col gap-0.5 text-[12px] text-[var(--text-primary)] pl-1">
          {item.reasons.slice(0, 4).map((r, i) => (
            <li key={i} className="leading-snug">
              • {r}
            </li>
          ))}
        </ul>
      )}

      {verdict && (
        <div className={`rounded-xl border px-3 py-2.5 text-[12px] flex flex-col gap-1 ${verdictMeta.cls}`}>
          <div className="font-bold flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5" />
            <span>{verdictMeta.label}</span>
          </div>
          <p className="text-[var(--text-primary)] leading-snug">{verdict.explanation}</p>
          {verdict.recommendation && (
            <p className="text-[11.5px] text-[var(--text-secondary)] font-medium">
              Совет: {verdict.recommendation}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
