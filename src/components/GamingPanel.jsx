import React, { useState } from 'react';
import { Gamepad2, Zap, Wifi, RefreshCw, Sparkles, Timer, ShieldAlert } from 'lucide-react';
import { AppleSwitch } from './AppleSwitch.jsx';
import { GlassTooltip } from './GlassTooltip.jsx';

export function GamingPanel({
  gaming,
  config,
  tweaks,
  isAdmin,
  pingResults,
  pinging,
  onUpdateConfig,
  onApplyTweak,
  onPingServers,
  onCleanCaches,
  onRelaunchAdmin,
}) {
  const [cleaningCache, setCleaningCache] = useState(false);

  const g = gaming || {};
  const gamingTweaks = (tweaks || []).filter((t) => t.category === 'gaming' || t.id === 'disable_net_throttling');

  const handleFlush = () => {
    setCleaningCache(true);
    onCleanCaches();
    setTimeout(() => setCleaningCache(false), 1200);
  };

  return (
    <div className="flex flex-col gap-4 pb-4 stagger-reveal">
      {/* Живой статус авто-буста + Таймер 0.5 мс */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Gamepad2 className="w-4.5 h-4.5 text-[#34C759]" />
              <span className="text-[15px] font-bold">Игровой Авто-Буст</span>
              <GlassTooltip
                title="Авто-оптимизация при запуске игры"
                text="Автоматически распознаёт CS2, Valorant, Apex, Dota 2, PUBG, Fortnite и другие игры: включает таймер ядра 0.5 мс, поднимает приоритет процесса и освобождает ОЗУ."
              />
            </div>
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px] font-semibold ${
                g.activeGame
                  ? 'bg-[#34C759]/18 text-[#1e9e42] dark:text-[#4ade80]'
                  : 'bg-[var(--glass-subtle)] text-[var(--text-secondary)]'
              }`}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${g.activeGame ? 'bg-[#34C759]' : 'bg-current'}`} />
              {g.activeGame ? `Игра: ${g.activeGame}` : 'Ожидание игры'}
            </span>
          </div>

          <div className="rounded-2xl bg-[var(--glass-subtle)] p-1.5 flex flex-col gap-0.5">
            <AppleSwitch
              checked={Boolean(config.gameAutoBoost)}
              onChange={(v) => onUpdateConfig({ gameAutoBoost: v })}
              label="Авто-буст при запуске игры"
              sublabel="Приоритет процесса + точный таймер 0.5 мс"
            />
            <AppleSwitch
              checked={config.gameAutoCleanRam !== false}
              onChange={(v) => onUpdateConfig({ gameAutoCleanRam: v })}
              label="Очищать ОЗУ при старте матча"
              sublabel="Мгновенно сбрасывает лишний кэш перед игрой"
            />
            <AppleSwitch
              checked={Boolean(config.manualTimer05ms)}
              onChange={(v) => onUpdateConfig({ manualTimer05ms: v })}
              label="Держать таймер 0.5 мс постоянно"
              sublabel={`Текущее разрешение Windows: ${g.currentMs ?? '—'} мс`}
            />
          </div>
        </div>

        {/* Тест пинга и джиттера до игровых серверов */}
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Wifi className="w-4.5 h-4.5 text-[#007AFF]" />
              <span className="text-[15px] font-bold">Пинг до серверов</span>
              <GlassTooltip
                title="Проверка маршрута перед матчем"
                text="Показывает задержку (мс), стабильность (джиттер ±мс) и потерю пакетов до ключевых узлов Европы и СНГ."
              />
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleFlush}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer"
                title="Сбросить кэш DNS и DirectX шейдеров"
              >
                <Sparkles className={`w-3.5 h-3.5 text-[#AF52DE] ${cleaningCache ? 'animate-spin' : ''}`} />
                DNS и кэш
              </button>
              <button
                type="button"
                disabled={pinging}
                onClick={onPingServers}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12.5px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${pinging ? 'animate-spin' : ''}`} />
                {pinging ? 'Замер…' : 'Замер пинга'}
              </button>
            </div>
          </div>

          {pingResults.length === 0 ? (
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-8 text-center text-[12.5px] text-[var(--text-secondary)]">
              Нажмите «Замер пинга», чтобы проверить задержку и потери пакетов до игровых регионов
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {pingResults.map((r) => {
                const ms = r.avgMs;
                const badgeColor =
                  !r.ok || ms === null
                    ? 'text-[#FF3B30]'
                    : ms <= 55
                    ? 'text-[#1e9e42] dark:text-[#4ade80]'
                    : ms <= 105
                    ? 'text-[#FF9500]'
                    : 'text-[#FF3B30]';
                return (
                  <div key={r.id} className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-[13px] font-semibold truncate">{r.name}</div>
                      <div className="text-[11px] text-[var(--text-secondary)]">
                        {r.ok ? `±${r.jitterMs} мс джиттер · потери ${r.lossPct}%` : 'Таймаут ICMP'}
                      </div>
                    </div>
                    <span className={`text-[14px] font-bold tabular-nums shrink-0 ${badgeColor}`}>
                      {r.ok && ms !== null ? `${ms} мс` : '—'}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Быстрый список игровых твиков */}
      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            Сетевые и системные твики (MMCSS, HAGS, питание) требуют прав администратора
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

      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Zap className="w-4.5 h-4.5 text-[#007AFF]" />
            <span className="text-[15px] font-bold">Оптимизация для FPS-игр и звука</span>
          </div>
          <span className="text-[11.5px] text-[var(--text-secondary)] flex items-center gap-1">
            <Timer className="w-3.5 h-3.5" />
            Таймер: {g.currentMs ?? '—'} мс
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {gamingTweaks.map((t) => {
            const locked = t.requiresAdmin && !isAdmin;
            return (
              <div
                key={t.id}
                className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-3 flex items-center justify-between gap-3"
              >
                <div className="min-w-0 flex flex-col gap-0.5">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[13.5px] font-semibold truncate">{t.title}</span>
                    <GlassTooltip title={t.title} text={t.tip} />
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`text-[10.5px] font-semibold ${
                        t.risk === 'safe' ? 'text-[#1e9e42] dark:text-[#4ade80]' : 'text-[#c76a00] dark:text-[#fbbf24]'
                      }`}
                    >
                      {t.risk === 'safe' ? 'Безопасно' : 'Умеренно'}
                    </span>
                    {t.requiresAdmin && !isAdmin && (
                      <span className="text-[10.5px] text-[var(--text-tertiary)]">· Нужен Админ</span>
                    )}
                  </div>
                </div>
                <input
                  type="checkbox"
                  role="switch"
                  aria-label={t.title}
                  checked={Boolean(t.enabled)}
                  disabled={locked}
                  onChange={(e) => onApplyTweak(t.id, e.target.checked)}
                  className={locked ? 'opacity-45 cursor-not-allowed' : 'cursor-pointer'}
                  {...{ switch: '' }}
                />
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
