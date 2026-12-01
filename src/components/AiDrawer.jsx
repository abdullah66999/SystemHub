import React, { useState } from 'react';
import { X, Sparkles, Send, Settings, CheckCircle2, AlertTriangle, Zap } from 'lucide-react';
import { GlassTooltip } from './GlassTooltip.jsx';

export function AiDrawer({
  open,
  onClose,
  config,
  aiLoading,
  aiMessages,
  aiExplain,
  onDiagnose,
  onSendChat,
  onRunAction,
  onOpenSettings,
}) {
  const [input, setInput] = useState('');

  if (!open) return null;

  const hasSetup = Boolean(config?.geminiApiKey || config?.geminiRelayUrl);

  const handleSubmit = (e) => {
    e.preventDefault();
    const q = input.trim();
    if (!q || aiLoading) return;
    setInput('');
    onSendChat(q);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end modal-backdrop" onClick={onClose}>
      <aside
        className="w-full max-w-md h-full liquid-glass-strong p-5 flex flex-col gap-4 shadow-2xl stagger-reveal"
        onClick={(e) => e.stopPropagation()}
        aria-label="ИИ-помощник Google Gemini"
      >
        <div className="flex items-center justify-between gap-2 pb-2 border-b border-[var(--glass-border-outer)]">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-full bg-[#007AFF]/16 text-[#007AFF] flex items-center justify-center">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-1.5 text-[15px] font-bold leading-tight">
                <span>Gemini ИИ-Диагност</span>
                <GlassTooltip
                  title="Умный помощник SystemHub"
                  text="Читает обезличенные цифры вашего ПК (CPU, RAM, пинг, трассировку, твики, процессы), объясняет причину лагов и предлагает готовые кнопки для фикса."
                  compact
                />
              </div>
              <div className="text-[11px] text-[var(--text-secondary)]">
                Модель: {config?.geminiModel || 'gemini-3.1-flash-lite-preview'}
                {config?.geminiRelayUrl ? ' · через Vercel-релей' : ''}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenSettings();
              }}
              title="Настроить API-ключ и релей"
              className="w-8 h-8 rounded-full liquid-pill hover:bg-[var(--glass-hover)] flex items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] ios-spring cursor-pointer"
            >
              <Settings className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Закрыть ИИ-панель"
              className="w-8 h-8 rounded-full hover:bg-[var(--glass-subtle)] flex items-center justify-center text-[var(--text-secondary)] ios-spring cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {!hasSetup && (
          <div className="rounded-2xl bg-[#FF9500]/12 px-4 py-3 text-[12.5px] flex flex-col gap-2">
            <div className="font-semibold text-[#c76a00] dark:text-[#fbbf24]">
              Нужно подключить Google Gemini API
            </div>
            <div className="text-[var(--text-secondary)] leading-relaxed">
              Вставьте свой API-ключ из Google AI Studio и (для работы без VPN) адрес вашего Vercel-релея в настройках.
            </div>
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenSettings();
              }}
              className="self-start px-3.5 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer"
            >
              Настроить сейчас
            </button>
          </div>
        )}

        {/* Быстрые кнопки 1-кликовой диагностики */}
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: 'general', label: 'Полный диагноз ПК' },
            { id: 'fps', label: 'Почему лагает FPS?' },
            { id: 'network', label: 'Почему скачет пинг?' },
          ].map((btn) => (
            <button
              key={btn.id}
              type="button"
              disabled={aiLoading}
              onClick={() => onDiagnose(btn.id)}
              className="px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[11.5px] font-semibold ios-spring cursor-pointer disabled:opacity-50"
            >
              {btn.label}
            </button>
          ))}
        </div>

        {/* Область сообщений и объяснения процессов */}
        <div className="flex-1 min-h-0 overflow-y-auto soft-scroll flex flex-col gap-3 pr-1">
          {aiExplain && (
            <div className="rounded-2xl bg-[var(--glass-subtle)] p-3.5 flex flex-col gap-1.5 text-[12.5px]">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">Разбор: {aiExplain.name}</span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10.5px] font-semibold ${
                    aiExplain.safety === 'safe_to_close'
                      ? 'bg-[#34C759]/16 text-[#1e9e42] dark:text-[#4ade80]'
                      : aiExplain.safety === 'caution'
                      ? 'bg-[#FF9500]/16 text-[#c76a00] dark:text-[#fbbf24]'
                      : 'bg-[#007AFF]/14 text-[#007AFF]'
                  }`}
                >
                  {aiExplain.safety === 'safe_to_close'
                    ? 'Можно отключить'
                    : aiExplain.safety === 'caution'
                    ? 'С осторожностью'
                    : 'Лучше оставить'}
                </span>
              </div>
              <div className="text-[11.5px] text-[var(--text-secondary)] font-medium">{aiExplain.role}</div>
              <div className="leading-relaxed text-[var(--text-primary)]">{aiExplain.explanation}</div>
            </div>
          )}

          {aiMessages.length === 0 && !aiExplain && (
            <div className="rounded-2xl bg-[var(--glass-subtle)] p-4 text-[12.5px] text-[var(--text-secondary)] leading-relaxed">
              Нажмите любую кнопку выше или опишите проблему своими словами. Gemini посмотрит текущие метрики ПК, процессы, трассировку и подскажет, что конкретно исправить.
            </div>
          )}

          {aiMessages.map((msg, idx) => (
            <div
              key={idx}
              className={`rounded-2xl p-3.5 text-[12.5px] flex flex-col gap-2 ${
                msg.role === 'user'
                  ? 'bg-[#007AFF]/14 self-end max-w-[90%]'
                  : msg.error
                  ? 'bg-[#FF3B30]/12 text-[#FF3B30]'
                  : 'bg-[var(--glass-subtle)]'
              }`}
            >
              {msg.role === 'user' && <div className="font-medium">{msg.text}</div>}
              {msg.error && (
                <div className="flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{msg.error}</span>
                </div>
              )}
              {msg.data && (
                <>
                  <div className="font-bold text-[13.5px]">{msg.data.headline}</div>
                  <div className="leading-relaxed text-[var(--text-primary)]">{msg.data.summary}</div>
                  {msg.data.causes?.length > 0 && (
                    <ul className="list-disc pl-4 flex flex-col gap-1 text-[12px] text-[var(--text-secondary)]">
                      {msg.data.causes.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  )}
                  {msg.data.actions?.length > 0 && (
                    <div className="flex flex-col gap-1.5 pt-1 border-t border-[var(--glass-border-outer)]">
                      <span className="text-[11px] font-semibold text-[var(--text-secondary)]">
                        Рекомендуемые действия (по вашему клику):
                      </span>
                      {msg.data.actions.map((act, i) => (
                        <button
                          key={i}
                          type="button"
                          onClick={() => onRunAction(act)}
                          className="w-full px-3 py-2 rounded-xl liquid-pill hover:bg-[var(--glass-hover)] text-left flex items-center justify-between gap-2 ios-spring cursor-pointer"
                        >
                          <div className="min-w-0">
                            <div className="text-[12px] font-semibold text-[#007AFF] flex items-center gap-1.5">
                              <Zap className="w-3.5 h-3.5 shrink-0" />
                              <span className="truncate">{act.label}</span>
                            </div>
                            {act.reason && (
                              <div className="text-[11px] text-[var(--text-secondary)] truncate">{act.reason}</div>
                            )}
                          </div>
                          <CheckCircle2 className="w-4 h-4 text-[#34C759] shrink-0" />
                        </button>
                      ))}
                    </div>
                  )}
                </>
              )}
            </div>
          ))}

          {aiLoading && (
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-3 text-[12px] text-[var(--text-secondary)] animate-pulse">
              Gemini анализирует состояние системы…
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="flex items-center gap-2 pt-1">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Спросите про FPS, пинг, лаги или процессы…"
            className="flex-1 px-3.5 py-2 rounded-full liquid-pill bg-transparent text-[12.5px] outline-none placeholder:text-[var(--text-tertiary)]"
          />
          <button
            type="submit"
            disabled={aiLoading || !input.trim()}
            aria-label="Отправить в Gemini"
            className="w-9 h-9 rounded-full bg-[#007AFF] text-white flex items-center justify-center ios-spring cursor-pointer disabled:opacity-45 shrink-0"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </aside>
    </div>
  );
}
