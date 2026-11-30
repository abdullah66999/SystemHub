import React from 'react';
import { Cpu, MemoryStick, HardDrive, Wifi, Zap, Trash2, ShieldCheck, Sparkles, Clock } from 'lucide-react';
import { MetricRing } from './MetricRing.jsx';
import { AppleSwitch } from './AppleSwitch.jsx';
import { LiquidSlider } from './LiquidSlider.jsx';
import { GlassTooltip } from './GlassTooltip.jsx';

function formatUptime(sec) {
  if (!sec) return '—';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  if (h >= 24) {
    const d = Math.floor(h / 24);
    return `${d} д ${h % 24} ч`;
  }
  return `${h} ч ${m} мин`;
}

export function OverviewPanel({ metrics, config, busyAction, onCleanRam, onCleanTemp, onGameBoost, onRestorePoint, onUpdateConfig }) {
  const m = metrics || {};
  const disks = m.disks || [];

  return (
    <div className="flex flex-col gap-4 pb-4 stagger-reveal">
      {/* 4 стеклянных кольца-метрики */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="liquid-glass rounded-[26px] p-4 flex items-center justify-between gap-3">
          <div className="flex flex-col gap-1 min-w-0">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-secondary)]">
              <Cpu className="w-3.5 h-3.5 text-[#007AFF]" />
              Процессор
            </span>
            <span className="text-[20px] font-bold tabular-nums">{m.cpuPercent ?? 0}%</span>
            <span className="text-[11.5px] text-[var(--text-secondary)] truncate">
              {m.cpuFreqGhz ? `${m.cpuFreqGhz} ГГц · ` : ''}{m.cpuCores || '—'} ядер
            </span>
          </div>
          <MetricRing percent={m.cpuPercent ?? 0} color="#007AFF" />
        </div>

        <div className="liquid-glass rounded-[26px] p-4 flex items-center justify-between gap-3">
          <div className="flex flex-col gap-1 min-w-0">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-secondary)]">
              <MemoryStick className="w-3.5 h-3.5 text-[#34C759]" />
              Оперативная память
            </span>
            <span className="text-[20px] font-bold tabular-nums">{m.ramUsedGb ?? 0} ГБ</span>
            <span className="text-[11.5px] text-[var(--text-secondary)] truncate">
              из {m.ramTotalGb ?? 0} ГБ · свободно {m.ramAvailGb ?? 0}
            </span>
          </div>
          <MetricRing
            percent={m.ramPercent ?? 0}
            color={(m.ramPercent ?? 0) > 85 ? '#FF3B30' : (m.ramPercent ?? 0) > 70 ? '#FF9500' : '#34C759'}
          />
        </div>

        <div className="liquid-glass rounded-[26px] p-4 flex items-center justify-between gap-3">
          <div className="flex flex-col gap-1 min-w-0">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-secondary)]">
              <HardDrive className="w-3.5 h-3.5 text-[#AF52DE]" />
              Диск {disks[0]?.mount || 'C:'}
            </span>
            <span className="text-[20px] font-bold tabular-nums">{disks[0]?.freeGb ?? '—'} ГБ</span>
            <span className="text-[11.5px] text-[var(--text-secondary)] truncate">
              свободно · Чт {m.diskReadMbs ?? 0} / Зп {m.diskWriteMbs ?? 0} МБ/с
            </span>
          </div>
          <MetricRing percent={disks[0]?.percent ?? 0} color="#AF52DE" />
        </div>

        <div className="liquid-glass rounded-[26px] p-4 flex flex-col justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-secondary)]">
            <Wifi className="w-3.5 h-3.5 text-[#007AFF]" />
            Сеть и система
          </span>
          <div className="flex items-baseline justify-between gap-2 text-[13px] font-semibold tabular-nums">
            <span className="text-[#34C759]">↓ {m.netDownMbps ?? 0} Мбит/с</span>
            <span className="text-[#007AFF]">↑ {m.netUpMbps ?? 0}</span>
          </div>
          <div className="flex items-center justify-between text-[11.5px] text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1">
              <Clock className="w-3 h-3" />
              {formatUptime(m.uptimeSec)}
            </span>
            <span>Процессов: {m.processCount ?? '—'}</span>
          </div>
        </div>
      </div>

      {/* Быстрые действия оптимизации */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-4">
          <div className="flex items-start justify-between gap-3">
            <div className="flex flex-col gap-1">
              <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                Очистка оперативной памяти
                <GlassTooltip
                  title="Безопасная очистка ОЗУ"
                  text="Сбрасывает неиспользуемые рабочие наборы программ и системный кэш без закрытия открытых приложений."
                />
              </div>
              <span className="text-[12.5px] text-[var(--text-secondary)]">
                Сейчас занято {m.ramUsedGb ?? 0} из {m.ramTotalGb ?? 0} ГБ ({m.ramPercent ?? 0}%)
              </span>
            </div>
            <button
              type="button"
              disabled={busyAction === 'clean_ram'}
              onClick={onCleanRam}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[13px] font-semibold ios-spring cursor-pointer shrink-0 disabled:opacity-60"
            >
              <Sparkles className="w-3.5 h-3.5" />
              {busyAction === 'clean_ram' ? 'Очистка...' : 'Очистить ОЗУ'}
            </button>
          </div>

          <div className="rounded-2xl bg-[var(--glass-subtle)] p-1.5 flex flex-col gap-1">
            <AppleSwitch
              checked={Boolean(config.autoCleanRam)}
              onChange={(v) => onUpdateConfig({ autoCleanRam: v })}
              label="Авто-очистка при нагрузке"
              sublabel="Срабатывает автоматически, если память заполнена"
            />
            {config.autoCleanRam && (
              <div className="px-3 py-2 flex items-center justify-between gap-3">
                <span className="text-[12.5px] text-[var(--text-secondary)]">Порог</span>
                <div className="flex items-center gap-3 flex-1 max-w-48">
                  <LiquidSlider
                    value={config.autoCleanThresholdPct ?? 80}
                    min={60}
                    max={95}
                    step={5}
                    label="Порог авто-очистки ОЗУ"
                    valueText={`${config.autoCleanThresholdPct ?? 80}%`}
                    onChange={(v) => onUpdateConfig({ autoCleanThresholdPct: v })}
                  />
                  <span className="text-[13px] font-semibold tabular-nums w-9 text-right">
                    {config.autoCleanThresholdPct ?? 80}%
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3.5">
          <div className="flex flex-col gap-1">
            <span className="text-[15px] font-bold">Быстрая оптимизация</span>
            <span className="text-[12.5px] text-[var(--text-secondary)]">
              Освобождение кэша, игровой режим перед запуском игр и резервная точка отката Windows
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <button
              type="button"
              onClick={onGameBoost}
              className="rounded-2xl bg-[#34C759]/15 hover:bg-[#34C759]/24 text-[#1e9e42] dark:text-[#4ade80] px-3.5 py-3 flex flex-col items-start gap-1 ios-spring cursor-pointer text-left"
            >
              <Zap className="w-4 h-4" />
              <span className="text-[13px] font-semibold">Игровой буст</span>
              <span className="text-[11px] opacity-80">ОЗУ + твики</span>
            </button>

            <button
              type="button"
              onClick={onCleanTemp}
              className="rounded-2xl liquid-pill hover:bg-[var(--glass-hover)] px-3.5 py-3 flex flex-col items-start gap-1 ios-spring cursor-pointer text-left"
            >
              <Trash2 className="w-4 h-4 text-[#007AFF]" />
              <span className="text-[13px] font-semibold">Очистить Temp</span>
              <span className="text-[11px] text-[var(--text-secondary)]">Мусор и кэш</span>
            </button>

            <button
              type="button"
              onClick={onRestorePoint}
              disabled={busyAction === 'restore_point'}
              className="rounded-2xl liquid-pill hover:bg-[var(--glass-hover)] px-3.5 py-3 flex flex-col items-start gap-1 ios-spring cursor-pointer text-left disabled:opacity-60"
            >
              <ShieldCheck className="w-4 h-4 text-[#AF52DE]" />
              <span className="text-[13px] font-semibold">Точка отката</span>
              <span className="text-[11px] text-[var(--text-secondary)]">
                {busyAction === 'restore_point' ? 'Создание…' : 'Бэкап системы'}
              </span>
            </button>
          </div>
        </div>
      </div>

      {/* Все разделы дисков */}
      {disks.length > 0 && (
        <div className="liquid-glass rounded-[26px] p-4 flex flex-col gap-3">
          <span className="text-[13.5px] font-semibold px-1">Накопители</span>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {disks.map((d) => (
              <div key={d.mount} className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-3 flex flex-col gap-2">
                <div className="flex items-center justify-between text-[13px] font-semibold">
                  <span>Диск {d.mount}</span>
                  <span className="tabular-nums text-[var(--text-secondary)]">
                    {d.usedGb} / {d.totalGb} ГБ
                  </span>
                </div>
                <div className="w-full h-2 rounded-full bg-[var(--glass-hover)] overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${d.percent}%`,
                      background: d.percent > 88 ? '#FF3B30' : '#007AFF',
                    }}
                  />
                </div>
                <span className="text-[11.5px] text-[var(--text-secondary)]">Свободно {d.freeGb} ГБ</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
