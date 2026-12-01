import React, { useEffect, useRef } from 'react';
import { X, Sun, Moon, Monitor } from 'lucide-react';
import { AppleSwitch } from './AppleSwitch.jsx';
import { GlassTooltip } from './GlassTooltip.jsx';

export function SettingsModal({
  open,
  onClose,
  themeMode,
  systemPrefersDark,
  onThemeChange,
  config,
  appSettings,
  onUpdateConfig,
  onSetAppSettings,
}) {
  const closeBtnRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    closeBtnRef.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const themes = [
    { id: 'system', label: `Система (${systemPrefersDark ? 'тёмная' : 'светлая'})`, icon: Monitor },
    { id: 'light', label: 'Светлая', icon: Sun },
    { id: 'dark', label: 'Тёмная', icon: Moon },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 modal-backdrop" onClick={onClose}>
      <div
        className="liquid-glass-strong rounded-[30px] w-full max-w-lg max-h-[90vh] overflow-y-auto soft-scroll p-6 flex flex-col gap-4 stagger-reveal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="text-[18px] font-bold tracking-tight">Настройки SystemHub</h2>
          <button
            ref={closeBtnRef}
            onClick={onClose}
            aria-label="Закрыть"
            className="w-8 h-8 rounded-full bg-[var(--glass-subtle)] hover:bg-[var(--glass-hover)] flex items-center justify-center ios-spring cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Тема оформления */}
        <div className="flex flex-col gap-2">
          <span className="inline-flex items-center gap-1.5 text-[12.5px] font-semibold text-[var(--text-secondary)] px-1">
            <span>Тема интерфейса</span>
            <GlassTooltip title="Оформление" text="По умолчанию подстраивается под светлую или тёмную тему Windows." compact />
          </span>
          <div className="grid grid-cols-3 gap-1.5 p-1 rounded-2xl bg-[var(--glass-subtle)]">
            {themes.map((t) => {
              const Icon = t.icon;
              const active = themeMode === t.id;
              return (
                <button
                  key={t.id}
                  onClick={() => onThemeChange(t.id)}
                  className={`flex flex-col items-center justify-center gap-1 py-2 px-2 rounded-xl text-[11.5px] font-medium ios-spring cursor-pointer ${
                    active ? 'liquid-glass-strong text-[var(--text-primary)]' : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span className="text-center leading-tight">{t.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Автозапуск и трей */}
        <div className="flex flex-col gap-1 rounded-2xl bg-[var(--glass-subtle)] p-1">
          <AppleSwitch
            checked={Boolean(appSettings?.autoLaunch)}
            onChange={(v) => onSetAppSettings({ autoLaunch: v })}
            label={
              <span className="inline-flex items-center gap-1.5">
                <span>Автозапуск с Windows</span>
                <GlassTooltip title="Запуск при входе" text="Добавляет SystemHub в автозапуск Windows, чтобы игровой авто-буст и автоочистка работали сразу после включения ПК." compact />
              </span>
            }
          />
          <AppleSwitch
            checked={Boolean(appSettings?.startMinimized)}
            onChange={(v) => onSetAppSettings({ startMinimized: v })}
            label={
              <span className="inline-flex items-center gap-1.5">
                <span>Запускать свернутым в трей</span>
                <GlassTooltip title="Тихий старт в трее" text="При запуске окно не выскакивает на экран, а сразу прячется на панель возле часов." compact />
              </span>
            }
          />
        </div>

        {/* Частота мониторинга */}
        <div className="px-4 py-2.5 rounded-2xl bg-[var(--glass-subtle)] flex items-center justify-between gap-3">
          <span className="inline-flex items-center gap-1.5 text-[13px] font-medium">
            <span>Частота мониторинга</span>
            <GlassTooltip title="Интервал обновления датчиков" text="1с — максимально живой отклик графиков, 2с — баланс, 5с — минимум нагрузки на CPU." compact />
          </span>
          <div className="flex items-center gap-1.5">
            {[1, 2, 5].map((sec) => (
              <button
                key={sec}
                onClick={() => onUpdateConfig({ pollIntervalSec: sec })}
                className={`px-3 py-1 rounded-lg text-[12px] font-medium ios-spring cursor-pointer ${
                  config.pollIntervalSec === sec
                    ? 'bg-[var(--text-primary)] text-[var(--bg-base)]'
                    : 'bg-[var(--glass-pill)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                {sec}с
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
