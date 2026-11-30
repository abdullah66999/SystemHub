import React, { useState, useMemo } from 'react';
import { Search, ArrowUpDown, XCircle, Shield } from 'lucide-react';
import { ConfirmDialog } from './ConfirmDialog.jsx';

const textCollator = new Intl.Collator('ru', { numeric: true, sensitivity: 'base' });

export function ProcessesPanel({ processes, onKillProcess }) {
  const [query, setQuery] = useState('');
  const [sortKey, setSortKey] = useState('ramMb'); // 'displayName' | 'ramMb' | 'cpuPercent' | 'count'
  const [sortDir, setSortDir] = useState('descending'); // 'ascending' | 'descending'
  const [statusMsg, setStatusMsg] = useState('');
  const [pendingKill, setPendingKill] = useState(null);

  const toggleSort = (col) => {
    const nextDir = sortKey === col ? (sortDir === 'ascending' ? 'descending' : 'ascending') : col === 'displayName' ? 'ascending' : 'descending';
    setSortKey(col);
    setSortDir(nextDir);
    setStatusMsg(`Сортировка по ${col}, ${nextDir === 'ascending' ? 'по возрастанию' : 'по убыванию'}`);
  };

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = q
      ? processes.filter((p) => p.displayName.toLowerCase().includes(q) || p.name.toLowerCase().includes(q))
      : [...processes];
    const factor = sortDir === 'ascending' ? 1 : -1;
    filtered.sort((a, b) => {
      if (sortKey === 'displayName') {
        return factor * textCollator.compare(a.displayName, b.displayName);
      }
      return factor * ((a[sortKey] ?? 0) - (b[sortKey] ?? 0));
    });
    return filtered;
  }, [processes, query, sortKey, sortDir]);

  const cols = [
    { key: 'displayName', label: 'Приложение', align: 'text-left' },
    { key: 'ramMb', label: 'ОЗУ', align: 'text-right' },
    { key: 'cpuPercent', label: 'CPU', align: 'text-right' },
    { key: 'count', label: 'Процессы', align: 'text-right' },
  ];

  return (
    <div className="flex flex-col gap-3.5 pb-4 stagger-reveal h-full min-h-0">
      <div className="liquid-glass rounded-[22px] px-4 py-2.5 flex items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-2.5 flex-1">
          <Search className="w-4 h-4 text-[var(--text-tertiary)] shrink-0" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Поиск по процессам и программам…"
            className="w-full bg-transparent outline-none text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)]"
          />
        </div>
        <span className="text-[12px] text-[var(--text-secondary)] tabular-nums shrink-0">
          Показано: {rows.length}
        </span>
      </div>

      <div role="status" className="sr-only-live">
        {statusMsg}
      </div>

      <div className="liquid-glass rounded-[26px] flex-1 min-h-0 overflow-auto soft-scroll" role="region" aria-label="Список процессов" tabIndex={0}>
        <table className="w-full border-collapse text-[13px] min-w-[540px]">
          <caption className="sr-only-live">Активные процессы Windows с расходом ОЗУ и процессора</caption>
          <thead className="sticky top-0 z-10 liquid-glass-strong">
            <tr>
              {cols.map((c) => {
                const active = sortKey === c.key;
                return (
                  <th
                    key={c.key}
                    scope="col"
                    aria-sort={active ? sortDir : undefined}
                    className={`${c.align} text-[12px] font-semibold text-[var(--text-secondary)] border-b border-[var(--glass-border-outer)]`}
                  >
                    <button
                      type="button"
                      aria-description="Sortable"
                      onClick={() => toggleSort(c.key)}
                      className={`w-full px-4 py-3 inline-flex items-center gap-1.5 hover:bg-[var(--glass-subtle)] transition-colors cursor-pointer ${
                        c.align === 'text-right' ? 'justify-end' : 'justify-start'
                      }`}
                    >
                      <span>{c.label}</span>
                      <ArrowUpDown className="w-3.5 h-3.5 sort-icon" aria-hidden="true" />
                    </button>
                  </th>
                );
              })}
              <th scope="col" className="text-right px-4 py-3 text-[12px] font-semibold text-[var(--text-secondary)] border-b border-[var(--glass-border-outer)]">
                Действие
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((p) => (
              <tr key={p.name} className="border-b border-[var(--glass-border-outer)]/60 hover:bg-[var(--glass-subtle)] transition-colors">
                <td className="px-4 py-2.5 font-medium">
                  <div className="flex items-center gap-2">
                    <span className="truncate max-w-[240px]">{p.displayName}</span>
                    {p.protected && (
                      <span title="Системный процесс защищён" className="text-[var(--text-tertiary)]">
                        <Shield className="w-3.5 h-3.5" />
                      </span>
                    )}
                  </div>
                </td>
                <td className="px-4 py-2.5 text-right font-semibold tabular-nums" data-value={p.ramMb}>
                  {p.ramMb >= 1024 ? `${(p.ramMb / 1024).toFixed(2)} ГБ` : `${p.ramMb.toFixed(0)} МБ`}
                </td>
                <td className="px-4 py-2.5 text-right tabular-nums text-[var(--text-secondary)]" data-value={p.cpuPercent}>
                  {p.cpuPercent.toFixed(1)}%
                </td>
                <td className="px-4 py-2.5 text-right tabular-nums text-[var(--text-secondary)]" data-value={p.count}>
                  {p.count}
                </td>
                <td className="px-4 py-2.5 text-right">
                  {p.protected ? (
                    <span className="text-[11.5px] text-[var(--text-tertiary)]">Система</span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setPendingKill(p)}
                      className="inline-flex items-center gap-1 px-3 py-1 rounded-full liquid-pill hover:bg-[#FF3B30]/15 hover:text-[#FF3B30] text-[12px] font-medium ios-spring cursor-pointer"
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      Выгрузить
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ConfirmDialog
        open={Boolean(pendingKill)}
        title={`Выгрузить ${pendingKill?.displayName || ''}?`}
        message={`Все процессы "${pendingKill?.name || ''}" (${pendingKill?.count || 0} шт.) будут закрыты, что освободит ~${pendingKill?.ramMb || 0} МБ ОЗУ.`}
        confirmLabel="Выгрузить"
        onConfirm={() => {
          if (pendingKill) onKillProcess(pendingKill.name);
          setPendingKill(null);
        }}
        onCancel={() => setPendingKill(null)}
      />
    </div>
  );
}
