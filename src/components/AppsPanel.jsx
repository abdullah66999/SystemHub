import React, { useState, useEffect, useMemo } from 'react';
import { Search, RefreshCw, Trash2, CheckSquare, Square } from 'lucide-react';
import { ConfirmDialog } from './ConfirmDialog.jsx';

const APP_CATS = [
  { id: 'all', label: 'Все' },
  { id: 'ai', label: 'Реклама и ИИ' },
  { id: 'xbox', label: 'Xbox и игры' },
  { id: 'apps', label: 'Программы' },
];

export function AppsPanel({ apps, loaded, onRefresh, onRemoveApps }) {
  const [cat, setCat] = useState('all');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState([]);
  const [confirmOpen, setConfirmOpen] = useState(false);

  useEffect(() => {
    if (!loaded) onRefresh();
  }, [loaded, onRefresh]);

  const installedList = useMemo(() => apps.filter((a) => a.installed), [apps]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return apps.filter((a) => {
      if (cat !== 'all' && a.category !== cat) return false;
      if (q && !a.name.toLowerCase().includes(q) && !a.id.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [apps, cat, query]);

  const toggleSelect = (id) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const selectSafeBloat = () => {
    const safeIds = installedList
      .filter((a) => a.category === 'ai' || a.id === 'Microsoft.MicrosoftSolitaireCollection' || a.id === 'Clipchamp.Clipchamp')
      .map((a) => a.id);
    setSelected(safeIds);
  };

  return (
    <div className="flex flex-col gap-3.5 pb-4 stagger-reveal">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="inline-flex items-center gap-1 p-1 rounded-2xl liquid-glass">
          {APP_CATS.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => setCat(c.id)}
              className={`px-3.5 py-1.5 rounded-xl text-[12.5px] font-medium ios-spring cursor-pointer ${
                cat === c.id
                  ? 'liquid-glass-strong text-[var(--text-primary)] font-semibold'
                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={selectSafeBloat}
            className="px-3.5 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12.5px] font-medium ios-spring cursor-pointer"
          >
            Выбрать рекламу и ИИ
          </button>
          <button
            type="button"
            onClick={onRefresh}
            className="p-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[#007AFF] ios-spring cursor-pointer"
            title="Обновить список"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
          {selected.length > 0 && (
            <button
              type="button"
              onClick={() => setConfirmOpen(true)}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#FF3B30] text-white text-[12.5px] font-semibold ios-spring cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Удалить ({selected.length})
            </button>
          )}
        </div>
      </div>

      <div className="liquid-glass rounded-[22px] px-4 py-2.5 flex items-center gap-2.5">
        <Search className="w-4 h-4 text-[var(--text-tertiary)] shrink-0" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Поиск встроенных приложений Windows…"
          className="w-full bg-transparent outline-none text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)]"
        />
        <span className="text-[12px] text-[var(--text-secondary)] shrink-0">
          Установлено: {installedList.length}
        </span>
      </div>

      {!loaded ? (
        <div className="liquid-glass rounded-[26px] py-12 text-center text-[13px] text-[var(--text-secondary)]">
          Сканирование установленных пакетов Windows…
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {filtered.map((app) => {
            const isSel = selected.includes(app.id);
            return (
              <div
                key={app.id}
                onClick={() => app.installed && toggleSelect(app.id)}
                className={`liquid-glass rounded-[22px] p-4 flex items-center justify-between gap-3 transition-all ${
                  app.installed ? 'cursor-pointer hover:bg-[var(--glass-hover)]' : 'opacity-55'
                } ${isSel ? 'ring-1 ring-[#007AFF]' : ''}`}
              >
                <div className="flex flex-col gap-0.5 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-[14px] font-semibold truncate">{app.name}</span>
                    {!app.installed && (
                      <span className="px-2 py-0.5 rounded-full bg-[var(--glass-subtle)] text-[10.5px] font-medium text-[var(--text-tertiary)]">
                        Удалено
                      </span>
                    )}
                  </div>
                  <span className="text-[12px] text-[var(--text-secondary)] truncate">{app.desc}</span>
                </div>

                {app.installed && (
                  <button
                    type="button"
                    aria-label={`Выбрать ${app.name}`}
                    className={`shrink-0 ${isSel ? 'text-[#007AFF]' : 'text-[var(--text-tertiary)]'}`}
                  >
                    {isSel ? <CheckSquare className="w-5 h-5" /> : <Square className="w-5 h-5" />}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title={`Удалить выбранные приложения (${selected.length})?`}
        message="Встроенные пакеты будут удалены для текущего пользователя. При необходимости любое приложение можно потом вернуть через Microsoft Store."
        confirmLabel="Удалить"
        onConfirm={() => {
          onRemoveApps(selected);
          setSelected([]);
          setConfirmOpen(false);
        }}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
