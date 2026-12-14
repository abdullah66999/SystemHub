import React, { useEffect, useRef, useState } from 'react';
import { X, Sun, Moon, Monitor, Sparkles, CheckCircle2, AlertTriangle } from 'lucide-react';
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
  aiTestResult,
  aiTesting,
  onTestAi,
  onUpdateConfig,
  onSetAppSettings,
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
        {/* ИИ-помощник (Локальный из коробки + Gemini / OpenAI / Ollama) */}
        <div className="px-4 py-3 rounded-2xl bg-[var(--glass-subtle)] flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold">
              <Sparkles className="w-3.5 h-3.5 text-[#007AFF]" />
              <span>ИИ-диагностика</span>
              <GlassTooltip
                title="Режим работы ИИ"
                text="Локальный ИИ работает всегда без ключа и без интернета. Для свободного чата можно указать ключ Gemini, Groq/OpenRouter (OpenAI API) или локальную Ollama."
                compact
              />
            </span>
            <button
              type="button"
              disabled={aiTesting}
              onClick={() => onTestAi?.({
                provider: config.aiProvider || 'auto',
                apiKey: config.geminiApiKey || '',
                relayUrl: config.geminiRelayUrl || '',
                proxyUrl: config.geminiProxyUrl || '',
                baseUrl: config.aiBaseUrl || '',
                model: config.geminiModel || '',
              })}
              className="px-2.5 py-1 rounded-lg liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold text-[#007AFF] ios-spring cursor-pointer disabled:opacity-50"
            >
              {aiTesting ? 'Проверка…' : 'Проверить ИИ'}
            </button>
          </div>

          <div className="grid grid-cols-4 gap-1 p-1 rounded-xl bg-[var(--glass-pill)]">
            {[
              { id: 'auto', label: 'Авто' },
              { id: 'gemini', label: 'Gemini' },
              { id: 'openai', label: 'Groq / OpenAI' },
              { id: 'ollama', label: 'Ollama' },
            ].map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => onUpdateConfig({ aiProvider: p.id })}
                className={`py-1 px-1.5 rounded-lg text-[11px] font-medium ios-spring cursor-pointer ${
                  (config.aiProvider || 'auto') === p.id
                    ? 'bg-[var(--text-primary)] text-[var(--bg-base)]'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>

          {(config.aiProvider || 'auto') !== 'ollama' && (
            <div className="flex items-center gap-1.5">
              <input
                type={showKey ? 'text' : 'password'}
                value={config.geminiApiKey || ''}
                onChange={(e) => onUpdateConfig({ geminiApiKey: e.target.value })}
                placeholder="API-ключ (опционально — без ключа работает Локальный ИИ)"
                className="flex-1 min-w-0 px-3 py-1.5 rounded-xl bg-[var(--glass-pill)] border border-[var(--glass-border-outer)] text-[12px] outline-none placeholder:text-[var(--text-tertiary)]"
              />
              <button
                type="button"
                onClick={() => setShowKey((v) => !v)}
                className="px-2.5 py-1.5 rounded-xl bg-[var(--glass-pill)] text-[11px] font-medium text-[var(--text-secondary)] cursor-pointer shrink-0"
              >
                {showKey ? 'Скрыть' : 'Показ'}
              </button>
            </div>
          )}

          {(config.aiProvider === 'openai' || config.aiProvider === 'ollama') ? (
            <div className="grid grid-cols-2 gap-1.5">
              <input
                type="text"
                value={config.aiBaseUrl || ''}
                onChange={(e) => onUpdateConfig({ aiBaseUrl: e.target.value })}
                placeholder={config.aiProvider === 'ollama' ? 'http://127.0.0.1:11434/v1' : 'https://api.groq.com/openai/v1'}
                className="px-2.5 py-1.5 rounded-xl bg-[var(--glass-pill)] border border-[var(--glass-border-outer)] text-[11.5px] outline-none placeholder:text-[var(--text-tertiary)]"
              />
              <input
                type="text"
                value={config.geminiModel || ''}
                onChange={(e) => onUpdateConfig({ geminiModel: e.target.value })}
                placeholder={config.aiProvider === 'ollama' ? 'llama3.1' : 'llama-3.3-70b-versatile'}
                className="px-2.5 py-1.5 rounded-xl bg-[var(--glass-pill)] border border-[var(--glass-border-outer)] text-[11.5px] outline-none placeholder:text-[var(--text-tertiary)]"
              />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-1.5">
              <input
                type="text"
                value={config.geminiRelayUrl || ''}
                onChange={(e) => onUpdateConfig({ geminiRelayUrl: e.target.value })}
                placeholder="Vercel-релей (https://...)"
                className="px-2.5 py-1.5 rounded-xl bg-[var(--glass-pill)] border border-[var(--glass-border-outer)] text-[11.5px] outline-none placeholder:text-[var(--text-tertiary)]"
              />
              <input
                type="text"
                value={config.geminiProxyUrl || ''}
                onChange={(e) => onUpdateConfig({ geminiProxyUrl: e.target.value })}
                placeholder="Прокси (http://127.0.0.1:2080)"
                className="px-2.5 py-1.5 rounded-xl bg-[var(--glass-pill)] border border-[var(--glass-border-outer)] text-[11.5px] outline-none placeholder:text-[var(--text-tertiary)]"
              />
            </div>
          )}

          {aiTestResult && (
            <div className={`text-[11.5px] flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl ${
              aiTestResult.ok ? 'bg-[#34C759]/14 text-[#1e9e42] dark:text-[#4ade80]' : 'bg-[#FF3B30]/12 text-[#FF3B30]'
            }`}>
              {aiTestResult.ok ? <CheckCircle2 className="w-3.5 h-3.5 shrink-0" /> : <AlertTriangle className="w-3.5 h-3.5 shrink-0" />}
              <span className="truncate">
                {aiTestResult.ok ? (aiTestResult.reply || `Подключено (${aiTestResult.model})`) : aiTestResult.error}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
