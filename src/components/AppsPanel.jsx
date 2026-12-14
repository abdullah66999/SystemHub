import React, { useState, useEffect, useMemo, useRef } from 'react';
import { Search, RefreshCw, Trash2, CheckSquare, Square, ShieldAlert, Download, Package } from 'lucide-react';
import { ConfirmDialog } from './ConfirmDialog.jsx';
import { GlassTooltip } from './GlassTooltip.jsx';

const APP_CATS = [
  { id: 'all', label: 'Все' },
  { id: 'ai', label: 'Реклама и ИИ' },
  { id: 'xbox', label: 'Xbox и игры' },
  { id: 'apps', label: 'Программы' },
];

export function AppsPanel({
  apps,
  loaded,
  refreshing,
  removing,
  programs = [],
  programsLoaded = false,
  loadingPrograms = false,
  wingetCatalog = { available: true, items: [] },
  installingWingetId = null,
  isAdmin,
  onRefresh,
  onRemoveApps,
  onRefreshPrograms,
  onUninstallProgram,
  onInstallWinget,
  onRelaunchAdmin,
}) {
  const [section, setSection] = useState('bloat'); // 'bloat' | 'installed' | 'winget'
  const [cat, setCat] = useState('all');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState([]);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [uninstallTarget, setUninstallTarget] = useState(null);
  const didAutoLoad = useRef(false);
  const didLoadProgs = useRef(false);

  useEffect(() => {
    if (didAutoLoad.current) return;
    if (!loaded && !refreshing) {
      didAutoLoad.current = true;
      onRefresh();
    }
  }, [loaded, refreshing, onRefresh]);

  useEffect(() => {
    if ((section === 'installed' || section === 'winget') && !programsLoaded && !loadingPrograms && !didLoadProgs.current) {
      didLoadProgs.current = true;
      onRefreshPrograms?.();
    }
  }, [section, programsLoaded, loadingPrograms, onRefreshPrograms]);

  const installedList = useMemo(() => apps.filter((a) => a.installed), [apps]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return apps.filter((a) => {
      if (cat !== 'all' && a.category !== cat) return false;
      if (q && !a.name.toLowerCase().includes(q) && !a.id.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [apps, cat, query]);

  const filteredPrograms = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (programs || []).filter((p) => {
      if (!q) return true;
      return p.name.toLowerCase().includes(q) || (p.publisher || '').toLowerCase().includes(q);
    });
  }, [programs, query]);

  const filteredWinget = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (wingetCatalog?.items || []).filter((w) => {
      if (!q) return true;
      return w.name.toLowerCase().includes(q) || w.desc.toLowerCase().includes(q) || w.id.toLowerCase().includes(q);
    });
  }, [wingetCatalog, query]);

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
      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            Часть системных пакетов Windows (например Copilot / AIX / Phone) удаляются надёжнее с правами администратора
          </span>
          <button
            type="button"
            onClick={onRelaunchAdmin}
            className="px-3 py-1 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer shrink-0"
          >
            Режим Админа
          </button>
        </div>
      )}

      {/* Верхний переключатель: Встроенный мусор | Мои программы (Удаление) | Установщик (WinGet) */}
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="inline-flex items-center gap-1 p-1 rounded-2xl liquid-glass">
          {[
            { id: 'bloat', label: 'Встроенные (Debloat)' },
            { id: 'installed', label: 'Мои программы (Удаление)' },
            { id: 'winget', label: 'Быстрый софт (WinGet)' },
          ].map((sec) => (
            <button
              key={sec.id}
              type="button"
              onClick={() => setSection(sec.id)}
              className={`px-3.5 py-1.5 rounded-xl text-[12.5px] font-medium ios-spring cursor-pointer ${
                section === sec.id
                  ? 'liquid-glass-strong text-[var(--text-primary)] font-semibold'
                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              }`}
            >
              {sec.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          disabled={section === 'bloat' ? refreshing : loadingPrograms}
          onClick={() => (section === 'bloat' ? onRefresh() : onRefreshPrograms?.())}
          className="p-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[#007AFF] ios-spring cursor-pointer disabled:opacity-60"
          title="Обновить список"
        >
          <RefreshCw className={`w-4 h-4 ${(section === 'bloat' ? refreshing : loadingPrograms) ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {section === 'bloat' && (
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex items-center gap-2">
            <div className="inline-flex items-center gap-1 p-1 rounded-2xl liquid-glass">
              {APP_CATS.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setCat(c.id)}
                  className={`px-3 py-1 rounded-xl text-[12px] font-medium ios-spring cursor-pointer ${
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
              title="Удаление встроенного мусора (Debloat)"
              text="Здесь собраны только безопасные к удалению встроенные пакеты Microsoft (Copilot, ИИ-модули, новости, погода, Xbox и лишние программы)."
            />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={selectSafeBloat}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer"
            >
              <span>Выбрать рекламу и ИИ</span>
            </button>
            {selected.length > 0 && (
              <button
                type="button"
                disabled={removing}
                onClick={() => setConfirmOpen(true)}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#FF3B30] text-white text-[12.5px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
              >
                <Trash2 className={`w-3.5 h-3.5 ${removing ? 'animate-pulse' : ''}`} />
                {removing ? 'Удаление…' : `Удалить (${selected.length})`}
              </button>
            )}
          </div>
        </div>
      )}

      <div className="liquid-glass rounded-[22px] px-4 py-2.5 flex items-center gap-2.5">
        <Search className="w-4 h-4 text-[var(--text-tertiary)] shrink-0" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={
            section === 'bloat'
              ? 'Поиск встроенных приложений Windows…'
              : section === 'installed'
              ? 'Поиск установленных программ на ПК…'
              : 'Поиск софта для установки через WinGet…'
          }
          className="w-full bg-transparent outline-none text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)]"
        />
        <span className="text-[12px] text-[var(--text-secondary)] shrink-0 tabular-nums">
          {section === 'bloat'
            ? `Установлено: ${installedList.length}`
            : section === 'installed'
            ? `Программ: ${filteredPrograms.length}`
            : `Пакетов: ${filteredWinget.length}`}
        </span>
      </div>

      {section === 'bloat' && (
        !loaded ? (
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
                    <div className="flex items-center gap-1.5">
                      <span className="text-[14px] font-semibold truncate">{app.name}</span>
                      <GlassTooltip title={app.name} text={`${app.desc} (Пакет: ${app.id})`} compact />
                      {!app.installed && (
                        <span className="px-2 py-0.5 rounded-full bg-[var(--glass-subtle)] text-[10.5px] font-medium text-[var(--text-tertiary)]">
                          Удалено
                        </span>
                      )}
                    </div>
                    <span className="text-[12px] text-[var(--text-secondary)] truncate">{app.desc}</span>
                  </div>

                  {app.installed && (
                    <span className={`shrink-0 ${isSel ? 'text-[#007AFF]' : 'text-[var(--text-tertiary)]'}`}>
                      {isSel ? <CheckSquare className="w-5 h-5" /> : <Square className="w-5 h-5" />}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        )
      )}

      {section === 'installed' && (
        loadingPrograms && !programsLoaded ? (
          <div className="liquid-glass rounded-[26px] py-12 text-center text-[13px] text-[var(--text-secondary)]">
            Чтение установленных программ Windows…
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {filteredPrograms.map((prog) => (
              <div
                key={`${prog.id}-${prog.name}`}
                className="liquid-glass rounded-[22px] p-4 flex items-center justify-between gap-3"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Package className="w-4 h-4 text-[#007AFF] shrink-0" />
                  <div className="min-w-0">
                    <div className="text-[13.5px] font-semibold truncate">{prog.name}</div>
                    <div className="text-[11.5px] text-[var(--text-secondary)] truncate">
                      {prog.publisher}
                      {prog.version ? ` · v${prog.version}` : ''}
                      {prog.sizeMb ? ` · ${prog.sizeMb} МБ` : ''}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setUninstallTarget(prog)}
                  className="px-3 py-1.5 rounded-full liquid-pill hover:bg-[#FF3B30]/15 hover:text-[#FF3B30] text-[11.5px] font-semibold ios-spring cursor-pointer shrink-0"
                  title="Удалить программу и почистить остаточный кэш в AppData"
                >
                  Удалить
                </button>
              </div>
            ))}
          </div>
        )
      )}

      {section === 'winget' && (
        <div className="flex flex-col gap-3">
          {wingetCatalog && wingetCatalog.available === false && (
            <div className="rounded-2xl bg-[#FF9500]/14 px-4 py-3 text-[12.5px] text-[#c76a00] dark:text-[#fbbf24]">
              WinGet пока не найден в вашей Windows — обновите «Установщик приложений» в Microsoft Store.
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {filteredWinget.map((pkg) => {
              const busy = installingWingetId === pkg.id;
              return (
                <div
                  key={pkg.id}
                  className="liquid-glass rounded-[22px] p-4 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="text-[14px] font-semibold truncate">{pkg.name}</div>
                    <div className="text-[12px] text-[var(--text-secondary)] truncate">{pkg.desc}</div>
                  </div>
                  <button
                    type="button"
                    disabled={Boolean(installingWingetId)}
                    onClick={() => onInstallWinget?.(pkg.id)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#007AFF] text-white text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-55 shrink-0"
                  >
                    <Download className={`w-3.5 h-3.5 ${busy ? 'animate-bounce' : ''}`} />
                    {busy ? 'Установка…' : 'Установить'}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title={`Удалить выбранные приложения (${selected.length})?`}
        message="Встроенные пакеты будут удалены. При необходимости любое приложение можно потом вернуть через Microsoft Store."
        confirmLabel="Удалить"
        onConfirm={() => {
          onRemoveApps(selected);
          setSelected([]);
          setConfirmOpen(false);
        }}
        onCancel={() => setConfirmOpen(false)}
      />

      <ConfirmDialog
        open={Boolean(uninstallTarget)}
        title={`Удалить «${uninstallTarget?.name || ''}»?`}
        message="Откроется штатный деинсталлятор программы, а после удаления SystemHub автоматически проверит и удалит остаточный кэш в AppData."
        confirmLabel="Удалить"
        onConfirm={() => {
          const t = uninstallTarget;
          setUninstallTarget(null);
          if (t) onUninstallProgram?.(t);
        }}
        onCancel={() => setUninstallTarget(null)}
      />
    </div>
  );
}
