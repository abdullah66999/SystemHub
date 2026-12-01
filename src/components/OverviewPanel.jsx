import React from 'react';
import {
  Cpu,
  MemoryStick,
  HardDrive,
  Wifi,
  Zap,
  Trash2,
  ShieldCheck,
  ShieldAlert,
  Sparkles,
  Clock,
  Layers,
  Scale,
} from 'lucide-react';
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

export function OverviewPanel({
  metrics,
  gaming,
  config,
  baseline,
  isAdmin,
  busyAction,
  onCleanRam,
  onPurgeStandby,
  onCleanTemp,
  onGameBoost,
  onRestorePoint,
  onSaveBaseline,
  onUpdateConfig,
  onOpenAiDiag,
  onRelaunchAdmin,
}) {
  const m = metrics || {};
  const g = gaming || {};
  const disks = m.disks || [];

  const diffAvail = baseline && m.ramAvailGb !== undefined ? (m.ramAvailGb - baseline.ramAvailGb).toFixed(2) : null;
  const diffProcs = baseline && m.processCount !== undefined ? m.processCount - baseline.processCount : null;
  const diffStandby = baseline && m.standbyRamMb !== undefined ? m.standbyRamMb - baseline.standbyRamMb : null;

  return (
    <div className="flex flex-col gap-4 pb-4 stagger-reveal">
      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            <span>Глубокий сброс кэша памяти (Standby ISLC), точка отката и чистка системного Temp требуют прав администратора</span>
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

      {/* 4 стеклянных кольца-метрики */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="liquid-glass rounded-[26px] p-4 flex items-center justify-between gap-3">
          <div className="flex flex-col gap-1 min-w-0">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-secondary)]">
              <Cpu className="w-3.5 h-3.5 text-[#007AFF]" />
              <span>Процессор</span>
              <GlassTooltip title="Загрузка CPU" text="Общая нагрузка на все ядра процессора и его текущая рабочая частота." compact />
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
              <span>Оперативная память</span>
              <GlassTooltip title="Оперативная память (RAM)" text="Сколько памяти занято программами прямо сейчас. Кэш ожидания (Standby) Windows копит отдельно и иногда вызывает микрофризы в играх." compact />
            </span>
            <span className="text-[20px] font-bold tabular-nums">{m.ramUsedGb ?? 0} ГБ</span>
            <span className="text-[11.5px] text-[var(--text-secondary)] truncate">
              из {m.ramTotalGb ?? 0} ГБ · кэш {m.standbyRamMb ?? 0} МБ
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
              <span>Диск {disks[0]?.mount || 'C:'}</span>
              <GlassTooltip title="Системный диск" text="Свободное место и скорость чтения/записи диска в реальном времени." compact />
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
            <span>Сеть и система</span>
            <GlassTooltip title="Трафик и время работы" text="Текущая скорость скачивания/отдачи интернета и время работы Windows без перезагрузки." compact />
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

      {/* Очистка ОЗУ / Standby + Быстрая оптимизация */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-4">
          <div className="flex items-start justify-between gap-2.5 flex-wrap">
            <div className="flex flex-col gap-1 min-w-0">
              <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                <span>Очистка ОЗУ и Standby кэша</span>
                <GlassTooltip
                  title="Безопасная очистка памяти + ISLC"
                  text="«Очистить ОЗУ» сбрасывает неиспользуемую память программ без их закрытия. «Standby кэш» — прицельно сбрасывает системный кэш ожидания Windows (главная причина микрофризов в играх)."
                />
              </div>
              <span className="text-[12px] text-[var(--text-secondary)]">
                Занято {m.ramUsedGb ?? 0} из {m.ramTotalGb ?? 0} ГБ · кэш Standby: <strong>{m.standbyRamMb ?? 0} МБ</strong>
              </span>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                disabled={busyAction === 'purge_standby'}
                onClick={onPurgeStandby}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
                title="Сбросить только кэш Standby (как в ISLC)"
              >
                <Layers className={`w-3.5 h-3.5 text-[#AF52DE] ${busyAction === 'purge_standby' ? 'animate-spin' : ''}`} />
                {busyAction === 'purge_standby' ? 'Сброс…' : 'Standby'}
              </button>

              <button
                type="button"
                disabled={busyAction === 'clean_ram'}
                onClick={onCleanRam}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12.5px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
              >
                <Sparkles className={`w-3.5 h-3.5 ${busyAction === 'clean_ram' ? 'animate-spin' : ''}`} />
                {busyAction === 'clean_ram' ? 'Очистка…' : 'Очистить ОЗУ'}
              </button>
            </div>
          </div>

          <div className="rounded-2xl bg-[var(--glass-subtle)] p-1.5 flex flex-col gap-1">
            <AppleSwitch
              checked={Boolean(config.autoCleanRam)}
              onChange={(v) => onUpdateConfig({ autoCleanRam: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>Авто-очистка при нагрузке</span>
                  <GlassTooltip title="Умная очистка по порогу" text="Если заполненность RAM превысит выбранный процент, SystemHub сам мягко очистит память (не чаще раза в 2 минуты)." compact />
                </span>
              }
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
          <div className="flex items-center justify-between gap-2">
            <div className="flex flex-col gap-0.5">
              <div className="inline-flex items-center gap-1.5 text-[15px] font-bold">
                <span>Быстрая оптимизация</span>
                <GlassTooltip
                  title="Быстрые действия"
                  text="Комплексный игровой буст, быстрая чистка мусора Windows и создание безопасной точки восстановления системы."
                />
              </div>
              <span className="text-[12px] text-[var(--text-secondary)]">
                Ускорение перед матчем, чистка кэша и бэкап Windows
              </span>
            </div>

            <button
              type="button"
              onClick={onOpenAiDiag}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold text-[#007AFF] ios-spring cursor-pointer shrink-0"
            >
              <Sparkles className="w-3.5 h-3.5" />
              Спросить Gemini
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <button
              type="button"
              disabled={busyAction === 'game_boost'}
              onClick={onGameBoost}
              className="rounded-2xl bg-[#34C759]/15 hover:bg-[#34C759]/24 text-[#1e9e42] dark:text-[#4ade80] px-3.5 py-3 flex flex-col items-start gap-1 ios-spring cursor-pointer text-left disabled:opacity-60"
            >
              <div className="flex items-center justify-between w-full">
                <Zap className={`w-4 h-4 ${busyAction === 'game_boost' ? 'animate-pulse' : ''}`} />
                <GlassTooltip
                  title="Игровой буст в 1 клик"
                  text="Чистит ОЗУ + Temp, включает Игровой режим, отключает Game DVR, FSE, акселерацию мыши, усыпление USB и ставит максимальную производительность питания."
                  compact
                />
              </div>
              <span className="text-[13px] font-semibold">{busyAction === 'game_boost' ? 'Ускорение…' : 'Игровой буст'}</span>
              <span className="text-[11px] opacity-80">ОЗУ + питание + USB</span>
            </button>

            <button
              type="button"
              disabled={busyAction === 'clean_temp'}
              onClick={onCleanTemp}
              className="rounded-2xl liquid-pill hover:bg-[var(--glass-hover)] px-3.5 py-3 flex flex-col items-start gap-1 ios-spring cursor-pointer text-left disabled:opacity-60"
            >
              <div className="flex items-center justify-between w-full">
                <Trash2 className={`w-4 h-4 text-[#007AFF] ${busyAction === 'clean_temp' ? 'animate-spin' : ''}`} />
                <GlassTooltip
                  title="Быстрая чистка Temp"
                  text="Удаляет временные файлы из %TEMP% и Windows\\Temp. Подробный чистильщик Steam/Discord/GPU кэшей есть во вкладке «Диск и чистка»."
                  compact
                />
              </div>
              <span className="text-[13px] font-semibold">{busyAction === 'clean_temp' ? 'Чистка…' : 'Очистить Temp'}</span>
              <span className="text-[11px] text-[var(--text-secondary)]">Мусор и кэш</span>
            </button>

            <button
              type="button"
              onClick={onRestorePoint}
              disabled={busyAction === 'restore_point'}
              className="rounded-2xl liquid-pill hover:bg-[var(--glass-hover)] px-3.5 py-3 flex flex-col items-start gap-1 ios-spring cursor-pointer text-left disabled:opacity-60"
            >
              <div className="flex items-center justify-between w-full">
                <ShieldCheck className={`w-4 h-4 text-[#AF52DE] ${busyAction === 'restore_point' ? 'animate-pulse' : ''}`} />
                <GlassTooltip
                  title="Точка восстановления Windows"
                  text="Создаёт системный снимок (Checkpoint-Computer) перед настройкой Windows. Требует прав администратора; Windows разрешает не чаще 1 раза в сутки."
                  compact
                />
              </div>
              <span className="text-[13px] font-semibold">Точка отката</span>
              <span className="text-[11px] text-[var(--text-secondary)]">
                {busyAction === 'restore_point' ? 'Создание…' : isAdmin ? 'Бэкап системы' : 'Нужен Админ'}
              </span>
            </button>
          </div>
        </div>
      </div>

      {/* Сравнение Было / Стало */}
      <div className="liquid-glass rounded-[26px] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="inline-flex items-center gap-1.5 text-[14px] font-bold">
            <Scale className="w-4 h-4 text-[#007AFF]" />
            <span>Сравнение «Было / Стало»</span>
            <GlassTooltip
              title="Наглядный результат оптимизации"
              text="Нажмите «Зафиксировать Было» до чистки и твиков — затем примените оптимизации и посмотрите в цифрах, сколько памяти, процессов и миллисекунд отклика вы выиграли."
            />
          </div>
          {!baseline ? (
            <span className="text-[12px] text-[var(--text-secondary)]">
              Сделайте замер до начала оптимизаций, чтобы потом видеть реальный выигрыш в ОЗУ и процессах
            </span>
          ) : (
            <div className="flex flex-wrap items-center gap-3 text-[12px] tabular-nums">
              <span className="px-2.5 py-0.5 rounded-full bg-[var(--glass-subtle)]">
                Свободно ОЗУ: <strong>{baseline.ramAvailGb} → {m.ramAvailGb ?? '—'} ГБ</strong>
                {diffAvail !== null && (
                  <span className={`ml-1 font-bold ${Number(diffAvail) >= 0 ? 'text-[#34C759]' : 'text-[#FF9500]'}`}>
                    ({Number(diffAvail) >= 0 ? `+${diffAvail}` : diffAvail})
                  </span>
                )}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-[var(--glass-subtle)]">
                Кэш Standby: <strong>{baseline.standbyRamMb} → {m.standbyRamMb ?? '—'} МБ</strong>
                {diffStandby !== null && (
                  <span className={`ml-1 font-bold ${diffStandby <= 0 ? 'text-[#34C759]' : 'text-[#FF9500]'}`}>
                    ({diffStandby > 0 ? `+${diffStandby}` : diffStandby})
                  </span>
                )}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-[var(--glass-subtle)]">
                Процессы: <strong>{baseline.processCount} → {m.processCount ?? '—'}</strong>
                {diffProcs !== null && (
                  <span className={`ml-1 font-bold ${diffProcs <= 0 ? 'text-[#34C759]' : 'text-[#FF9500]'}`}>
                    ({diffProcs > 0 ? `+${diffProcs}` : diffProcs})
                  </span>
                )}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-[var(--glass-subtle)]">
                Таймер: <strong>{baseline.timerMs} → {g.currentMs ?? '—'} мс</strong>
              </span>
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={onSaveBaseline}
          className="px-3.5 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-semibold ios-spring cursor-pointer shrink-0"
        >
          {baseline ? 'Обновить точку «Было»' : 'Зафиксировать «Было»'}
        </button>
      </div>

      {/* Накопители */}
      {disks.length > 0 && (
        <div className="liquid-glass rounded-[26px] p-4 flex flex-col gap-3">
          <div className="inline-flex items-center gap-1.5 text-[13.5px] font-semibold px-1">
            <span>Накопители</span>
            <GlassTooltip title="Состояние дисков" text="Занятый и свободный объём на локальных разделах. Красным подсвечиваются диски, заполненные более чем на 88% (это тормозит SSD)." compact />
          </div>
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
