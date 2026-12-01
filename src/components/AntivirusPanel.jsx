import React, { useState } from 'react';
import {
  Shield,
  ShieldCheck,
  ShieldAlert,
  Search,
  Upload,
  FolderOpen,
  FileCheck2,
  Sparkles,
  Trash2,
  RotateCcw,
  Lock,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  Loader2,
  Download,
} from 'lucide-react';
import { AppleSwitch } from './AppleSwitch.jsx';
import { GlassTooltip } from './GlassTooltip.jsx';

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
  onUpdateConfig,
  onDismissAlerts,
  onRelaunchAdmin,
}) {
  const [dragActive, setDragActive] = useState(false);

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

  const isScanning = Boolean(scanningMode);
  const findings = avScanResult?.findings || [];
  const rulesCount = avStatus?.yaraRulesCount || 5084;
  const threatsTotal = (avScanResult?.threatsCount || 0) + avAlerts.length;

  return (
    <div className="flex flex-col gap-4 pb-4 stagger-reveal">
      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            <span>Обычная проверка работает и так, но для изоляции системных процессов в карантин лучше включить Режим Админа</span>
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

      {/* Главная панель сканирования и Фоновый сторож */}
      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3.5">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div className="flex flex-col gap-1.5 min-w-0">
            <div className="inline-flex items-center gap-2 text-[16px] font-bold">
              <Shield className="w-5 h-5 text-[#007AFF] shrink-0" />
              <span>Антивирус и ИИ-защита</span>
              <GlassTooltip
                title="Опенсорс-движок без подписок"
                text="Работает автономно без Windows Defender: YARA-X + открытая база YARA-Forge (5000+ правил), PE-анализатор энтропии/WinAPI, аудит реестра (IFEO/Winlogon/Run), проверка LOLBins, C2-соединений, hosts и разбор угроз ИИ."
              />
            </div>

            <div className="flex flex-wrap items-center gap-2 text-[12px] text-[var(--text-secondary)]">
              <span className="px-2.5 py-0.5 rounded-full bg-[#34C759]/12 text-[#1e9e42] dark:text-[#4ade80] font-semibold tabular-nums">
                YARA-X · {rulesCount} правил
              </span>
              <button
                type="button"
                disabled={updatingRules || isScanning}
                onClick={onUpdateRules}
                className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer disabled:opacity-50"
                title="Обновить встроенную базу YARA-Forge Core с GitHub при наличии интернета"
              >
                {updatingRules ? <Loader2 className="w-3 h-3 animate-spin" /> : <Download className="w-3 h-3" />}
                {updatingRules
                  ? 'Обновление…'
                  : avStatus?.yaraForgeUpdated && avStatus.yaraForgeUpdated !== 'встроена'
                  ? `Обновить базу (${avStatus.yaraForgeUpdated})`
                  : 'Обновить базу (встроена)'}
              </button>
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
              {scanningMode === 'deep' ? 'Глубокий скан…' : 'Глубокий скан (+Temp и Загрузки)'}
            </button>
          </div>
        </div>

        {/* Живой индикатор прогресса во время сканирования */}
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

        <div className="rounded-2xl bg-[var(--glass-subtle)] p-1.5">
          <AppleSwitch
            checked={Boolean(config?.antivirusGuard)}
            onChange={(v) => onUpdateConfig({ antivirusGuard: v })}
            label={
              <span className="inline-flex items-center gap-1.5">
                <span>Фоновый сторож процессов</span>
                <GlassTooltip
                  title="Защита без просадки FPS"
                  text="Раз в 8 секунд проверяет новые запуски программ из Temp, AppData и Загрузки, а также маскировку под системные процессы Windows."
                  compact
                />
              </span>
            }
            sublabel="Страхует вместо отключённого Defender: ловит тихие запуски и маскировку"
          />
        </div>
      </div>

      {/* Сетка 2 колонки: Drag&Drop проверка файла/папки И Карантин */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3.5">
          <div className="flex flex-col gap-0.5">
            <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
              <FileCheck2 className="w-4 h-4 text-[#007AFF]" />
              <span>Проверка файла или папки</span>
              <GlassTooltip
                title="Перетащи перед запуском"
                text="Закиньте сюда любой скачанный .exe, .bat, .ps1, .vbs или целую папку. Проверим подпись, YARA-X/Forge сигнатуры, энтропию, хэш SHA-256 и покажем вердикт ИИ."
              />
            </div>
            <span className="text-[12px] text-[var(--text-secondary)]">
              Перетащите скачанный файл или выберите папку вручную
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
                : 'Перетащите .exe / .bat / .ps1 / папку сюда'}
            </span>
            <span className="text-[11px] text-[var(--text-secondary)]">
              Проверка YARA + подписи + бесплатная сверка SHA-256 + анализ ИИ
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
              Выбрать файл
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

        {/* Правая карточка: Карантин и сводка */}
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex flex-col gap-0.5">
              <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                <Lock className="w-4 h-4 text-[#AF52DE]" />
                <span>Карантин и статус</span>
                <GlassTooltip
                  title="Безопасный изолятор"
                  text="Опасные файлы переименовываются и убираются в защищённую папку, где не могут запуститься. Если файл оказался нужным — его можно вернуть в 1 клик."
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

          <div className="rounded-2xl bg-[var(--glass-subtle)] p-2 flex flex-col gap-1.5 min-h-[156px] max-h-[195px] overflow-y-auto soft-scroll">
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

      {/* Срочные предупреждения от Фонового сторожа */}
      {avAlerts.length > 0 && (
        <div className="liquid-glass rounded-[26px] p-4 border border-[#FF3B30]/35 flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2 text-[14px] font-bold text-[#FF3B30]">
              <AlertTriangle className="w-4 h-4" />
              Сработал фоновый сторож ({avAlerts.length})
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
            />
          ))}
        </div>
      )}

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
                />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function FindingRow({ item, verdict, aiLoading, onAskAi, onQuarantine }) {
  const meta = levelMeta(item.level);
  const verdictMeta = verdict ? levelMeta(verdict.verdict === 'malware' ? 'danger' : verdict.verdict) : null;

  return (
    <div className={`rounded-2xl bg-[var(--glass-subtle)] p-3.5 flex flex-col gap-2.5 ${meta.border}`}>
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div className="flex flex-col gap-1 min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${meta.badge}`}>
              {meta.label} · {item.riskScore ?? 0}/100
            </span>
            <span className="text-[13.5px] font-bold truncate">{item.name}</span>
            {item.signed ? (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-[#34C759]/12 text-[#1e9e42] dark:text-[#4ade80]">
                Подпись: {item.signer || 'OK'}
              </span>
            ) : (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-[var(--glass-hover)] text-[var(--text-secondary)]">
                Без подписи
              </span>
            )}
          </div>
          <span className="text-[11.5px] text-[var(--text-secondary)] truncate" title={item.path}>
            {item.path}
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            disabled={aiLoading}
            onClick={() => onAskAi(item)}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer disabled:opacity-50"
          >
            {aiLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            {aiLoading ? 'Думаю…' : 'Вердикт ИИ'}
          </button>

          {item.canQuarantine !== false && item.path && (
            <button
              type="button"
              onClick={() => onQuarantine(item.path, item.reasons?.[0] || item.name)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-[#FF3B30]/15 hover:bg-[#FF3B30]/25 text-[#FF3B30] text-[11.5px] font-semibold ios-spring cursor-pointer"
            >
              <Lock className="w-3.5 h-3.5" />
              В карантин
            </button>
          )}
        </div>
      </div>

      {item.reasons?.length > 0 && (
        <ul className="text-[12px] text-[var(--text-secondary)] flex flex-col gap-0.5 pl-1">
          {item.reasons.map((r, i) => (
            <li key={i}>• {r}</li>
          ))}
        </ul>
      )}

      {verdict && (
        <div className="rounded-xl bg-[var(--glass-hover)]/45 p-3 flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <Sparkles className="w-3.5 h-3.5 text-[#007AFF] shrink-0" />
            <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold ${verdictMeta?.badge}`}>
              ИИ: {verdict.headline}
            </span>
          </div>
          <p className="text-[12px] text-[var(--text-primary)] leading-relaxed">{verdict.explanation}</p>
        </div>
      )}
    </div>
  );
}
