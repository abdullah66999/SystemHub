import React, { useEffect, useState } from 'react';
import { Activity, Cpu, Thermometer, MemoryStick } from 'lucide-react';

/**
 * Компактный плавающий Мини-HUD поверх экрана / игр (в духе LiteMonitor / MangoHud).
 * Перетаскивается мышкой за любую область (-webkit-app-region: drag).
 */
export function HudOverlayView() {
  const [payload, setPayload] = useState(null);

  useEffect(() => {
    const api = window.systemHub;
    if (!api) return;
    const u1 = api.onHudUpdate?.((data) => setPayload(data));
    const u2 = api.onMetrics?.((data) => setPayload(data));
    api.requestAll?.();
    return () => {
      u1?.();
      u2?.();
    };
  }, []);

  const m = payload?.metrics || {};
  const g = payload?.gaming || {};
  const cpuPct = m.cpuPercent ?? '—';
  const cpuTemp = m.cpuTempC ?? null;
  const gpuPct = m.gpu?.loadPct ?? null;
  const gpuTemp = m.gpu?.tempC ?? null;
  const ramUsed = m.ramUsedGb ?? '—';
  const hotCpu = cpuTemp != null && cpuTemp >= 88;
  const hotGpu = gpuTemp != null && gpuTemp >= 84;

  return (
    <div
      className="w-full h-full flex items-center justify-center p-1"
      style={{ WebkitAppRegion: 'drag' }}
    >
      <div className="w-full h-full rounded-full bg-[#0f131d]/88 backdrop-blur-xl border border-white/15 px-3.5 flex items-center justify-between gap-2.5 text-[11.5px] font-semibold text-white shadow-lg">
        <div className="flex items-center gap-1.5 shrink-0">
          <span className={`w-2 h-2 rounded-full ${g.activeGame ? 'bg-[#34C759]' : 'bg-[#007AFF]'}`} />
          <Cpu className="w-3.5 h-3.5 text-[#38BDF8]" />
          <span className="tabular-nums">{cpuPct}%</span>
          {cpuTemp != null && (
            <span className={`tabular-nums ${hotCpu ? 'text-[#FF453A]' : 'text-white/75'}`}>
              {Math.round(cpuTemp)}°C
            </span>
          )}
        </div>

        {(gpuPct != null || gpuTemp != null) && (
          <div className="flex items-center gap-1 shrink-0 border-l border-white/12 pl-2">
            <Activity className="w-3.5 h-3.5 text-[#34C759]" />
            {gpuPct != null && <span className="tabular-nums">{Math.round(gpuPct)}%</span>}
            {gpuTemp != null && (
              <span className={`tabular-nums ${hotGpu ? 'text-[#FF453A]' : 'text-white/75'}`}>
                {Math.round(gpuTemp)}°C
              </span>
            )}
          </div>
        )}

        <div className="flex items-center gap-1 shrink-0 border-l border-white/12 pl-2">
          <MemoryStick className="w-3.5 h-3.5 text-[#AF52DE]" />
          <span className="tabular-nums">{ramUsed} ГБ</span>
        </div>

        {hotCpu || hotGpu ? (
          <Thermometer className="w-3.5 h-3.5 text-[#FF453A] shrink-0 animate-pulse" />
        ) : null}
      </div>
    </div>
  );
}
