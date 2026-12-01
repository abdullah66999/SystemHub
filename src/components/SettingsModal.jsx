import React, { useEffect, useRef, useState } from 'react';
import { X, Sun, Moon, Monitor, Sparkles, Eye, EyeOff, CheckCircle2, AlertTriangle, RefreshCw } from 'lucide-react';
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
  aiTesting,
  aiTestResult,
  onUpdateConfig,
  onSetAppSettings,
  onTestAi,
}) {
  const closeBtnRef = useRef(null);
  const [showKey, setShowKey] = useState(false);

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

        {/* Google Gemini API (Google AI Studio) без VPN */}
        <div className="rounded-2xl bg-[var(--glass-subtle)] p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <div className="inline-flex items-center gap-1.5 text-[13.5px] font-bold">
              <Sparkles className="w-4 h-4 text-[#007AFF]" />
              <span>Google Gemini ИИ (Google AI Studio)</span>
              <GlassTooltip
                title="Работает без VPN на всём ПК"
                text="Ключ сохраняется локально в AppData и никогда не уходит в GitHub. Для работы из РФ без общего VPN укажите URL вашего проекта Vercel (репо abdullah66999/systemhub-gemini-relay) или локальный прокси-порт."
              />
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-[11.5px] font-medium text-[var(--text-secondary)] flex items-center gap-1">
              <span>API-ключ Gemini</span>
              <GlassTooltip title="Ключ Google AI Studio" text="Бесплатный ключ создаётся на aistudio.google.com/apikey. Хранится только на вашем компьютере." compact />
            </label>
            <div className="flex items-center gap-1.5">
              <input
                type={showKey ? 'text' : 'password'}
                value={config.geminiApiKey || ''}
                onChange={(e) => onUpdateConfig({ geminiApiKey: e.target.value })}
                placeholder="AIzaSy..."
                className="flex-1 px-3 py-1.5 rounded-xl liquid-pill bg-transparent text-[12.5px] outline-none"
              />
              <button
                type="button"
                onClick={() => setShowKey((v) => !v)}
                aria-label="Показать или скрыть ключ"
                className="w-8 h-8 rounded-xl liquid-pill hover:bg-[var(--glass-hover)] flex items-center justify-center cursor-pointer"
              >
                {showKey ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-[11.5px] font-medium text-[var(--text-secondary)] flex items-center gap-1">
              <span>Адрес Vercel-релея (Base URL, без VPN)</span>
              <GlassTooltip title="Ваш мостик на Vercel" text="Вставьте адрес вашего развернутого на Vercel проекта systemhub-gemini-relay (например https://systemhub-gemini-relay.vercel.app). Оставьте пустым для прямого доступа." compact />
            </label>
            <input
              type="text"
              value={config.geminiRelayUrl || ''}
              onChange={(e) => onUpdateConfig({ geminiRelayUrl: e.target.value })}
              placeholder="https://systemhub-gemini-relay-xxx.vercel.app"
              className="px-3 py-1.5 rounded-xl liquid-pill bg-transparent text-[12.5px] outline-none"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <div className="flex flex-col gap-1">
              <label className="text-[11.5px] font-medium text-[var(--text-secondary)] flex items-center gap-1">
                <span>Локальный прокси (опц.)</span>
                <GlassTooltip title="Только для ИИ-запросов" text="Если не используете Vercel-релей, можно указать локальный порт xray/v2ray (напр. http://127.0.0.1:10808) — игры при этом не затрагиваются." compact />
              </label>
              <input
                type="text"
                value={config.geminiProxyUrl || ''}
                onChange={(e) => onUpdateConfig({ geminiProxyUrl: e.target.value })}
                placeholder="http://127.0.0.1:10808"
                className="px-3 py-1.5 rounded-xl liquid-pill bg-transparent text-[12px] outline-none"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label className="text-[11.5px] font-medium text-[var(--text-secondary)]">Модель Gemini</label>
              <select
                value={config.geminiModel || 'gemini-3.1-flash-lite-preview'}
                onChange={(e) => onUpdateConfig({ geminiModel: e.target.value })}
                className="px-3 py-1.5 rounded-xl liquid-pill bg-transparent text-[12px] outline-none cursor-pointer"
              >
                <option value="gemini-3.1-flash-lite-preview" className="text-black bg-white">gemini-3.1-flash-lite-preview (самая быстрая)</option>
                <option value="gemini-3-flash-preview" className="text-black bg-white">gemini-3-flash-preview (подробная)</option>
                <option value="gemini-3.8-flash" className="text-black bg-white">gemini-3.8-flash</option>
                <option value="gemini-flash-latest" className="text-black bg-white">gemini-flash-latest</option>
              </select>
            </div>
          </div>

          <div className="flex items-center justify-between gap-2 pt-1 flex-wrap">
            <button
              type="button"
              disabled={aiTesting}
              onClick={() =>
                onTestAi({
                  apiKey: config.geminiApiKey || '',
                  relayUrl: config.geminiRelayUrl || '',
                  proxyUrl: config.geminiProxyUrl || '',
                  model: config.geminiModel || 'gemini-3.1-flash-lite-preview',
                })
              }
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#007AFF] text-white text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${aiTesting ? 'animate-spin' : ''}`} />
              {aiTesting ? 'Проверка…' : 'Проверить связь с Gemini'}
            </button>

            {aiTestResult && (
              <span
                className={`inline-flex items-center gap-1 text-[11.5px] font-semibold ${
                  aiTestResult.ok ? 'text-[#1e9e42] dark:text-[#4ade80]' : 'text-[#FF3B30]'
                }`}
              >
                {aiTestResult.ok ? (
                  <>
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                    Подключено!
                  </>
                ) : (
                  <>
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    <span className="max-w-[210px] truncate" title={aiTestResult.error}>
                      {aiTestResult.error}
                    </span>
                  </>
                )}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
