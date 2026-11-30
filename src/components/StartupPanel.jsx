import React, { useState, useMemo } from 'react';
import { Search, RefreshCw, Trash2, ShieldAlert } from 'lucide-react';
import { AppleSwitch } from './AppleSwitch.jsx';
import { ConfirmDialog } from './ConfirmDialog.jsx';

export function StartupPanel({ items, isAdmin, onRefresh, onToggle, onDelete, onRelaunchAdmin }) {
  const [query, setQuery] = useState('');
  const [pendingDelete, setPendingDelete] = useState(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q
      ? items.filter((x) => x.name.toLowerCase().includes(q) || x.command.toLowerCase().includes(q))
      : items;
  }, [items, query]);

  return (
    <div className="flex flex-col gap-3.5 pb-4 stagger-reveal">
      <div className="liquid-glass rounded-[22px] px-4 py-2.5 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 flex-1">
          <Search className="w-4 h-4 text-[var(--text-tertiary)] shrink-0" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Поиск программ в автозагрузке…"
            className="w-full bg-transparent outline-none text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)]"
          />
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium text-[#007AFF] ios-spring cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Обновить
        </button>
      </div>

      {!isAdmin && items.some((x) => x.requiresAdmin) && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            Для отключения системных пунктов («Система») нужны права администратора
          </span>
          <button
            type="button"
            onClick={onRelaunchAdmin}
            className="px-3 py-1 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer shrink-0"
          >
            Перезапустить как Админ
          </button>
        </div>
      )}

      <div className="liquid-glass rounded-[26px] p-2 flex flex-col gap-1">
        {filtered.length === 0 ? (
          <div className="py-10 text-center text-[13px] text-[var(--text-tertiary)]">
            Программы автозагрузки не найдены
          </div>
        ) : (
          filtered.map((item) => (
            <div
              key={item.id}
              className="flex items-center justify-between gap-3 px-3 py-1.5 rounded-2xl hover:bg-[var(--glass-subtle)] transition-colors"
            >
              <div className="flex-1 min-w-0">
                <AppleSwitch
                  checked={item.enabled}
                  disabled={item.requiresAdmin && !isAdmin}
                  onChange={(v) => onToggle(item.id, v)}
                  label={item.name}
                  sublabel={`${item.scopeLabel} · ${item.exe}`}
                />
              </div>
              <button
                type="button"
                disabled={item.requiresAdmin && !isAdmin}
                onClick={() => setPendingDelete(item)}
                title="Удалить запись из автозагрузки"
                className="w-8 h-8 rounded-full hover:bg-[#FF3B30]/15 text-[var(--text-tertiary)] hover:text-[#FF3B30] flex items-center justify-center ios-spring cursor-pointer disabled:opacity-35 shrink-0"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))
        )}
      </div>

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Удалить из автозагрузки?"
        message={`Запись «${pendingDelete?.name || ''}» будет полностью удалена. Сама программа останется на диске. (Чтобы просто временно отключить её, достаточно переключить тумблер.)`}
        confirmLabel="Удалить запись"
        onConfirm={() => {
          if (pendingDelete) onDelete(pendingDelete.id);
          setPendingDelete(null);
        }}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}
