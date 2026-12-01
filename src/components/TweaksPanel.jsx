import React, { useState } from 'react';
import { RotateCcw, ShieldAlert, Lock } from 'lucide-react';
import { GlassTooltip } from './GlassTooltip.jsx';
import { ConfirmDialog } from './ConfirmDialog.jsx';

const CATEGORIES = [
  { id: 'all', label: 'Все' },
  { id: 'gaming', label: 'Игры' },
  { id: 'network', label: 'Сеть' },
  { id: 'ai', label: 'Анти-ИИ' },
  { id: 'privacy', label: 'Приватность' },
  { id: 'ui', label: 'Интерфейс' },
  { id: 'system', label: 'Система' },
];

export function TweaksPanel({ tweaks, isAdmin, pendingTweaks = {}, onApplyTweak, onRevertAll, onRelaunchAdmin }) {
  const [cat, setCat] = useState('all');
  const [confirmRevert, setConfirmRevert] = useState(false);

  const visible = cat === 'all' ? tweaks : tweaks.filter((t) => t.category === cat);
  const backupCount = tweaks.filter((t) => t.hasBackup).length;

  return (
    <div className="flex flex-col gap-3.5 pb-4 stagger-reveal">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex items-center gap-2 flex-wrap">
          <div className="inline-flex items-center gap-1 p-1 rounded-2xl liquid-glass flex-wrap">
            {CATEGORIES.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setCat(c.id)}
                className={`px-3 py-1.5 rounded-xl text-[12.5px] font-medium ios-spring cursor-pointer ${
                  cat === c.id
                    ? 'liquid-glass-strong text-[var(--text-primary)] font-semibold'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>
          <GlassTooltip
            title="Раздел «Анти-ИИ» и системные твики"
            text="«Анти-ИИ» вырезает Microsoft Copilot, Windows Recall (фоновые скриншоты), Edge AI и ИИ в Блокноте/Paint. Все настройки перед изменением сохраняются в бэкап."
          />
        </div>

        {backupCount > 0 && (
          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              onClick={() => setConfirmRevert(true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12.5px] font-semibold ios-spring cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5 text-[#007AFF]" />
              <span>Откатить изменения ({backupCount})</span>
            </button>
            <GlassTooltip title="Откат всех твиков" text="Возвращает все изменённые настройки реестра, служб и питания к значениям, которые были до применения в SystemHub." compact />
          </div>
        )}
      </div>

      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            Системные твики (Анти-ИИ политики, HAGS, телеметрия, сеть) требуют запуска от имени администратора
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

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {visible.map((t) => {
          const needsAdminLock = t.requiresAdmin && !isAdmin;
          const isBusy = Object.prototype.hasOwnProperty.call(pendingTweaks, t.id);
          const displayChecked = isBusy ? Boolean(pendingTweaks[t.id]) : Boolean(t.enabled);
          return (
            <div key={t.id} className="liquid-glass rounded-[24px] p-4 flex flex-col justify-between gap-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex flex-col gap-1 min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-[14px] font-semibold leading-snug">{t.title}</span>
                    <GlassTooltip title={t.title} text={t.tip} />
                  </div>
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10.5px] font-semibold ${
                        t.risk === 'safe'
                          ? 'bg-[#34C759]/15 text-[#1f9e44] dark:text-[#4ade80]'
                          : 'bg-[#FF9500]/15 text-[#c76a00] dark:text-[#fbbf24]'
                      }`}
                    >
                      {t.risk === 'safe' ? 'Безопасно' : 'Умеренно'}
                    </span>
                    {needsAdminLock && (
                      <span className="inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full text-[10.5px] font-medium bg-[#FF9500]/12 text-[#c76a00] dark:text-[#fbbf24]">
                        <Lock className="w-2.5 h-2.5" /> Нужен Админ
                      </span>
                    )}
                    {t.hasBackup && (
                      <span className="px-2 py-0.5 rounded-full text-[10.5px] font-medium bg-[#007AFF]/12 text-[#007AFF]">
                        Есть бэкап
                      </span>
                    )}
                    {isBusy && (
                      <span className="px-2 py-0.5 rounded-full text-[10.5px] font-medium bg-[#007AFF]/15 text-[#007AFF]">
                        Применение…
                      </span>
                    )}
                  </div>
                </div>

                <div className="pt-0.5 shrink-0">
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
              </div>
            </div>
          );
        })}
      </div>

      <ConfirmDialog
        open={confirmRevert}
        title="Откатить все твики?"
        message={`Будут восстановлены исходные параметры Windows для ${backupCount} изменённых настроек из сохранённого бэкапа.`}
        confirmLabel="Откатить всё"
        danger={false}
        onConfirm={() => {
          setConfirmRevert(false);
          onRevertAll();
        }}
        onCancel={() => setConfirmRevert(false)}
      />
    </div>
  );
}
