import React, { useEffect, useMemo } from 'react';
import { Gamepad2, Zap, Wifi, RefreshCw, Sparkles, Timer, ShieldAlert, Eye, X, Lock, Loader2, Maximize, Gauge, CheckCircle2, AlertTriangle, Copy, RotateCcw, Crosshair } from 'lucide-react';
import { AppleSwitch } from './AppleSwitch.jsx';
import { GlassTooltip } from './GlassTooltip.jsx';

export function GamingPanel({
  gaming,
  config,
  tweaks,
  thieves,
  isAdmin,
  pendingTweaks = {},
  pingResults,
  pinging,
  cleaningCache,
  cs2Status,
  cs2Busy,
  onUpdateConfig,
  onApplyTweak,
  onPingServers,
  onCleanCaches,
  onApplyBorderless,
  onRefreshCs2Status,
  onApplyCs2Preset,
  onRestoreCs2Backup,
  onCopyText,
  onKillProcess,
  onOpenAiDiag,
  onRelaunchAdmin,
}) {
  const g = gaming || {};
  const gamingTweaks = (tweaks || []).filter((t) => t.category === 'gaming' || t.id === 'disable_net_throttling');
  const thiefList = thieves || [];

  useEffect(() => {
    onRefreshCs2Status?.();
  }, []);

  // Живой радар главных тормозов FPS для CS2 (реактивно обновляется при переключении любого твика)
  const fpsRadar = useMemo(() => {
    const tmap = {};
    (tweaks || []).forEach((t) => { tmap[t.id] = t; });
    const checks = [
      { id: 'disable_vbs_hvci', title: 'Изоляция ядра (VBS / HVCI)', okText: 'Отключена (+5–15% CPU FPS)', badText: 'Активна — режет FPS в CS2', weight: 25 },
      { id: 'global_timer_win11', title: 'Глобальный таймер 0.5 мс (Win 11)', okText: 'CS2 видит таймер 0.5 мс', badText: 'Локальный — CS2 его не видит', weight: 20 },
      { id: 'disable_mpo', title: 'Windows MPO (MPO-GPU-FIX)', okText: 'Отключён (нет статтеров DWM)', badText: 'Активен — риск лагов Alt+Tab', weight: 15 },
      { id: 'disable_core_parking', title: 'Парковка ядер CPU', okText: 'Выключена (все ядра активны)', badText: 'Ядра могут усыпляться в катке', weight: 15 },
      { id: 'gpu_cs2_perf', title: 'GPU Max Perf + TDR фикс', okText: 'Профиль макс. частот активен', badText: 'Стандартный профиль питания', weight: 15 },
      { id: 'msi_mode_gpu_nic', title: 'MSI Mode для GPU и сети', okText: 'Включён (низкая задержка DPC)', badText: 'Не активен на контроллерах', weight: 10 },
    ].map((c) => {
      const tw = tmap[c.id];
      return { ...c, ok: Boolean(tw?.enabled), requiresAdmin: Boolean(tw?.requiresAdmin) };
    });
    let score = checks.reduce((acc, c) => acc + (c.ok ? c.weight : 0), 0);
    if (thiefList.length > 0) score = Math.max(0, score - Math.min(15, thiefList.length * 5));
    return { score, checks };
  }, [tweaks, thiefList.length]);

  return (
    <div className="flex flex-col gap-4 pb-4 stagger-reveal">
      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            <span>Системные твики (MMCSS, HAGS, троттлинг питания и ISLC авто-сброс Standby) требуют прав администратора</span>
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

      {/* Живой статус авто-буста + Пинг до серверов */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <Gamepad2 className="w-4.5 h-4.5 text-[#34C759]" />
              <span className="text-[15px] font-bold">Игровой Авто-Буст</span>
              <GlassTooltip
                title="Автоматизация при старте игры"
                text="SystemHub сам видит запуск CS2, Valorant, Dota 2, Apex, PUBG, Deadlock и других игр: включает таймер 0.5 мс, поднимает приоритет игры, чистит память и приглушает тяжёлый фон."
              />
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onOpenAiDiag}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer"
              >
                <Sparkles className="w-3 h-3" />
                Спросить у ИИ
              </button>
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
          </div>

          <div className="rounded-2xl bg-[var(--glass-subtle)] p-1.5 flex flex-col gap-0.5">
            <AppleSwitch
              checked={Boolean(config.gameAutoBoost)}
              onChange={(v) => onUpdateConfig({ gameAutoBoost: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>Авто-буст при запуске игры</span>
                  <GlassTooltip title="Главный переключатель" text="При входе в игру автоматически ставит процессу высокий приоритет CPU и включает таймер ядра 0.5 мс для стабильного фреймтайма." compact />
                </span>
              }
              sublabel="Приоритет процесса + точный таймер 0.5 мс"
            />
            <AppleSwitch
              checked={config.gameAutoCleanRam !== false}
              onChange={(v) => onUpdateConfig({ gameAutoCleanRam: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>Очищать ОЗУ при старте матча</span>
                  <GlassTooltip title="Чистка при запуске" text="Один раз освобождает ненужную память других программ сразу в момент старта игры." compact />
                </span>
              }
              sublabel="Мгновенно сбрасывает лишний кэш перед игрой"
            />
            <AppleSwitch
              checked={config.autoStandbyIslc !== false}
              onChange={(v) => onUpdateConfig({ autoStandbyIslc: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>ISLC: авто-сброс Standby кэша в игре</span>
                  <GlassTooltip title="Борьба со статтерами (как ISLC)" text="Во время матча следит за кэшированной памятью (Standby). Если свободной RAM мало, а кэш раздулся > 2.2 ГБ — тихо сбрасывает его (требует Режим Админа)." compact />
                </span>
              }
              sublabel="Убирает резкие просадки 1% Low FPS при забитом кэше"
            />
            <AppleSwitch
              checked={Boolean(config.gameFocusBg)}
              onChange={(v) => onUpdateConfig({ gameFocusBg: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>Game Focus: EcoQoS + усыпление фона</span>
                  <GlassTooltip title="Режим Pavise-Game для фона" text="Во время игры переводит браузеры, торренты и лаунчеры в Efficiency Mode (EcoQoS), ставит Memory Priority 1, переносит на E-ядра и ставит на паузу Windows Update (Discord не трогает), с полным откатом при выходе." compact />
                </span>
              }
              sublabel={
                g.bgThrottledCount > 0
                  ? `Усыплено процессов: ${g.bgThrottledCount}${g.pausedUpdatesCount ? ' · Update на паузе' : ''}`
                  : 'EcoQoS + Memory Priority 1 + пауза Windows Update на время катки'
              }
            />
            <AppleSwitch
              checked={config.gameAntiStutter !== false}
              onChange={(v) => onUpdateConfig({ gameAntiStutter: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>Anti-Stutter: CPU Sets (P-ядра) + High I/O</span>
                  <GlassTooltip title="Мягкое планирование CPU Sets (как в Pavise)" text="На гибридных Intel сажает игру на быстрые P-ядра, на остальных многоядерных ПК убирает с Core 0 и поднимает приоритет чтения с диска (безопасно для VAC/FACEIT)." compact />
                </span>
              }
              sublabel={
                g.affinityApplied
                  ? `Активно (${g.hybridCpu ? 'P-ядра через CPU Sets' : 'CPU Sets без Core 0'})`
                  : g.hybridCpu
                  ? 'Гибридный CPU: выделит быстрые P-ядра под CS2'
                  : 'Мягко отвязывает игру от прерываний Core 0 на любых ПК'
              }
            />
            <AppleSwitch
              checked={Boolean(config.gamingHudOverlay)}
              onChange={(v) => onUpdateConfig({ gamingHudOverlay: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>Мини-HUD виджет поверх экрана</span>
                  <GlassTooltip title="Оверлей в стиле LiteMonitor / MangoHud" text="Показывает компактную перетаскиваемую плашку CPU/GPU/°C/RAM поверх окон. В выключенном состоянии занимает 0 МБ ОЗУ." compact />
                </span>
              }
              sublabel="CPU%, GPU%, температуры °C и занятая ОЗУ поверх игр"
            />
            <AppleSwitch
              checked={config.thermalAlerts !== false}
              onChange={(v) => onUpdateConfig({ thermalAlerts: v })}
              label="Контроль перегрева (88°C+)"
              sublabel={
                (g.thermalPeakCpu || g.thermalPeakGpu)
                  ? `Пик сессии: CPU ${g.thermalPeakCpu ? Math.round(g.thermalPeakCpu) + '°C' : '—'} · GPU ${g.thermalPeakGpu ? Math.round(g.thermalPeakGpu) + '°C' : '—'}`
                  : 'Предупреждает о риске теплового троттлинга на любых ПК'
              }
            />
            <AppleSwitch
              checked={Boolean(config.manualTimer05ms)}
              onChange={(v) => onUpdateConfig({ manualTimer05ms: v })}
              label={
                <span className="inline-flex items-center gap-1.5">
                  <span>Держать таймер 0.5 мс постоянно</span>
                  <GlassTooltip title="Точный системный таймер" text="По умолчанию Windows тикает каждые 15.6 мс. 0.5 мс ускоряет реакцию планировщика и мыши." compact />
                </span>
              }
              sublabel={`Текущее разрешение Windows: ${g.currentMs ?? '—'} мс`}
            />
          </div>
        </div>

        {/* Тест пинга и джиттера до игровых серверов */}
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <Wifi className="w-4.5 h-4.5 text-[#007AFF]" />
              <span className="text-[15px] font-bold">Пинг до серверов</span>
              <GlassTooltip
                title="Проверка маршрута перед матчем"
                text="Показывает задержку (мс), стабильность (джиттер ±мс) и потерю пакетов до ключевых узлов Valve/СНГ и ваших серверов из вкладки «Пинг и сеть»."
              />
            </div>

            <div className="flex items-center gap-1.5 flex-wrap">
              <button
                type="button"
                onClick={onApplyBorderless}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer"
                title="Перевести запущенную игру в режим без рамки (убирает чёрный экран при Alt+Tab, как Magpie/Borderless Gaming)"
              >
                <Maximize className="w-3.5 h-3.5 text-[#007AFF]" />
                Borderless Alt+Tab
              </button>
              <button
                type="button"
                disabled={cleaningCache}
                onClick={onCleanCaches}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer disabled:opacity-60"
                title="Сбросить кэш DNS и DirectX шейдеров"
              >
                {cleaningCache ? (
                  <Loader2 className="w-3.5 h-3.5 text-[#AF52DE] animate-spin" />
                ) : (
                  <Sparkles className="w-3.5 h-3.5 text-[#AF52DE]" />
                )}
                {cleaningCache ? 'Очистка…' : 'DNS и шейдеры'}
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
            <div className="flex-1 rounded-2xl bg-[var(--glass-subtle)] px-5 py-8 flex flex-col items-center justify-center text-center gap-2">
              <Wifi className="w-6 h-6 text-[#007AFF] opacity-80" />
              <div className="text-[13px] font-semibold">Проверьте задержку перед матчем</div>
              <div className="text-[12px] text-[var(--text-secondary)] max-w-xs">
                Нажмите «Замер пинга», чтобы увидеть пинг, джиттер и потери до серверов CS2 (Стокгольм, Варшава, Франкфурт, Вена, Москва) и ваших IP.
              </div>
            </div>
          ) : (() => {
            const okList = pingResults.filter((r) => r.ok && r.avgMs !== null);
            const bestSrv = okList.length ? [...okList].sort((a, b) => a.avgMs - b.avgMs)[0] : null;
            const hasLoss = okList.some((r) => (r.lossPct || 0) > 0);
            return (
              <div className="flex-1 flex flex-col justify-between gap-2.5">
                {bestSrv && (
                  <div className="rounded-2xl bg-[#34C759]/12 px-3.5 py-2 flex items-center justify-between gap-2 text-[12px]">
                    <span className="text-[var(--text-secondary)] truncate">
                      Лучший узел: <strong className="text-[var(--text-primary)]">{bestSrv.name}</strong>
                    </span>
                    <span className="font-bold text-[#1e9e42] dark:text-[#4ade80] tabular-nums shrink-0">
                      {bestSrv.avgMs} мс · ±{bestSrv.jitterMs} мс
                    </span>
                  </div>
                )}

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
                      <div key={r.id || r.host} className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-[13px] font-semibold truncate">{r.name}</div>
                          <div className="text-[11px] text-[var(--text-secondary)] truncate tabular-nums">
                            {r.ok ? `±${r.jitterMs} мс · потери ${r.lossPct}%` : 'Таймаут ICMP'}
                          </div>
                        </div>
                        <span className={`text-[14px] font-bold tabular-nums shrink-0 ${badgeColor}`}>
                          {r.ok && ms !== null ? `${ms} мс` : '—'}
                        </span>
                      </div>
                    );
                  })}
                </div>

                <div className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2 flex items-center justify-between gap-2 text-[11.5px] text-[var(--text-secondary)]">
                  <span>Статус соединения: {hasLoss ? 'замечены потери пакетов' : 'потерь пакетов нет (0%)'}</span>
                  <span className="tabular-nums">Узлов: {pingResults.length}</span>
                </div>
              </div>
            );
          })()}
        </div>
      </div>

      {/* Радар тормозов FPS (CS2) + CS2 Pro Tuner */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Gauge className="w-4.5 h-4.5 text-[#34C759]" />
              <span className="text-[15px] font-bold">Радар тормозов FPS (CS2)</span>
              <GlassTooltip
                title="Оценка готовности ПК к CS2"
                text="Проверяет главные системные причины потерь FPS и 1% Low в Windows 11 (VBS/HVCI, таймер 0.5 мс, MPO, Core Parking, GPU, MSI Mode). Всё чинится в 1 клик с откатом."
              />
            </div>
            <span
              className={`px-2.5 py-1 rounded-full text-[12px] font-bold tabular-nums ${
                fpsRadar.score >= 80
                  ? 'bg-[#34C759]/18 text-[#1e9e42] dark:text-[#4ade80]'
                  : fpsRadar.score >= 45
                  ? 'bg-[#FF9500]/16 text-[#c76a00] dark:text-[#fbbf24]'
                  : 'bg-[#FF3B30]/15 text-[#FF3B30]'
              }`}
            >
              Готовность: {fpsRadar.score}%
            </span>
          </div>

          <div className="flex flex-col gap-1.5">
            {fpsRadar.checks.map((c) => {
              const needsLock = c.requiresAdmin && !isAdmin;
              const isBusy = Object.prototype.hasOwnProperty.call(pendingTweaks, c.id);
              return (
                <div
                  key={c.id}
                  className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2 flex items-center justify-between gap-2.5"
                >
                  <div className="min-w-0 flex items-center gap-2">
                    {c.ok ? (
                      <CheckCircle2 className="w-4 h-4 text-[#34C759] shrink-0" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 text-[#FF9500] shrink-0" />
                    )}
                    <div className="min-w-0">
                      <div className="text-[12.5px] font-semibold truncate">{c.title}</div>
                      <div className="text-[11px] text-[var(--text-secondary)] truncate">
                        {c.ok ? c.okText : c.badText}
                      </div>
                    </div>
                  </div>
                  {!c.ok && (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onApplyTweak(c.id, true, needsLock)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11px] font-semibold text-[#007AFF] ios-spring cursor-pointer shrink-0 disabled:opacity-50"
                    >
                      {needsLock && <Lock className="w-2.5 h-2.5 text-[#FF9500]" />}
                      {isBusy ? '…' : 'Исправить'}
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* CS2 Pro Tuner: автопоиск cs2_video.txt + параметры запуска */}
        <div className="liquid-glass rounded-[28px] p-5 flex flex-col justify-between gap-3">
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Crosshair className="w-4.5 h-4.5 text-[#007AFF]" />
                <span className="text-[15px] font-bold">CS2 Pro Tuner</span>
                <GlassTooltip
                  title="Тюнер конфига Source 2"
                  text="Сам находит cs2_video.txt в папке Steam и выставляет проверенный турнирный пресет (Reflex ON, VSync OFF, AO OFF, Boost Player Contrast ON, MSAA 2x) с автоматическим бэкапом."
                />
              </div>
              {cs2Status?.found && (
                <span className="px-2.5 py-1 rounded-full text-[11.5px] font-semibold bg-[var(--glass-subtle)] text-[var(--text-secondary)] tabular-nums">
                  {cs2Status.optimizedCount}/{cs2Status.totalCount} Pro-параметров
                </span>
              )}
            </div>

            {cs2Status?.found ? (
              <div className="rounded-2xl bg-[var(--glass-subtle)] p-3.5 flex flex-col gap-2.5">
                <div className="flex items-center justify-between gap-2 text-[12px]">
                  <span className="text-[var(--text-secondary)] truncate">Конфиг CS2 найден</span>
                  <span className={cs2Status.isOptimized ? 'font-semibold text-[#1e9e42] dark:text-[#4ade80]' : 'font-semibold text-[#FF9500]'}>
                    {cs2Status.isOptimized ? 'Оптимизирован' : 'Можно ускорить'}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1.5 text-[11px]">
                  <div className="rounded-xl bg-[var(--glass-pill)] px-2.5 py-1.5">
                    <div className="text-[var(--text-tertiary)]">Reflex</div>
                    <div className="font-semibold">
                      {cs2Status.current?.reflex === '2' ? 'Boost' : cs2Status.current?.reflex === '1' ? 'Вкл' : cs2Status.current?.reflex === '0' ? 'Выкл' : 'Авто'}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[var(--glass-pill)] px-2.5 py-1.5">
                    <div className="text-[var(--text-tertiary)]">VSync</div>
                    <div className="font-semibold">
                      {cs2Status.current?.vsync === '0' ? 'Выкл' : cs2Status.current?.vsync === '?' ? 'Авто' : 'Вкл'}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[var(--glass-pill)] px-2.5 py-1.5">
                    <div className="text-[var(--text-tertiary)]">Затенение AO</div>
                    <div className="font-semibold">
                      {cs2Status.current?.ao === '0' ? 'Выкл' : cs2Status.current?.ao === '?' ? 'Авто' : 'Вкл'}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2 pt-0.5 flex-wrap">
                  <button
                    type="button"
                    disabled={cs2Busy}
                    onClick={onApplyCs2Preset}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
                  >
                    {cs2Busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5" />}
                    Применить Pro FPS пресет
                  </button>
                  {cs2Status.hasBackup && (
                    <button
                      type="button"
                      disabled={cs2Busy}
                      onClick={onRestoreCs2Backup}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer disabled:opacity-60"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      Откатить
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div className="rounded-2xl bg-[var(--glass-subtle)] p-4 text-[12px] text-[var(--text-secondary)]">
                Файл <code className="font-mono text-[11px]">cs2_video.txt</code> не найден. Если CS2 установлена, запустите её один раз через Steam и нажмите обновить.
              </div>
            )}
          </div>

          {/* Чистые параметры запуска Steam без устаревшего мусора CS:GO */}
          <div className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex flex-col gap-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11.5px] font-semibold text-[var(--text-secondary)]">
                Параметры запуска Steam (Source 2)
              </span>
              <button
                type="button"
                onClick={() =>
                  onCopyText?.(
                    cs2Status?.launchOptions || '+fps_max 0 +engine_low_latency_sleep_after_client_tick true',
                    'Параметры запуска CS2 скопированы — вставьте в свойства CS2 в Steam'
                  )
                }
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11px] font-semibold text-[#007AFF] ios-spring cursor-pointer"
              >
                <Copy className="w-3 h-3" />
                Копировать
              </button>
            </div>
            <code className="text-[11px] font-mono text-[var(--text-primary)] bg-[var(--glass-pill)] px-2.5 py-1.5 rounded-xl break-all">
              {cs2Status?.launchOptions || '+fps_max 0 +engine_low_latency_sleep_after_client_tick true'}
            </code>
          </div>
        </div>
      </div>

      {/* Детектор «воров FPS» и оверлеев */}
      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Eye className="w-4.5 h-4.5 text-[#FF9500]" />
            <span className="text-[15px] font-bold">Детектор «воров FPS» и оверлеев</span>
            <GlassTooltip
              title="Что может воровать плавность прямо сейчас"
              text="Ищет запущенные оверлеи, браузеры, лаунчеры и торренты, которые отбирают ресурсы CPU/GPU или забивают сеть во время игры."
            />
          </div>
          <span className="text-[12px] text-[var(--text-secondary)]">
            Найдено: {thiefList.length}
          </span>
        </div>

        {thiefList.length === 0 ? (
          <div className="rounded-2xl bg-[#34C759]/10 px-4 py-3 text-[12.5px] text-[#1e9e42] dark:text-[#4ade80]">
            Чисто: лишних оверлеев, торрентов и тяжёлых браузеров в фоне не обнаружено.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {thiefList.map((th) => (
              <div key={th.name} className="rounded-2xl bg-[var(--glass-subtle)] px-3.5 py-2.5 flex items-center justify-between gap-2.5">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[13px] font-semibold truncate">{th.title}</span>
                    <span className="text-[11px] text-[var(--text-tertiary)] tabular-nums">
                      ({th.ramMb} МБ)
                    </span>
                  </div>
                  <div className="text-[11px] text-[var(--text-secondary)] truncate">{th.reason}</div>
                </div>
                <button
                  type="button"
                  onClick={() => onKillProcess(th.name)}
                  title={`Выгрузить ${th.name}`}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full liquid-pill hover:bg-[#FF3B30]/15 hover:text-[#FF3B30] text-[11px] font-semibold ios-spring cursor-pointer shrink-0"
                >
                  <X className="w-3 h-3" />
                  Закрыть
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Быстрый список игровых твиков */}
      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Zap className="w-4.5 h-4.5 text-[#007AFF]" />
            <span className="text-[15px] font-bold">Оптимизация для FPS-игр, USB и звука</span>
            <GlassTooltip
              title="Игровые твики с откатом"
              text="Все настройки сохраняют исходное состояние в бэкап и откатываются в 1 клик. Пункты с замочком подскажут, если для них нужен Режим Админа."
            />
          </div>
          <span className="text-[11.5px] text-[var(--text-secondary)] flex items-center gap-1">
            <Timer className="w-3.5 h-3.5" />
            Таймер: {g.currentMs ?? '—'} мс
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {gamingTweaks.map((t) => {
            const needsAdminLock = t.requiresAdmin && !isAdmin;
            const isBusy = Object.prototype.hasOwnProperty.call(pendingTweaks, t.id);
            const displayChecked = isBusy ? Boolean(pendingTweaks[t.id]) : Boolean(t.enabled);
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
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span
                      className={`text-[10.5px] font-semibold ${
                        t.risk === 'safe' ? 'text-[#1e9e42] dark:text-[#4ade80]' : 'text-[#c76a00] dark:text-[#fbbf24]'
                      }`}
                    >
                      {t.risk === 'safe' ? 'Безопасно' : 'Умеренно'}
                    </span>
                    {needsAdminLock && (
                      <span className="inline-flex items-center gap-0.5 text-[10.5px] text-[#FF9500]">
                        <Lock className="w-2.5 h-2.5" /> Нужен Админ
                      </span>
                    )}
                    {isBusy && (
                      <span className="text-[10.5px] text-[#007AFF] font-medium">Применение…</span>
                    )}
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
    </div>
  );
}
